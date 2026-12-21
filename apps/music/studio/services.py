from django.core.exceptions import PermissionDenied
from django.db import transaction

from ..models import PublicationStatus, TrackArtist
from ..moderation.services import lock_release
from ..permissions import can_manage_artist, get_artist_id
from .forms import TrackStudioForm


def require_editable(release):
    if release.status != PublicationStatus.DRAFT:
        raise PermissionDenied(
            "Редактировать можно только черновики."
        )


def require_editable_track(track, artist, user):
    if track.status == PublicationStatus.PUBLISHED:
        if get_artist_id(track) != artist.pk or not can_manage_artist(
            user, artist.pk, owner_only=True
        ):
            raise PermissionDenied(
                "Опубликованную композицию может редактировать только владелец "
                "профиля основного исполнителя."
            )
        return

    require_editable(track)


def create_album(form, *, artist, user):
    album = form.save(commit=False)
    album.artist = artist
    album.created_by = user
    album.status = PublicationStatus.DRAFT
    album.save()


@transaction.atomic
def create_track(form, *, artist, user):
    track = form.save(commit=False)
    track.uploaded_by = user
    track.status = PublicationStatus.DRAFT
    track.save()
    form.save_m2m()

    TrackArtist.objects.create(
        track=track,
        artist=artist,
        role=TrackArtist.Role.MAIN,
        position=1,
    )


@transaction.atomic
def update_track(track, *, artist, user, data, files):
    track = lock_release(track)
    require_editable_track(track, artist, user)

    was_published = track.status == PublicationStatus.PUBLISHED
    if was_published:
        track.status = PublicationStatus.DRAFT
        track.submitted_at = None
        track.reviewed_at = None
        track.reviewed_by = None
        track.moderation_note = ""

    form = TrackStudioForm(data, files, instance=track, artist=artist)
    if form.is_valid() and (not was_published or form.has_changed()):
        form.save()

    return form
