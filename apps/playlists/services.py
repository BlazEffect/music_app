from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max

from .models import Playlist, PlaylistTrack

from django.utils import timezone

from ..music.models import Track

MAX_BULK_TRACKS = 100


@transaction.atomic
def add_track(playlist_id, track):
    playlist = Playlist.objects.select_for_update().get(
        pk=playlist_id
    )

    max_position = (
            playlist.items.aggregate(value=Max("position"))["value"]
            or 0
    )

    item = PlaylistTrack.objects.create(
        playlist=playlist,
        track=track,
        position=max_position + 1,
    )

    touch_playlist(playlist.pk)

    return item


@transaction.atomic
def remove_track(playlist_id, item_id):
    playlist = Playlist.objects.select_for_update().get(
        pk=playlist_id
    )

    item = playlist.items.get(pk=item_id)
    item.delete()

    normalize_positions(playlist)

    touch_playlist(playlist.pk)


def normalize_positions(playlist):
    """
    Called inside a transaction after locking Playlist.
    Reassign positions using a temporary range to avoid collisions.
    """
    items = list(
        playlist.items.order_by("position", "pk")
    )

    if not items:
        return

    max_position = max(item.position for item in items)
    offset = max_position + len(items) + 1

    for item in items:
        PlaylistTrack.objects.filter(pk=item.pk).update(
            position=item.position + offset
        )

    for index, item in enumerate(items, start=1):
        PlaylistTrack.objects.filter(pk=item.pk).update(
            position=index
        )


@transaction.atomic
def move_track(playlist_id, item_id, direction):
    playlist = Playlist.objects.select_for_update().get(
        pk=playlist_id
    )

    items = list(
        playlist.items.order_by("position", "pk")
    )

    current_index = next(
        (index for index, item in enumerate(items) if item.pk == item_id),
        None,
    )

    if current_index is None:
        raise PlaylistTrack.DoesNotExist

    shift = -1 if direction == "up" else 1
    next_index = current_index + shift

    if next_index < 0 or next_index >= len(items):
        return

    items[current_index], items[next_index] = (
        items[next_index],
        items[current_index],
    )

    max_position = max(item.position for item in items)
    offset = max_position + len(items) + 1

    for item in items:
        PlaylistTrack.objects.filter(pk=item.pk).update(
            position=item.position + offset
        )

    for index, item in enumerate(items, start=1):
        PlaylistTrack.objects.filter(pk=item.pk).update(
            position=index
        )

    touch_playlist(playlist.pk)


def touch_playlist(playlist_id):
    Playlist.objects.filter(
        pk=playlist_id
    ).update(
        updated_at=timezone.now()
    )


def parse_track_ids(values):
    if len(values) > MAX_BULK_TRACKS:
        raise ValidationError(
            "За один раз можно добавить не более 100 композиций."
        )

    ids = []

    for value in values:
        if (
                not isinstance(value, str)
                or not value.isascii()
                or not value.isdecimal()
                or len(value) > 19
        ):
            raise ValidationError(
                "Некорректный идентификатор композиции."
            )

        track_id = int(value)

        if track_id <= 0 or track_id > 9223372036854775807:
            raise ValidationError(
                "Некорректный идентификатор композиции."
            )

        ids.append(track_id)

    return list(dict.fromkeys(ids))


@transaction.atomic
def add_tracks_to_playlist(playlist_id, user, track_ids):
    playlist = (
        Playlist.objects
        .select_for_update()
        .get(
            pk=playlist_id,
            owner=user,
        )
    )

    ids = parse_track_ids(track_ids)

    if not ids:
        raise ValidationError(
            "Выберите хотя бы одну композицию."
        )

    published_tracks = {
        track.pk: track
        for track in Track.objects.published().filter(
            pk__in=ids
        )
    }

    if len(published_tracks) != len(ids):
        raise ValidationError(
            "Некоторые композиции недоступны для добавления."
        )

    current_max = (
        PlaylistTrack.objects
        .filter(playlist=playlist)
        .aggregate(value=Max("position"))
        ["value"]
    )

    next_position = (
        current_max + 1
        if current_max is not None
        else 1
    )

    entries = []

    for offset, track_id in enumerate(ids):
        entries.append(
            PlaylistTrack(
                playlist=playlist,
                track_id=track_id,
                position=next_position + offset,
            )
        )

    PlaylistTrack.objects.bulk_create(entries)

    return playlist, len(entries)
