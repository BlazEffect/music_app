
from django.contrib import admin

from .models import FavoriteTrack, Playlist, PlaylistTrack


class PlaylistTrackInline(admin.TabularInline):
    model = PlaylistTrack
    extra = 0
    autocomplete_fields = ["track"]


@admin.register(Playlist)
class PlaylistAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "owner",
        "is_public",
        "created_at",
    )
    list_filter = ("is_public",)
    search_fields = (
        "title",
        "owner__username",
    )
    autocomplete_fields = ["owner"]
    inlines = [PlaylistTrackInline]


@admin.register(FavoriteTrack)
class FavoriteTrackAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "track",
        "created_at",
    )
    search_fields = (
        "user__username",
        "track__title",
    )
    autocomplete_fields = ["user", "track"]
