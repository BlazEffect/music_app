
from django.urls import path

from . import views


app_name = "player"

urlpatterns = [
    path(
        "listening/start/",
        views.start_listening,
        name="start",
    ),
    path(
        "listening/<uuid:session_id>/report/",
        views.report_listening,
        name="report",
    ),
    path(
        "history/",
        views.listening_history,
        name="history",
    ),
]
