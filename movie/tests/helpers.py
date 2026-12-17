from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from movie.models import Movie, UserMovieEntry

User = get_user_model()

class EntryAPITestCase(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(
            username="alice", password="pass12345"
        )
        cls.bob = User.objects.create_user(
            username="bob", password="pass12345"
        )
        cls.batman = Movie.objects.create(
            tmdb_id=1,
            title="Batman",
            release_year=1989,
            description="Dark knight."
        )

    def setUp(self):
        self.list_url = reverse("movie:api_entries")
        self.client.force_authenticate(user=self.alice)

        # Prevent every API test from making a real TMDB request.
        self.tmdb_patcher = patch("movie.importing.services.get_movie")
        self.mock_get_movie = self.tmdb_patcher.start()
        self.addCleanup(self.tmdb_patcher.stop)

    def add_entry(self, user, movie=None, **extra):
        return UserMovieEntry.objects.create(
            user=user,
            movie=movie or self.batman,
            **extra
        )

    def post_entry(self, tmdb_id=1, entry_status="Watchlist"):
        return self.client.post(
            self.list_url,
            {"tmdb_id": tmdb_id, "status": entry_status},
            format="json"
        )

HEAT = {
    "tmdb_id": 99,
    "title": "Heat",
    "release_year": 1995,
    "description": "x",
    "poster_url": ""
}

def fake_response(status_code):
    """A real requests.Response, so raise_for_status() behaves like in real life."""
    response = requests.Response()
    response.status_code = status_code
    return response