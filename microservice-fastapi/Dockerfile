FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first: they are only reinstalled when these files change
COPY domain-package /app/domain-package
COPY microservice-fastapi/requirements.in /app/requirements.in
RUN pip install --no-cache-dir -e /app/domain-package -r requirements.in

COPY microservice-fastapi /app/

# Without root privileges, in case someone manages to run code in the container
RUN useradd --system --no-create-home app
USER app

EXPOSE 8001

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
