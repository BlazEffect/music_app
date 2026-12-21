
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.music.models import Track


class ListeningSession(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="listening_sessions",
    )

    track = models.ForeignKey(
        Track,
        on_delete=models.PROTECT,
        related_name="listening_sessions",
    )

    started_at = models.DateTimeField(
        auto_now_add=True,
    )

    last_reported_at = models.DateTimeField(
        default=timezone.now,
    )

    listened_seconds = models.PositiveIntegerField(
        default=0,
    )

    last_position = models.PositiveIntegerField(
        default=0,
    )

    completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "Сессия прослушивания"
        verbose_name_plural = "Сессии прослушивания"
        ordering = ["-started_at", "-pk"]
        indexes = [
            models.Index(
                fields=["user", "-started_at"],
                name="listening_user_date_idx",
            ),
            models.Index(
                fields=["track", "-started_at"],
                name="listening_track_date_idx",
            ),
        ]

    def __str__(self):
        return f"{self.user} — {self.track}"

    @property
    def is_completed(self):
        return self.completed_at is not None
