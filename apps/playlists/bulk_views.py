from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.music.models import Track

from .models import Playlist
from .services import add_tracks_to_playlist


@login_required
@require_GET
def search_playlist_tracks(request, playlist_id):
    get_object_or_404(
        Playlist,
        pk=playlist_id,
        owner=request.user,
    )

    query = " ".join(
        (request.GET.get("q") or "").split()
    )[:100]

    if len(query) < 2:
        return JsonResponse({"results": []})

    tracks = (
        Track.objects.published()
        .filter(
            Q(title__icontains=query)
            | Q(artists__name__icontains=query)
        )
        .distinct()
        .prefetch_related("artists")
        .order_by("title", "pk")[:15]
    )

    results = []

    for track in tracks:
        results.append({
            "id": track.pk,
            "title": track.title,
            "artists": ", ".join(
                artist.name
                for artist in track.artists.all()
            ),
        })

    return JsonResponse({
        "results": results,
    })


@login_required
@require_POST
def bulk_add_tracks(request, playlist_id):
    get_object_or_404(
        Playlist,
        pk=playlist_id,
        owner=request.user,
    )

    track_ids = request.POST.getlist("track_ids")

    try:
        playlist, added_count = add_tracks_to_playlist(
            playlist_id=playlist_id,
            user=request.user,
            track_ids=track_ids,
        )
    except ValidationError as exc:
        return JsonResponse(
            {
                "success": False,
                "errors": exc.messages,
            },
            status=400,
        )

    return JsonResponse({
        "success": True,
        "added_count": added_count,
        "url": reverse(
            "playlists:detail",
            args=[playlist.pk],
        ),
    })
