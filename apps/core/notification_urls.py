from django.urls import path
from . import notification_views as views

app_name = "notifications"

urlpatterns = [
    path(
        "notifications/",
        views.notifications_page,
        name="list",
    ),
    path(
        "notifications/unread-count/",
        views.unread_count,
        name="unread_count",
    ),
    path(
        "notifications/read-all/",
        views.mark_all_read,
        name="mark_all_read",
    ),
    path(
        "notifications/<int:pk>/read/",
        views.mark_read,
        name="mark_read",
    ),

    path(
        "notifications/settings/",
        views.notification_settings,
        name="settings",
    ),

    path(
        "notifications/delete-all/",
        views.delete_all_notifications,
        name="delete_all",
    ),

    path(
        "notifications/<int:pk>/delete/",
        views.delete_notification,
        name="delete",
    ),

]
