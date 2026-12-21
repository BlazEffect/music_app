from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from ..models import (
    Album,
    Artist,
    ArtistMember,
    PublicationStatus,
    Track,
    TrackArtist,
)

from ..moderation.services import (
    return_to_draft,
    review_release,
    submit_release,
)

User = get_user_model()


class ModerationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="artist_owner",
            password="StrongPassword123!",
        )

        cls.stranger = User.objects.create_user(
            username="another_user",
            password="StrongPassword123!",
        )

        cls.moderator = User.objects.create_superuser(
            username="moderator",
            email="moderator@example.com",
            password="StrongPassword123!",
        )

        cls.artist = Artist.objects.create(
            name="New Artist",
            slug="new-artist",
        )

        ArtistMember.objects.create(
            artist=cls.artist,
            user=cls.owner,
            role=ArtistMember.Role.OWNER,
        )

        cls.album = Album.objects.create(
            title="New Release",
            slug="new-release",
            artist=cls.artist,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.DRAFT,
        )

    def test_owner_can_submit_album(self):
        result = submit_release(self.album, self.owner)

        self.assertEqual(
            result.status,
            PublicationStatus.PENDING,
        )
        self.assertIsNotNone(result.submitted_at)

    def test_stranger_cannot_submit_album(self):
        with self.assertRaises(PermissionDenied):
            submit_release(self.album, self.stranger)

    def test_owner_cannot_approve_album(self):
        submit_release(self.album, self.owner)

        with self.assertRaises(PermissionDenied):
            review_release(
                self.album,
                self.owner,
                approve=True,
            )

    def test_moderator_can_approve_album(self):
        submit_release(self.album, self.owner)

        result = review_release(
            self.album,
            self.moderator,
            approve=True,
        )

        self.assertEqual(
            result.status,
            PublicationStatus.PUBLISHED,
        )
        self.assertEqual(
            result.reviewed_by,
            self.moderator,
        )

    def test_rejection_requires_reason(self):
        submit_release(self.album, self.owner)

        with self.assertRaises(ValidationError):
            review_release(
                self.album,
                self.moderator,
                approve=False,
            )

    def test_rejected_album_can_return_to_draft(self):
        submit_release(self.album, self.owner)

        review_release(
            self.album,
            self.moderator,
            approve=False,
            reason="Проверьте обложку релиза.",
        )

        result = return_to_draft(
            self.album,
            self.owner,
        )

        self.assertEqual(
            result.status,
            PublicationStatus.DRAFT,
        )
        self.assertEqual(
            result.moderation_note,
            "Проверьте обложку релиза.",
        )

    def test_cannot_approve_pending_track_in_pending_album(self):
        submit_release(self.album, self.owner)

        with TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                track = Track.objects.create(
                    title="New Track",
                    slug="new-track-moderation",
                    album=self.album,
                    audio_file=SimpleUploadedFile(
                        "sample.mp3",
                        b"demo audio data",
                        content_type="audio/mpeg",
                    ),
                    duration=180,
                    release_date=date(2026, 11, 18),
                    status=PublicationStatus.DRAFT,
                )

                TrackArtist.objects.create(
                    track=track,
                    artist=self.artist,
                    role=TrackArtist.Role.MAIN,
                    position=1,
                )

                submit_release(track, self.owner)

                with self.assertRaises(ValidationError):
                    review_release(
                        track,
                        self.moderator,
                        approve=True,
                    )

                review_release(
                    self.album,
                    self.moderator,
                    approve=True,
                )

                approved_track = review_release(
                    track,
                    self.moderator,
                    approve=True,
                )

                self.assertEqual(
                    approved_track.status,
                    PublicationStatus.PUBLISHED,
                )
