from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from ..models import (
    Album,
    Artist,
    ArtistMember,
    Track,
    TrackArtist,
)
from ..moderation.services import return_to_draft, submit_release
from ..permissions import can_manage_artist
from .forms import (
    AlbumStudioForm,
    ArtistManagerForm,
    ArtistStudioForm,
    TrackStudioForm,
)
from .services import (
    create_album,
    create_track,
    require_editable,
    require_editable_track,
    update_track,
)
from .statistics import build_artist_statistics


def get_managed_artist(request, artist_id, *, owner_only=False, for_update=False):
    artists = Artist.objects.select_for_update() if for_update else Artist.objects.all()
    artist = get_object_or_404(artists, pk=artist_id)

    if not can_manage_artist(request.user, artist.pk, owner_only=owner_only):
        raise PermissionDenied(
            "У вас нет прав на управление исполнителем."
        )

    return artist


def get_managed_album(artist, album_id):
    return get_object_or_404(
        Album,
        pk=album_id,
        artist=artist,
    )


def get_managed_track(artist, track_id):
    return get_object_or_404(
        Track.objects.filter(
            track_artists__artist=artist,
            track_artists__role=TrackArtist.Role.MAIN,
        ).distinct(),
        pk=track_id,
    )


def form_error_response(form):
    return JsonResponse(
        {
            "success": False,
            "errors": form.errors.get_json_data(),
        },
        status=400,
    )


def success_response(url):
    return JsonResponse({
        "success": True,
        "url": url,
    })


@login_required
@require_GET
def dashboard(request):
    memberships = (
        ArtistMember.objects
        .filter(user=request.user)
        .select_related("artist")
        .order_by("artist__name")
    )

    return render(
        request,
        "music/studio/dashboard.html",
        {"memberships": memberships},
    )


@login_required
@require_GET
def artist_dashboard(request, artist_id):
    artist = get_managed_artist(request, artist_id)

    albums = (
        Album.objects.filter(artist=artist)
        .order_by("-created_at", "-pk")
    )

    tracks = (
        Track.objects.filter(
            track_artists__artist=artist,
            track_artists__role=TrackArtist.Role.MAIN,
        )
        .select_related("album")
        .annotate(primary_artist_id=Subquery(
            TrackArtist.objects.filter(
                track_id=OuterRef("pk"), role=TrackArtist.Role.MAIN,
            ).order_by("position", "pk").values("artist_id")[:1]
        ))
        .distinct()
        .order_by("-created_at", "-pk")
    )

    return render(
        request,
        "music/studio/artist_detail.html",
        {
            "artist": artist,
            "albums": albums,
            "tracks": tracks,
            "is_artist_owner": can_manage_artist(
                request.user, artist.pk, owner_only=True
            ),
        },
    )


@login_required
@require_GET
def artist_edit_page(request, artist_id):
    artist = get_managed_artist(request, artist_id)
    can_rename = can_manage_artist(request.user, artist.pk, owner_only=True)

    return render(
        request,
        "music/studio/artist_form.html",
        {
            "artist": artist,
            "form": ArtistStudioForm(instance=artist, can_rename=can_rename),
            "action_url": reverse(
                "studio:artist_update",
                args=[artist.pk],
            ),
        },
    )


@login_required
@require_POST
@transaction.atomic
def artist_update(request, artist_id):
    artist = get_managed_artist(request, artist_id, for_update=True)
    can_rename = can_manage_artist(request.user, artist.pk, owner_only=True)
    if not can_rename and request.POST.get("name", artist.name) != artist.name:
        raise PermissionDenied(
            "Публичное имя исполнителя может менять только владелец."
        )

    form = ArtistStudioForm(
        request.POST,
        request.FILES,
        instance=artist,
        can_rename=can_rename,
    )

    if not form.is_valid():
        return form_error_response(form)

    form.save()

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_GET
def artist_managers(request, artist_id):
    artist = get_managed_artist(request, artist_id, owner_only=True)
    managers = artist.members.filter(role=ArtistMember.Role.MANAGER)
    return render(
        request,
        "music/studio/artist_managers.html",
        {
            "artist": artist,
            "managers": managers.select_related("user").order_by("user__username"),
            "form": ArtistManagerForm(),
        },
    )


@login_required
@require_POST
@transaction.atomic
def artist_manager_add(request, artist_id):
    artist = get_managed_artist(
        request, artist_id, owner_only=True, for_update=True
    )
    form = ArtistManagerForm(request.POST)
    if not form.is_valid():
        return form_error_response(form)

    member, _ = artist.members.get_or_create(
        user=form.cleaned_data["username"],
        defaults={"role": ArtistMember.Role.MANAGER},
    )
    if member.role != ArtistMember.Role.MANAGER:
        form.add_error("username", "У пользователя уже есть роль владельца.")
        return form_error_response(form)

    return success_response(reverse("studio:artist_managers", args=[artist.pk]))


@login_required
@require_POST
@transaction.atomic
def artist_manager_remove(request, artist_id, member_id):
    artist = get_managed_artist(
        request, artist_id, owner_only=True, for_update=True
    )
    member = get_object_or_404(
        artist.members.select_for_update(),
        pk=member_id,
        role=ArtistMember.Role.MANAGER,
    )
    member.delete()
    return success_response(reverse("studio:artist_managers", args=[artist.pk]))


