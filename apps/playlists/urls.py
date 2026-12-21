from django.urls import path

from . import views, bulk_views

app_name = "playlists"

urlpatterns = [
    path(
        "playlists/",
        views.playlist_list,
        name="list",
    ),
    path(
        "playlists/new/",
        views.playlist_create_page,
        name="new",
    ),
    path(
        "playlists/create/",
        views.playlist_create,
        name="create",
    ),
    path(
        "playlists/<int:pk>/",
        views.playlist_detail,
        name="detail",
    ),
    path(
        "playlists/<int:pk>/edit/",
        views.playlist_edit_page,
        name="edit",
    ),
    path(
        "playlists/<int:pk>/update/",
        views.playlist_update,
        name="update",
    ),
    path(
        "playlists/<int:pk>/delete/",
        views.playlist_delete,
        name="delete",
    ),
    path(
        "playlists/<int:pk>/tracks/add/",
        views.playlist_add_track,
        name="add_track",
    ),
    path(
        "playlists/<int:pk>/tracks/<int:item_id>/remove/",
        views.playlist_remove_track,
        name="remove_track",
    ),
    path(
        "playlists/<int:pk>/tracks/<int:item_id>/move/",
        views.playlist_move_track,
        name="move_track",
    ),
    path(
        "favorites/",
        views.favorite_list,
        name="favorites",
    ),
    path(
        "favorites/status/",
        views.favorite_status,
        name="favorite_status",
    ),
    path(
        "favorites/<int:track_id>/toggle/",
        views.favorite_toggle,
        name="favorite_toggle",
    ),

    path(
        "<int:playlist_id>/tracks/search/",
        bulk_views.search_playlist_tracks,
        name="tracks_search",
    ),

    path(
        "<int:playlist_id>/tracks/bulk-add/",
        bulk_views.bulk_add_tracks,
        name="bulk_add_tracks",
    ),

]
