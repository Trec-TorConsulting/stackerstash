from __future__ import annotations

import io

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from PIL import Image

from apps.accounts.models import User, Workspace
from apps.catalog.models import CollectionItem, ItemPhoto

COMMAND_MODULE = "apps.catalog.management.commands.backfill_item_thumbnails"


def _make_jpeg_bytes(size: tuple[int, int] = (1200, 900)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=(180, 140, 60))
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


@pytest.fixture
def vault(tmp_path, settings):
    settings.MEDIA_ROOT = str(tmp_path)
    user = User.objects.create_user(email="thumb@example.com", password="StrongPassword!123")
    return Workspace.objects.create(name="Thumb Vault", slug="thumb-vault", owner=user)


def _make_photo(ws: Workspace, name: str, label: str = "OBVERSE") -> ItemPhoto:
    item = CollectionItem.objects.create(
        workspace=ws,
        title=f"Coin {name}",
        category=CollectionItem.Category.COIN,
    )
    return ItemPhoto.objects.create(
        workspace=ws,
        item=item,
        image=ContentFile(_make_jpeg_bytes(), name=f"{name}.jpg"),
        label=label,
        is_primary=True,
    )


@pytest.mark.django_db
def test_backfill_item_thumbnails_generates_missing_and_is_idempotent(vault):
    photo = _make_photo(vault, "morgan")
    assert not photo.thumbnail

    # Dry run does not modify DB
    dry_out = io.StringIO()
    call_command("backfill_item_thumbnails", dry_run=True, stdout=dry_out)
    assert "1 ItemPhoto record(s) missing thumbnails" in dry_out.getvalue()
    photo.refresh_from_db()
    assert not photo.thumbnail

    # Real run generates WebP thumbnail
    out = io.StringIO()
    call_command("backfill_item_thumbnails", stdout=out)
    assert "1 thumbnail(s) generated, 0 failed" in out.getvalue()
    photo.refresh_from_db()
    assert photo.thumbnail
    assert photo.thumbnail.name.endswith(".webp")

    # Second run is a no-op (idempotent)
    out2 = io.StringIO()
    call_command("backfill_item_thumbnails", stdout=out2)
    assert "0 thumbnail(s) generated, 0 failed" in out2.getvalue()


@pytest.mark.django_db
def test_backfill_item_thumbnails_respects_limit(vault):
    first = _make_photo(vault, "first")
    second = _make_photo(vault, "second", label="REVERSE")

    out = io.StringIO()
    call_command("backfill_item_thumbnails", limit=1, stdout=out)
    assert "1 thumbnail(s) generated, 0 failed" in out.getvalue()

    first.refresh_from_db()
    second.refresh_from_db()
    assert first.thumbnail
    assert not second.thumbnail


@pytest.mark.django_db
def test_backfill_item_thumbnails_counts_failures_and_continues(vault, monkeypatch):
    _make_photo(vault, "broken")

    def _boom(_raw: bytes):
        raise ValueError("corrupt image")

    monkeypatch.setattr(f"{COMMAND_MODULE}.generate_image_thumbnail", _boom)

    out = io.StringIO()
    call_command("backfill_item_thumbnails", stdout=out)
    assert "0 thumbnail(s) generated, 1 failed" in out.getvalue()
