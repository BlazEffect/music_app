from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from ..models import RecommendationDismissal, Track
from .ranking import get_recommendations


@login_required
@require_GET
def recommendations_page(request):
    tracks = get_recommendations(
        user=request.user,
        limit=20,
    )

    return render(
        request,
        "music/recommendations.html",
        {
            "tracks": tracks,
        },
    )


@login_required
@require_POST
def dismiss_recommendation(request, track_id):
    track = get_object_or_404(
        Track.objects.published(),
        pk=track_id,
    )

    RecommendationDismissal.objects.get_or_create(
        user=request.user,
        track=track,
    )

    return JsonResponse({
        "success": True,
        "track_id": track.pk,
        "dismissed": True,
    })


@login_required
@require_POST
def restore_recommendation(request, track_id):
    RecommendationDismissal.objects.filter(
        user=request.user,
        track_id=track_id,
    ).delete()

    return JsonResponse({
        "success": True,
        "track_id": track_id,
        "dismissed": False,
    })


@login_required
@require_GET
def dismissed_recommendations_page(request):
    queryset = (
        RecommendationDismissal.objects
        .filter(user=request.user)
        .select_related("track")
        .order_by("-created_at", "-pk")
    )

    page_obj = Paginator(queryset, 20).get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "music/dismissed_recommendations.html",
        {
            "dismissals": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
        },
    )
