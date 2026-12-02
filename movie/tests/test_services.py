from unittest.mock import patch
import requests
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from movie import services
from .helpers import fake_response
from ..models import Movie, UserMovieEntry
from ..services import get_seed_movie
from django.test import TestCase

User = get_user_model()


class SearchMoviesTests(SimpleTestCase):
    @patch("movie.services.requests.get")
    def test_maps_tmdb_result_to_our_shape(self, mock_get):
        mock_get.return_value.json.return_value = {"results": [{
            "id": 1, "title": "The Batman", "overview": "Dark.",
            "release_date": "2022-03-01", "poster_path": "/a.jpg",
        }]}

        result = services.search_movies("batman")

        self.assertEqual(result, [{
            "tmdb_id": 1, "title": "The Batman", "release_year": 2022,
            "description": "Dark.", "poster_url": "https://image.tmdb.org/t/p/w342/a.jpg",
        }])


class GetMovieErrorTests(SimpleTestCase):

    @patch("movie.services.requests.get", return_value=fake_response(404))
    def test_404_raises_tmdb_not_found(self, mock_get):
        with self.assertRaises(services.TMDBNotFound):
            services.get_movie(1)

    @patch("movie.services.requests.get")
    def test_other_http_errors_raise_tmdb_error(self, mock_get):
        for code in (400, 401, 429, 500, 502):
            with self.subTest(code=code):
                mock_get.return_value = fake_response(code)

                with self.assertRaises(services.TMDBError) as ctx:
                    services.get_movie(1)

                self.assertNotIsInstance(ctx.exception, services.TMDBNotFound)

    @patch("movie.services.requests.get", side_effect=requests.Timeout())
    def test_timeout_raises_tmdb_error(self, mock_get):
        with self.assertRaises(services.TMDBError) as ctx:
            services.get_movie(1)

        self.assertNotIsInstance(ctx.exception, services.TMDBNotFound)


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

        result = services.get_recommendations(414906)

        self.assertTrue(mock_get.call_args.args[0].endswith("/movie/414906/recommendations"))
        self.assertEqual([m["title"] for m in result], ["Joker", "Se7en"])
        self.assertEqual(result[0]["tmdb_id"], 2)
        self.assertEqual(result[1]["poster_url"], "")   # no poster → empty string

    @patch("movie.services.requests.get", return_value=fake_response(404))
    def test_404_raises_tmdb_not_found(self, mock_get):
        with self.assertRaises(services.TMDBNotFound):
            services.get_recommendations(1)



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