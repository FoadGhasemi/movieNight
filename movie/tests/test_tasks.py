from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from movie.models import Movie, RecommendationResult
from movie.tasks import generate_recommendations

from ..services import TMDBError

User = get_user_model()


class GenerateRecommendationsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(username="alice", password="pass12345")
        cls.movie = Movie.objects.create(
            tmdb_id=1, title="A", release_year=2000, description="x"
        )

    def setUp(self):
        self.result = RecommendationResult.objects.create(user=self.alice)  # pending

    @patch("movie.tasks.get_recommendations_for_user")
    def test_fills_the_row_and_marks_it_done(self, mock_recs):
        mock_recs.return_value = (self.movie, [{"title": "A"}])

        generate_recommendations(self.result.id)

        self.result.refresh_from_db()
        self.assertEqual(self.result.status, "done")
        self.assertEqual(self.result.seed_movie, self.movie)
        self.assertEqual(self.result.items, [{"title": "A"}])
        mock_recs.assert_called_once_with(self.alice)

    @patch("movie.tasks.get_recommendations_for_user", side_effect=TMDBError("down"))
    def test_tmdb_error_marks_the_row_failed(self, mock_recs):
        generate_recommendations(self.result.id)

        self.result.refresh_from_db()
        self.assertEqual(self.result.status, RecommendationResult.Status.FAILED)
        self.assertEqual(self.result.items, [])
        self.assertNotEqual(self.result.error, "")