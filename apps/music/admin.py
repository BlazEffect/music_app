from django.contrib import admin

from .moderation.admin import ModerationAdminMixin
from .models import (
    Album,
    Artist,
    ArtistMember,
    Genre,
    PublicationStatus,
    Track,
    TrackArtist, ArtistFollow, RecommendationDismissal, MusicCollection, MusicCollectionTrack,
)


class ArtistMemberInline(admin.TabularInline):
    model = ArtistMember
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Artist)
class ArtistAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ArtistMemberInline]


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Album)
class AlbumAdmin(
    ModerationAdminMixin,
    admin.ModelAdmin,
):
    list_display = (
        "title",
        "artist",
        "release_type",
        "release_date",
        "status",
        "review_link",
    )

    list_filter = (
        "status",
        "release_type",
        "release_date",
    )
    search_fields = (
        "title",
        "artist__name",
    )
    autocomplete_fields = ["artist"]
    prepopulated_fields = {"slug": ("title",)}
    exclude = ("created_by",)
    date_hierarchy = "release_date"

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user

        super().save_model(request, obj, form, change)


class TrackArtistInline(admin.TabularInline):
    model = TrackArtist
    extra = 1
    min_num = 1
    validate_min = True
    autocomplete_fields = ["artist"]


@admin.register(Track)
class TrackAdmin(
    ModerationAdminMixin,
    admin.ModelAdmin,
):
    list_display = (
        "title",
        "album",
        "duration",
        "status",
        "release_date",
        "review_link",
    )
    list_filter = (
        "status",
        "genres",
        "release_date",
    )
    search_fields = (
        "title",
        "album__title",
        "artists__name",
    )
    autocomplete_fields = ["album"]
    raw_id_fields = ("uploaded_by", "reviewed_by")
    filter_horizontal = ["genres"]
    prepopulated_fields = {"slug": ("title",)}
    inlines = [TrackArtistInline]
    date_hierarchy = "release_date"

    def get_readonly_fields(self, request, obj=None):
        if not self.has_change_permission(request, obj):
            return (*super().get_readonly_fields(request, obj), "uploaded_by")

        if obj is not None and obj.status == PublicationStatus.PENDING:
            return (*super().get_readonly_fields(request, obj), "review_link")

        return self.readonly_fields

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("album")
        )

    def save_model(self, request, obj, form, change):
        if not change and not obj.uploaded_by_id:
            obj.uploaded_by = request.user

        super().save_model(request, obj, form, change)


@admin.register(ArtistFollow)
class ArtistFollowAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "artist",
        "created_at",
    )

    search_fields = (
        "user__username",
        "artist__name",
    )

    list_filter = ("created_at",)

    autocomplete_fields = (
        "user",
        "artist",
    )

    readonly_fields = ("created_at",)


@admin.register(RecommendationDismissal)
class RecommendationDismissalAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "track",
        "created_at",
    )

    search_fields = (
        "user__username",
        "track__title",
    )

    autocomplete_fields = (
        "user",
        "track",
    )

    readonly_fields = ("created_at",)


class MusicCollectionTrackInline(admin.TabularInline):
    model = MusicCollectionTrack
    extra = 1

    fields = (
        "track",
        "position",
    )

    autocomplete_fields = ("track",)
    ordering = ("position", "pk")


@admin.register(MusicCollection)
class MusicCollectionAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "mood",
        "is_public",
        "position",
        "updated_at",
    )

    list_filter = (
        "mood",
        "is_public",
    )

    search_fields = (
        "title",
        "description",
    )

    prepopulated_fields = {
        "slug": ("title",),
    }

    list_editable = (
        "is_public",
        "position",
    )

    inlines = [
        MusicCollectionTrackInline,
    ]
