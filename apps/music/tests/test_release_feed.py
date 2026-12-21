from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ..models import (
    Album,
    Artist,
    ArtistFollow,
    PublicationStatus,
    Track,
    TrackArtist,
)
from ..following.feed import get_release_feed

User = get_user_model()


class ReleaseFeedTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()

        cls.user = User.objects.create_user(
            username="feed_user",
            password="StrongPassword123!",
        )

        cls.other_user = User.objects.create_user(
            username="feed_other",
            password="StrongPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="Followed Feed Artist",
            slug="followed-feed-artist",
        )

        cls.other_artist = Artist.objects.create(
            name="Other Feed Artist",
            slug="other-feed-artist",
        )

        cls.album = Album.objects.create(
            title="Fresh Feed Album",
            slug="fresh-feed-album",
            artist=cls.artist,
            release_type="album",
            release_date=cls.today,
            status=PublicationStatus.PUBLISHED,
        )

        cls.single = cls.create_track(
            title="Fresh Feed Single",
            slug="fresh-feed-single",
            artist=cls.artist,
            release_date=cls.today - timedelta(days=1),
        )

        cls.old_track = cls.create_track(
            title="Old Feed Single",
            slug="old-feed-single",
            artist=cls.artist,
            release_date=cls.today - timedelta(days=40),
        )

        cls.future_track = cls.create_track(
            title="Future Feed Single",
            slug="future-feed-single",
            artist=cls.artist,
            release_date=cls.today + timedelta(days=1),
        )

        cls.draft_track = cls.create_track(
            title="Draft Feed Single",
            slug="draft-feed-single",
            artist=cls.artist,
            release_date=cls.today,
            status=PublicationStatus.DRAFT,
        )

        cls.other_track = cls.create_track(
            title="Unfollowed Single",
            slug="unfollowed-single",
            artist=cls.other_artist,
            release_date=cls.today,
        )

    @classmethod
    def create_track(
            cls,
            title,
            slug,
            artist,
            release_date,
            status=PublicationStatus.PUBLISHED,
    ):
        track = Track.objects.create(
            title=title,
            slug=slug,
            audio_file=f"tracks/{slug}.mp3",
            duration=180,
            release_date=release_date,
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

    def subscribe(self):
        ArtistFollow.objects.get_or_create(
            user=self.user,
            artist=self.artist,
        )

    def test_guest_must_login(self):
        self.client.logout()

        response = self.client.get(
            reverse("music:new_releases")
        )

        self.assertEqual(response.status_code, 302)

    def test_empty_feed_without_subscriptions(self):
        result = get_release_feed(self.user)

        self.assertEqual(result, [])

    def test_followed_album_appears(self):
        self.subscribe()

        result = get_release_feed(self.user)

        album_ids = [
            item.pk
            for item in result
            if item.kind == "album"
        ]

        self.assertIn(self.album.pk, album_ids)

    def test_followed_standalone_track_appears(self):
        self.subscribe()

        result = get_release_feed(self.user)

        track_ids = [
            item.pk
            for item in result
            if item.kind == "track"
        ]

        self.assertIn(self.single.pk, track_ids)

    def test_old_future_and_draft_are_excluded(self):
        self.subscribe()

        track_ids = [
            item.pk
            for item in get_release_feed(self.user)
            if item.kind == "track"
        ]

        self.assertNotIn(self.old_track.pk, track_ids)
        self.assertNotIn(self.future_track.pk, track_ids)
        self.assertNotIn(self.draft_track.pk, track_ids)

    def test_unfollowed_artist_is_excluded(self):
        self.subscribe()

        track_ids = [
            item.pk
            for item in get_release_feed(self.user)
            if item.kind == "track"
        ]

        self.assertNotIn(self.other_track.pk, track_ids)

    def test_feed_is_sorted_by_release_date(self):
        self.subscribe()

        result = get_release_feed(self.user)

        dates = [
            item.release_date
            for item in result
        ]

        self.assertEqual(
            dates,
            sorted(dates, reverse=True),
        )

    def test_feed_is_private_to_user(self):
        self.subscribe()

        result = get_release_feed(self.other_user)

        self.assertEqual(result, [])

    def test_page_renders_releases(self):
        self.subscribe()

        response = self.client.get(
            reverse("music:new_releases")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Fresh Feed Album",
        )
        self.assertContains(
            response,
            "Fresh Feed Single",
        )
        self.assertNotContains(
            response,
            "Draft Feed Single",
        )

    def test_album_track_not_duplicated_as_single(self):
        self.subscribe()

        album_track = self.create_track(
            title="Track Inside Album",
            slug="track-inside-feed-album",
            artist=self.artist,
            release_date=self.today,
        )

        album_track.album = self.album
        album_track.save(update_fields=["album"])

        result = get_release_feed(self.user)

        standalone_ids = [
            item.pk
            for item in result
            if item.kind == "track"
        ]

        self.assertNotIn(
            album_track.pk,
            standalone_ids,
        )
