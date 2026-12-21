from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET, require_POST

from ..models import Artist, ArtistFollow
from .feed import get_release_feed


def follow_response(artist, following):
    followers_count = ArtistFollow.objects.filter(
        artist=artist,
    ).count()

    return JsonResponse({
        "success": True,
        "artist_id": artist.pk,
        "following": following,
        "followers_count": followers_count,
    })


@login_required
@require_POST
def follow_artist(request, slug):
    artist = get_object_or_404(
        Artist,
        slug=slug,
    )

    ArtistFollow.objects.get_or_create(
        user=request.user,
        artist=artist,
    )

    return follow_response(
        artist,
        following=True,
    )


@login_required
@require_POST
def unfollow_artist(request, slug):
    artist = get_object_or_404(
        Artist,
        slug=slug,
    )

    ArtistFollow.objects.filter(
        user=request.user,
        artist=artist,
    ).delete()

    return follow_response(
        artist,
        following=False,
    )


@login_required
@require_GET
def following_list(request):
    subscriptions = (
        ArtistFollow.objects
        .filter(user=request.user)
        .select_related("artist")
        .order_by("-created_at", "-pk")
    )

    paginator = Paginator(subscriptions, 24)

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "music/following.html",
        {
            "subscriptions": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
        },
    )


@login_required
@require_GET
def new_releases(request):
    items = get_release_feed(request.user)

    paginator = Paginator(items, 20)
    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "music/new_releases.html",
        {
            "feed_items": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
            "has_subscriptions": (
                request.user.artist_follows.exists()
            ),
        },
    )
