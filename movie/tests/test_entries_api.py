from django.contrib.auth import get_user_model
from rest_framework import status
from movie import services
from movie.models import Movie, UserMovieEntry
from .helpers import EntryAPITestCase, HEAT

User = get_user_model()


class EntryListCreateTests(EntryAPITestCase):

    def test_create_entry_for_new_movie(self):
        self.mock_get_movie.return_value = HEAT

        res = self.post_entry(tmdb_id=99)

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)

        self.mock_get_movie.assert_called_once_with(99)

        entry = UserMovieEntry.objects.get(
            user=self.alice,
            movie__tmdb_id=99
        )

        self.assertTrue(UserMovieEntry.objects.filter(user=self.alice, movie__tmdb_id=99).exists())
        self.assertEqual(entry.status, "Watchlist")
        self.assertEqual(Movie.objects.filter(tmdb_id=99).count(), 1)

    def test_create_entry_reuses_existing_movie(self):
        res = self.post_entry()

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.mock_get_movie.assert_not_called()

        self.assertEqual(Movie.objects.filter(tmdb_id=1).count(), 1)

        self.assertTrue(
            UserMovieEntry.objects.filter(
                user=self.alice,
                movie=self.batman
            ).exists()
        )

    def test_posting_same_movie_twice_keeps_one_entry(self):
        self.post_entry()
        self.post_entry()

        self.assertEqual(
            UserMovieEntry.objects.filter(user=self.alice).count(),
            1
        )

    def test_two_users_can_track_the_same_movie(self):
        self.post_entry()

        self.client.force_authenticate(user=self.bob)
        res = self.post_entry()

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual(UserMovieEntry.objects.filter(movie=self.batman).count(), 2)
        self.assertEqual(Movie.objects.count(), 1)

    def test_list_returns_only_my_entries(self):
        heat = Movie.objects.create(tmdb_id=2, title="Heat", release_year=1995, description="x")
        self.add_entry(self.alice)
        self.add_entry(self.bob, movie=heat)

        res = self.client.get(self.list_url)

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(len(res.data["results"]), 1)
        self.assertEqual(res.data["results"][0]["movie"]["title"], "Batman")

    def test_anonymous_requests_are_rejected(self):
        self.client.force_authenticate(user=None)

        get_res = self.client.get(self.list_url)
        post_res = self.post_entry()

        # Session auth answers 403, token/JWT auth would answer 401.
        for res in (get_res, post_res):
            self.assertIn(
                res.status_code,
                (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
            )
        self.assertEqual(UserMovieEntry.objects.count(), 0)

    def test_bad_payload_returns_400_and_creates_nothing(self):
        cases = {
            "missing tmdb_id": ({"status": "Watchlist"}, "tmdb_id"),
            "tmdb_id not a number": ({"tmdb_id": "abc", "status": "Watchlist"}, "tmdb_id"),
            "tmdb_id zero": ({"tmdb_id": 0, "status": "Watchlist"}, "tmdb_id"),
            "unknown status": ({"tmdb_id": 1, "status": "Binged"}, "status"),
        }
        for name, (body, error_key) in cases.items():
            with self.subTest(name):
                res = self.client.post(self.list_url, body, format="json")
                self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(error_key, res.data)

        self.mock_get_movie.assert_not_called()
        self.assertEqual(UserMovieEntry.objects.count(), 0)

    def test_existing_movie_does_not_call_tmdb(self):
        res = self.post_entry(tmdb_id=1)  # Batman is already in the database

        self.assertEqual(res.status_code, 201, res.data)
        self.mock_get_movie.assert_not_called()

    def test_tmdb_down_returns_502(self):
        self.mock_get_movie.side_effect = services.TMDBError("down")
        res = self.post_entry(tmdb_id=99)

        self.assertEqual(res.status_code, 502)
        self.assertEqual(UserMovieEntry.objects.count(), 0)

