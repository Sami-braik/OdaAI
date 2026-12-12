from django.urls import path

from apps.common.views import LivenessAPIView, ReadinessAPIView

app_name = "common"

urlpatterns = [
    path("health/live", LivenessAPIView.as_view(), name="health-live"),
    path("health/ready", ReadinessAPIView.as_view(), name="health-ready"),
]
