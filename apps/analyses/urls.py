from django.urls import path

from apps.analyses.views import RoomAnalysisConfirmAPIView, RoomAnalysisCreateAPIView

app_name = "analyses"

# Slashless; the ID is matched as text so a malformed ID gets the JSON 404.
urlpatterns = [
    path("room-analyses", RoomAnalysisCreateAPIView.as_view(), name="analysis-create"),
    path(
        "room-analyses/<str:analysis_id>/confirm",
        RoomAnalysisConfirmAPIView.as_view(),
        name="analysis-confirm",
    ),
]
