FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first: they are only reinstalled when these files change
COPY domain-package /app/domain-package
COPY backend-django/requirements.in /app/requirements.in
RUN pip install --no-cache-dir -e /app/domain-package -r requirements.in
# This image comes without its modules compiled. Otherwise, Python compiles them again on every
# start, which on Render's free CPU (0.1) takes most of the time that the service needs to wake up
RUN python -m compileall -q /usr/local/lib/python3*

COPY backend-django /app/
RUN python -m compileall -q /app

# Without root privileges, in case someone manages to run code in the container
RUN useradd --system --no-create-home app
USER app

EXPOSE 8000

CMD ["sh", "-c", "python init_db.py && exec gunicorn core.wsgi:application --bind 0.0.0.0:8000"]
