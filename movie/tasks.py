from celery import shared_task

from .models import RecommendationResult
from .recommendations import get_recommendations_for_user

@shared_task
def generate_recommendations(result_id):
    result = RecommendationResult.objects.get(pk=result_id)

    seed, items = get_recommendations_for_user(result.user)

    result.seed_movie = seed
    result.items = items
    result.status = RecommendationResult.Status.DONE
    result.save()