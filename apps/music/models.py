from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse


def validate_audio_size(value):
    max_size = 30 * 1024 * 1024

    if value.size > max_size:
        raise ValidationError(
            "Размер аудиофайла не должен превышать 30 МБ."
        )


class Artist(models.Model):
    name = models.CharField(
        "Имя исполнителя",
        max_length=200,
    )
    slug = models.SlugField(
        "URL-идентификатор",
        max_length=220,
        unique=True,
        allow_unicode=True,
    )
    biography = models.TextField(
        "Биография",
        blank=True,
    )
    image = models.ImageField(
        "Фотография",
        upload_to="artists/",
        blank=True,
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "Исполнитель"
        verbose_name_plural = "Исполнители"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("music:artist_detail", kwargs={"slug": self.slug})


class ArtistMember(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Владелец"
        MANAGER = "manager", "Менеджер"

    artist = models.ForeignKey(
        Artist,
        on_delete=models.CASCADE,
        related_name="members",
        verbose_name="Исполнитель",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="artist_memberships",
        verbose_name="Пользователь",
    )
    role = models.CharField(
        "Роль",
        max_length=20,
        choices=Role.choices,
        default=Role.MANAGER,
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Участник исполнителя"
        verbose_name_plural = "Участники исполнителей"
        constraints = [
            models.UniqueConstraint(
                fields=["artist", "user"],
                name="unique_artist_member",
            ),
        ]

    def __str__(self):
        return f"{self.user} — {self.artist} ({self.get_role_display()})"


class Genre(models.Model):
    name = models.CharField(
        "Название жанра",
        max_length=100,
        unique=True,
    )
    slug = models.SlugField(
        "URL-идентификатор",
        max_length=120,
        unique=True,
        allow_unicode=True,
    )

    class Meta:
        verbose_name = "Жанр"
        verbose_name_plural = "Жанры"
        ordering = ["name"]

    def __str__(self):
        return self.name


class PublicationStatus(models.TextChoices):
    DRAFT = "draft", "Черновик"
    PENDING = "pending", "На модерации"
    PUBLISHED = "published", "Опубликовано"
    REJECTED = "rejected", "Отклонено"


class Album(models.Model):
    class ReleaseType(models.TextChoices):
        ALBUM = "album", "Альбом"
        EP = "ep", "EP"
        SINGLE = "single", "Сингл"

    title = models.CharField(
        "Название",
        max_length=250,
    )
    slug = models.SlugField(
        "URL-идентификатор",
        max_length=270,
        allow_unicode=True,
    )
    artist = models.ForeignKey(
        Artist,
        on_delete=models.PROTECT,
        related_name="albums",
        verbose_name="Основной исполнитель",
    )
    cover = models.ImageField(
        "Обложка",
        upload_to="covers/albums/",
        blank=True,
    )
    release_type = models.CharField(
        "Тип релиза",
        max_length=10,
        choices=ReleaseType.choices,
        default=ReleaseType.ALBUM,
    )
    release_date = models.DateField(
        "Дата выпуска",
    )
    status = models.CharField(
        "Статус",
        max_length=20,
        choices=PublicationStatus.choices,
        default=PublicationStatus.DRAFT,
    )
    submitted_at = models.DateTimeField(
        "Отправлен на модерацию",
        null=True,
        blank=True,
    )

    reviewed_at = models.DateTimeField(
        "Дата проверки",
        null=True,
        blank=True,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_albums",
        verbose_name="Проверил",
    )

    moderation_note = models.TextField(
        "Комментарий модератора",
        blank=True,
        default="",
        max_length=2000,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_albums",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "Альбом"
        verbose_name_plural = "Альбомы"
        ordering = ["-release_date", "title"]
        constraints = [
            models.UniqueConstraint(
                fields=["artist", "slug"],
                name="unique_artist_album_slug",
            ),
        ]
        indexes = [
            models.Index(
                fields=["status", "-release_date", "-id"],
                name="album_status_date_idx",
            ),
        ]

    def __str__(self):
        return f"{self.title} — {self.artist.name}"

    def get_absolute_url(self):
        return reverse("music:album_detail", kwargs={"pk": self.pk})


class TrackQuerySet(models.QuerySet):
    def published(self):
        return self.filter(
            status=PublicationStatus.PUBLISHED
        ).filter(
            Q(album__isnull=True)
            | Q(album__status=PublicationStatus.PUBLISHED)
        )


class Track(models.Model):
    title = models.CharField(
        "Название",
        max_length=250,
    )
    slug = models.SlugField(
        "URL-идентификатор",
        max_length=270,
        unique=True,
        allow_unicode=True,
    )
    album = models.ForeignKey(
        Album,
        on_delete=models.PROTECT,
        related_name="tracks",
        null=True,
        blank=True,
        verbose_name="Альбом",
    )
    artists = models.ManyToManyField(
        Artist,
        through="TrackArtist",
        related_name="tracks",
        verbose_name="Исполнители",
    )
    genres = models.ManyToManyField(
        Genre,
        related_name="tracks",
        blank=True,
        verbose_name="Жанры",
    )
    audio_file = models.FileField(
        "Аудиофайл",
        upload_to="tracks/",
        validators=[
            FileExtensionValidator(["mp3"]),
            validate_audio_size,
        ],
    )
    cover = models.ImageField(
        "Обложка",
        upload_to="covers/tracks/",
        blank=True,
    )
    duration = models.PositiveIntegerField(
        "Продолжительность в секундах",
        validators=[MinValueValidator(1)],
    )
    track_number = models.PositiveIntegerField(
        "Номер в альбоме",
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    release_date = models.DateField(
        "Дата выпуска",
    )
    status = models.CharField(
        "Статус",
        max_length=20,
        choices=PublicationStatus.choices,
        default=PublicationStatus.DRAFT,
    )
    submitted_at = models.DateTimeField(
        "Отправлен на модерацию",
        null=True,
        blank=True,
    )

    reviewed_at = models.DateTimeField(
        "Дата проверки",
        null=True,
        blank=True,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_tracks",
        verbose_name="Проверил",
    )

    moderation_note = models.TextField(
        "Комментарий модератора",
        blank=True,
        default="",
        max_length=2000,
    )
    objects = TrackQuerySet.as_manager()
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_tracks",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
    )
    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        verbose_name = "Композиция"
        verbose_name_plural = "Композиции"
        ordering = ["title"]
        indexes = [
            models.Index(
                fields=["status", "-release_date", "-id"],
                name="track_status_date_idx",
            ),
        ]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()

        errors = {}

        if self.track_number and not self.album_id:
            errors["track_number"] = (
                "Укажите альбом для номера трека."
            )

        if (
                self.status == PublicationStatus.PUBLISHED
                and self.album_id
                and self.album.status != PublicationStatus.PUBLISHED
        ):
            errors["status"] = (
                "Нельзя публиковать трек, "
                "пока его альбом не опубликован."
            )

        if errors:
            raise ValidationError(errors)

    @property
    def filename(self):
        if not self.audio_file:
            return ""
        return Path(self.audio_file.name).name

    def get_absolute_url(self):
        return reverse("music:track_detail", kwargs={"pk": self.pk})


class TrackArtist(models.Model):
    class Role(models.TextChoices):
        MAIN = "main", "Основной исполнитель"
        FEATURED = "featured", "Приглашённый исполнитель"

    track = models.ForeignKey(
        Track,
        on_delete=models.CASCADE,
        related_name="track_artists",
    )
    artist = models.ForeignKey(
        Artist,
        on_delete=models.PROTECT,
        related_name="track_credits",
    )
    role = models.CharField(
        "Участие",
        max_length=20,
        choices=Role.choices,
        default=Role.MAIN,
    )
    position = models.PositiveIntegerField(
        "Порядок",
        default=1,
        validators=[MinValueValidator(1)],
    )

    class Meta:
        verbose_name = "Исполнитель композиции"
        verbose_name_plural = "Исполнители композиций"
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["track", "artist"],
                name="unique_track_artist",
            ),
            models.UniqueConstraint(
                fields=["track", "position"],
                name="unique_track_artist_position",
            ),
        ]

    def __str__(self):
        return f"{self.track} — {self.artist}"


class ArtistFollow(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="artist_follows",
        verbose_name="Подписчик",
    )

    artist = models.ForeignKey(
        Artist,
        on_delete=models.CASCADE,
        related_name="followers",
        verbose_name="Исполнитель",
    )

    created_at = models.DateTimeField(
        "Дата подписки",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Подписка на исполнителя"
        verbose_name_plural = "Подписки на исполнителей"
        ordering = ["-created_at", "-pk"]

        constraints = [
            models.UniqueConstraint(
                fields=["user", "artist"],
                name="unique_user_artist_follow",
            ),
        ]

        indexes = [
            models.Index(
                fields=["user", "-created_at", "-id"],
                name="artistfollow_user_date_idx",
            ),
        ]

    def __str__(self):
        return f"{self.user} → {self.artist}"


class RecommendationDismissal(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="dismissed_recommendations",
    )

    track = models.ForeignKey(
        Track,
        on_delete=models.CASCADE,
        related_name="recommendation_dismissals",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "Скрытая рекомендация"
        verbose_name_plural = "Скрытые рекомендации"

        constraints = [
            models.UniqueConstraint(
                fields=["user", "track"],
                name="unique_recommendation_dismissal",
            ),
        ]

        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.user} — {self.track}"


class MusicCollection(models.Model):
    class Mood(models.TextChoices):
        CHILL = "chill", "Спокойная"
        ENERGY = "energy", "Энергичная"
        EVENING = "evening", "Вечерняя"
        FOCUS = "focus", "Для концентрации"
        OTHER = "other", "Другое"

    title = models.CharField(
        max_length=150,
        verbose_name="Название",
    )

    slug = models.SlugField(
        max_length=160,
        unique=True,
    )

    description = models.TextField(
        blank=True,
        verbose_name="Описание",
    )

    mood = models.CharField(
        max_length=20,
        choices=Mood.choices,
        default=Mood.OTHER,
    )

    is_public = models.BooleanField(
        default=False,
        verbose_name="Опубликована",
    )

    position = models.PositiveIntegerField(
        default=0,
        verbose_name="Порядок на главной",
    )

    tracks = models.ManyToManyField(
        "music.Track",
        through="MusicCollectionTrack",
        related_name="editorial_collections",
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = "Музыкальная коллекция"
        verbose_name_plural = "Музыкальные коллекции"

    def __str__(self):
        return self.title


class MusicCollectionTrack(models.Model):
    collection = models.ForeignKey(
        MusicCollection,
        on_delete=models.CASCADE,
        related_name="entries",
    )

    track = models.ForeignKey(
        "music.Track",
        on_delete=models.CASCADE,
        related_name="collection_entries",
    )

    position = models.PositiveIntegerField(
        default=0,
    )

    class Meta:
        ordering = ["position", "pk"]

        constraints = [
            models.UniqueConstraint(
                fields=["collection", "track"],
                name="unique_music_collection_track",
            ),
        ]

    def __str__(self):
        return f"{self.collection} — {self.track}"
