import re
from urllib.parse import quote

from django.http import Http404, HttpResponse
from django.views.decorators.http import require_safe
from django.views.static import serve

from apps.music.models import Track, TrackArtist

BYTE_RANGE = re.compile(r"bytes=([0-9]{0,20})-([0-9]{0,20})", re.IGNORECASE)


def read_range(file, remaining, block_size):
    while remaining:
        chunk = file.read(min(block_size, remaining))
        if not chunk:
            break
        remaining -= len(chunk)
        yield chunk


@require_safe
def serve_media(request, path, document_root):
    """Serve development media with single byte ranges for browser seeking."""
    response = serve(request, path, document_root=document_root)
    if response.status_code != 200:
        return response

    response["Accept-Ranges"] = "bytes"
    if_range = request.headers.get("If-Range")
    if request.method != "GET" or (if_range and if_range != response.get("Last-Modified")):
        return response

    match = BYTE_RANGE.fullmatch(request.headers.get("Range", ""))
    if not match or not any(match.groups()):
        return response

    first, last = match.groups()
    size = int(response["Content-Length"])
    if first:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
        if last and int(last) < start:
            return response
    else:
        start = max(0, size - int(last))
        end = size - 1

    if start > end:
        response.close()
        return HttpResponse(
            status=416, headers={"Accept-Ranges": "bytes", "Content-Range": f"bytes */{size}"}
        )

    length = end - start + 1
    file = response.file_to_stream
    file.seek(start)
    response.streaming_content = read_range(file, length, response.block_size)
    response.status_code = 206
    response["Content-Length"] = str(length)
    response["Content-Range"] = f"bytes {start}-{end}/{size}"
    return response


@require_safe
def serve_track_audio(request, media_path):
    """Authorize playback and let Nginx serve the file and byte ranges."""
    if not media_path.lower().endswith(".mp3"):
        raise Http404
    tracks = Track.objects.filter(audio_file=media_path)
    if not tracks.published().exists():
        user = request.user
        if not user.is_authenticated or not user.is_active:
            raise Http404

        can_view_all = user.is_superuser or (
            user.is_staff and (
                user.has_perm("music.view_track") or user.has_perm("music.change_track")
            )
        )
        if not can_view_all:
            tracks = tracks.filter(
                track_artists__role=TrackArtist.Role.MAIN,
                track_artists__artist__members__user=user,
            )
        if not tracks.exists():
            raise Http404

    encoded_path = quote(media_path)
    return HttpResponse(
        content_type="audio/mpeg",
        headers={"X-Accel-Redirect": f"/_media/{encoded_path}"},
    )
