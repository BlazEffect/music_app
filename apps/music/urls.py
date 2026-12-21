from django.urls import path

from .catalog.views import (
    AlbumDetailView,
    ArtistDetailView,
    ArtistListView,
    CatalogView,
    TrackDetailView,
)

app_name = "music"

urlpatterns = [
    path(
        "music/",
        CatalogView.as_view(),
        name="catalog",
    ),
    path(
        "artists/",
        ArtistListView.as_view(),
        name="artist_list",
    ),
    path(
        "artists/<str:slug>/",
        ArtistDetailView.as_view(),
        name="artist_detail",
    ),
    path(
        "albums/<int:pk>/",
        AlbumDetailView.as_view(),
        name="album_detail",
    ),
    path(
        "tracks/<int:pk>/",
        TrackDetailView.as_view(),
        name="track_detail",
    ),
]
