from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.music.models import (
    Artist,
    ArtistMember,
    PublicationStatus,
    Track,
    TrackArtist,
)

from .models import ListeningSession

User = get_user_model()


class ListeningTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="history_user",
            password="TestPassword123!strong",
        )

        cls.other_user = User.objects.create_user(
            username="history_other",
            password="TestPassword123!strong",
        )

        cls.artist = Artist.objects.create(
            name="History Artist",
            slug="history-artist",
        )

        cls.track = Track.objects.create(
            title="History Track",
            slug="history-track",
            audio_file="tracks/history.mp3",
            duration=20,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PUBLISHED,
        )

        cls.draft_track = Track.objects.create(
            title="Private History Track",
            slug="private-history-track",
            audio_file="tracks/private-history.mp3",
            duration=20,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.DRAFT,
        )

        TrackArtist.objects.create(
            track=cls.track,
            artist=cls.artist,
        )

    def setUp(self):
        self.client.force_login(self.user)

    def start_session(self):
        response = self.client.post(
            reverse("player:start"),
            {"track_id": self.track.pk},
        )

        self.assertEqual(response.status_code, 201)

        return response.json()["session_id"]

    def test_start_listening(self):
        session_id = self.start_session()

        self.assertTrue(
            ListeningSession.objects.filter(
                pk=session_id,
                user=self.user,
                track=self.track,
            ).exists()
        )

    def test_cannot_start_draft_track(self):
        response = self.client.post(
            reverse("player:start"),
            {"track_id": self.draft_track.pk},
        )

        self.assertEqual(response.status_code, 404)

    def test_guest_cannot_start_session(self):
        self.client.logout()

        response = self.client.post(
            reverse("player:start"),
            {"track_id": self.track.pk},
        )

        self.assertEqual(response.status_code, 302)

    def test_other_user_cannot_update_session(self):
        session_id = self.start_session()

        self.client.force_login(self.other_user)

        response = self.client.post(
            reverse(
                "player:report",
                args=[session_id],
            ),
            {
                "listened_seconds": "10",
                "position": "10",
            },
        )

        self.assertEqual(response.status_code, 404)

    def test_server_limits_reported_seconds(self):
        session_id = self.start_session()
        session = ListeningSession.objects.get(pk=session_id)

        report_time = (
                session.last_reported_at
                + timedelta(seconds=3)
        )

        with patch(
                "apps.player.views.timezone.now",
                return_value=report_time,
        ):
            self.client.post(
                reverse(
                    "player:report",
                    args=[session_id],
                ),
                {
                    "listened_seconds": "1000",
                    "position": "20",
                },
            )

        session.refresh_from_db()

        self.assertLessEqual(
            session.listened_seconds,
            5,
        )

    def test_completed_listening(self):
        session_id = self.start_session()
        session = ListeningSession.objects.get(pk=session_id)

        report_time = (
                session.last_reported_at
                + timedelta(seconds=12)
        )

        with patch(
                "apps.player.views.timezone.now",
                return_value=report_time,
        ):
            response = self.client.post(
                reverse(
                    "player:report",
                    args=[session_id],
                ),
                {
                    "listened_seconds": "11",
                    "position": "20",
                    "ended": "1",
                },
            )

        self.assertTrue(response.json()["completed"])

        session.refresh_from_db()
        self.assertIsNotNone(session.completed_at)

    def test_unknown_duration_records_listening_for_artist_statistics(self):
        Track.objects.filter(pk=self.track.pk).update(duration=0)
        session_id = self.start_session()
        session = ListeningSession.objects.get(pk=session_id)
        report_url = reverse("player:report", args=[session_id])

        response = self.client.post(
            report_url, {"listened_seconds": "0", "position": "0", "ended": "1"}
        )
        self.assertFalse(response.json()["completed"])
        session.refresh_from_db()

        with patch(
            "apps.player.views.timezone.now",
            return_value=session.last_reported_at + timedelta(seconds=8),
        ):
            response = self.client.post(
                report_url,
                {"listened_seconds": "1000", "position": "8", "ended": "1"},
            )

        self.assertEqual(response.json()["listened_seconds"], 10)
        self.assertTrue(response.json()["completed"])
        session.refresh_from_db()
        self.assertEqual(session.last_position, 8)

        artist = self.track.artists.get()
        ArtistMember.objects.create(artist=artist, user=self.other_user)
        self.client.force_login(self.other_user)
        statistics = self.client.get(
            reverse("studio:artist_statistics", args=[artist.pk])
        )
        self.assertEqual(statistics.context["summary_7"]["plays"], 1)

    def test_history_shows_listened_tracks(self):
        ListeningSession.objects.create(
            user=self.user,
            track=self.track,
            listened_seconds=12,
        )

        response = self.client.get(
            reverse("player:history")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "History Track")

    def test_history_is_private(self):
        ListeningSession.objects.create(
            user=self.user,
            track=self.track,
            listened_seconds=12,
        )

        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse("player:history")
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "History Track")
