from datetime import timedelta, date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.player.models import ListeningSession

from ..models import (
    Artist,
    ArtistFollow,
    ArtistMember,
    PublicationStatus,
    Track,
    TrackArtist,
)

User = get_user_model()


class ArtistStatisticsTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="stats_owner",
            password="StrongPassword123!",
        )

        cls.listener = User.objects.create_user(
            username="stats_listener",
            password="StrongPassword123!",
        )

        cls.other_listener = User.objects.create_user(
            username="stats_listener_two",
            password="StrongPassword123!",
        )

        cls.stranger = User.objects.create_user(
            username="stats_stranger",
            password="StrongPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="Statistics Artist",
            slug="statistics-artist",
        )

        cls.other_artist = Artist.objects.create(
            name="Unrelated Artist",
            slug="unrelated-artist",
        )

        ArtistMember.objects.create(
            artist=cls.artist,
            user=cls.owner,
            role=ArtistMember.Role.OWNER,
        )

        cls.track = Track.objects.create(
            title="Statistics Song",
            slug="statistics-song",
            audio_file="tracks/statistics.mp3",
            duration=180,
            status=PublicationStatus.PUBLISHED,
            release_date=date(2026, 11, 18),
        )

        cls.other_track = Track.objects.create(
            title="Unrelated Song",
            slug="unrelated-song",
            audio_file="tracks/unrelated.mp3",
            duration=180,
            status=PublicationStatus.PUBLISHED,
            release_date=date(2026, 11, 18),
        )

        TrackArtist.objects.create(
            track=cls.track,
            artist=cls.artist,
            role=TrackArtist.Role.MAIN,
            position=1,
        )

        TrackArtist.objects.create(
            track=cls.other_track,
            artist=cls.other_artist,
            role=TrackArtist.Role.MAIN,
            position=1,
        )

    def setUp(self):
        self.client.force_login(self.owner)

    def stats_url(self, artist=None):
        return reverse(
            "studio:artist_statistics",
            args=[(artist or self.artist).pk],
        )

    def create_listening(
            self,
            user,
            track,
            seconds=30,
            completed=False,
            days_ago=0,
    ):
        session = ListeningSession.objects.create(
            user=user,
            track=track,
            listened_seconds=seconds,
            completed_at=(
                timezone.now() if completed else None
            ),
        )

        if days_ago:
            ListeningSession.objects.filter(
                pk=session.pk
            ).update(
                started_at=(
                        timezone.now()
                        - timedelta(days=days_ago)
                )
            )

        return session

    def test_owner_can_view_statistics(self):
        response = self.client.get(self.stats_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Statistics Artist",
        )

    def test_stranger_cannot_view_statistics(self):
        self.client.force_login(self.stranger)

        response = self.client.get(self.stats_url())

        self.assertEqual(response.status_code, 403)

    def test_guest_must_login(self):
        self.client.logout()

        response = self.client.get(self.stats_url())

        self.assertEqual(response.status_code, 302)

    def test_statistics_counts_listens(self):
        self.create_listening(
            self.listener,
            self.track,
            seconds=60,
            completed=True,
        )

        self.create_listening(
            self.listener,
            self.track,
            seconds=10,
        )

        self.create_listening(
            self.other_listener,
            self.track,
            seconds=40,
        )

        # Less than 5 seconds: ignored.
        self.create_listening(
            self.listener,
            self.track,
            seconds=3,
        )

        response = self.client.get(self.stats_url())
        summary = response.context["summary_30"]

        self.assertEqual(summary["plays"], 3)
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["listeners"], 2)
        self.assertEqual(summary["seconds"], 110)

    def test_7_and_30_day_windows(self):
        self.create_listening(
            self.listener,
            self.track,
            days_ago=0,
        )

        self.create_listening(
            self.listener,
            self.track,
            days_ago=10,
        )

        self.create_listening(
            self.listener,
            self.track,
            days_ago=40,
        )

        response = self.client.get(self.stats_url())

        self.assertEqual(
            response.context["summary_7"]["plays"],
            1,
        )

        self.assertEqual(
            response.context["summary_30"]["plays"],
            2,
        )

    def test_other_artist_listens_are_excluded(self):
        self.create_listening(
            self.listener,
            self.track,
        )

        self.create_listening(
            self.other_listener,
            self.other_track,
        )

        response = self.client.get(self.stats_url())

        self.assertEqual(
            response.context["summary_30"]["plays"],
            1,
        )

        self.assertEqual(
            response.context["top_tracks"][0]["track_id"],
            self.track.pk,
        )

    def test_followers_count(self):
        ArtistFollow.objects.create(
            user=self.listener,
            artist=self.artist,
        )

        ArtistFollow.objects.create(
            user=self.other_listener,
            artist=self.artist,
        )

        response = self.client.get(self.stats_url())

        self.assertEqual(
            response.context["followers_count"],
            2,
        )

    def test_empty_statistics(self):
        response = self.client.get(self.stats_url())

        self.assertEqual(
            response.context["summary_30"]["plays"],
            0,
        )

        self.assertEqual(
            response.context["summary_30"]["seconds"],
            0,
        )

        self.assertEqual(
            len(response.context["daily"]),
            7,
        )

        self.assertEqual(
            response.context["top_tracks"],
            [],
        )
