# Alpine runtime selected after compatibility and strict security comparison.
FROM python:3.12-alpine
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN apk upgrade --no-cache \
    && pip install --only-binary=:all: --no-cache-dir -r requirements.txt \
    && addgroup -g 10001 appuser \
    && adduser -D -H -u 10001 -G appuser appuser \
    && mkdir -p /app/data \
    && chown appuser:appuser /app/data
COPY eco_app ./eco_app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
CMD ["uvicorn", "eco_app.app:app", "--host", "0.0.0.0", "--port", "8000"]
