from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.common.urls")),
    path("api/v1/", include("apps.catalog.urls")),
    path("api/v1/", include("apps.uploads.urls")),
    path("api/v1/", include("apps.analyses.urls")),
]
