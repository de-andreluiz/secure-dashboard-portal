FROM node:20-slim AS frontend-build

WORKDIR /build

COPY package.json ./
RUN npm install

COPY tailwind.config.js ./
COPY scripts/ ./scripts/
COPY app/static/ ./app/static/
COPY app/templates/ ./app/templates/

RUN npm run build:css && npm run build:css:dev && npm run obfuscate:js


FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* && \
    useradd --uid 1000 --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY gunicorn_config.py .
COPY --from=frontend-build /build/app/static/dist ./app/static/dist
COPY --from=frontend-build /build/app/static/js/sw.min.js ./app/static/js/sw.min.js

RUN mkdir -p /app/logs && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 5500

CMD ["gunicorn", "--config", "gunicorn_config.py", "app:app"]
