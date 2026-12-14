FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY WebAdmin/sellingbot-main/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY WebAdmin/sellingbot-main/web_admin ./web_admin
COPY WebAdmin/sellingbot-main/utils ./utils
COPY WebAdmin/sellingbot-main/config.py WebAdmin/sellingbot-main/database.py ./
COPY Website/storefront_service.py .
USER 10001

CMD ["sh", "-c", "exec gunicorn 'storefront_service:create_app()' --bind 0.0.0.0:${PORT:-8080} --workers 1 --threads 2 --timeout 120"]
