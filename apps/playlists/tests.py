
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.music.models import (
    Artist,
    PublicationStatus,
    Track,
    TrackArtist,
)

from .models import FavoriteTrack, Playlist, PlaylistTrack


User = get_user_model()


class PlaylistTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="owner",
            password="TestPassword123!",
        )
        cls.stranger = User.objects.create_user(
            username="stranger",
            password="TestPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="Test Artist",
            slug="test-artist",
        )

        cls.track = Track.objects.create(
            title="Test Track",
            slug="test-playlist-track",
            audio_file="tracks/test.mp3",
            duration=180,
            release_date=date(2026, 1, 1),
            status=PublicationStatus.PUBLISHED,
        )

        TrackArtist.objects.create(
            track=cls.track,
            artist=cls.artist,
        )

        cls.playlist = Playlist.objects.create(
            owner=cls.owner,
            title="Private Playlist",
            is_public=False,
        )

    def test_private_playlist_hidden_from_stranger(self):
        self.client.force_login(self.stranger)

        response = self.client.get(
            reverse(
                "playlists:detail",
                args=[self.playlist.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_owner_can_view_private_playlist(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse(
                "playlists:detail",
                args=[self.playlist.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_public_playlist_visible_to_guest(self):
        self.playlist.is_public = True
        self.playlist.save()

        response = self.client.get(
            reverse(
                "playlists:detail",
                args=[self.playlist.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_create_playlist(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("playlists:create"),
            {
                "title": "New Playlist",
                "description": "My music",
                "is_public": "on",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.assertTrue(
            Playlist.objects.filter(
                owner=self.owner,
                title="New Playlist",
            ).exists()
        )

    def test_stranger_cannot_delete_playlist(self):
        self.client.force_login(self.stranger)

        response = self.client.post(
            reverse(
                "playlists:delete",
                args=[self.playlist.pk],
            )
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Playlist.objects.filter(
                pk=self.playlist.pk
            ).exists()
        )

    def test_add_track(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse(
                "playlists:add_track",
                args=[self.playlist.pk],
            ),
            {"track_id": self.track.pk},
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            PlaylistTrack.objects.filter(
                playlist=self.playlist,
                track=self.track,
                position=1,
            ).exists()
        )

    def test_duplicate_track_allowed(self):
        self.client.force_login(self.owner)

        url = reverse(
            "playlists:add_track",
            args=[self.playlist.pk],
        )

        self.client.post(url, {"track_id": self.track.pk})
        self.client.post(url, {"track_id": self.track.pk})

        positions = list(
            self.playlist.items
            .order_by("position")
            .values_list("position", flat=True)
        )

        self.assertEqual(positions, [1, 2])

    def test_favorite_toggle(self):
        self.client.force_login(self.owner)

        url = reverse(
            "playlists:favorite_toggle",
            args=[self.track.pk],
        )

        response = self.client.post(url)
        self.assertTrue(response.json()["is_favorite"])

        self.assertTrue(
            FavoriteTrack.objects.filter(
                user=self.owner,
                track=self.track,
            ).exists()
        )

        response = self.client.post(url)
        self.assertFalse(response.json()["is_favorite"])

        self.assertFalse(
            FavoriteTrack.objects.filter(
                user=self.owner,
                track=self.track,
            ).exists()
        )
