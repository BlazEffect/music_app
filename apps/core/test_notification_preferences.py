from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.music.models import (
    Album,
    Artist,
    ArtistFollow,
    PublicationStatus,
)

from .models import Notification, NotificationPreference
from .notification_service import (
    notify_followers,
    notify_release_owner,
)

User = get_user_model()


class NotificationPreferenceTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="preference_owner",
            password="TestPassword123!",
        )

        cls.listener = User.objects.create_user(
            username="preference_listener",
            password="TestPassword123!",
        )

        cls.other = User.objects.create_user(
            username="preference_other",
            password="TestPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="Preference Artist",
            slug="preference-artist",
        )

        ArtistFollow.objects.create(
            user=cls.listener,
            artist=cls.artist,
        )

    def setUp(self):
        self.client.force_login(self.listener)

    def make_album(self, slug):
        return Album.objects.create(
            title=f"Album {slug}",
            slug=slug,
            artist=self.artist,
            release_type="album",
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PUBLISHED,
            created_by=self.owner,
        )

    def make_notification(self, user, key):
        return Notification.objects.create(
            recipient=user,
            kind=Notification.Kind.NEW_ALBUM,
            title="Тестовое уведомление",
            message="Тест",
            url="/notifications/",
            event_key=key,
        )

    def test_settings_page_creates_default_preference(self):
        response = self.client.get(
            reverse("notifications:settings")
        )

        self.assertEqual(response.status_code, 200)

        preference = NotificationPreference.objects.get(
            user=self.listener,
        )

        self.assertTrue(preference.new_releases_enabled)

    def test_user_can_disable_release_notifications(self):
        response = self.client.post(
            reverse("notifications:settings"),
            {},
        )

        self.assertEqual(response.status_code, 302)

        preference = NotificationPreference.objects.get(
            user=self.listener,
        )

        self.assertFalse(preference.new_releases_enabled)

    def test_user_can_enable_release_notifications(self):
        NotificationPreference.objects.create(
            user=self.listener,
            new_releases_enabled=False,
        )

        self.client.post(
            reverse("notifications:settings"),
            {"new_releases_enabled": "on"},
        )

        preference = NotificationPreference.objects.get(
            user=self.listener,
        )

        self.assertTrue(preference.new_releases_enabled)

    def test_disabled_listener_receives_no_new_releases(self):
        NotificationPreference.objects.create(
            user=self.listener,
            new_releases_enabled=False,
        )

        album = self.make_album("preference-muted")
        notify_followers(album)

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.listener,
            ).exists()
        )

    def test_default_listener_receives_new_releases(self):
        album = self.make_album("preference-default")
        notify_followers(album)

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.listener,
                kind=Notification.Kind.NEW_ALBUM,
            ).exists()
        )

    def test_reenabled_listener_receives_future_release(self):
        preference = NotificationPreference.objects.create(
            user=self.listener,
            new_releases_enabled=False,
        )

        first_album = self.make_album("preference-first")
        notify_followers(first_album)

        preference.new_releases_enabled = True
        preference.save(update_fields=["new_releases_enabled"])

        second_album = self.make_album("preference-second")
        notify_followers(second_album)

        notices = Notification.objects.filter(
            recipient=self.listener,
            kind=Notification.Kind.NEW_ALBUM,
        )

        self.assertEqual(notices.count(), 1)

        notification = notices.get()

        self.assertEqual(
            notification.event_key,
            f"album:{second_album.pk}:published",
        )

        self.assertIn(
            second_album.title,
            notification.message,
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.listener,
                event_key=f"album:{first_album.pk}:published",
            ).exists()
        )

    def test_moderation_notices_remain_enabled(self):
        NotificationPreference.objects.create(
            user=self.owner,
            new_releases_enabled=False,
        )

        album = self.make_album("preference-reviewed")
        album.moderation_note = "Исправьте обложку."

        notify_release_owner(album, approved=False)

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.owner,
                kind=Notification.Kind.REJECTED,
            ).exists()
        )

    def test_delete_one_notification(self):
        notice = self.make_notification(
            self.listener,
            "preference-delete-one",
        )

        response = self.client.post(
            reverse("notifications:delete", args=[notice.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Notification.objects.filter(pk=notice.pk).exists()
        )

    def test_cannot_delete_other_users_notification(self):
        notice = self.make_notification(
            self.other,
            "preference-other-notice",
        )

        response = self.client.post(
            reverse("notifications:delete", args=[notice.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Notification.objects.filter(pk=notice.pk).exists()
        )

    def test_delete_all_keeps_other_users_data(self):
        self.make_notification(
            self.listener,
            "preference-my-one",
        )
        self.make_notification(
            self.listener,
            "preference-my-two",
        )
        self.make_notification(
            self.other,
            "preference-their-one",
        )

        response = self.client.post(
            reverse("notifications:delete_all")
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.listener,
            ).count(),
            0,
        )

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.other,
            ).count(),
            1,
        )

    def test_delete_requires_post(self):
        notice = self.make_notification(
            self.listener,
            "preference-get-delete",
        )

        response = self.client.get(
            reverse("notifications:delete", args=[notice.pk])
        )

        self.assertEqual(response.status_code, 405)

    def test_csrf_protects_deletion(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.listener)

        notice = self.make_notification(
            self.listener,
            "preference-csrf",
        )

        response = client.post(
            reverse("notifications:delete", args=[notice.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            Notification.objects.filter(pk=notice.pk).exists()
        )

    def test_guest_cannot_manage_preferences(self):
        self.client.logout()

        response = self.client.get(
            reverse("notifications:settings")
        )

        self.assertEqual(response.status_code, 302)
