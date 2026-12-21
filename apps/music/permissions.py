from django.core.exceptions import ValidationError

from .models import Album, ArtistMember, Track


def can_manage_artist(user, artist_id, *, owner_only=False):
    if not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser and not owner_only:
        return True

    memberships = ArtistMember.objects.filter(
        artist_id=artist_id,
        user=user,
    )
    if owner_only:
        memberships = memberships.filter(role=ArtistMember.Role.OWNER)
    return memberships.exists()


def can_moderate(user, obj):
    if not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    permission = (
        "music.change_album"
        if isinstance(obj, Album)
        else "music.change_track"
    )

    return user.is_staff and user.has_perm(permission)


def get_artist_id(obj):
    if isinstance(obj, Album):
        return obj.artist_id

    if isinstance(obj, Track):
        # A track may have no album.
        # Its first MAIN artist owns the submission context.
        main_artist = (
            obj.track_artists
            .filter(role="main")
            .order_by("position", "pk")
            .first()
        )

        if main_artist is None:
            raise ValidationError(
                "У композиции должен быть основной исполнитель."
            )

        return main_artist.artist_id

    raise TypeError("Неподдерживаемый тип релиза.")
