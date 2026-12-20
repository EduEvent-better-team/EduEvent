"""The project's URLs plus C4, used only with test_settings.py."""

from django.urls import include, path

from backend.app.urls import urlpatterns as project_urlpatterns

urlpatterns = [
    *project_urlpatterns,
    path("catalogue/", include("backend.modules.catalogue.urls")),
]
