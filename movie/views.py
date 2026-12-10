import logging
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import (
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import BrowsableAPIRenderer, JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .forms import EntryForm
from .models import Movie, UserMovieEntry
from .recommendations import get_recommendations_for_user
from .serializers import AddEntrySerializer, MovieEntrySerializer, RecommendationResultSerializer
from django.contrib.auth import get_user_model
from .models import RecommendationResult
from .tasks import generate_recommendations

logger = logging.getLogger(__name__)


class MovieSearchView(TemplateView):
    template_name = "movie/search_from_tmdb.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = self.request.GET.get("q", "").strip()
        context.update({"q": q, "movies": [], "error": None})

        if q:
            try:
                context["movies"] = services.search_movies(q)
            except services.TMDBError:
                logger.warning("TMDB search failed for %r", q, exc_info=True)
                context["error"] = "Movie search is unavailable right now. Please try again."
        return context


def create_recommendationresult(user):
    result = RecommendationResult.objects.create(user=user)

    #transaction.on_commit(lambda: generate_recommendations.delay(result.id))
    generate_recommendations.delay(result.id)
    return result


class RecommendationRequestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        result = create_recommendationresult(request.user)
        return Response(
            RecommendationResultSerializer(result).data,
            status=status.HTTP_202_ACCEPTED,
        )

class RecommendationResultDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RecommendationResultSerializer

    def get_queryset(self):
        return RecommendationResult.objects.filter(user=self.request.user)


class MyMoviesListView(ListView):
    model = UserMovieEntry
    template_name = 'movie/my_movies.html'

    def get_queryset(self, **kwargs):
        # If the user is not logged in, return an empty list to avoid errors
        if not self.request.user.is_authenticated:
            return UserMovieEntry.objects.none()

        return UserMovieEntry.objects.filter(user=self.request.user).select_related('movie')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            seed, recs = get_recommendations_for_user(user=self.request.user)
            context["seed_movie"] = seed
            context["recommendations"] = recs
        return context


class EntryListCreateAPIView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]

    def get_serializer_class(self):
        return AddEntrySerializer if self.request.method == "POST" else MovieEntrySerializer

    def get_queryset(self):
        return UserMovieEntry.objects.filter(user=self.request.user)



class MoviesDetailView(DetailView):
    model = Movie
    template_name = 'movie/movie_detail.html'
    context_object_name = 'movie'
    slug_url_kwarg = 'movie_slug'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Check if the current user has an entry for this movie
        if self.request.user.is_authenticated:
            context['user_entry'] = UserMovieEntry.objects.filter(
                user=self.request.user,
                movie=self.object
            ).first()
        return context


class OwnEntriesMixin(LoginRequiredMixin):
    """Login required, and only the current user's entries are reachable."""
    def get_queryset(self):
        return UserMovieEntry.objects.filter(user=self.request.user).select_related("movie")

class EntryUpdateView(OwnEntriesMixin, UpdateView):
    model = UserMovieEntry
    form_class = EntryForm
    template_name = "movie/entry_update_form.html"
    slug_url_kwarg = 'entry_slug'

    def get_success_url(self):
        return reverse('movie:detail', kwargs={'movie_slug': self.object.movie.slug})


class EntryDeleteView(OwnEntriesMixin, DeleteView):
    model = UserMovieEntry
    template_name = "movie/entry_confirm_delete.html"
    success_url = reverse_lazy("movie:my_movies")
    slug_url_kwarg = 'entry_slug'
