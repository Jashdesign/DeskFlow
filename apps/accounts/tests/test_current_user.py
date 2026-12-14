from datetime import timedelta

from rest_framework import serializers
from rest_framework_simplejwt.tokens import AccessToken

from .helpers import ME_URL, PASSWORD, AuthAPITestCase, User

PROFILE_FIELDS = {"id", "email", "first_name", "last_name", "is_active", "date_joined"}


class CurrentUserTests(AuthAPITestCase):
    def setUp(self):
        super().setUp()
        self.tokens = self.get_tokens()

    def test_authenticated_user_gets_their_own_profile(self):
        self.use_access_token(self.tokens["access"])

        response = self.client.get(ME_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "id": self.user.pk,
                "email": "test@deskflow.com",
                "first_name": "Test",
                "last_name": "User",
                "is_active": True,
                "date_joined": serializers.DateTimeField().to_representation(self.user.date_joined),
            },
        )

    def test_unauthenticated_request_gets_401(self):
        response = self.client.get(ME_URL)

        self.assertEqual(response.status_code, 401)
        self.assertTrue(response["WWW-Authenticate"].startswith("Bearer"))

    def test_invalid_access_token_gets_401(self):
        self.use_access_token("not-a-jwt")
        self.assertEqual(self.client.get(ME_URL).status_code, 401)

    def test_expired_access_token_gets_401(self):
        token = AccessToken.for_user(self.user)
        token.set_exp(lifetime=-timedelta(seconds=1))
        self.use_access_token(str(token))

        self.assertEqual(self.client.get(ME_URL).status_code, 401)

    def test_refresh_token_cannot_be_used_as_an_access_token(self):
        self.use_access_token(self.tokens["refresh"])
        self.assertEqual(self.client.get(ME_URL).status_code, 401)

    def test_token_of_a_deactivated_user_gets_401(self):
        self.user.is_active = False
        self.user.save()
        self.use_access_token(self.tokens["access"])

        self.assertEqual(self.client.get(ME_URL).status_code, 401)

    def test_no_sensitive_information_is_returned(self):
        self.use_access_token(self.tokens["access"])

        response = self.client.get(ME_URL)

        self.assertEqual(set(response.json()), PROFILE_FIELDS)
        self.user.refresh_from_db()
        for secret in (self.user.password, PASSWORD, self.tokens["access"], self.tokens["refresh"]):
            self.assertNotIn(secret.encode(), response.content)

    def test_user_id_in_the_request_is_ignored(self):
        other = User.objects.create_user(email="other@deskflow.com", password=PASSWORD)
        self.use_access_token(self.tokens["access"])

        response = self.client.get(ME_URL, {"id": other.pk, "user_id": other.pk, "email": other.email})

        self.assertEqual(response.json()["id"], self.user.pk)
        self.assertEqual(response.json()["email"], "test@deskflow.com")

    def test_endpoint_is_read_only(self):
        self.use_access_token(self.tokens["access"])

        for method in ("post", "put", "patch", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(ME_URL, {"email": "hacked@deskflow.com"}, format="json")
                self.assertEqual(response.status_code, 405)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "test@deskflow.com")
