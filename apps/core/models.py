from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Kind(models.TextChoices):
        NEW_ALBUM = "new_album", "Новый альбом"
        NEW_TRACK = "new_track", "Новая композиция"
        APPROVED = "approved", "Релиз одобрен"
        REJECTED = "rejected", "Релиз отклонён"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )

    kind = models.CharField(
        max_length=20,
        choices=Kind.choices,
    )

    title = models.CharField(max_length=200)
    message = models.TextField(max_length=2000)

    # Created by our server, not by a user-supplied form.
    url = models.CharField(max_length=500)

    # Prevent duplicate delivery of the same event.
    event_key = models.CharField(max_length=120)

    created_at = models.DateTimeField(auto_now_add=True)

    read_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at", "-pk"]

        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "event_key"],
                name="unique_notification_event",
            ),
        ]

        indexes = [
            models.Index(
                fields=["recipient", "read_at", "-created_at"],
                name="notification_unread_idx",
            ),
        ]

    @property
    def is_read(self):
        return self.read_at is not None

    def __str__(self):
        return f"{self.recipient}: {self.title}"


class NotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preference",
    )

    new_releases_enabled = models.BooleanField(
        default=True,
        verbose_name="Новости о новых релизах",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "Настройки уведомлений"
        verbose_name_plural = "Настройки уведомлений"

    def __str__(self):
        return f"Настройки уведомлений: {self.user}"
