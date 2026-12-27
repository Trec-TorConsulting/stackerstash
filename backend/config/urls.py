import mimetypes
import re
from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.core.files.storage import default_storage
from django.http import (
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseNotModified,
    HttpResponseRedirect,
)
from django.urls import path, re_path
from django.views.static import serve

from apps.catalog.corpus_views import (
    corpus_chunk_view,
    corpus_delta_view,
    corpus_manifest_view,
    corpus_sqlite_view,
)

from .api import api
from .health import healthz, readyz
from .media_signing import MediaSignatureError, verify_signed_media_path
from .metrics import metrics_view

# Minimal container images (e.g. python:3.12-slim) omit /etc/mime.types entries for modern
# image formats, causing django.views.static.serve to return application/octet-stream with
# X-Content-Type-Options: nosniff, which breaks WebP thumbnail decoding on iOS.
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("image/heic", ".heic")

admin.site.site_header = "Stacker Stash Admin"
admin.site.site_title = "Stacker Stash Operator Portal"


_VARIANT_TIER_RE = re.compile(r"-w(\d{3,4})\.webp$")
_IMMUTABLE_CACHE = "private, max-age=31536000, immutable, no-transform"


def _weak_etag(path: Path) -> str | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return f'"{st.st_mtime_ns:x}-{st.st_size:x}"'


def _record_media_event(rel_path: str, status_code: int) -> None:
    try:
        from .metrics import record_image_event

        match = _VARIANT_TIER_RE.search(rel_path)
        record_image_event(f"served_w{match.group(1)}" if match else "served_original")
        if status_code == 304:
            record_image_event("revalidated_304")
    except Exception:  # pragma: no cover - metrics must never break media serving
        pass


def serve_media(request, path: str):
    """Serve uploaded media files only when presented with a valid HMAC signature.

    Object paths are uuid-versioned (any pixel change yields a new path), so successful responses are
    cacheable as immutable. Clients key their caches by the unsigned path so URL re-signing does not
    force a re-download; ETag validation covers clients that revalidate anyway.
    """
    try:
        rel_path = verify_signed_media_path(path)
    except MediaSignatureError as exc:
        return HttpResponseForbidden(str(exc))
    backend = getattr(settings, "MEDIA_STORAGE_BACKEND", "local")
    if backend == "s3":
        response = HttpResponseRedirect(default_storage.url(rel_path))
        # The 302 target is a presigned URL that expires; never cache the redirect past that.
        response["Cache-Control"] = (
            f"private, max-age={int(getattr(settings, 'MEDIA_REDIRECT_MAX_AGE', 3000))}"
        )
    else:
        etag = _weak_etag(Path(settings.MEDIA_ROOT) / rel_path)
        if etag and request.META.get("HTTP_IF_NONE_MATCH", "").strip() == etag:
            response = HttpResponseNotModified()
            response["ETag"] = etag
        elif getattr(settings, "USE_X_ACCEL_REDIRECT", False):
            response = HttpResponse()
            response["X-Accel-Redirect"] = f"/_internal_media/{rel_path}"
            if etag:
                response["ETag"] = etag
        else:
            response = serve(request, rel_path, document_root=settings.MEDIA_ROOT)
            if etag:
                response["ETag"] = etag
        response["Cache-Control"] = _IMMUTABLE_CACHE
    response["Vary"] = "Accept-Encoding"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'"
    response["Referrer-Policy"] = "same-origin"
    _record_media_event(rel_path, response.status_code)
    return response


media_prefix = re.escape(settings.MEDIA_URL.lstrip("/"))

urlpatterns = [
    path("super-admin/", admin.site.urls),
    path("healthz", healthz, name="healthz"),
    path("readyz", readyz, name="readyz"),
    path("metrics", metrics_view, name="metrics"),
    path("api/v1/", api.urls),
    path("api/corpus/manifest.json", corpus_manifest_view, name="corpus-manifest"),
    path("api/corpus/chunks/<str:chunk_name>.<str:sha256>.json", corpus_chunk_view, name="corpus-chunk"),
    path("api/corpus/sqlite/<str:version>.sqlite.gz", corpus_sqlite_view, name="corpus-sqlite"),
    path("api/corpus/deltas/<str:from_version>..<str:to_version>.json", corpus_delta_view, name="corpus-delta"),
    re_path(rf"^{media_prefix}(?P<path>.*)$", serve_media),
]

