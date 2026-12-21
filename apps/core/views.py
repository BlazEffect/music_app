from django.shortcuts import render

from apps.music.models import Album, Artist, PublicationStatus, Track


def home_view(request):
    latest_tracks = (
        Track.objects.published()
        .select_related("album")
        .prefetch_related("artists")
        .order_by("-release_date", "-pk")[:8]
    )

    latest_albums = (
        Album.objects
        .filter(status=PublicationStatus.PUBLISHED)
        .select_related("artist")
        .order_by("-release_date", "-pk")[:8]
    )

    featured_artists = (
        Artist.objects
        .order_by("name")[:8]
    )

    return render(
        request,
        "core/home.html",
        {
            "latest_tracks": latest_tracks,
            "latest_albums": latest_albums,
            "featured_artists": featured_artists,
        },
    )