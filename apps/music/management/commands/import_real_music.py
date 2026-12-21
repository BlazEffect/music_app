"""Download eligible Wikimedia Commons MP3 files and locally generated cover art.

Install as apps/music/management/commands/import_commons_local.py

Requires Pillow (normally installed for Django ImageField).

Examples:
  python manage.py import_commons_local --contact me@example.org --limit 5 --scan 200 --dry-run
  python manage.py import_commons_local --contact me@example.org --limit 5 --scan 200
  python manage.py import_commons_local --contact me@example.org --backfill-only

Wikimedia Commons contributors are not necessarily *performers*. Confirm metadata
and attribution before publishing a public catalog. This does NOT import album art.
"""

import hashlib
import html
import io
import json
import re
import time
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from tempfile import SpooledTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from django.core.files import File
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.music.models import Artist, PublicationStatus, Track, TrackArtist

API = "https://commons.wikimedia.org/w/api.php"
CATEGORIES = (
    "Category:Audio files of songs",
    "Category:Audio files of music",
)
ALLOWED_LICENSES = {
    "https://creativecommons.org/licenses/by/4.0/",
    "https://creativecommons.org/licenses/by/3.0/",
    "https://creativecommons.org/licenses/by-sa/4.0/",
    "https://creativecommons.org/licenses/by-sa/3.0/",
    "https://creativecommons.org/publicdomain/zero/1.0/",
}
MAX_FILE_BYTES = 35 * 1024 * 1024  # 35 MiB; lower by --max-mb if needed
DOWNLOAD_TIMEOUT = 25


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain(value):
    if not value:
        return ""
    parser = _Text()
    parser.feed(html.unescape(str(value)))
    return " ".join(html.unescape(" ".join(parser.parts)).split())


def meta_value(meta, name):
    entry = meta.get(name) or {}
    return entry.get("value", "") if isinstance(entry, dict) else ""


def normalize_license(raw):
    value = html.unescape(raw or "").strip().split("?", 1)[0]
    value = value.replace("http://", "https://").rstrip("/") + "/"
    return value if value in ALLOWED_LICENSES else ""


def wikimedia_audio_url(url):
    """Avoid downloading from arbitrary hosts discovered in untrusted metadata."""
    parts = urlsplit(url)
    return (
        parts.scheme == "https"
        and parts.hostname == "upload.wikimedia.org"
        and parts.path.lower().endswith(".mp3")
    )


def fetch_json(params, contact):
    url = API + "?" + urlencode(params)
    req = Request(url, headers={
        "User-Agent": f"MusicServiceLocalImporter/1.0 ({contact})",
        "Accept": "application/json",
    })
    with urlopen(req, timeout=15) as response:
        return json.load(response)


def download_mp3(url, contact, max_bytes):
    if not wikimedia_audio_url(url):
        raise ValueError("audio URL is not a Wikimedia-hosted MP3")

    req = Request(url, headers={
        "User-Agent": f"MusicServiceLocalImporter/1.0 ({contact})",
        "Accept": "audio/mpeg,*/*;q=0.5",
    })
    temp = SpooledTemporaryFile(max_size=2 * 1024 * 1024, mode="w+b")
    try:
        with urlopen(req, timeout=DOWNLOAD_TIMEOUT) as response:
            if not wikimedia_audio_url(response.geturl()):
                raise ValueError("unexpected download redirect")
            declared = response.headers.get("Content-Length")
            if declared and int(declared) > max_bytes:
                raise ValueError("MP3 is larger than --max-mb")
            amount = 0
            first = b""
            while True:
                chunk = response.read(128 * 1024)
                if not chunk:
                    break
                if not first:
                    first = chunk[:4]
                amount += len(chunk)
                if amount > max_bytes:
                    raise ValueError("MP3 exceeds --max-mb")
                temp.write(chunk)
        if amount < 1024:
            raise ValueError("download is too small to be a valid MP3")
        if not (first.startswith(b"ID3") or (len(first) > 1 and first[0] == 0xff and (first[1] & 0xe0) == 0xe0)):
            raise ValueError("download does not begin with an MP3 header")
        temp.seek(0)
        return temp, amount
    except Exception:
        temp.close()
        raise


