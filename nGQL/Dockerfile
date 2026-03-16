FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/nGQL:/app/extracting_data:/app/tests \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app

RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --upgrade pip

FROM base AS deps

COPY requirements/backend.txt ./requirements/backend.txt
COPY requirements/test.txt ./requirements/test.txt

RUN /opt/venv/bin/pip install -r requirements/backend.txt && \
    /opt/venv/bin/pip install -r requirements/test.txt

FROM deps AS dev

COPY nGQL ./nGQL
COPY extracting_data ./extracting_data
COPY tests ./tests
COPY user_history_database ./user_history_database

WORKDIR /app/nGQL

EXPOSE 8001

CMD ["python", "-m", "uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8001"]

FROM base AS runtime

COPY --from=deps /opt/venv /opt/venv
COPY nGQL ./nGQL
COPY extracting_data ./extracting_data
COPY tests ./tests
COPY user_history_database ./user_history_database

WORKDIR /app/nGQL

EXPOSE 8001

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
