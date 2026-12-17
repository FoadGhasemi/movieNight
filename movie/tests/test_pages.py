from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from movie.models import Movie, UserMovieEntry

User = get_user_model()

class PageViewOwnershipTests(TestCase):
    """The template-based update/delete pages must not touch other users' entries."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(username="alice", password="pass12345")
        cls.bob = User.objects.create_user(username="bob", password="pass12345")
        movie = Movie.objects.create(
            tmdb_id=1, title="Batman", release_year=1989, description="Dark knight."
        )
        cls.alice_entry = UserMovieEntry.objects.create(user=cls.alice, movie=movie)
        cls.bob_entry = UserMovieEntry.objects.create(user=cls.bob, movie=movie)

    def test_bob_cannot_open_alices_update_page(self):
        self.client.force_login(self.bob)
        res = self.client.get(reverse("movie:update", args=[self.alice_entry.slug]))
        self.assertEqual(res.status_code, 404)

    def test_delete_of_someone_elses_entry_is_404_and_keeps_it(self):
        self.client.force_login(self.bob)

        res = self.client.post(reverse("movie:delete", args=[self.alice_entry.slug]))

        self.assertEqual(res.status_code, 404)
        self.assertTrue(UserMovieEntry.objects.filter(pk=self.alice_entry.pk).exists())

