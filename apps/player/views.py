
import math

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.music.models import Track

from .models import ListeningSession


def parse_nonnegative_int(raw, maximum):
    if not isinstance(raw, str):
        return None

    if not raw.isascii() or not raw.isdecimal():
        return None

    if len(raw) > 10:
        return None

    value = int(raw)

    if value > maximum:
        return None

    return value


@login_required
@require_POST
def start_listening(request):
    track_id = parse_nonnegative_int(
        request.POST.get("track_id"),
        2_147_483_647,
    )

    if track_id is None:
        return JsonResponse(
            {"error": "Некорректный трек."},
            status=400,
        )

    track = get_object_or_404(
        Track.objects.published(),
        pk=track_id,
    )

    session = ListeningSession.objects.create(
        user=request.user,
        track=track,
    )

    return JsonResponse(
        {
            "success": True,
            "session_id": str(session.pk),
        },
        status=201,
    )


@login_required
@require_POST
@transaction.atomic
def report_listening(request, session_id):
    session = get_object_or_404(
        ListeningSession.objects
        .select_for_update()
        .select_related("track"),
        pk=session_id,
        user=request.user,
    )

    if session.completed_at is not None:
        return JsonResponse({
            "success": True,
            "completed": True,
            "listened_seconds": session.listened_seconds,
        })

    duration = session.track.duration

    reported_seconds = parse_nonnegative_int(
        request.POST.get("listened_seconds"),
        100_000_000,
    )

    position = parse_nonnegative_int(
        request.POST.get("position"),
        100_000_000,
    )

    if reported_seconds is None or position is None:
        return JsonResponse(
            {"error": "Некорректные данные прослушивания."},
            status=400,
        )

    now = timezone.now()

    elapsed = max(
        0,
        (now - session.last_reported_at).total_seconds(),
    )

    proposed_increment = max(
        0,
        reported_seconds - session.listened_seconds,
    )

    # Reject implausibly large increments.
    allowed_increment = min(
        proposed_increment,
        math.floor(elapsed) + 2,
        30,
    )

    if duration > 0:
        allowed_increment = min(
            allowed_increment,
            max(0, duration - session.listened_seconds),
        )

    session.listened_seconds += allowed_increment
    session.last_position = min(position, duration) if duration > 0 else position
    session.last_reported_at = now

    ended = request.POST.get("ended") == "1"

    if duration > 0:
        minimum_listened = min(duration, max(5, math.ceil(duration * 0.5)))
    else:
        minimum_listened = 5

    enough_listened = session.listened_seconds >= minimum_listened
    near_end = session.last_position >= max(0, duration - 3)

    if ended and enough_listened and near_end:
        session.completed_at = now

    session.save(
        update_fields=[
            "listened_seconds",
            "last_position",
            "last_reported_at",
            "completed_at",
        ]
    )

    return JsonResponse({
        "success": True,
        "completed": session.is_completed,
        "listened_seconds": session.listened_seconds,
    })


@login_required
@require_GET
def listening_history(request):
    sessions = (
        ListeningSession.objects
        .filter(
            user=request.user,
            listened_seconds__gte=5,
            track__status="published",
        )
        .filter(
            Q(track__album__isnull=True)
            | Q(track__album__status="published")
        )
        .select_related("track", "track__album")
        .prefetch_related("track__artists")
        .order_by("-started_at", "-pk")
    )

    paginator = Paginator(sessions, 20)
    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "player/history.html",
        {
            "sessions": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
        },
    )
