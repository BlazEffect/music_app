
from datetime import date

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.music.models import (
    Artist,
    PublicationStatus,
    Track,
    TrackArtist,
)

from .models import FavoriteTrack, Playlist, PlaylistTrack


User = get_user_model()


class PlaylistQueryTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="performance_user",
            password="TestPassword123!strong",
        )

        cls.artist = Artist.objects.create(
            name="Performance Artist",
            slug="performance-artist",
        )

        cls.tracks = []

        for index in range(20):
            track = Track.objects.create(
                title=f"Performance Track {index}",
                slug=f"performance-track-{index}",
                audio_file=f"tracks/performance-{index}.mp3",
                duration=180,
                release_date=date(2026, 1, 1),
                status=PublicationStatus.PUBLISHED,
            )

            TrackArtist.objects.create(
                track=track,
                artist=cls.artist,
            )

            cls.tracks.append(track)

        cls.playlist = Playlist.objects.create(
            owner=cls.user,
            title="Performance Playlist",
            is_public=True,
        )

    def setUp(self):
        self.client.force_login(self.user)

    def count_select_queries(self, url):
        with CaptureQueriesContext(connection) as context:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)

            # Evaluate the page and template within this block.
            response.content

        return sum(
            1
            for query in context.captured_queries
            if query["sql"].lstrip().upper().startswith("SELECT")
        )

    def test_playlist_query_count_does_not_grow_linearly(self):
        PlaylistTrack.objects.create(
            playlist=self.playlist,
            track=self.tracks[0],
            position=1,
        )

        url = reverse(
            "playlists:detail",
            args=[self.playlist.pk],
        )

        one_track_queries = self.count_select_queries(url)

        for index, track in enumerate(
            self.tracks[1:],
            start=2,
        ):
            PlaylistTrack.objects.create(
                playlist=self.playlist,
                track=track,
                position=index,
            )

        twenty_track_queries = self.count_select_queries(url)

        self.assertLessEqual(
            twenty_track_queries,
            one_track_queries + 2,
        )

    def test_favorites_query_count_does_not_grow_linearly(self):
        FavoriteTrack.objects.create(
            user=self.user,
            track=self.tracks[0],
        )

        url = reverse("playlists:favorites")

        one_favorite_queries = self.count_select_queries(url)

        for track in self.tracks[1:]:
            FavoriteTrack.objects.create(
                user=self.user,
                track=track,
            )

        twenty_favorite_queries = self.count_select_queries(url)

        self.assertLessEqual(
            twenty_favorite_queries,
            one_favorite_queries + 2,
        )
