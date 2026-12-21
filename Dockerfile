FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Production default. docker-compose overrides this for development.
CMD ["sh", "-c", "python manage.py collectstatic --noinput && gunicorn movieNight.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 3 --access-logfile -"]