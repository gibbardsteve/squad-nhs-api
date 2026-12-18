FROM docker.io/library/python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    PIP_NO_CACHE_DIR=1 \
    SQUAD_NHS_DATA_DIR=/app/data

WORKDIR /app

RUN pip install poetry==2.2.1

COPY pyproject.toml poetry.lock README.md ./
COPY src ./src
RUN poetry install --only main --no-interaction --no-ansi \
    && useradd --uid 10001 --create-home api
COPY data ./data

USER api
EXPOSE 8000

CMD ["uvicorn", "squad_nhs_api.app:app", "--host", "0.0.0.0", "--port", "8000"]
