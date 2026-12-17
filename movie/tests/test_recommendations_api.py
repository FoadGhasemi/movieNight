from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from movie.models import RecommendationResult

User = get_user_model()


class RecommendationAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(username="alice", password="pass12345")
        cls.bob = User.objects.create_user(username="bob", password="pass12345")

    def setUp(self):
        self.client.force_authenticate(user=self.alice)   # acts as alice by default

    @patch("movie.views.generate_recommendations")
    def test_post_creates_pending_row_and_queues_the_task(self, mock_task):
        res = self.client.post(reverse("movie:api_recommendations"))

        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        result = RecommendationResult.objects.get(user=self.alice)
        self.assertEqual(result.status, "pending")
        mock_task.delay.assert_called_once_with(result.id)

    def test_users_only_see_their_own_results(self):
        result = RecommendationResult.objects.create(user=self.alice)
        url = reverse("movie:api_recommendation_detail", args=[result.pk])

        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=self.bob)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    @patch("movie.views.generate_recommendations")
    def test_anonymous_post_is_rejected_and_queues_nothing(self, mock_task):
        self.client.force_authenticate(user=None)

        res = self.client.post(reverse("movie:api_recommendations"))

        self.assertIn(res.status_code, (401, 403))
        self.assertEqual(RecommendationResult.objects.count(), 0)
        mock_task.delay.assert_not_called()