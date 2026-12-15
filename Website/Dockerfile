FROM node:24-bookworm-slim AS frontend

ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /frontend
COPY Website/frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY Website/frontend/next.config.mjs Website/frontend/server.mjs ./
COPY Website/frontend/pages ./pages
COPY Website/frontend/components ./components
RUN npm run build

FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
COPY --from=frontend /frontend /app/frontend

COPY WebAdmin/sellingbot-main/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY WebAdmin/sellingbot-main/web_admin ./web_admin
COPY WebAdmin/sellingbot-main/utils ./utils
COPY WebAdmin/sellingbot-main/config.py WebAdmin/sellingbot-main/database.py ./
COPY Website/storefront_service.py .
ENV PYTHONPATH=/app
WORKDIR /app/frontend
USER 10001

CMD ["node", "server.mjs"]
