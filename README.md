# MovieNight

![CI](https://github.com/FoadGhasemi/movieNight/actions/workflows/ci.yml/badge.svg)

A Django movie tracker. Search movies on TMDB, add them to your watchlist, rate what you've watched, and get "Because you watched X" recommendations that are computed in the background by a Celery worker.

I built it to practice backend engineering beyond CRUD: a layered design, an external API that can fail, background jobs, and tests that never touch the network.

![MovieNight demo](docs/demo.gif)
<!-- TODO: live demo link and demo credentials, once deployed -->

## Features

- Search movies through the TMDB API
- Personal list per user with a status (Watchlist, Watched, Dropped), rating and review
- JSON API for adding and listing entries (Django REST Framework)
- Asynchronous recommendations: the request returns immediately, a Celery worker does the work, and the page polls for the result
- Ownership rules: you can only see and change your own entries and results

## Architecture

```text
Browser ──► Django views / DRF API ──► importing.py / recommendations.py ──► services.py ──► TMDB
                    │                                   │
                    │                                   └── cache (1 hour per movie)
                    │
                    └── queues a task ──► RabbitMQ ──► Celery worker ──► PostgreSQL
```

Each layer only talks to the one below it:

| Layer | Files | Job |
| ----- | ----- | --- |
| HTTP | `views.py`, `serializers.py` | Authentication, validation, status codes (400, 404, 502, 202) |
| Policy | `importing.py`, `recommendations.py` | "Local movie first, TMDB only if missing", choosing the seed movie, caching |
| Background | `tasks.py` | A thin Celery wrapper that fills a `RecommendationResult` row |
| TMDB client | `services.py` | One place that knows TMDB's URLs, maps responses to our shape, and raises `TMDBError` / `TMDBNotFound` |

### How recommendations flow

1. The user clicks the button. `POST /movie/api/recommendations/` creates a `RecommendationResult` row (status `pending`) and queues `generate_recommendations(result_id)`. The response is `202 Accepted` with the row's id.
2. A Celery worker (a separate container running the same code) takes the message from RabbitMQ and runs the task.
3. The task picks the user's highest-rated movie, asks TMDB for similar movies (cached for an hour), and saves the list on the row as `done`. If TMDB fails, the row becomes `failed` with a friendly message.
4. Meanwhile the page polls `GET /movie/api/recommendations/<id>/` until the status is no longer `pending`, then shows the movies.

The database row is the shared mailbox between the web process and the worker.

## API

All endpoints require a logged-in user.

| Method | URL | What it does |
| ------ | --- | ------------ |
| GET | `/movie/api/entries/` | Your entries (paginated) |
| POST | `/movie/api/entries/` | Add a movie by `{tmdb_id, status}`. The server fetches the details from TMDB |
| POST | `/movie/api/recommendations/` | Start a recommendation request, returns `202` and the pending row |
| GET | `/movie/api/recommendations/<id>/` | Current state of one of your requests (someone else's id is a `404`) |

## Tech stack

Python, Django, Django REST Framework, PostgreSQL, Celery, RabbitMQ, Docker Compose, GitHub Actions, ruff.

## Run it locally

You need Docker and a free [TMDB](https://www.themoviedb.org/) account for a read access token.

```bash
cp .env.example .env          # then fill in the values (see below)
docker compose up --build
docker compose exec app python manage.py migrate
docker compose exec app python manage.py createsuperuser
```

Compose starts four services: the Django `app`, the Celery `worker`, `rabbitmq`, and the Postgres `db`. Open the app on the port your compose file publishes (in this case`http://localhost:8000`).

### Configuration

Everything that changes per machine comes from environment variables (see `.env.example`). Real values live in `.env`, which is not committed.

| Variable | Meaning |
| -------- | ------- |
| `SECRET_KEY` | Django secret key (no default, the app refuses to start without it) |
| `DEBUG` | `True` for local development, anything else means off |
| `ALLOWED_HOSTS` | Comma-separated host names |
| `TMDB_READ_TOKEN` | TMDB read access token |
| `CELERY_BROKER_URL` | RabbitMQ address, for example `amqp://guest:guest@rabbitmq:5672//` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL connection |

## Tests

```bash
docker compose exec app python manage.py test movie.tests
```

The tests never touch the network. The rule is **mock the layer directly below the one you are testing**:

| Under test | Mocked |
| ---------- | ------ |
| API views | the task (`.delay`) and the TMDB service functions |
| Task | `get_recommendations_for_user` (the task is called directly, no worker needed) |
| `recommendations.py` | the layer below it (`get_cached_recommendations`, then `get_recommendations`) |
| `services.py` | `requests.get` |

The test modules are split by layer. Cache behaviour has its own tests: the second call must not reach TMDB, and a failure must not be cached.

## Continuous integration

Every push and pull request runs GitHub Actions on a clean machine with a real Postgres service: `ruff check`, a check that no model change is missing its migration, and the full test suite.

## Design decisions

- **The server fetches movie details, not the browser.** The button sends only a `tmdb_id`. Never trust client-supplied data you can look up yourself.
- **Local first.** `get_or_import_movie` reuses a stored movie and only calls TMDB when it is missing.
- **TMDB errors become HTTP errors at the edge.** The service layer raises `TMDBError` (or `TMDBNotFound`), and only the HTTP layer decides it is a 400 or a 502. The task turns it into a `failed` row.
- **Ownership is enforced by the queryset.** Views filter by `request.user`, so another user's id is a `404`, not a `403`: the object does not exist for you.
- **202 plus polling for slow work.** The request returns right away with an id, and the result is fetched separately.
- **The task is a thin wrapper.** All logic lives in plain functions that are easy to test; Celery only moves the data.
- **Errors shown to users are friendly sentences.** Raw exception text stays in the logs.
- **Configuration through the environment**, with a safe default for `DEBUG` and no default for `SECRET_KEY`.

## Limitations and next steps

- Recommendations come from TMDB's "similar movies" for one seed movie. Next: a content-based recommender (TF-IDF over genres and overview, cosine similarity) over the user's rated movies, with the TMDB baseline as the cold-start fallback. That is the slow computation the background worker is for.
- Genres are not stored yet.
- Not deployed yet (production settings, WhiteNoise, gunicorn, hosted Postgres).
- No throttling on the recommendation endpoint yet.
- 4 separate caches, one for each container, minimizing hits. redis would be useful to unify the caching.

## Credits

This product uses the TMDB API but is not endorsed or certified by TMDB.
