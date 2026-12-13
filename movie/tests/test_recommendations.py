from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase
from .. import services
from .helpers import fake_response
from ..models import Movie, UserMovieEntry
from ..services import TMDBError
from django.test import TestCase
from ..recommendations import get_seed_movie, get_recommendations_for_user, get_recommendations, \
    get_cached_recommendations

User = get_user_model()


class GetRecommendationsTests(SimpleTestCase):
    @patch("movie.services.requests.get")
    def test_returns_our_shape(self, mock_get):
        mock_get.return_value.json.return_value = {
            "results": [
                {"id": 2, "title": "Joker", "overview": "x",
                 "release_date": "2019-10-01", "poster_path": "/j.jpg"},
                {"id": 3, "title": "Se7en", "overview": "y",
                 "release_date": "1995-09-22", "poster_path": None},
            ]
        }

        result = get_recommendations(414906)

        self.assertTrue(mock_get.call_args.args[0].endswith("/movie/414906/recommendations"))
        self.assertEqual([m["title"] for m in result], ["Joker", "Se7en"])
        self.assertEqual(result[0]["tmdb_id"], 2)
        self.assertEqual(result[1]["poster_url"], "")   # no poster → empty string

    @patch("movie.services.requests.get", return_value=fake_response(404))
    def test_404_raises_tmdb_not_found(self, mock_get):
        with self.assertRaises(services.TMDBNotFound):
            get_recommendations(1)



class GetSeedMovieTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(username="alice", password="pass12345")
        cls.bob = User.objects.create_user(username="bob", password="pass12345")
        cls.movie_a = Movie.objects.create(tmdb_id=1, title="A", release_year=2000, description="x")
        cls.movie_b = Movie.objects.create(tmdb_id=2, title="B", release_year=2001, description="x")
        cls.movie_c = Movie.objects.create(tmdb_id=3, title="C", release_year=2002, description="x")

    def rate(self, user, movie, rating=None):
        return UserMovieEntry.objects.create(user=user, movie=movie, rating=rating)

    def test_returns_the_highest_rated_movie(self):
        self.rate(self.alice, self.movie_a, 6)
        self.rate(self.alice, self.movie_b, 9)
        self.rate(self.alice, self.movie_c, 7)

        self.assertEqual(get_seed_movie(self.alice), self.movie_b)

    def test_returns_none_when_user_has_no_entries(self):
        self.assertIsNone(get_seed_movie(self.alice))

    def test_returns_none_when_no_entry_has_a_rating(self):
        self.rate(self.alice, self.movie_a)  # rating=None

        self.assertIsNone(get_seed_movie(self.alice))

    def test_unrated_entries_are_ignored(self):
        self.rate(self.alice, self.movie_a, 5)
        self.rate(self.alice, self.movie_b)  # unrated

        self.assertEqual(get_seed_movie(self.alice), self.movie_a)

    def test_tie_goes_to_the_most_recently_added(self):
        self.rate(self.alice, self.movie_a, 8)
        self.rate(self.alice, self.movie_b, 8)  # added later

        self.assertEqual(get_seed_movie(self.alice), self.movie_b)

    def test_other_users_ratings_are_ignored(self):
        self.rate(self.alice, self.movie_b, 10)
        self.rate(self.bob, self.movie_a, 8)

        self.assertEqual(get_seed_movie(self.bob), self.movie_a)


class GetRecommendationsForUserTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(username="alice", password="pass12345")
        cls.movie = Movie.objects.create(tmdb_id=1, title="A", release_year=2000, description="x")

    @patch("movie.recommendations.get_cached_recommendations")
    def test_no_rated_entries_returns_empty(self, mock_recs):
        self.assertEqual(get_recommendations_for_user(self.alice), (None, []))
        mock_recs.assert_not_called()

    @patch("movie.recommendations.get_cached_recommendations", return_value=[{"title": "A"}])
    def test_successful_response_gets_back_the_seed(self, mock_recs):
        UserMovieEntry.objects.create(user=self.alice, movie=self.movie, rating=9)

        result = get_recommendations_for_user(self.alice)

        self.assertEqual(result, (self.movie, [{"title": "A"}]))
        mock_recs.assert_called_once_with(1)  # it asked TMDB about the seed's id

    @patch("movie.recommendations.get_cached_recommendations", side_effect=TMDBError("down"))
    def test_failed_response_gets_back_no_recommendations(self, mock_recs):
        UserMovieEntry.objects.create(user=self.alice, movie=self.movie, rating=9)

        with self.assertRaises(TMDBError):
            get_recommendations_for_user(self.alice)


class GetCachedRecommendationsTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @patch("movie.recommendations.get_recommendations", return_value=[{"title": "A"}])
    def test_second_call_does_not_hit_tmdb(self, mock_recs):
        first = get_cached_recommendations(1)
        second = get_cached_recommendations(1)

        self.assertEqual(first, [{"title": "A"}])
        self.assertEqual(second, first)
        mock_recs.assert_called_once_with(1)

    @patch(
        "movie.recommendations.get_recommendations",
        side_effect=[TMDBError("down"), [{"title": "A"}]],
    )
    def test_error_is_not_cached(self, mock_recs):
        with self.assertRaises(TMDBError):
            get_cached_recommendations(1)

        result = get_cached_recommendations(1)

        self.assertEqual(result, [{"title": "A"}])
        self.assertEqual(mock_recs.call_count, 2)