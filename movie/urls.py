from django.urls import path

from . import views
from .views import RecommendationRequestView, RecommendationResultDetailView

app_name = "movie"

urlpatterns = [
    path("api/entries/", views.EntryListCreateAPIView.as_view(), name="api_entries"),
    path("api/recommendations/", RecommendationRequestView.as_view(), name="api_recommendations"),
    path("api/recommendations/<int:pk>/", RecommendationResultDetailView.as_view(),
         name="api_recommendation_detail"),
    path('my_movies/', views.MyMoviesListView.as_view(), name="my_movies"),
    path('search/', views.MovieSearchView.as_view(), name="search"),
    path('detail/<slug:movie_slug>', views.MoviesDetailView.as_view(), name="detail"),
    path('update/<slug:entry_slug>', views.EntryUpdateView.as_view(), name="update"),
    path('delete/<slug:entry_slug>', views.EntryDeleteView.as_view(), name="delete"),
]