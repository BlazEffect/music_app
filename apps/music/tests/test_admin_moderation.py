
from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import (
    Album,
    Artist,
    PublicationStatus,
    Track,
    TrackArtist,
)


User = get_user_model()


class AdminModerationTests(TestCase):

    def setUp(self):
        self.media_dir = TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)

        media_override = override_settings(
            MEDIA_ROOT=self.media_dir.name
        )
        media_override.enable()
        self.addCleanup(media_override.disable)

        self.moderator = User.objects.create_user(
            username="review_moderator",
            password="TestPassword123!",
            is_staff=True,
        )

        self.listener = User.objects.create_user(
            username="review_listener",
            password="TestPassword123!",
        )

        for model in (Album, Track):
            content_type = ContentType.objects.get_for_model(
                model
            )
            permission = Permission.objects.get(
                content_type=content_type,
                codename=f"change_{model._meta.model_name}",
            )
            self.moderator.user_permissions.add(permission)

        self.artist = Artist.objects.create(
            name="Review Artist",
            slug="review-artist",
        )

        self.album = Album.objects.create(
            title="Review Album",
            slug="review-album",
            artist=self.artist,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PENDING,
        )

    def album_review_url(self):
        return reverse(
            "admin:music_album_review",
            args=[self.album.pk],
        )

    def test_moderator_can_open_review_page(self):
        self.client.force_login(self.moderator)

        response = self.client.get(
            self.album_review_url()
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Review Album")

    def test_listener_cannot_approve_album(self):
        self.client.force_login(self.listener)

        response = self.client.post(
            self.album_review_url(),
            {"decision": "approve"},
        )

        self.assertNotEqual(response.status_code, 200)

        self.album.refresh_from_db()
        self.assertEqual(
            self.album.status,
            PublicationStatus.PENDING,
        )

    def test_moderator_can_approve_album(self):
        self.client.force_login(self.moderator)

        response = self.client.post(
            self.album_review_url(),
            {"decision": "approve"},
        )

        self.assertEqual(response.status_code, 302)

        self.album.refresh_from_db()

        self.assertEqual(
            self.album.status,
            PublicationStatus.PUBLISHED,
        )
        self.assertEqual(
            self.album.reviewed_by,
            self.moderator,
        )

    def test_rejection_requires_reason(self):
        self.client.force_login(self.moderator)

        response = self.client.post(
            self.album_review_url(),
            {
                "decision": "reject",
                "reason": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Укажите причину отклонения",
        )

        self.album.refresh_from_db()
        self.assertEqual(
            self.album.status,
            PublicationStatus.PENDING,
        )

    def test_rejection_saves_moderation_note(self):
        self.client.force_login(self.moderator)

        response = self.client.post(
            self.album_review_url(),
            {
                "decision": "reject",
                "reason": "Необходимо заменить обложку.",
            },
        )

        self.assertEqual(response.status_code, 302)

        self.album.refresh_from_db()

        self.assertEqual(
            self.album.status,
            PublicationStatus.REJECTED,
        )
        self.assertEqual(
            self.album.moderation_note,
            "Необходимо заменить обложку.",
        )

    def test_moderator_can_edit_track_status_and_moderation_details(self):
        track = Track.objects.create(
            title="Editable Track",
            slug="editable-track",
            audio_file=SimpleUploadedFile("editable.mp3", b"test audio"),
            duration=180,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PUBLISHED,
        )
        self.client.force_login(self.moderator)

        response = self.client.post(
            reverse("admin:music_track_change", args=[track.pk]),
            {
                "title": track.title,
                "slug": track.slug,
                "duration": track.duration,
                "release_date": "2026-11-18",
                "status": PublicationStatus.REJECTED,
                "submitted_at_0": "2026-11-18",
                "submitted_at_1": "10:00:00",
                "reviewed_at_0": "2026-11-19",
                "reviewed_at_1": "11:00:00",
                "reviewed_by": self.moderator.pk,
                "moderation_note": "Необходимо заменить аудиофайл.",
                "uploaded_by": self.listener.pk,
                "_save": "1",
            },
        )

        self.assertRedirects(response, reverse("admin:music_track_changelist"))
        track.refresh_from_db()
        self.assertEqual(track.status, PublicationStatus.REJECTED)
        self.assertIsNotNone(track.submitted_at)
        self.assertIsNotNone(track.reviewed_at)
        self.assertEqual(track.reviewed_by, self.moderator)
        self.assertEqual(track.moderation_note, "Необходимо заменить аудиофайл.")
        self.assertEqual(track.uploaded_by, self.listener)

    def test_pending_track_must_use_review_form_to_reject_and_notify(self):
        track = Track.objects.create(
            title="Pending Track",
            slug="pending-track",
            audio_file=SimpleUploadedFile("pending.mp3", b"test audio"),
            duration=180,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PENDING,
            uploaded_by=self.listener,
        )
        TrackArtist.objects.create(
            track=track,
            artist=self.artist,
            role=TrackArtist.Role.MAIN,
        )
        self.client.force_login(self.moderator)
        change_url = reverse("admin:music_track_change", args=[track.pk])
        review_url = reverse("admin:music_track_review", args=[track.pk])

        response = self.client.get(change_url)
        self.assertContains(response, f'href="{review_url}"')

        response = self.client.post(
            change_url,
            {
                "title": "Updated Pending Track",
                "slug": track.slug,
                "duration": track.duration,
                "release_date": "2026-11-18",
                "status": PublicationStatus.REJECTED,
                "moderation_note": "Replace the audio file.",
                "uploaded_by": self.listener.pk,
                "_save": "1",
            },
        )
        self.assertRedirects(response, reverse("admin:music_track_changelist"))
        track.refresh_from_db()
        self.assertEqual(track.title, "Updated Pending Track")
        self.assertEqual(track.status, PublicationStatus.PENDING)
        self.assertEqual(track.moderation_note, "")
        self.assertFalse(self.listener.notifications.exists())

        response = self.client.post(
            review_url,
            {"decision": "reject", "reason": "Replace the audio file."},
        )
        self.assertRedirects(response, reverse("admin:music_track_changelist"))
        track.refresh_from_db()
        self.assertEqual(track.status, PublicationStatus.REJECTED)
        self.assertEqual(track.reviewed_by, self.moderator)
        notification = self.listener.notifications.get()
        self.assertEqual(notification.kind, "rejected")
        self.assertIn("Replace the audio file.", notification.message)


    def test_track_cannot_be_approved_before_album(self):
        track = Track.objects.create(
            title="Pending Song",
            slug="pending-review-song",
            album=self.album,
            audio_file=SimpleUploadedFile(
                "review.mp3",
                b"test audio",
                content_type="audio/mpeg",
            ),
            duration=180,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PENDING,
        )

        TrackArtist.objects.create(
            track=track,
            artist=self.artist,
            role=TrackArtist.Role.MAIN,
        )

        self.client.force_login(self.moderator)

        track_url = reverse(
            "admin:music_track_review",
            args=[track.pk],
        )

        response = self.client.post(
            track_url,
            {"decision": "approve"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Перед публикацией трека",
        )

        track.refresh_from_db()
        self.assertEqual(
            track.status,
            PublicationStatus.PENDING,
        )

        self.client.post(
            self.album_review_url(),
            {"decision": "approve"},
        )

        response = self.client.post(
            track_url,
            {"decision": "approve"},
        )

        self.assertEqual(response.status_code, 302)

        track.refresh_from_db()
        self.assertEqual(
            track.status,
            PublicationStatus.PUBLISHED,
        )

        catalog_response = self.client.get(
            reverse("music:catalog")
        )

        self.assertContains(
            catalog_response,
            "Pending Song",
        )
