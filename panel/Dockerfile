ARG BASE=python:3.14-slim
FROM ${BASE} AS builder
WORKDIR /build
COPY pyproject.toml ./
COPY app ./app
COPY web ./web
RUN python -m pip wheel --no-deps --wheel-dir /dist .

FROM ${BASE} AS installed
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
RUN --mount=type=bind,from=builder,source=/dist,target=/dist python -m pip install --no-cache-dir /dist/*.whl

FROM installed AS dev
RUN --mount=type=bind,from=builder,source=/dist,target=/dist set -e; for w in /dist/*.whl; do python -m pip install --no-cache-dir "${w}[test]"; done

FROM dev AS test
COPY tests ./tests
COPY cachemire.example.yaml ./
RUN python -m pip check && python -I -m pytest -q -p no:cacheprovider tests

FROM installed AS runtime
EXPOSE 8097
CMD ["python", "-m", "app"]
