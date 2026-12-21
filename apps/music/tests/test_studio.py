from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import (
    Album,
    Artist,
    ArtistMember,
    PublicationStatus,
    Track,
    TrackArtist,
)

from ..moderation.services import review_release

User = get_user_model()


class ArtistStudioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="studio_owner",
            password="TestPassword123!strong",
        )

        cls.stranger = User.objects.create_user(
            username="studio_stranger",
            password="TestPassword123!strong",
        )
        cls.manager = User.objects.create_user(username="studio_manager")

        cls.artist = Artist.objects.create(
            name="Studio Artist",
            slug="studio-artist",
        )

        cls.other_artist = Artist.objects.create(
            name="Other Artist",
            slug="other-studio-artist",
        )

        ArtistMember.objects.create(
            user=cls.owner,
            artist=cls.artist,
            role=ArtistMember.Role.OWNER,
        )
        cls.manager_membership = ArtistMember.objects.create(
            user=cls.manager,
            artist=cls.artist,
            role=ArtistMember.Role.MANAGER,
        )

    def setUp(self):
        self.client.force_login(self.owner)

    def test_dashboard_shows_managed_artist(self):
        response = self.client.get(
            reverse("studio:dashboard")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Studio Artist")
        self.assertNotContains(response, "Other Artist")

    def test_stranger_cannot_manage_artist(self):
        self.client.force_login(self.stranger)

        response = self.client.get(
            reverse(
                "studio:artist_detail",
                args=[self.artist.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

    def test_manager_can_edit_profile_except_public_name(self):
        args = [self.artist.pk]
        edit_url = reverse("studio:artist_edit", args=args)
        update_url = reverse("studio:artist_update", args=args)
        self.artist.image = "artists/current.gif"
        self.artist.save(update_fields=["image"])

        self.client.force_login(self.manager)
        response = self.client.get(edit_url)
        self.assertNotContains(response, 'name="name"')
        self.assertEqual(
            self.client.post(update_url, {"name": "Renamed Artist"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                update_url, {"biography": "Edited by manager", "image-clear": "on"}
            ).status_code,
            200,
        )
        self.artist.refresh_from_db()
        self.assertEqual(self.artist.name, "Studio Artist")
        self.assertEqual(self.artist.biography, "Edited by manager")
        self.assertFalse(self.artist.image)

        self.client.force_login(self.owner)
        self.assertContains(self.client.get(edit_url), 'name="name"')
        self.assertEqual(
            self.client.post(update_url, {"name": "Renamed Artist"}).status_code,
            200,
        )
        self.artist.refresh_from_db()
        self.assertEqual(self.artist.name, "Renamed Artist")
        self.assertEqual(self.artist.slug, "studio-artist")

    def test_coowners_can_assign_and_revoke_manager_access(self):
        coowner = ArtistMember.objects.create(
            artist=self.artist, user=self.stranger, role=ArtistMember.Role.OWNER
        )
        new_manager = User.objects.create_user(username="new_studio_manager")
        args = [self.artist.pk]
        detail_url = reverse("studio:artist_detail", args=args)
        managers_url = reverse("studio:artist_managers", args=args)
        add_url = reverse("studio:artist_manager_add", args=args)

        self.assertContains(self.client.get(detail_url), managers_url)
        self.assertContains(self.client.get(managers_url), self.manager.username)
        for _ in range(2):
            self.assertEqual(
                self.client.post(
                    add_url, {"username": new_manager.username, "role": "owner"}
                ).status_code,
                200,
            )
        membership = self.artist.members.get(user=new_manager)
        self.assertEqual(membership.role, ArtistMember.Role.MANAGER)
        self.client.force_login(new_manager)
        self.assertEqual(self.client.get(detail_url).status_code, 200)

        self.client.force_login(coowner.user)
        remove_url = reverse(
            "studio:artist_manager_remove", args=[self.artist.pk, membership.pk]
        )
        self.assertEqual(self.client.get(remove_url).status_code, 405)
        self.assertEqual(self.client.post(remove_url).status_code, 200)
        self.client.force_login(new_manager)
        self.assertEqual(self.client.get(detail_url).status_code, 403)

    def test_staff_permissions_do_not_grant_artist_ownership_in_studio(self):
        admin = User.objects.create_superuser(username="studio_admin")
        self.client.force_login(admin)
        args = [self.artist.pk]
        self.assertEqual(
            self.client.get(reverse("studio:artist_detail", args=args)).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("studio:artist_managers", args=args)).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("studio:artist_update", args=args), {"name": "New Name"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("admin:music_artist_change", args=args)).status_code,
            200,
        )

    def test_manager_cannot_manage_access_and_owner_cannot_modify_coowner(self):
        coowner = ArtistMember.objects.create(
            artist=self.artist, user=self.stranger, role=ArtistMember.Role.OWNER
        )
        foreign_member = ArtistMember.objects.create(
            artist=self.other_artist, user=self.manager
        )
        args = [self.artist.pk]
        managers_url = reverse("studio:artist_managers", args=args)
        add_url = reverse("studio:artist_manager_add", args=args)
        remove_url = reverse(
            "studio:artist_manager_remove",
            args=[self.artist.pk, self.manager_membership.pk],
        )
        self.client.force_login(self.manager)
        self.assertNotContains(
            self.client.get(reverse("studio:artist_detail", args=args)), managers_url
        )
        self.assertEqual(self.client.get(managers_url).status_code, 403)
        self.assertEqual(
            self.client.post(add_url, {"username": "someone"}).status_code, 403
        )
        self.assertEqual(self.client.post(remove_url).status_code, 403)

        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.post(add_url, {"username": coowner.user.username}).status_code,
            400,
        )
        for member in (coowner, foreign_member):
            url = reverse(
                "studio:artist_manager_remove", args=[self.artist.pk, member.pk]
            )
            self.assertEqual(self.client.post(url).status_code, 404)
            member.refresh_from_db()
        self.assertEqual(coowner.role, ArtistMember.Role.OWNER)

    def test_owner_can_create_album(self):
        response = self.client.post(
            reverse(
                "studio:album_create",
                args=[self.artist.pk],
            ),
            {
                "title": "Studio Album",
                "slug": "studio-album",
                "release_type": "album",
                "release_date": "2026-11-18",
                "status": "published",
            },
        )

        self.assertEqual(response.status_code, 200)

        album = Album.objects.get(slug="studio-album")

        self.assertEqual(album.artist, self.artist)
        self.assertEqual(album.created_by, self.owner)
        self.assertEqual(
            album.status,
            PublicationStatus.DRAFT,
        )

    def test_stranger_cannot_create_album(self):
        self.client.force_login(self.stranger)

        response = self.client.post(
            reverse(
                "studio:album_create",
                args=[self.artist.pk],
            ),
            {
                "title": "Unauthorized Album",
                "slug": "unauthorized-album",
                "release_type": "album",
                "release_date": "2026-11-18",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            Album.objects.filter(
                slug="unauthorized-album"
            ).exists()
        )

    def test_track_cannot_use_foreign_artist_album(self):
        other_album = Album.objects.create(
            title="Other Album",
            slug="other-album",
            artist=self.other_artist,
            release_date=date(2026, 11, 18),
        )

        with TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                response = self.client.post(
                    reverse(
                        "studio:track_create",
                        args=[self.artist.pk],
                    ),
                    {
                        "title": "Wrong Album Track",
                        "slug": "wrong-album-track",
                        "album": other_album.pk,
                        "duration": 180,
                        "release_date": "2026-11-18",
                        "audio_file": SimpleUploadedFile(
                            "test.mp3",
                            b"test data",
                            content_type="audio/mpeg",
                        ),
                    },
                )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            Track.objects.filter(
                slug="wrong-album-track"
            ).exists()
        )

    def test_owner_can_upload_draft_track(self):
        with TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                response = self.client.post(
                    reverse(
                        "studio:track_create",
                        args=[self.artist.pk],
                    ),
                    {
                        "title": "Uploaded Track",
                        "slug": "uploaded-studio-track",
                        "duration": 180,
                        "release_date": "2026-11-18",
                        "status": "published",
                        "audio_file": SimpleUploadedFile(
                            "upload.mp3",
                            b"test audio",
                            content_type="audio/mpeg",
                        ),
                    },
                )

                self.assertEqual(response.status_code, 200)

                track = Track.objects.get(
                    slug="uploaded-studio-track"
                )

                self.assertEqual(
                    track.status,
                    PublicationStatus.DRAFT,
                )

                self.assertEqual(
                    track.uploaded_by,
                    self.owner,
                )

                self.assertTrue(
                    TrackArtist.objects.filter(
                        track=track,
                        artist=self.artist,
                        role=TrackArtist.Role.MAIN,
                    ).exists()
                )

    def test_pending_album_cannot_be_edited(self):
        album = Album.objects.create(
            title="Pending Album",
            slug="pending-studio-album",
            artist=self.artist,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PENDING,
        )

        response = self.client.post(
            reverse(
                "studio:album_update",
                args=[self.artist.pk, album.pk],
            ),
            {
                "title": "Changed Title",
                "slug": "pending-studio-album",
                "release_type": "album",
                "release_date": "2026-11-18",
            },
        )

        self.assertEqual(response.status_code, 403)

        album.refresh_from_db()
        self.assertEqual(album.title, "Pending Album")

    def test_owner_can_submit_album(self):
        album = Album.objects.create(
            title="Draft Album",
            slug="draft-studio-album",
            artist=self.artist,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.DRAFT,
        )

        response = self.client.post(
            reverse(
                "studio:album_submit",
                args=[self.artist.pk, album.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

        album.refresh_from_db()

        self.assertEqual(
            album.status,
            PublicationStatus.PENDING,
        )

    def test_published_track_edits_require_moderation_again(self):
        media_dir = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=media_dir))
        moderator = User.objects.create_superuser(username="track_reviewer")
        track = Track.objects.create(
            title="Published Track",
            slug="published-studio-track",
            audio_file=SimpleUploadedFile("published.mp3", b"test audio"),
            duration=180,
            release_date=date(2026, 11, 18),
            status=PublicationStatus.PUBLISHED,
            submitted_at=timezone.now(),
            reviewed_at=timezone.now(),
            reviewed_by=moderator,
        )
        TrackArtist.objects.create(track=track, artist=self.artist)
        args = [self.artist.pk, track.pk]
        edit_url = reverse("studio:track_edit", args=args)
        update_url = reverse("studio:track_update", args=args)
        submit_url = reverse("studio:track_submit", args=args)
        data = {
            "title": "Updated Track",
            "slug": track.slug,
            "duration": track.duration,
            "release_date": track.release_date.isoformat(),
            "status": "published",
        }

        dashboard = self.client.get(
            reverse("studio:artist_detail", args=[self.artist.pk])
        )
        self.assertContains(dashboard, edit_url)
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        unchanged = self.client.post(update_url, {**data, "title": track.title})
        self.assertEqual(unchanged.status_code, 200)
        track.refresh_from_db()
        self.assertEqual(track.status, PublicationStatus.PUBLISHED)
        self.assertEqual(
            self.client.post(update_url, {**data, "duration": 0}).status_code, 400
        )
        track.refresh_from_db()
        self.assertEqual(track.title, "Published Track")
        self.assertEqual(track.status, PublicationStatus.PUBLISHED)

        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(update_url, data).status_code, 403)
        self.client.force_login(self.manager)
        self.assertNotContains(
            self.client.get(reverse("studio:artist_detail", args=[self.artist.pk])),
            edit_url,
        )
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(self.client.post(update_url, data).status_code, 403)
        track.refresh_from_db()
        self.assertEqual(track.status, PublicationStatus.PUBLISHED)
        self.client.force_login(self.owner)

        self.assertEqual(self.client.post(update_url, data).status_code, 200)
        track.refresh_from_db()
        self.assertEqual(track.title, "Updated Track")
        self.assertEqual(track.status, PublicationStatus.DRAFT)
        self.assertEqual(track.audio_file.name, "tracks/published.mp3")
        self.assertIsNone(track.submitted_at)
        self.assertIsNone(track.reviewed_at)
        self.assertIsNone(track.reviewed_by_id)
        self.assertEqual(self.client.get(track.get_absolute_url()).status_code, 404)

        self.assertEqual(self.client.post(submit_url).status_code, 200)
        self.assertEqual(self.client.post(update_url, data).status_code, 403)
        review_release(track, moderator, approve=False, reason="Correct the title")
        track.refresh_from_db()
        self.assertEqual(track.status, PublicationStatus.REJECTED)
        self.assertEqual(track.moderation_note, "Correct the title")

        draft_url = reverse("studio:track_draft", args=args)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(draft_url).status_code, 200)
        self.assertEqual(
            self.client.post(update_url, {**data, "title": "Approved Title"}).status_code,
            200,
        )
        self.assertEqual(self.client.post(submit_url).status_code, 200)
        review_release(track, moderator, approve=True)

        response = self.client.get(track.get_absolute_url())
        self.assertContains(response, "Approved Title")
