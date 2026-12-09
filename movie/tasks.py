from celery import shared_task

from .models import RecommendationResult
from .recommendations import get_recommendations_for_user

"""load the pending row by its id   →  do the real work (your existing function)
→  write the answer onto the row →  mark it done and save
this is what the worker RUNS when a message arrives."""
@shared_task
def generate_recommendations(result_id):
    result = RecommendationResult.objects.get(pk=result_id)

    seed, items = get_recommendations_for_user(result.user)

    result.seed_movie = seed
    result.items = items
    result.status = RecommendationResult.Status.DONE
    result.save()