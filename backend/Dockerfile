FROM python:3.12-slim@sha256:9f24d416a9f5785d999eb99b3fa62199b4363506d93007f57f7f0030b650c276 AS builder

WORKDIR /app
RUN pip install --no-cache-dir uv==0.7.12
COPY pyproject.toml ./
RUN uv venv /app/.venv \
    && uv pip install --python /app/.venv/bin/python -r pyproject.toml \
    && uv pip install --python /app/.venv/bin/python packaging \
    && uv pip uninstall --python /app/.venv/bin/python opencv-python \
    && uv pip install --python /app/.venv/bin/python opencv-python-headless

FROM python:3.12-slim@sha256:9f24d416a9f5785d999eb99b3fa62199b4363506d93007f57f7f0030b650c276

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN groupadd -r -g 10001 app && useradd -r -u 10001 -g app -d /app app
WORKDIR /app

COPY --from=builder /app/.venv /app/.venv
COPY . .

RUN mkdir -p /app/media /app/staticfiles \
    && .venv/bin/python manage.py collectstatic --noinput \
    && chown -R 10001:10001 /app

USER 10001
EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "4", "--timeout", "120", "--max-requests", "500", "--max-requests-jitter", "50"]

