import logging
import requests
from django.conf import settings
from .models import UserMovieEntry
from .services import TMDBNotFound, TMDBError, _to_movie_dict
from django.core.cache import cache

TMDB_RECOMMENDATION_URL = "https://api.themoviedb.org/3/movie/{tmdb_id}/recommendations"

logger = logging.getLogger(__name__)


def get_recommendations(tmdb_id):
    try:
        response = requests.get(
            TMDB_RECOMMENDATION_URL.format(tmdb_id=tmdb_id),
            headers={
                "Authorization": f"Bearer {settings.TMDB_READ_TOKEN}",
                "accept": "application/json",
            },
            timeout=5,
        )
        if response.status_code == 404:
            raise TMDBNotFound(f"TMDB has no movie with id {tmdb_id}")
        response.raise_for_status()
    except requests.RequestException as exc:
        raise TMDBError(f"TMDB request failed: {exc}") from exc
    return [_to_movie_dict(r) for r in response.json().get("results", [])]


def get_seed_movie(user):
    entry = (
        UserMovieEntry.objects
        .filter(user=user, rating__isnull=False)
        .select_related("movie")
        .order_by("-rating", "-date_added")
        .first()
    )
    return entry.movie if entry else None


"""Remember TMDB's answer for each movie id for an hour.
 Anyone whose seed is that movie reuses the same answer."""
RECS_CACHE_SECONDS = 60 * 60
def get_cached_recommendations(tmdb_id):
    return cache.get_or_set(
        f"tmdb:recs:{tmdb_id}",
        lambda: get_recommendations(tmdb_id),
        RECS_CACHE_SECONDS,
    )


def get_recommendations_for_user(user):
    seed = get_seed_movie(user)
    if seed is None:
        return None, []

    try:
        return seed, get_cached_recommendations(seed.tmdb_id)
    except TMDBError:
        logger.warning(
            "TMDB recommendations failed for movie %s", seed.title, exc_info=True
        )
        return seed, []
