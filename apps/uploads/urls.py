from django.urls import path

from apps.uploads.views import PhotoUploadAPIView

app_name = "uploads"

urlpatterns = [
    path("uploads/photos", PhotoUploadAPIView.as_view(), name="photo-upload"),
]
