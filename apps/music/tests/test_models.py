from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from ..models import (
    Album,
    Artist,
    ArtistMember,
    PublicationStatus,
    Track,
    TrackArtist,
)

User = get_user_model()


class MusicModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="demo_user",
            password="TestPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="Demo Artist",
            slug="demo-artist",
        )

        cls.album = Album.objects.create(
            title="Demo Album",
            slug="demo-album",
            artist=cls.artist,
            release_date=date(2026, 1, 1),
            status=PublicationStatus.PUBLISHED,
        )

    def test_artist_creation(self):
        self.assertEqual(
            str(self.artist),
            "Demo Artist",
        )

    def test_artist_membership(self):
        membership = ArtistMember.objects.create(
            artist=self.artist,
            user=self.user,
            role=ArtistMember.Role.OWNER,
        )

        self.assertEqual(
            membership.artist,
            self.artist,
        )

    def test_track_without_album(self):
        track = Track.objects.create(
            title="Independent Single",
            slug="independent-single",
            audio_file="tracks/demo.mp3",
            duration=180,
            release_date=date(2026, 1, 1),
        )

        TrackArtist.objects.create(
            track=track,
            artist=self.artist,
        )

        self.assertIsNone(track.album)
        self.assertEqual(track.artists.count(), 1)

    def test_track_with_album(self):
        track = Track.objects.create(
            title="Album Track",
            slug="album-track",
            album=self.album,
            audio_file="tracks/demo.mp3",
            duration=240,
            release_date=date(2026, 1, 1),
        )

        self.assertEqual(track.album, self.album)
        self.assertEqual(self.album.tracks.count(), 1)

    def test_cannot_publish_track_in_draft_album(self):
        self.album.status = PublicationStatus.DRAFT
        self.album.save()

        track = Track(
            title="Unpublished Track",
            slug="unpublished-track",
            album=self.album,
            audio_file="tracks/demo.mp3",
            duration=120,
            release_date=date(2026, 1, 1),
            status=PublicationStatus.PUBLISHED,
        )

        track.audio_file = SimpleUploadedFile(
            "demo.mp3",
            b"test audio content",
            content_type="audio/mpeg",
        )

        with self.assertRaises(ValidationError):
            track.full_clean()
