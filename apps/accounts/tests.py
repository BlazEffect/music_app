from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Profile


User = get_user_model()


class AccountTests(TestCase):

    def test_registration(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "listener",
                "email": "listener@example.com",
                "password1": "ExamplePass123!strong",
                "password2": "ExamplePass123!strong",
            },
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(username="listener")

        self.assertTrue(
            user.check_password("ExamplePass123!strong")
        )

        self.assertTrue(
            Profile.objects.filter(user=user).exists()
        )

    def test_duplicate_email(self):
        User.objects.create_user(
            username="first_user",
            email="test@example.com",
            password="ExamplePass123!strong",
        )

        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "second_user",
                "email": "TEST@example.com",
                "password1": "ExamplePass123!strong",
                "password2": "ExamplePass123!strong",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            User.objects.filter(
                username="second_user"
            ).exists()
        )

    def test_login_required_for_edit(self):
        response = self.client.get(
            reverse("accounts:profile_edit")
        )

        self.assertEqual(response.status_code, 302)

    def test_profile_page(self):
        user = User.objects.create_user(
            username="music_fan",
            password="ExamplePass123!strong",
        )

        response = self.client.get(
            reverse(
                "user_profile",
                kwargs={"username": user.username},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "music_fan")

    def test_logout(self):
        user = User.objects.create_user(
            username="listener",
            password="ExamplePass123!strong",
        )

        self.client.force_login(user)

        response = self.client.post(
            reverse("accounts:logout")
        )

        self.assertEqual(response.status_code, 302)

        self.assertNotIn(
            "_auth_user_id",
            self.client.session,
        )