@login_required
@require_GET
def album_create_page(request, artist_id):
    artist = get_managed_artist(request, artist_id)

    return render(
        request,
        "music/studio/album_form.html",
        {
            "artist": artist,
            "form": AlbumStudioForm(),
            "page_title": "Новый альбом",
            "action_url": reverse(
                "studio:album_create",
                args=[artist.pk],
            ),
        },
    )


@login_required
@require_POST
def album_create(request, artist_id):
    artist = get_managed_artist(request, artist_id)

    form = AlbumStudioForm(
        request.POST,
        request.FILES,
    )

    if not form.is_valid():
        return form_error_response(form)

    create_album(form, artist=artist, user=request.user)

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_GET
def album_edit_page(request, artist_id, album_id):
    artist = get_managed_artist(request, artist_id)
    album = get_managed_album(artist, album_id)

    require_editable(album)

    return render(
        request,
        "music/studio/album_form.html",
        {
            "artist": artist,
            "album": album,
            "form": AlbumStudioForm(instance=album),
            "page_title": "Редактирование альбома",
            "action_url": reverse(
                "studio:album_update",
                args=[artist.pk, album.pk],
            ),
        },
    )


@login_required
@require_POST
def album_update(request, artist_id, album_id):
    artist = get_managed_artist(request, artist_id)
    album = get_managed_album(artist, album_id)

    require_editable(album)

    form = AlbumStudioForm(
        request.POST,
        request.FILES,
        instance=album,
    )

    if not form.is_valid():
        return form_error_response(form)

    form.save()

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_GET
def track_create_page(request, artist_id):
    artist = get_managed_artist(request, artist_id)

    form = TrackStudioForm(artist=artist)

    return render(
        request,
        "music/studio/track_form.html",
        {
            "artist": artist,
            "form": form,
            "page_title": "Загрузка композиции",
            "action_url": reverse(
                "studio:track_create",
                args=[artist.pk],
            ),
        },
    )


@login_required
@require_POST
def track_create(request, artist_id):
    artist = get_managed_artist(request, artist_id)

    form = TrackStudioForm(
        request.POST,
        request.FILES,
        artist=artist,
    )

    if not form.is_valid():
        return form_error_response(form)

    create_track(form, artist=artist, user=request.user)

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_GET
def track_edit_page(request, artist_id, track_id):
    artist = get_managed_artist(request, artist_id)
    track = get_managed_track(artist, track_id)

    require_editable_track(track, artist, request.user)

    form = TrackStudioForm(
        instance=track,
        artist=artist,
    )

    return render(
        request,
        "music/studio/track_form.html",
        {
            "artist": artist,
            "track": track,
            "form": form,
            "page_title": "Редактирование композиции",
            "action_url": reverse(
                "studio:track_update",
                args=[artist.pk, track.pk],
            ),
        },
    )


@login_required
@require_POST
def track_update(request, artist_id, track_id):
    artist = get_managed_artist(request, artist_id)
    track = get_managed_track(artist, track_id)
    form = update_track(
        track,
        artist=artist,
        user=request.user,
        data=request.POST,
        files=request.FILES,
    )

    if form.errors:
        return form_error_response(form)


    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


def moderation_error_response(error):
    if hasattr(error, "messages"):
        message = " ".join(error.messages)
    else:
        message = str(error)

    return JsonResponse(
        {"success": False, "error": message},
        status=400,
    )


@login_required
@require_POST
def album_submit(request, artist_id, album_id):
    artist = get_managed_artist(request, artist_id)
    album = get_managed_album(artist, album_id)

    try:
        submit_release(album, request.user)
    except ValidationError as error:
        return moderation_error_response(error)

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_POST
def track_submit(request, artist_id, track_id):
    artist = get_managed_artist(request, artist_id)
    track = get_managed_track(artist, track_id)

    try:
        submit_release(track, request.user)
    except ValidationError as error:
        return moderation_error_response(error)

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_POST
def album_return_to_draft(request, artist_id, album_id):
    artist = get_managed_artist(request, artist_id)
    album = get_managed_album(artist, album_id)

    try:
        return_to_draft(album, request.user)
    except ValidationError as error:
        return moderation_error_response(error)

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_POST
def track_return_to_draft(request, artist_id, track_id):
    artist = get_managed_artist(request, artist_id)
    track = get_managed_track(artist, track_id)

    try:
        return_to_draft(track, request.user)
    except ValidationError as error:
        return moderation_error_response(error)

    return success_response(
        reverse("studio:artist_detail", args=[artist.pk])
    )


@login_required
@require_GET
def artist_statistics(request, artist_id):
    artist = get_object_or_404(
        Artist,
        pk=artist_id,
    )

    if not can_manage_artist(request.user, artist.pk):
        raise PermissionDenied(
            "У вас нет прав на просмотр статистики."
        )

    statistics = build_artist_statistics(artist)

    return render(
        request,
        "music/studio/statistics.html",
        {
            "artist": artist,
            **statistics,
        },
    )
