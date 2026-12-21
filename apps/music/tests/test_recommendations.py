from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.player.models import ListeningSession
from apps.playlists.models import FavoriteTrack

from ..models import (
    Artist,
    ArtistFollow,
    Genre,
    PublicationStatus,
    Track,
    TrackArtist,
)
from ..recommendations.ranking import get_recommendations

User = get_user_model()


class RecommendationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="recommend_user",
            password="StrongPassword123!",
        )

        cls.other_user = User.objects.create_user(
            username="recommend_other",
            password="StrongPassword123!",
        )

        cls.artist_one = Artist.objects.create(
            name="Recommended Artist",
            slug="recommended-artist",
        )

        cls.artist_two = Artist.objects.create(
            name="Unrelated Artist",
            slug="recommend-unrelated-artist",
        )

        cls.genre = Genre.objects.create(
            name="Electronic",
            slug="electronic-recommend",
        )

        cls.liked_track = cls.create_track(
            "Liked Track",
            "liked-recommend-track",
            cls.artist_one,
        )

        cls.recommended_track = cls.create_track(
            "Recommended Track",
            "recommended-track",
            cls.artist_one,
        )

        cls.other_track = cls.create_track(
            "Other Track",
            "other-recommend-track",
            cls.artist_two,
        )

        cls.draft_track = cls.create_track(
            "Draft Track",
            "draft-recommend-track",
            cls.artist_one,
            status=PublicationStatus.DRAFT,
        )

        cls.liked_track.genres.add(cls.genre)
        cls.recommended_track.genres.add(cls.genre)

    @classmethod
    def create_track(
            cls,
            title,
            slug,
            artist,
            status=PublicationStatus.PUBLISHED,
    ):
        track = Track.objects.create(
            title=title,
            slug=slug,
            audio_file=f"tracks/{slug}.mp3",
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

    def test_guest_cannot_open_recommendations(self):
        response = self.client.get(
            reverse("music:recommendations")
        )

        self.assertEqual(response.status_code, 302)

    def test_page_opens_for_authenticated_user(self):
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("music:recommendations")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Рекомендации для вас",
        )

    def test_followed_artist_is_prioritized(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist_one,
        )

        result = get_recommendations(
            self.user,
            limit=3,
        )

        self.assertTrue(result)

        self.assertEqual(
            result[0].artists.first(),
            self.artist_one,
        )

    def test_favorites_influence_recommendations(self):
        FavoriteTrack.objects.create(
            user=self.user,
            track=self.liked_track,
        )

        result = get_recommendations(
            self.user,
            limit=3,
        )

        ids = [track.pk for track in result]

        self.assertNotIn(
            self.liked_track.pk,
            ids,
        )

        self.assertEqual(
            result[0].pk,
            self.recommended_track.pk,
        )

    def test_recently_listened_track_is_excluded(self):
        ListeningSession.objects.create(
            user=self.user,
            track=self.liked_track,
            listened_seconds=30,
        )

        result = get_recommendations(
            self.user,
            limit=3,
        )

        ids = [track.pk for track in result]

        self.assertNotIn(
            self.liked_track.pk,
            ids,
        )

    def test_draft_track_is_never_recommended(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist_one,
        )

        result = get_recommendations(
            self.user,
            limit=20,
        )

        ids = [track.pk for track in result]

        self.assertNotIn(
            self.draft_track.pk,
            ids,
        )

    def test_recommendations_do_not_exceed_limit(self):
        result = get_recommendations(
            self.user,
            limit=2,
        )

        self.assertLessEqual(len(result), 2)

        ids = [track.pk for track in result]

        self.assertEqual(
            len(ids),
            len(set(ids)),
        )

    def test_user_preferences_are_isolated(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist_one,
        )

        other_result = get_recommendations(
            self.other_user,
        )

        self.assertTrue(other_result)

        self.assertEqual(
            other_result[0].recommendation_reason,
            "Новый релиз",
        )
