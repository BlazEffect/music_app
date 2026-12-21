from datetime import datetime, time, timedelta

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.player.models import ListeningSession

from ..models import ArtistFollow, TrackArtist

MIN_LISTENED_SECONDS = 5


def local_midnight(day):
    value = datetime.combine(day, time.min)

    if settings.USE_TZ:
        return timezone.make_aware(
            value,
            timezone.get_current_timezone(),
        )

    return value


def listening_queryset(artist):
    """
    Qualified listening sessions for tracks where
    this artist is the main performer.

    Historical listens remain counted if a track
    is subsequently taken out of publication.
    """
    return (
        ListeningSession.objects.filter(
            track__track_artists__artist=artist,
            track__track_artists__role=TrackArtist.Role.MAIN,
            listened_seconds__gte=MIN_LISTENED_SECONDS,
        )
    )


def aggregate_sessions(queryset):
    result = queryset.aggregate(
        plays=Count("pk"),
        completed=Count(
            "pk",
            filter=Q(completed_at__isnull=False),
        ),
        listeners=Count("user_id", distinct=True),
        seconds=Sum("listened_seconds"),
    )

    result["seconds"] = result["seconds"] or 0
    return result


def build_artist_statistics(artist):
    today = timezone.localdate()
    day_after_today = today + timedelta(days=1)

    start_7 = local_midnight(
        today - timedelta(days=6)
    )
    start_30 = local_midnight(
        today - timedelta(days=29)
    )
    end = local_midnight(day_after_today)

    base = listening_queryset(artist)

    # Both windows end at the start of tomorrow
    # in the current Django timezone.
    last_30 = base.filter(
        started_at__gte=start_30,
        started_at__lt=end,
    )

    last_7 = last_30.filter(
        started_at__gte=start_7,
    )

    summary_7 = aggregate_sessions(last_7)
    summary_30 = aggregate_sessions(last_30)

    followers_count = ArtistFollow.objects.filter(
        artist=artist,
    ).count()

    top_tracks = list(
        last_30.order_by()
        .values(
            "track_id",
            "track__title",
        )
        .annotate(
            plays=Count("pk"),
            completed=Count(
                "pk",
                filter=Q(completed_at__isnull=False),
            ),
            seconds=Sum("listened_seconds"),
        )
        .order_by("-plays", "-seconds", "track_id")[:10]
    )

    # TruncDate converts timestamps to the active
    # timezone before grouping by local calendar day.
    grouped = (
        last_7.order_by()
        .annotate(day=TruncDate("started_at"))
        .values("day")
        .annotate(plays=Count("pk"))
        .order_by("day")
    )

    counts_by_day = {
        row["day"]: row["plays"]
        for row in grouped
    }

    daily = []

    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)

        daily.append({
            "date": day,
            "plays": counts_by_day.get(day, 0),
        })

    max_daily = max(
        (row["plays"] for row in daily),
        default=0,
    )

    for row in daily:
        row["percent"] = (
            round(row["plays"] / max_daily * 100)
            if max_daily
            else 0
        )

    return {
        "summary_7": summary_7,
        "summary_30": summary_30,
        "followers_count": followers_count,
        "top_tracks": top_tracks,
        "daily": daily,
    }
