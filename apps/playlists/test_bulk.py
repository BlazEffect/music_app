from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.music.models import (
    Artist,
    PublicationStatus,
    Track,
    TrackArtist,
)

from .models import Playlist, PlaylistTrack

User = get_user_model()


class PlaylistBulkTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="bulk_user",
            password="StrongPassword123!",
        )

        cls.other_user = User.objects.create_user(
            username="bulk_other",
            password="StrongPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="Bulk Artist",
            slug="bulk-artist",
        )

        cls.track_a = cls.make_track(
            "Bulk Track A",
            "bulk-track-a",
        )

        cls.track_b = cls.make_track(
            "Bulk Track B",
            "bulk-track-b",
        )

        cls.track_c = cls.make_track(
            "Bulk Track C",
            "bulk-track-c",
        )

        cls.draft = cls.make_track(
            "Bulk Draft",
            "bulk-draft",
            status=PublicationStatus.DRAFT,
        )

    @classmethod
    def make_track(
            cls,
            title,
            slug,
            status=PublicationStatus.PUBLISHED,
    ):
        track = Track.objects.create(
            title=title,
            slug=slug,
            audio_file=f"tracks/{slug}.mp3",
            duration=180,
            release_date=timezone.localdate(),
            status=status,
        )

        TrackArtist.objects.create(
            track=track,
            artist=cls.artist,
            role=TrackArtist.Role.MAIN,
            position=1,
        )

        return track

    def setUp(self):
        self.client.force_login(self.user)

        self.playlist = Playlist.objects.create(
            owner=self.user,
            title="My Bulk Playlist",
            is_public=False,
        )

    def add_url(self):
        return reverse(
            "playlists:bulk_add_tracks",
            args=[self.playlist.pk],
        )

    def search_url(self):
        return reverse(
            "playlists:tracks_search",
            args=[self.playlist.pk],
        )

    def test_bulk_add_tracks(self):
        response = self.client.post(
            self.add_url(),
            {
                "track_ids": [
                    str(self.track_a.pk),
                    str(self.track_b.pk),
                ],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["added_count"],
            2,
        )

        entries = list(
            PlaylistTrack.objects
            .filter(playlist=self.playlist)
            .order_by("position")
            .values_list("track_id", flat=True)
        )

        self.assertEqual(
            entries,
            [self.track_a.pk, self.track_b.pk],
        )

    def test_bulk_add_appends_positions(self):
        PlaylistTrack.objects.create(
            playlist=self.playlist,
            track=self.track_c,
            position=5,
        )

        self.client.post(
            self.add_url(),
            {
                "track_ids": [
                    str(self.track_a.pk),
                    str(self.track_b.pk),
                ]
            },
        )

        positions = list(
            PlaylistTrack.objects
            .filter(playlist=self.playlist)
            .order_by("position")
            .values_list("position", flat=True)
        )

        self.assertEqual(positions, [5, 6, 7])

    def test_duplicate_ids_within_batch_are_ignored(self):
        response = self.client.post(
            self.add_url(),
            {
                "track_ids": [
                    str(self.track_a.pk),
                    str(self.track_a.pk),
                ]
            },
        )

        self.assertEqual(
            response.json()["added_count"],
            1,
        )

    def test_existing_track_can_be_added_again(self):
        PlaylistTrack.objects.create(
            playlist=self.playlist,
            track=self.track_a,
            position=1,
        )

        response = self.client.post(
            self.add_url(),
            {"track_ids": [str(self.track_a.pk)]},
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            PlaylistTrack.objects.filter(
                playlist=self.playlist,
                track=self.track_a,
            ).count(),
            2,
        )

    def test_draft_causes_atomic_rejection(self):
        response = self.client.post(
            self.add_url(),
            {
                "track_ids": [
                    str(self.track_a.pk),
                    str(self.draft.pk),
                ],
            },
        )

        self.assertEqual(response.status_code, 400)

        self.assertEqual(
            PlaylistTrack.objects.filter(
                playlist=self.playlist
            ).count(),
            0,
        )

    def test_cannot_edit_other_users_playlist(self):
        self.client.force_login(self.other_user)

        response = self.client.post(
            self.add_url(),
            {"track_ids": [str(self.track_a.pk)]},
        )

        self.assertEqual(response.status_code, 404)

    def test_search_finds_published_track(self):
        response = self.client.get(
            self.search_url(),
            {"q": "Bulk Track"},
        )

        self.assertEqual(response.status_code, 200)

        ids = {
            item["id"]
            for item in response.json()["results"]
        }

        self.assertIn(self.track_a.pk, ids)
        self.assertNotIn(self.draft.pk, ids)

    def test_other_user_cannot_search_for_my_playlist(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            self.search_url(),
            {"q": "Bulk Track"},
        )

        self.assertEqual(response.status_code, 404)

    def test_bulk_add_requires_post(self):
        response = self.client.get(
            self.add_url()
        )

        self.assertEqual(response.status_code, 405)

    def test_csrf_protection(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(
            self.add_url(),
            {"track_ids": [str(self.track_a.pk)]},
        )

        self.assertEqual(response.status_code, 403)
