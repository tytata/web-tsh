FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system app && useradd --system --gid app --home-dir /app app \
    && mkdir -p /var/lib/enrollment-web \
    && chown app:app /var/lib/enrollment-web

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY create_enrollment_excel.py .
COPY webapp ./webapp
COPY scripts ./scripts

USER app
EXPOSE 8000

CMD ["gunicorn", "--bind=0.0.0.0:8000", "--workers=1", "--threads=4", "--timeout=1800", "webapp.app:create_app()"]
