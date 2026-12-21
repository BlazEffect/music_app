from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from ..models import Artist, ArtistFollow

User = get_user_model()


class ArtistFollowTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="follow_user",
            password="TestPassword123!strong",
        )

        cls.other_user = User.objects.create_user(
            username="follow_other",
            password="TestPassword123!strong",
        )

        cls.artist = Artist.objects.create(
            name="Follow Artist",
            slug="follow-artist",
        )

        cls.other_artist = Artist.objects.create(
            name="Second Follow Artist",
            slug="second-follow-artist",
        )

    def setUp(self):
        self.client.force_login(self.user)

    def follow_url(self):
        return reverse(
            "music:follow_artist",
            kwargs={"slug": self.artist.slug},
        )

    def unfollow_url(self):
        return reverse(
            "music:unfollow_artist",
            kwargs={"slug": self.artist.slug},
        )

    def test_user_can_follow_artist(self):
        response = self.client.post(self.follow_url())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["following"])

        self.assertTrue(
            ArtistFollow.objects.filter(
                user=self.user,
                artist=self.artist,
            ).exists()
        )

    def test_duplicate_follow_does_not_create_duplicates(self):
        self.client.post(self.follow_url())
        self.client.post(self.follow_url())

        count = ArtistFollow.objects.filter(
            user=self.user,
            artist=self.artist,
        ).count()

        self.assertEqual(count, 1)

    def test_user_can_unfollow_artist(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist,
        )

        response = self.client.post(self.unfollow_url())

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["following"])

        self.assertFalse(
            ArtistFollow.objects.filter(
                user=self.user,
                artist=self.artist,
            ).exists()
        )

    def test_repeated_unfollow_is_safe(self):
        first = self.client.post(self.unfollow_url())
        second = self.client.post(self.unfollow_url())

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertFalse(second.json()["following"])

    def test_guest_cannot_follow(self):
        self.client.logout()

        response = self.client.post(self.follow_url())

        self.assertEqual(response.status_code, 302)

        self.assertEqual(
            ArtistFollow.objects.count(),
            0,
        )

    def test_get_cannot_modify_subscription(self):
        response = self.client.get(self.follow_url())

        self.assertEqual(response.status_code, 405)

        self.assertFalse(
            ArtistFollow.objects.filter(
                user=self.user,
                artist=self.artist,
            ).exists()
        )

    def test_artist_page_shows_follow_status(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist,
        )

        response = self.client.get(
            self.artist.get_absolute_url()
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            response.context["is_following"]
        )
        self.assertContains(
            response,
            "Вы подписаны",
        )

    def test_user_sees_only_own_subscriptions(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist,
        )

        ArtistFollow.objects.create(
            user=self.other_user,
            artist=self.other_artist,
        )

        response = self.client.get(
            reverse("music:following")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Follow Artist")
        self.assertNotContains(
            response,
            "Second Follow Artist",
        )

    def test_another_user_does_not_see_my_follow_state(self):
        ArtistFollow.objects.create(
            user=self.user,
            artist=self.artist,
        )

        self.client.force_login(self.other_user)

        response = self.client.get(
            self.artist.get_absolute_url()
        )

        self.assertFalse(
            response.context["is_following"]
        )

    def test_csrf_protection(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(self.follow_url())

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            ArtistFollow.objects.filter(
                user=self.user,
                artist=self.artist,
            ).exists()
        )
