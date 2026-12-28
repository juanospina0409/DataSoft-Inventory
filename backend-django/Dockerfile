FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first: they are only reinstalled when these files change
COPY domain-package /app/domain-package
COPY backend-django/requirements.in /app/requirements.in
RUN pip install --no-cache-dir -e /app/domain-package -r requirements.in

COPY backend-django /app/

# Without root privileges, in case someone manages to run code in the container
RUN useradd --system --no-create-home app
USER app

EXPOSE 8000

CMD ["sh", "-c", "python init_db.py && exec gunicorn core.wsgi:application --bind 0.0.0.0:8000"]
