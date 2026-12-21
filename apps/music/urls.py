from django.urls import path

from .catalog.views import (
    AlbumDetailView,
    ArtistDetailView,
    ArtistListView,
    CatalogView,
    TrackDetailView,
)
from .following import views as following_views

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
    path(
        "following/",
        following_views.following_list,
        name="following",
    ),

    path(
        "artists/<str:slug>/follow/",
        following_views.follow_artist,
        name="follow_artist",
    ),

    path(
        "artists/<str:slug>/unfollow/",
        following_views.unfollow_artist,
        name="unfollow_artist",
    ),
    path(
        "new-releases/",
        following_views.new_releases,
        name="new_releases",
    ),
]
