from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.music.models import (
    Album,
    Artist,
    ArtistFollow,
    PublicationStatus,
    Track,
    TrackArtist,
)
from apps.music.moderation.services import review_release

from .models import Notification
from .notification_service import notify_followers

User = get_user_model()


class NotificationTests(TestCase):
    def setUp(self):
        self.media_dir = TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)

        media_override = override_settings(
            MEDIA_ROOT=self.media_dir.name
        )
        media_override.enable()
        self.addCleanup(media_override.disable)

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="notice_artist_owner",
            password="TestPassword123!",
        )

        cls.follower = User.objects.create_user(
            username="notice_follower",
            password="TestPassword123!",
        )

        cls.stranger = User.objects.create_user(
            username="notice_stranger",
            password="TestPassword123!",
        )

        cls.moderator = User.objects.create_superuser(
            username="notice_moderator",
            email="moderator@example.com",
            password="TestPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="Notification Artist",
            slug="notification-artist",
        )

        ArtistFollow.objects.create(
            user=cls.follower,
            artist=cls.artist,
        )

    def make_album(self, title="Notification Album"):
        return Album.objects.create(
            title=title,
            slug=f"notification-album-{Album.objects.count() + 1}",
            artist=self.artist,
            release_type="album",
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PENDING,
            created_by=self.owner,
        )

    def make_track(self):
        track = Track.objects.create(
            title="New Notification Track",
            slug="new-notification-track",
            audio_file=SimpleUploadedFile(
                "notification.mp3",
                b"test audio content",
                content_type="audio/mpeg",
            ),
            duration=180,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PENDING,
            uploaded_by=self.owner,
        )

        TrackArtist.objects.create(
            track=track,
            artist=self.artist,
            role=TrackArtist.Role.MAIN,
            position=1,
        )

        return track

    def test_album_approval_notifies_owner_and_follower(self):
        album = self.make_album()

        review_release(
            album,
            self.moderator,
            approve=True,
        )

        owner_notice = Notification.objects.get(
            recipient=self.owner,
            kind=Notification.Kind.APPROVED,
        )

        follower_notice = Notification.objects.get(
            recipient=self.follower,
            kind=Notification.Kind.NEW_ALBUM,
        )

        self.assertIn(album.title, owner_notice.message)
        self.assertIn(album.title, follower_notice.message)

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.stranger,
            ).exists()
        )

    def test_rejection_notifies_only_owner(self):
        album = self.make_album()

        review_release(
            album,
            self.moderator,
            approve=False,
            reason="Замените обложку релиза.",
        )

        notice = Notification.objects.get(
            recipient=self.owner,
            kind=Notification.Kind.REJECTED,
        )

        self.assertIn(
            "Замените обложку",
            notice.message,
        )

        self.assertFalse(
            Notification.objects.filter(
                recipient=self.follower,
            ).exists()
        )

    def test_standalone_track_notifies_follower(self):
        track = self.make_track()

        review_release(
            track,
            self.moderator,
            approve=True,
        )

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.follower,
                kind=Notification.Kind.NEW_TRACK,
            ).exists()
        )

    def test_duplicate_delivery_is_prevented(self):
        album = self.make_album()

        album.status = PublicationStatus.PUBLISHED
        album.save(update_fields=["status"])

        notify_followers(album)
        notify_followers(album)

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.follower,
                kind=Notification.Kind.NEW_ALBUM,
            ).count(),
            1,
        )

    def test_unread_count(self):
        album = self.make_album()

        review_release(
            album,
            self.moderator,
            approve=True,
        )

        self.client.force_login(self.follower)

        response = self.client.get(
            reverse("notifications:unread_count")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["unread_count"],
            1,
        )

    def test_user_cannot_read_foreign_notice(self):
        album = self.make_album()

        review_release(
            album,
            self.moderator,
            approve=True,
        )

        notice = Notification.objects.get(
            recipient=self.follower,
        )

        self.client.force_login(self.stranger)

        response = self.client.post(
            reverse(
                "notifications:mark_read",
                args=[notice.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

        notice.refresh_from_db()
        self.assertIsNone(notice.read_at)

    def test_mark_read(self):
        album = self.make_album()

        review_release(
            album,
            self.moderator,
            approve=True,
        )

        notice = Notification.objects.get(
            recipient=self.follower,
        )

        self.client.force_login(self.follower)

        response = self.client.post(
            reverse(
                "notifications:mark_read",
                args=[notice.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

        notice.refresh_from_db()
        self.assertIsNotNone(notice.read_at)

    def test_mark_all_read_only_current_user(self):
        album = self.make_album()

        review_release(
            album,
            self.moderator,
            approve=True,
        )

        self.client.force_login(self.follower)

        response = self.client.post(
            reverse("notifications:mark_all_read")
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            Notification.objects.filter(
                recipient=self.follower,
                read_at__isnull=True,
            ).count(),
            0,
        )

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.owner,
                read_at__isnull=True,
            ).exists()
        )

    def test_csrf_protection(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.follower)

        response = client.post(
            reverse("notifications:mark_all_read")
        )

        self.assertEqual(response.status_code, 403)
