
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from ..models import (
    Album,
    Artist,
    Genre,
    PublicationStatus,
    Track,
    TrackArtist,
)


class CatalogViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.artist = Artist.objects.create(
            name="Demo Artist",
            slug="demo-artist",
        )

        cls.genre = Genre.objects.create(
            name="Electronic",
            slug="electronic",
        )

        cls.album = Album.objects.create(
            title="First Album",
            slug="first-album",
            artist=cls.artist,
            release_date=date(2026, 1, 1),
            status=PublicationStatus.PUBLISHED,
        )

        cls.published_track = Track.objects.create(
            title="Published Song",
            slug="published-song",
            album=cls.album,
            audio_file="tracks/published.mp3",
            duration=180,
            release_date=date(2026, 1, 2),
            status=PublicationStatus.PUBLISHED,
        )

        cls.draft_track = Track.objects.create(
            title="Secret Draft",
            slug="secret-draft",
            audio_file="tracks/draft.mp3",
            duration=120,
            release_date=date(2026, 1, 3),
            status=PublicationStatus.DRAFT,
        )

        TrackArtist.objects.create(
            track=cls.published_track,
            artist=cls.artist,
        )

        cls.published_track.genres.add(cls.genre)

    def test_catalog_shows_published_tracks_only(self):
        response = self.client.get(
            reverse("music:catalog")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Published Song")
        self.assertNotContains(response, "Secret Draft")

    def test_catalog_shows_favorite_button_only_to_authenticated_users(self):
        url = reverse("music:catalog")
        response = self.client.get(url)
        self.assertContains(response, "js-play-track")
        self.assertNotContains(response, "js-favorite-toggle")

        user = get_user_model().objects.create_user(username="listener")
        self.client.force_login(user)

        response = self.client.get(url)
        self.assertContains(response, "js-favorite-toggle")

    def test_search_by_title(self):
        response = self.client.get(
            reverse("music:catalog"),
            {"q": "Published"},
        )

        self.assertContains(response, "Published Song")

    def test_search_by_artist(self):
        response = self.client.get(
            reverse("music:catalog"),
            {"q": "Demo Artist"},
        )

        self.assertContains(response, "Published Song")

    def test_filter_by_genre(self):
        response = self.client.get(
            reverse("music:catalog"),
            {"genre": "electronic"},
        )

        self.assertContains(response, "Published Song")

    def test_draft_track_returns_404(self):
        response = self.client.get(
            reverse(
                "music:track_detail",
                kwargs={"pk": self.draft_track.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_artist_page(self):
        response = self.client.get(
            reverse(
                "music:artist_detail",
                kwargs={"slug": self.artist.slug},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Published Song")

    def test_album_page(self):
        response = self.client.get(
            reverse(
                "music:album_detail",
                kwargs={"pk": self.album.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Published Song")

    def test_draft_album_hides_published_track(self):
        self.album.status = PublicationStatus.DRAFT
        self.album.save()

        response = self.client.get(
            reverse("music:catalog")
        )

        self.assertNotContains(response, "Published Song")

        detail_response = self.client.get(
            reverse(
                "music:track_detail",
                kwargs={"pk": self.published_track.pk},
            )
        )

        self.assertEqual(detail_response.status_code, 404)
