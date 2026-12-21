from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.notification_service import notify_review_result

from ..models import Album, PublicationStatus, Track
from ..permissions import can_manage_artist, can_moderate, get_artist_id


def lock_release(obj):
    model = type(obj)

    if model not in (Album, Track):
        raise TypeError("Неподдерживаемый тип релиза.")

    if obj.pk is None:
        raise ValidationError("Сначала сохраните релиз.")

    return model.objects.select_for_update().get(pk=obj.pk)


@transaction.atomic
def submit_release(obj, user):
    release = lock_release(obj)

    artist_id = get_artist_id(release)

    if not can_manage_artist(user, artist_id):
        raise PermissionDenied(
            "Нет прав на управление этим исполнителем."
        )

    if release.status not in (
        PublicationStatus.DRAFT,
        PublicationStatus.REJECTED,
    ):
        raise ValidationError(
            "Этот релиз нельзя отправить на модерацию."
        )

    if isinstance(release, Track):
        if not release.audio_file:
            raise ValidationError(
                "Перед отправкой загрузите аудиофайл."
            )

        if (
            release.album_id
            and release.album.status not in (
                PublicationStatus.PENDING,
                PublicationStatus.PUBLISHED,
            )
        ):
            raise ValidationError(
                "Сначала отправьте альбом на модерацию."
            )

    release.status = PublicationStatus.PENDING
    release.submitted_at = timezone.now()
    release.reviewed_at = None
    release.reviewed_by = None
    release.moderation_note = ""

    release.full_clean()
    release.save()

    return release


@transaction.atomic
def review_release(obj, moderator, approve, reason=""):
    release = lock_release(obj)

    if not can_moderate(moderator, release):
        raise PermissionDenied(
            "Нет прав на модерацию релиза."
        )

    if release.status != PublicationStatus.PENDING:
        raise ValidationError(
            "Проверять можно только релизы на модерации."
        )

    reason = reason.strip()

    if not approve and not reason:
        raise ValidationError(
            "При отклонении необходимо указать причину."
        )

    if approve and isinstance(release, Track):
        if (
            release.album_id
            and release.album.status != PublicationStatus.PUBLISHED
        ):
            raise ValidationError(
                "Перед публикацией трека одобрите его альбом."
            )

    release.status = (
        PublicationStatus.PUBLISHED
        if approve
        else PublicationStatus.REJECTED
    )

    release.reviewed_at = timezone.now()
    release.reviewed_by = moderator
    release.moderation_note = "" if approve else reason

    release.full_clean()
    release.save()

    notify_review_result(
        release,
        approved=approve,
    )

    return release


@transaction.atomic
def return_to_draft(obj, user):
    release = lock_release(obj)

    if not can_manage_artist(user, get_artist_id(release)):
        raise PermissionDenied(
            "Нет прав на управление этим исполнителем."
        )

    if release.status != PublicationStatus.REJECTED:
        raise ValidationError(
            "Вернуть в черновик можно только отклонённый релиз."
        )

    release.status = PublicationStatus.DRAFT
    release.full_clean()
    release.save(update_fields=["status", "updated_at"])

    return release
