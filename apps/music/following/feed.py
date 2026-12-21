from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Prefetch
from django.utils import timezone

from ..models import (
    Album,
    ArtistFollow,
    PublicationStatus,
    Track,
    TrackArtist,
)

FEED_DAYS = 30
MAX_ALBUMS = 100
MAX_SINGLES = 100


@dataclass
class FeedItem:
    kind: str
    release_date: object
    object: object
    artist_name: str

    @property
    def pk(self):
        return self.object.pk


def get_release_feed(user):
    """
    Return recent albums and standalone tracks
    from artists followed by this user.

    No database writes are performed.
    """
    if not user.is_authenticated or not user.is_active:
        return []

    followed_ids = list(
        ArtistFollow.objects
        .filter(user=user)
        .values_list("artist_id", flat=True)
    )

    if not followed_ids:
        return []

    today = timezone.localdate()
    first_day = today - timedelta(days=FEED_DAYS - 1)

    albums = (
        Album.objects.filter(
            artist_id__in=followed_ids,
            status=PublicationStatus.PUBLISHED,
            release_date__gte=first_day,
            release_date__lte=today,
        )
        .select_related("artist")
        .order_by("-release_date", "-pk")[:MAX_ALBUMS]
    )

    singles = (
        Track.objects.published()
        .filter(
            album__isnull=True,
            track_artists__artist_id__in=followed_ids,
            track_artists__role=TrackArtist.Role.MAIN,
            release_date__gte=first_day,
            release_date__lte=today,
        )
        .prefetch_related(
            Prefetch(
                "track_artists",
                queryset=(
                    TrackArtist.objects
                    .filter(role=TrackArtist.Role.MAIN)
                    .select_related("artist")
                    .order_by("position", "pk")
                ),
                to_attr="feed_main_artist_links",
            )
        )
        .distinct()
        .order_by("-release_date", "-pk")[:MAX_SINGLES]
    )

    items = []

    for album in albums:
        items.append(
            FeedItem(
                kind="album",
                release_date=album.release_date,
                object=album,
                artist_name=album.artist.name,
            )
        )

    for track in singles:
        main_artist = next(
            (
                link.artist
                for link in track.feed_main_artist_links
                if link.artist_id in followed_ids
            ),
            None,
        )

        items.append(
            FeedItem(
                kind="track",
                release_date=track.release_date,
                object=track,
                artist_name=(
                    main_artist.name if main_artist else ""
                ),
            )
        )

    items.sort(
        key=lambda item: (
            item.release_date,
            item.kind == "album",
            item.pk,
        ),
        reverse=True,
    )

    return items
