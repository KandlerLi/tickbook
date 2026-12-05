FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

FROM base AS test
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[test]"
COPY tests ./tests
RUN python -m pytest -q -p no:cacheprovider

FROM base AS runtime
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install . && rm -rf /app/src \
    && useradd --system --uid 10020 --no-create-home tickbook \
    && mkdir /data && chown tickbook /data
USER 10020
VOLUME /data
EXPOSE 8080
CMD ["uvicorn", "tickbook.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--no-server-header"]
