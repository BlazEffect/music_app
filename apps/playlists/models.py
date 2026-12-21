
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

from apps.music.models import Track


class Playlist(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="playlists",
        verbose_name="Владелец",
    )
    title = models.CharField(
        "Название",
        max_length=150,
    )
    description = models.TextField(
        "Описание",
        blank=True,
        max_length=1000,
    )
    cover = models.ImageField(
        "Обложка",
        upload_to="covers/playlists/",
        blank=True,
    )
    is_public = models.BooleanField(
        "Публичный",
        default=False,
    )
    created_at = models.DateTimeField(
        "Создан",
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        "Изменён",
        auto_now=True,
    )

    class Meta:
        verbose_name = "Плейлист"
        verbose_name_plural = "Плейлисты"
        ordering = ["-updated_at", "-pk"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse(
            "playlists:detail",
            kwargs={"pk": self.pk},
        )


class PlaylistTrack(models.Model):
    playlist = models.ForeignKey(
        Playlist,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Плейлист",
    )
    track = models.ForeignKey(
        Track,
        on_delete=models.PROTECT,
        related_name="playlist_items",
        verbose_name="Композиция",
    )
    position = models.PositiveIntegerField(
        "Позиция",
        validators=[MinValueValidator(1)],
    )
    added_at = models.DateTimeField(
        "Добавлен",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Композиция плейлиста"
        verbose_name_plural = "Композиции плейлистов"
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["playlist", "position"],
                name="unique_playlist_position",
            ),
            models.CheckConstraint(
                condition=models.Q(position__gte=1),
                name="playlist_position_positive",
            ),
        ]

    def __str__(self):
        return f"{self.playlist}: {self.track} ({self.position})"

    @property
    def is_playable(self):
        track = self.track

        if track.status != "published":
            return False

        if track.album_id and track.album.status != "published":
            return False

        return True


class FavoriteTrack(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_tracks",
        verbose_name="Пользователь",
    )
    track = models.ForeignKey(
        Track,
        on_delete=models.PROTECT,
        related_name="favorited_by",
        verbose_name="Композиция",
    )
    created_at = models.DateTimeField(
        "Добавлен",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Избранная композиция"
        verbose_name_plural = "Избранные композиции"
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "track"],
                name="unique_user_favorite_track",
            ),
        ]

    def __str__(self):
        return f"{self.user}: {self.track}"
