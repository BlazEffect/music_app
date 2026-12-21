from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.music.models import Track

from .forms import PlaylistForm
from .models import FavoriteTrack, Playlist
from .services import add_track, move_track, remove_track


def json_error(message, status=400):
    return JsonResponse(
        {"success": False, "error": message},
        status=status,
    )


def owned_playlist(request, pk):
    return get_object_or_404(
        Playlist,
        pk=pk,
        owner=request.user,
    )


@login_required
@require_GET
def playlist_list(request):
    playlists = (
        Playlist.objects
        .filter(owner=request.user)
        .order_by("-updated_at", "-pk")
    )

    return render(
        request,
        "playlists/list.html",
        {"playlists": playlists},
    )


@require_GET
def playlist_detail(request, pk):
    queryset = Playlist.objects.select_related("owner")

    if not request.user.is_authenticated:
        queryset = queryset.filter(is_public=True)
    else:
        queryset = queryset.filter(
            Q(is_public=True) | Q(owner=request.user)
        )

    playlist = get_object_or_404(queryset, pk=pk)

    is_owner = (
            request.user.is_authenticated
            and playlist.owner_id == request.user.pk
    )

    items = (
        playlist.items
        .select_related(
            "track",
            "track__album",
        )
        .prefetch_related(
            "track__artists",
        )
    )

    if not is_owner:
        items = items.filter(
            track__status="published",
        ).filter(
            Q(track__album__isnull=True)
            | Q(track__album__status="published")
        )

    items = items.order_by("position", "pk")

    search_query = request.GET.get("q", "").strip()[:100]
    search_results = Track.objects.none()

    if is_owner and search_query:
        search_results = (
            Track.objects.published()
            .filter(
                Q(title__icontains=search_query)
                | Q(artists__name__icontains=search_query)
            )
            .distinct()
            .order_by("title", "pk")[:20]
        )

    return render(
        request,
        "playlists/detail.html",
        {
            "playlist": playlist,
            "items": items,
            "is_owner": is_owner,
            "search_query": search_query,
            "search_results": search_results,
        },
    )


@login_required
@require_GET
def playlist_create_page(request):
    return render(
        request,
        "playlists/form.html",
        {
            "form": PlaylistForm(),
            "page_title": "Новый плейлист",
            "action_url": reverse("playlists:create"),
        },
    )


@login_required
@require_GET
def playlist_edit_page(request, pk):
    playlist = owned_playlist(request, pk)

    return render(
        request,
        "playlists/form.html",
        {
            "form": PlaylistForm(instance=playlist),
            "page_title": "Редактирование плейлиста",
            "action_url": reverse(
                "playlists:update",
                args=[playlist.pk],
            ),
        },
    )


@login_required
@require_POST
def playlist_create(request):
    form = PlaylistForm(request.POST, request.FILES)

    if not form.is_valid():
        return JsonResponse(
            {"success": False, "errors": form.errors.get_json_data()},
            status=400,
        )

    playlist = form.save(commit=False)
    playlist.owner = request.user
    playlist.save()

    return JsonResponse({
        "success": True,
        "url": playlist.get_absolute_url(),
    })


@login_required
@require_POST
def playlist_update(request, pk):
    playlist = owned_playlist(request, pk)

    form = PlaylistForm(
        request.POST,
        request.FILES,
        instance=playlist,
    )

    if not form.is_valid():
        return JsonResponse(
            {"success": False, "errors": form.errors.get_json_data()},
            status=400,
        )

    form.save()

    return JsonResponse({
        "success": True,
        "url": playlist.get_absolute_url(),
    })


@login_required
@require_POST
def playlist_delete(request, pk):
    playlist = owned_playlist(request, pk)
    playlist.delete()

    return JsonResponse({
        "success": True,
        "url": reverse("playlists:list"),
    })


@login_required
@require_POST
def playlist_add_track(request, pk):
    playlist = owned_playlist(request, pk)

    track = get_object_or_404(
        Track.objects.published(),
        pk=request.POST.get("track_id"),
    )

    add_track(playlist.pk, track)

    return JsonResponse({
        "success": True,
        "url": playlist.get_absolute_url(),
    })


@login_required
@require_POST
def playlist_remove_track(request, pk, item_id):
    playlist = owned_playlist(request, pk)

    get_object_or_404(playlist.items, pk=item_id)

    remove_track(playlist.pk, item_id)

    return JsonResponse({
        "success": True,
        "url": playlist.get_absolute_url(),
    })


@login_required
@require_POST
def playlist_move_track(request, pk, item_id):
    playlist = owned_playlist(request, pk)

    get_object_or_404(playlist.items, pk=item_id)

    direction = request.POST.get("direction")

    if direction not in ("up", "down"):
        return json_error("Недопустимое направление.")

    move_track(playlist.pk, item_id, direction)

    return JsonResponse({
        "success": True,
        "url": playlist.get_absolute_url(),
    })


@login_required
@require_GET
def favorite_list(request):
    favorites = (
        FavoriteTrack.objects
        .filter(
            user=request.user,
            track__status="published",
        )
        .filter(
            Q(track__album__isnull=True)
            | Q(track__album__status="published")
        )
        .select_related(
            "track",
            "track__album",
        )
        .prefetch_related(
            "track__artists",
        )
        .order_by("-created_at", "-pk")
    )

    paginator = Paginator(favorites, 24)
    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "playlists/favorites.html",
        {
            "favorites": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
        },
    )


@require_GET
def favorite_status(request):
    if not request.user.is_authenticated:
        return JsonResponse({"ids": []})

    raw_ids = request.GET.get("ids", "")
    ids = [
        int(value)
        for value in raw_ids.split(",")[:100]
        if value.isascii() and value.isdecimal() and len(value) <= 19
    ]

    favorite_ids = list(
        FavoriteTrack.objects.filter(
            user=request.user,
            track_id__in=ids,
        ).values_list("track_id", flat=True)
    )

    return JsonResponse({"ids": favorite_ids})


@require_POST
def favorite_toggle(request, track_id):
    if not request.user.is_authenticated:
        return json_error(
            "Для добавления в избранное войдите в аккаунт.",
            status=401,
        )

    track = get_object_or_404(
        Track.objects.published(),
        pk=track_id,
    )

    favorite, created = FavoriteTrack.objects.get_or_create(
        user=request.user,
        track=track,
    )

    if not created:
        favorite.delete()

    return JsonResponse({
        "success": True,
        "track_id": track.pk,
        "is_favorite": created,
    })
