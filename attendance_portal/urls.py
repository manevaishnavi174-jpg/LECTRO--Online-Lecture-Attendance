from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.http import FileResponse
from django.urls import include, path


def service_worker(request):
    """Serve the service worker from the site root so it controls the whole site."""
    sw = Path(settings.BASE_DIR) / "static" / "pwa" / "sw.js"
    response = FileResponse(open(sw, "rb"), content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
    return response


urlpatterns = [
    path("sw.js", service_worker, name="service_worker"),
    path("admin/", admin.site.urls),
    path("", include("portal.urls")),
]
