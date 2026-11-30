from unittest.mock import patch
import requests
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework import status
from movie import services
from movie.models import Movie, UserMovieEntry
from .helpers import EntryAPITestCase, fake_response, HEAT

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
