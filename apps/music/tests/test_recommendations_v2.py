
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.player.models import ListeningSession

from ..models import (
    Artist,
    ArtistFollow,
    PublicationStatus,
    RecommendationDismissal,
    Track,
    TrackArtist,
)
from ..recommendations.ranking import (
    build_preferences,
    get_recommendations,
)


User = get_user_model()


class RecommendationV2Tests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="recommend_v2_user",
            password="TestPassword123!",
        )

        cls.other_user = User.objects.create_user(
            username="recommend_v2_other",
            password="TestPassword123!",
        )

        cls.artist_a = Artist.objects.create(
            name="Artist A V2",
            slug="artist-a-v2",
        )

        cls.artist_b = Artist.objects.create(
            name="Artist B V2",
            slug="artist-b-v2",
        )

        cls.a_tracks = [
            cls.make_track(
                index,
                cls.artist_a,
            )
            for index in range(4)
        ]

        cls.b_track = cls.make_track(
            5,
            cls.artist_b,
        )

        cls.draft = cls.make_track(
            6,
            cls.artist_a,
            status=PublicationStatus.DRAFT,
        )

    @classmethod
    def make_track(
        cls,
        index,
        artist,
        status=PublicationStatus.PUBLISHED,
    ):
        track = Track.objects.create(
            title=f"Recommendation V2 Track {index}",
            slug=f"recommendation-v2-track-{index}",
            audio_file=f"tracks/rec-v2-{index}.mp3",
            duration=180,
            release_date=date(2026, 11, 18),
            status=status,
        )

        TrackArtist.objects.create(
            track=track,
            artist=artist,
            role=TrackArtist.Role.MAIN,
            position=1,
        )

        return track

    def setUp(self):
        self.client.force_login(self.user)

    def test_dismissed_track_disappears(self):
        track = self.a_tracks[0]

        response = self.client.post(
            reverse(
                "music:dismiss_recommendation",
                args=[track.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

        ids = [
            item.pk
            for item in get_recommendations(self.user)
        ]

        self.assertNotIn(track.pk, ids)

    def test_repeated_dismissal_is_idempotent(self):
        track = self.a_tracks[0]

        url = reverse(
            "music:dismiss_recommendation",
            args=[track.pk],
        )

        self.client.post(url)
        self.client.post(url)

        self.assertEqual(
            RecommendationDismissal.objects.filter(
                user=self.user,
                track=track,
            ).count(),
            1,
        )

    def test_restore_allows_track_again(self):
        track = self.a_tracks[0]

        self.client.post(
            reverse(
                "music:dismiss_recommendation",
                args=[track.pk],
            )
        )

        response = self.client.post(
            reverse(
                "music:restore_recommendation",
                args=[track.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

        ids = [
            item.pk
            for item in get_recommendations(self.user)
        ]

        self.assertIn(track.pk, ids)

    def test_user_preferences_are_isolated(self):
        track = self.a_tracks[0]

        RecommendationDismissal.objects.create(
            user=self.user,
            track=track,
        )

        own_ids = [
            item.pk
            for item in get_recommendations(self.user)
        ]

        other_ids = [
            item.pk
            for item in get_recommendations(self.other_user)
        ]

        self.assertNotIn(track.pk, own_ids)
        self.assertIn(track.pk, other_ids)

    def test_old_listening_has_less_weight(self):
        old_session = ListeningSession.objects.create(
            user=self.user,
            track=self.b_track,
            listened_seconds=30,
        )

        ListeningSession.objects.filter(
            pk=old_session.pk,
        ).update(
            started_at=timezone.now()
            - timedelta(days=40)
        )

        ListeningSession.objects.create(
            user=self.user,
            track=self.a_tracks[0],
            listened_seconds=30,
        )

        preferences = build_preferences(self.user)

        self.assertGreater(
            preferences["artist_weights"][self.artist_a.pk],
            preferences["artist_weights"][self.artist_b.pk],
        )

    def test_repeated_listens_increase_weight(self):
        ListeningSession.objects.create(
            user=self.user,
            track=self.a_tracks[0],
            listened_seconds=30,
        )

        first = build_preferences(self.user)

        ListeningSession.objects.create(
            user=self.user,
            track=self.a_tracks[0],
            listened_seconds=30,
        )

        second = build_preferences(self.user)

        self.assertGreater(
            second["artist_weights"][self.artist_a.pk],
            first["artist_weights"][self.artist_a.pk],
        )

    def test_recommendations_have_artist_diversity(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist_a,
        )

        result = get_recommendations(
            self.user,
            limit=4,
        )

        first_three_artist_ids = [
            track.artists.first().pk
            for track in result[:3]
        ]

        self.assertIn(
            self.artist_b.pk,
            first_three_artist_ids,
        )

    def test_draft_is_never_recommended(self):
        ids = [
            track.pk
            for track in get_recommendations(self.user)
        ]

        self.assertNotIn(self.draft.pk, ids)

    def test_guest_cannot_dismiss(self):
        self.client.logout()

        response = self.client.post(
            reverse(
                "music:dismiss_recommendation",
                args=[self.a_tracks[0].pk],
            )
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            RecommendationDismissal.objects.count(),
            0,
        )

    def test_get_cannot_dismiss(self):
        response = self.client.get(
            reverse(
                "music:dismiss_recommendation",
                args=[self.a_tracks[0].pk],
            )
        )

        self.assertEqual(response.status_code, 405)

    def test_csrf_protection(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(
            reverse(
                "music:dismiss_recommendation",
                args=[self.a_tracks[0].pk],
            )
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            RecommendationDismissal.objects.count(),
            0,
        )

    def test_hidden_page_is_private(self):
        RecommendationDismissal.objects.create(
            user=self.user,
            track=self.a_tracks[0],
        )

        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse("music:dismissed_recommendations")
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response,
            self.a_tracks[0].title,
        )
