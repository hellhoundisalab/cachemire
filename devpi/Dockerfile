# devpi-server: caching PyPI mirror. No web UI/search (devpi-web would index all of PyPI).
FROM python:3.13-slim
ARG DEVPI_VERSION=6.14.0
RUN pip install --no-cache-dir "devpi-server==${DEVPI_VERSION}"
COPY entrypoint.sh setup_indexes.py /
RUN chmod 755 /entrypoint.sh
EXPOSE 3141
ENTRYPOINT ["/entrypoint.sh"]
