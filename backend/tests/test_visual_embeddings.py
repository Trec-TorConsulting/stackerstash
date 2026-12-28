from __future__ import annotations

import io
import json
import sys
import time
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import numpy as np
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from PIL import Image

from apps.vision import embeddings
from apps.vision.management.commands.build_visual_reference_index import _load_image_bytes
from apps.vision.models import PublicCertIdentity, VisualReferenceEmbedding


def _jpeg_bytes(color=(120, 120, 120)) -> bytes:
    img = Image.new("RGB", (64, 64), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _reset_embedder_state():
    embeddings._EMBEDDER_SESSION = None
    embeddings._EMBEDDER_MODEL_PATH = ""
    embeddings._EMBEDDER_LAST_FAIL_TS = 0.0
    embeddings.clear_embedding_index_cache()
    yield
    embeddings._EMBEDDER_SESSION = None
    embeddings._EMBEDDER_MODEL_PATH = ""
    embeddings._EMBEDDER_LAST_FAIL_TS = 0.0
    embeddings.clear_embedding_index_cache()


def test_pack_and_unpack_embedding_edge_cases():
    assert embeddings.pack_embedding([]) == b""
    assert embeddings.pack_embedding([0.0, 0.0]) == b""
    assert embeddings.pack_embedding([float("nan"), 1.0]) == b""

    blob = embeddings.pack_embedding([3.0, 4.0])
    vec = embeddings.unpack_embedding(blob, 2)
    assert vec is not None
    assert np.allclose(vec, [0.6, 0.8], atol=1e-5)

    assert embeddings.unpack_embedding(blob, 0) is None
    assert embeddings.unpack_embedding(b"short", 2) is None
    bad_blob = np.array([float("nan"), 1.0], dtype=np.float32).tobytes()
    assert embeddings.unpack_embedding(bad_blob, 2) is None


def test_embedder_lazy_load_missing_backoff_and_inference(tmp_path, settings):
    # Unset / missing model path degrades cleanly
    settings.VISUAL_EMBEDDING_MODEL_PATH = ""
    assert embeddings._get_embedder_session() is None
    assert embeddings.compute_image_embedding(_jpeg_bytes()) is None

    model_file = tmp_path / "dummy.onnx"
    model_file.write_bytes(b"fake-onnx")
    settings.VISUAL_EMBEDDING_MODEL_PATH = str(model_file)

    # Failure triggers 60s retry backoff
    bad_ort = types.SimpleNamespace(
        InferenceSession=MagicMock(side_effect=RuntimeError("bad onnx"))
    )
    with patch.dict(sys.modules, {"onnxruntime": bad_ort}):
        assert embeddings._get_embedder_session() is None
        assert embeddings._EMBEDDER_LAST_FAIL_TS > 0.0
        # Backoff hit avoids second InferenceSession call
        assert embeddings._get_embedder_session() is None
        assert bad_ort.InferenceSession.call_count == 1

    # Reset backoff and test successful lazy load + cache hit + inference
    embeddings._EMBEDDER_LAST_FAIL_TS = 0.0
    fake_input = types.SimpleNamespace(name="pixel_values")
    fake_session = MagicMock()
    fake_session.get_inputs.return_value = [fake_input]
    fake_session.run.return_value = [np.array([[3.0, 4.0]], dtype=np.float32)]
    good_ort = types.SimpleNamespace(InferenceSession=MagicMock(return_value=fake_session))
    with patch.dict(sys.modules, {"onnxruntime": good_ort}):
        s1 = embeddings._get_embedder_session()
        s2 = embeddings._get_embedder_session()
        assert s1 is s2 is fake_session
        assert good_ort.InferenceSession.call_count == 1
        out = embeddings.compute_image_embedding(_jpeg_bytes())
        assert out is not None and np.allclose(out, [0.6, 0.8], atol=1e-5)

        # Corrupt image bytes return None
        assert embeddings.compute_image_embedding(b"not-an-image") is None

        # Zero output vector returns None
        fake_session.run.return_value = [np.array([[0.0, 0.0]], dtype=np.float32)]
        assert embeddings.compute_image_embedding(_jpeg_bytes()) is None

        # Session runtime error returns None cleanly
        fake_session.run.side_effect = RuntimeError("ort crash")
        assert embeddings.compute_image_embedding(_jpeg_bytes()) is None


def test_embedder_double_checked_lock_branch(tmp_path, settings):
    model_file = tmp_path / "dummy.onnx"
    model_file.write_bytes(b"fake")
    settings.VISUAL_EMBEDDING_MODEL_PATH = str(model_file)
    embeddings._EMBEDDER_MODEL_PATH = str(model_file)
    sentinel = object()
    embeddings._EMBEDDER_SESSION = sentinel
    # Hit fast path
    assert embeddings._get_embedder_session() is sentinel
    # Exercise inner lock check by simulating model path swap race
    embeddings._EMBEDDER_LAST_FAIL_TS = time.monotonic() + 30.0
    embeddings._EMBEDDER_SESSION = None
    assert embeddings._get_embedder_session() is None

    # Exercise inner lock check returning already-initialized session via custom lock
    class _SetOnEnterLock:
        def __enter__(self):
            embeddings._EMBEDDER_SESSION = sentinel
            return self

        def __exit__(self, *args):
            return False

    embeddings._EMBEDDER_SESSION = None
    with patch.object(embeddings, "_EMBEDDER_LOCK", _SetOnEnterLock()):
        assert embeddings._get_embedder_session() is sentinel


@pytest.mark.django_db
def test_numpy_index_search_dedup_cache_and_pgvector_fallback(settings):
    # Empty index returns []
    assert embeddings.search_visual_references([1.0, 0.0]) == []

    # Invalid query returns []
    assert embeddings.search_visual_references([0.0, 0.0]) == []

    # Add valid entries + corrupted blob + mismatched dim
    VisualReferenceEmbedding.objects.create(
        reference_key="morgan-dollar",
        category="COIN",
        series="Morgan Dollar",
        title="Morgan Silver Dollar",
        side="OBVERSE",
        model_version="siglip-base-v1",
        embedding_dim=2,
        embedding_blob=embeddings.pack_embedding([1.0, 0.0]),
    )
    VisualReferenceEmbedding.objects.create(
        reference_key="morgan-dollar",
        category="COIN",
        series="Morgan Dollar",
        title="Morgan Silver Dollar",
        side="REVERSE",
        model_version="siglip-base-v1",
        embedding_dim=2,
        embedding_blob=embeddings.pack_embedding([0.9, 0.4358]),
    )
    VisualReferenceEmbedding.objects.create(
        reference_key="peace-dollar",
        category="COIN",
        series="Peace Dollar",
        title="Peace Silver Dollar",
        side="OBVERSE",
        model_version="siglip-base-v1",
        embedding_dim=2,
        embedding_blob=embeddings.pack_embedding([0.0, 1.0]),
    )
    VisualReferenceEmbedding.objects.create(
        reference_key="corrupt-ref",
        category="COIN",
        series="",
        title="Bad Blob",
        side="OBVERSE",
        model_version="siglip-base-v1",
        embedding_dim=2,
        embedding_blob=b"bad",
    )
    VisualReferenceEmbedding.objects.create(
        reference_key="dim-mismatch",
        category="COIN",
        series="",
        title="Wrong Dim",
        side="OBVERSE",
        model_version="siglip-base-v1",
        embedding_dim=3,
        embedding_blob=embeddings.pack_embedding([1.0, 0.0, 0.0]),
    )

    hits = embeddings.search_visual_references([1.0, 0.0], top_k=3)
    assert len(hits) == 2
    assert hits[0]["reference_key"] == "morgan-dollar"
    assert hits[0]["similarity"] == pytest.approx(1.0, abs=1e-4)

    # Cached index hit
    hits_cached = embeddings.search_visual_references([1.0, 0.0], top_k=3)
    assert hits_cached[0]["reference_key"] == "morgan-dollar"

    # Query with mismatched dimension returns []
    assert embeddings.search_visual_references([1.0, 0.0, 0.0, 0.0]) == []

    # pgvector path enabled on SQLite returns None (falls back cleanly)
    settings.VISUAL_EMBEDDING_USE_PGVECTOR = True
    assert embeddings._search_pgvector(np.array([1.0, 0.0]), model_version="siglip-base-v1", top_k=2) is None

    # pgvector mocked returning hits directly through search_visual_references
    fake_row = types.SimpleNamespace(
        reference_key="morgan-dollar",
        category="COIN",
        series="Morgan Dollar",
        title="Morgan Silver Dollar",
        side="OBVERSE",
        distance=0.05,
    )
    fake_qs = MagicMock()
    fake_qs.annotate.return_value.order_by.return_value = [fake_row]
    fake_pg = types.SimpleNamespace(CosineDistance=lambda *a, **kw: None)
    pg_conn = types.SimpleNamespace(vendor="postgresql")
    with (
        patch.object(embeddings, "connection", pg_conn),
        patch.dict(sys.modules, {"pgvector": types.SimpleNamespace(django=fake_pg), "pgvector.django": fake_pg}),
        patch.object(VisualReferenceEmbedding.objects, "filter", return_value=fake_qs),
    ):
        pg_res = embeddings.search_visual_references([1.0, 0.0], top_k=2)
        assert pg_res and pg_res[0]["similarity"] == pytest.approx(0.95, abs=1e-4)

    # pgvector error falls back to None
    with (
        patch.object(embeddings, "connection", pg_conn),
        patch.dict(sys.modules, {"pgvector.django": None}),
    ):
        assert embeddings._search_pgvector(
            np.array([1.0, 0.0]), model_version="siglip-base-v1", top_k=2
        ) is None


@pytest.mark.django_db
def test_only_corrupt_embeddings_returns_empty():
    VisualReferenceEmbedding.objects.create(
        reference_key="only-bad",
        category="COIN",
        series="",
        title="Bad",
        side="OBVERSE",
        model_version="siglip-base-v1",
        embedding_dim=2,
        embedding_blob=b"bad",
    )
    rows, matrix = embeddings._load_numpy_index("siglip-base-v1", 2)
    assert rows == [] and matrix is None


@pytest.mark.django_db
def test_match_visual_embedding_and_format_hints():
    assert embeddings.match_visual_embedding([])["matches"] == []

    VisualReferenceEmbedding.objects.create(
        reference_key="ase",
        category="COIN",
        series="American Silver Eagle",
        title="American Silver Eagle",
        side="OBVERSE",
        model_version="siglip-base-v1",
        embedding_dim=2,
        embedding_blob=embeddings.pack_embedding([1.0, 0.0]),
    )
    VisualReferenceEmbedding.objects.create(
        reference_key="maple",
        category="COIN",
        series="Maple Leaf",
        title="Canadian Silver Maple Leaf",
        side="OBVERSE",
        model_version="siglip-base-v1",
        embedding_dim=2,
        embedding_blob=embeddings.pack_embedding([0.6, 0.8]),
    )

    with patch.object(embeddings, "compute_image_embedding", return_value=None):
        assert embeddings.match_visual_embedding([(_jpeg_bytes(), "image/jpeg")])["matches"] == []

    with patch.object(
        embeddings,
        "compute_image_embedding",
        side_effect=[[0.98, 0.199], [1.0, 0.0]],
    ):
        res = embeddings.match_visual_embedding(
            [(_jpeg_bytes(), "image/jpeg"), (_jpeg_bytes(), "image/jpeg")]
        )
        assert res["matches"][0]["reference_key"] == "ase"
        assert res["top1_similarity"] == pytest.approx(1.0, abs=1e-3)
        assert res["margin"] >= 0.25

    hints = embeddings.format_visual_hints(
        [
            {"title": "American Silver Eagle", "series": "American Silver Eagle", "similarity": 0.91},
            {"title": "Generic Token", "series": "", "similarity": 0.80},
            {"title": "", "series": "X", "similarity": 0.95},
            {"title": "Low Score", "series": "Y", "similarity": 0.40},
            {"title": "Extra1", "series": "", "similarity": 0.88},
            {"title": "Extra2", "series": "", "similarity": 0.87},
        ],
        limit=3,
    )
    assert hints == [
        "American Silver Eagle (series=American Silver Eagle, score=0.91)",
        "Generic Token (score=0.80)",
        "Extra1 (score=0.88)",
    ]


@pytest.mark.django_db
def test_build_visual_reference_index_command_and_tenant_safety(tmp_path):
    from datetime import timedelta

    from django.utils import timezone

    # Tenant-safety schema assertions
    field_names = {f.name for f in VisualReferenceEmbedding._meta.get_fields()}
    assert "workspace" not in field_names
    assert "user" not in field_names
    assert "serial_number" not in field_names
    assert "cert_number" not in field_names

    # Missing manifest raises CommandError
    with pytest.raises(CommandError, match="not found"):
        call_command("build_visual_reference_index", manifest=str(tmp_path / "missing.json"))

    # Non-list manifest raises CommandError
    bad_manifest = tmp_path / "bad.json"
    bad_manifest.write_text("{}", encoding="utf-8")
    with pytest.raises(CommandError, match="list"):
        call_command("build_visual_reference_index", manifest=str(bad_manifest))

    img_file = tmp_path / "ase.jpg"
    img_file.write_bytes(_jpeg_bytes())
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            [
                {
                    "reference_key": "us-ase",
                    "title": "American Silver Eagle",
                    "series": "American Silver Eagle",
                    "category": "COIN",
                    "side": "BAD_SIDE",
                    "image_path": str(img_file),
                },
                {"reference_key": "", "title": "Skip", "image_path": str(img_file)},
                {"reference_key": "no-img", "title": "Skip", "image_path": str(tmp_path / "gone.jpg")},
            ]
        ),
        encoding="utf-8",
    )

    out = io.StringIO()
    with patch(
        "apps.vision.management.commands.build_visual_reference_index.compute_image_embedding",
        return_value=[0.6, 0.8],
    ):
        call_command("build_visual_reference_index", manifest=str(manifest), stdout=out)
        # Idempotent re-run keeps 1 row
        call_command("build_visual_reference_index", manifest=str(manifest), stdout=out)
    assert VisualReferenceEmbedding.objects.count() == 1
    assert VisualReferenceEmbedding.objects.first().side == VisualReferenceEmbedding.Side.OBVERSE
    assert "Indexed 1 visual embeddings (skipped 2)." in out.getvalue()

    # Empty vector / zero-norm blob skips cleanly
    with patch(
        "apps.vision.management.commands.build_visual_reference_index.compute_image_embedding",
        return_value=None,
    ):
        call_command("build_visual_reference_index", manifest=str(manifest), stdout=out)
    with patch(
        "apps.vision.management.commands.build_visual_reference_index.compute_image_embedding",
        return_value=[0.0, 0.0],
    ):
        call_command("build_visual_reference_index", manifest=str(manifest), stdout=out)

    # _load_image_bytes helper branches
    assert _load_image_bytes("") is None
    assert _load_image_bytes("http://example.com/a.jpg", allow_https=True) is None
    fake_client = MagicMock()
    fake_resp = MagicMock()
    fake_resp.raise_for_status.return_value = None
    fake_resp.iter_bytes.return_value = [_jpeg_bytes()]
    fake_client.__enter__.return_value.get.return_value = fake_resp
    with (
        patch(
            "apps.vision.management.commands.build_visual_reference_index.create_safe_httpx_client",
            return_value=fake_client,
        ),
        patch(
            "apps.vision.management.commands.build_visual_reference_index.read_bounded_response",
            return_value=_jpeg_bytes(),
        ),
    ):
        assert _load_image_bytes("https://example.com/a.jpg", allow_https=True) is not None
    with patch(
        "apps.vision.management.commands.build_visual_reference_index.create_safe_httpx_client",
        side_effect=httpx.ConnectError("blocked"),
    ):
        assert _load_image_bytes("https://example.com/a.jpg", allow_https=True) is None

    # --include-public-certs opt-in path
    PublicCertIdentity.objects.create(
        grading_service="PCGS",
        cert_number="53646429",
        title="1963-D Quarter",
        series="Washington Quarter",
        official_images=[123, str(img_file)],
        expires_at=timezone.now() + timedelta(days=30),
    )
    out2 = io.StringIO()
    with patch(
        "apps.vision.management.commands.build_visual_reference_index.compute_image_embedding",
        return_value=[1.0, 0.0],
    ):
        call_command("build_visual_reference_index", include_public_certs=True, stdout=out2)
    assert VisualReferenceEmbedding.objects.filter(reference_key="cert:pcgs:53646429").count() == 1
    assert "Indexed 1" in out2.getvalue()

    # Keep Path unused? Remove? No, check lint.
    assert Path(img_file).exists()
