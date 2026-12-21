from django.db.models import Q
from django.urls import reverse

from apps.music.models import (
    Album,
    ArtistFollow,
    Track,
    TrackArtist,
)

from .models import Notification

BATCH_SIZE = 500


def notify_release_owner(release, approved):
    """
    Notify the user who created/uploaded the release.
    Returns the number of attempted notifications.
    """
    if isinstance(release, Album):
        recipient_id = release.created_by_id
        release_type = "album"
        artist_id = release.artist_id
    elif isinstance(release, Track):
        recipient_id = release.uploaded_by_id
        release_type = "track"

        main_link = (
            TrackArtist.objects
            .filter(
                track=release,
                role=TrackArtist.Role.MAIN,
            )
            .order_by("position", "pk")
            .first()
        )

        artist_id = (
            main_link.artist_id if main_link else None
        )
    else:
        raise TypeError("Неизвестный тип релиза.")

    if not recipient_id:
        return 0

    # Link to the studio only if we know the artist.
    url = (
        reverse("studio:artist_detail", args=[artist_id])
        if artist_id
        else reverse("studio:dashboard")
    )

    kind = (
        Notification.Kind.APPROVED
        if approved
        else Notification.Kind.REJECTED
    )

    title = (
        "Релиз опубликован"
        if approved
        else "Релиз отклонён"
    )

    message = (
        f'Ваш релиз «{release.title}» опубликован.'
        if approved
        else (
            f'Релиз «{release.title}» отклонён. '
            f'{release.moderation_note}'
        )
    )

    event_key = (
        f"{release_type}:{release.pk}:"
        f"{'approved' if approved else 'rejected'}"
    )

    Notification.objects.get_or_create(
        recipient_id=recipient_id,
        event_key=event_key,
        defaults={
            "kind": kind,
            "title": title,
            "message": message[:2000],
            "url": url,
        },
    )

    return 1


def notify_followers(release):
    """
    Fan out a publication notice to followers.
    Only album releases and standalone tracks
    produce follower notifications.
    """
    if isinstance(release, Album):
        artist_id = release.artist_id

        url = reverse(
            "music:album_detail",
            args=[release.pk],
        )

        kind = Notification.Kind.NEW_ALBUM
        title = "Новый альбом"
        message = (
            f'{release.artist.name} выпустил новый релиз '
            f'«{release.title}».'
        )
        event_key = f"album:{release.pk}:published"

    elif isinstance(release, Track):
        # Album tracks are already represented
        # by the album notification.
        if release.album_id is not None:
            return 0

        main_link = (
            TrackArtist.objects
            .filter(
                track=release,
                role=TrackArtist.Role.MAIN,
            )
            .order_by("position", "pk")
            .first()
        )

        if main_link is None:
            return 0

        artist_id = main_link.artist_id

        url = reverse(
            "music:track_detail",
            args=[release.pk],
        )

        kind = Notification.Kind.NEW_TRACK
        title = "Новая композиция"
        message = (
            f'{main_link.artist.name} выпустил композицию '
            f'«{release.title}».'
        )
        event_key = f"track:{release.pk}:published"

    else:
        raise TypeError("Неизвестный тип релиза.")

    follower_ids = (
        ArtistFollow.objects
        .filter(artist_id=artist_id)
        .filter(
            Q(user__notification_preference__isnull=True)
            | Q(
                user__notification_preference__new_releases_enabled=True
            )
        )
        .values_list("user_id", flat=True)
        .iterator(chunk_size=BATCH_SIZE)
    )

    batch = []
    total_attempted = 0

    for user_id in follower_ids:
        batch.append(
            Notification(
                recipient_id=user_id,
                kind=kind,
                title=title,
                message=message,
                url=url,
                event_key=event_key,
            )
        )

        if len(batch) >= BATCH_SIZE:
            Notification.objects.bulk_create(
                batch,
                ignore_conflicts=True,
            )
            total_attempted += len(batch)
            batch = []

    if batch:
        Notification.objects.bulk_create(
            batch,
            ignore_conflicts=True,
        )
        total_attempted += len(batch)

    return total_attempted


def notify_review_result(release, approved):
    """
    Called after successful review_release().
    Must run in the same transaction.
    """
    notify_release_owner(release, approved)

    if approved:
        notify_followers(release)