def generated_cover(title, artist, unique_key):
    """Original LOCAL artwork, not a claimed official release cover."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise CommandError("Install Pillow: python -m pip install Pillow") from exc

    digest = hashlib.sha256(unique_key.encode("utf-8")).digest()
    base = tuple(32 + (value % 90) for value in digest[:3])
    accent = tuple(110 + (value % 145) for value in digest[3:6])
    image = Image.new("RGB", (700, 700), base)
    draw = ImageDraw.Draw(image)
    draw.ellipse((300, -120, 900, 470), fill=accent)
    draw.ellipse((-120, 400, 430, 940), outline=(230, 230, 235), width=12)
    draw.rectangle((0, 490, 700, 700), fill=(20, 24, 35))

    try:
        font_title = ImageFont.truetype("DejaVuSans-Bold.ttf", 39)
        font_artist = ImageFont.truetype("DejaVuSans.ttf", 27)
    except OSError:
        font_title = ImageFont.load_default()
        font_artist = ImageFont.load_default()

    def wrap(text, max_chars, max_lines):
        import textwrap
        lines = textwrap.wrap(text, width=max_chars, break_long_words=True)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(" .") + "…"
        return lines

    for i, line in enumerate(wrap(title, 25, 2)):
        draw.text((35, 525 + 48 * i), line, font=font_title, fill="white")
    draw.text((35, 648), artist[:48], font=font_artist, fill=(200, 206, 220))
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=88)
    return ContentFile(output.getvalue())


class Command(BaseCommand):
    help = "Save openly-licensed Commons MP3 and generated covers into MEDIA_ROOT. No registration required."

    def add_arguments(self, parser):
        parser.add_argument("--contact", required=True, help="Your email or website for Wikimedia User-Agent")
        parser.add_argument("--limit", type=int, default=10, help="Maximum new tracks or backfilled tracks")
        parser.add_argument("--scan", type=int, default=300, help="Maximum Commons items to inspect")
        parser.add_argument("--max-mb", type=int, default=35, help="Max MP3 size in MiB")
        parser.add_argument("--dry-run", action="store_true", help="Show matches, no DB writes or file downloads")
        parser.add_argument("--verbose", action="store_true", help="Show skip reasons")
        parser.add_argument("--backfill-only", action="store_true", help="Download already imported Commons tracks lacking local files")
        parser.add_argument("--delay", type=float, default=0.5)

    def handle(self, *args, **opts):
        if not 1 <= opts["limit"] <= 500 or not 1 <= opts["scan"] <= 5000:
            raise CommandError("--limit must be 1..500, --scan must be 1..5000")
        if not 1 <= opts["max_mb"] <= 200:
            raise CommandError("--max-mb must be 1..200")
        if not 0 <= opts["delay"] <= 15:
            raise CommandError("--delay must be 0..15")
        contact = opts["contact"].strip()
        if not contact or " " in contact:
            raise CommandError("--contact must be a single email address or website")

        limit = opts["limit"]
        max_bytes = opts["max_mb"] * 1024 * 1024
        count = 0
        scanned = 0
        skips = Counter()

        self.stdout.write(f"Mode={'PREVIEW' if opts['dry_run'] else 'LOCAL DOWNLOAD'}; limit={limit}; scan={opts['scan']}; max_mb={opts['max_mb']}")

        # Existing tracks first: user may have imported only external links before.
        # old = (Track.objects.exclude(external_audio_url="")
        #        .filter(external_source_url__startswith="https://commons.wikimedia.org/")
        #        .order_by("pk"))
        # for track in old.iterator(chunk_size=100):
        #     if count >= limit:
        #         break
        #     if track.audio_file:
        #         continue
        #     if not wikimedia_audio_url(track.external_audio_url):
        #         skips["old_bad_url"] += 1
        #         continue
        #     if normalize_license(track.external_license_url) == "":
        #         skips["old_unknown_license"] += 1
        #         continue
        #     self.stdout.write(f"[EXISTING] #{track.pk}: {track.title}")
        #     if opts["dry_run"]:
        #         count += 1
        #         continue
        #     try:
        #         self.save_audio_and_cover(track, track.external_audio_url, contact, max_bytes)
        #         count += 1
        #     except (ValueError, HTTPError, URLError, TimeoutError, OSError) as exc:
        #         skips["download_failure"] += 1
        #         self.stderr.write(f"  FAILED {track.pk}: {exc}")

        if opts["backfill_only"] or count >= limit:
            self.finish(scanned, count, skips, opts)
            return

        for category in CATEGORIES:
            continuation = {}
            while scanned < opts["scan"] and count < limit:
                params = {
                    "action": "query", "format": "json", "formatversion": "2",
                    "generator": "categorymembers", "gcmtitle": category,
                    "gcmtype": "file", "gcmlimit": "50", "prop": "imageinfo",
                    "iiprop": "url|extmetadata|mime|size|timestamp|metadata",
                    "iilimit": "1", "maxlag": "5",
                }
                params.update(continuation)
                try:
                    payload = fetch_json(params, contact)
                except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
                    raise CommandError(f"Commons API failed: {exc}") from exc
                if payload.get("error"):
                    raise CommandError(str(payload["error"]))

                pages = (payload.get("query") or {}).get("pages") or []
                self.stdout.write(f"{category}: received {len(pages)} files; checked={scanned}; local={count}/{limit}")
                if not pages:
                    break

                for page in pages:
                    if scanned >= opts["scan"] or count >= limit:
                        break
                    scanned += 1
                    title = page.get("title", "")
                    info = (page.get("imageinfo") or [None])[0]
                    if not info:
                        skips["metadata_missing"] += 1
                        continue
                    url = info.get("url", "")
                    if info.get("mime") != "audio/mpeg" or not wikimedia_audio_url(url):
                        skips["not_mp3"] += 1
                        continue
                    if info.get("size", 0) > max_bytes:
                        skips["too_big"] += 1
                        continue
                    metadata = info.get("extmetadata") or {}
                    license_url = normalize_license(meta_value(metadata, "LicenseUrl"))
                    if not license_url:
                        skips["unapproved_license"] += 1
                        continue
                    artist_name = plain(meta_value(metadata, "Artist"))
                    if (not artist_name or len(artist_name) > 160 or
                            artist_name.casefold() in {"unknown", "anonymous", "various", "own work"}):
                        skips["unknown_author"] += 1
                        continue
                    name = title.removeprefix("File:").rsplit(".", 1)[0].replace("_", " ").strip()[:200]
                    pageid = page.get("pageid")
                    if not name or not pageid:
                        skips["incomplete"] += 1
                        continue
                    slug = f"commons-{pageid}"
                    if Track.objects.filter(slug=slug).exists():
                        skips["already_imported"] += 1
                        continue
                    source_url = info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}"
                    self.stdout.write(f"[{'PREVIEW' if opts['dry_run'] else 'DOWNLOAD'}] {artist_name} — {name} ({license_url})")
                    if opts["dry_run"]:
                        count += 1
                        continue
                    timestamp = info.get("timestamp", "")
                    try:
                        release_date = date.fromisoformat(timestamp[:10])
                    except ValueError:
                        release_date = timezone.localdate()
                    duration = 0
                    for part in info.get("metadata") or []:
                        if part.get("name", "").lower() in {"duration", "length"}:
                            try:
                                duration = max(0, int(float(part["value"])))
                            except (TypeError, ValueError, KeyError):
                                pass
                            break
                    try:
                        # First download to a temporary file; no DB writes until successful.
                        tmp, size = download_mp3(url, contact, max_bytes)
                        try:
                            with transaction.atomic():
                                artist = Artist.objects.filter(name=artist_name).order_by("pk").first()
                                if artist is None:
                                    artist = Artist.objects.create(
                                        name=artist_name,
                                        slug=f"commons-artist-{pageid}",
                                    )
                                track = Track.objects.create(
                                    title=name, slug=slug, duration=duration,
                                    release_date=release_date,
                                    status=PublicationStatus.PUBLISHED,
                                )
                                TrackArtist.objects.create(
                                    track=track, artist=artist,
                                    role=TrackArtist.Role.MAIN, position=1,
                                )
                                track.audio_file.save(
                                    f"commons-{pageid}.mp3", File(tmp), save=False,
                                )
                                self.save_cover(track, artist_name)
                                track.save(update_fields=["audio_file", "cover"])
                                self.stdout.write(self.style.SUCCESS(f"  SAVED {size / 1024 / 1024:.1f} MiB to {track.audio_file.name}, cover: {track.cover.name}"))
                                count += 1
                        finally:
                            tmp.close()
                    except (ValueError, HTTPError, URLError, TimeoutError, OSError) as exc:
                        skips["download_failure"] += 1
                        self.stderr.write(f"  FAILED {title}: {exc}")
                    if opts["delay"]:
                        time.sleep(opts["delay"])

                if count >= limit or scanned >= opts["scan"]:
                    break
                continuation = payload.get("continue") or {}
                if not continuation:
                    break
                time.sleep(opts["delay"])

        self.finish(scanned, count, skips, opts)

    def save_cover(self, track, artist_name):
        cover = generated_cover(track.title, artist_name, f"commons:{track.pk}:{track.slug}")
        track.cover.save(f"commons-{track.pk}-art.jpg", cover, save=False)

    def save_audio_and_cover(self, track, url, contact, max_bytes):
        tmp, size = download_mp3(url, contact, max_bytes)
        try:
            track.audio_file.save(f"commons-{track.pk}.mp3", File(tmp), save=False)
            update_fields = ["audio_file"]
            if not track.cover:
                name = track.artists.order_by("pk").values_list("name", flat=True).first() or "Unknown"
                self.save_cover(track, name)
                update_fields.append("cover")
            track.save(update_fields=update_fields)
        finally:
            tmp.close()
        self.stdout.write(self.style.SUCCESS(f"  SAVED {size / 1024 / 1024:.1f} MiB: {track.audio_file.name}"))

    def finish(self, scanned, count, skips, opts):
        self.stdout.write(self.style.SUCCESS(
            f"Completed: scanned={scanned}, {'eligible' if opts['dry_run'] else 'saved locally'}={count}."
        ))
        self.stdout.write("Skipped: " + (", ".join(f"{key}={n}" for key, n in skips.most_common()) or "none"))
        if count == 0:
            self.stdout.write(self.style.WARNING(
                "No matching MP3 files. Commons categories contain many Ogg files; consider another open licensed catalog, don't increase --scan without checking skip stats."
            ))
