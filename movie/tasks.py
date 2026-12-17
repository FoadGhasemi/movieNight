import logging

from celery import shared_task

from .models import RecommendationResult
from .recommendations import get_recommendations_for_user
from .services import TMDBError

logger = logging.getLogger(__name__)


@shared_task
def generate_recommendations(result_id):
    result = RecommendationResult.objects.get(pk=result_id)

    try:
        seed, items = get_recommendations_for_user(result.user)
    except TMDBError:
        logger.warning(
            "TMDB recommendations failed for result %s", result_id, exc_info=True
        )
        result.status = RecommendationResult.Status.FAILED
        result.error = "TMDB is unavailable. Please try again later."
        result.save()
        return
    except Exception:
        logger.exception("Unexpected error in recommendations for result %s", result_id)
        result.status = RecommendationResult.Status.FAILED
        result.error = "Something went wrong. Please try again."
        result.save()
        return

    result.seed_movie = seed
    result.items = items
    result.status = RecommendationResult.Status.DONE
    result.save()