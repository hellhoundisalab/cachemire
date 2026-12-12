#!/bin/sh
# Initialise devpi on first start, make sure optional PyTorch mirror indexes exist, run the server.
set -e
DIR=/data/server

if [ ! -f "$DIR/.serverversion" ]; then
  devpi-init --serverdir "$DIR" --root-passwd "${DEVPI_ROOT_PASSWORD:-change-me}"
fi

# root/pypi (mirror of pypi.org) exists by default; optional extra indexes are added once the server is up
python /setup_indexes.py &

# --restrict-modify root: only root can create users or indexes (this is a cache, not a repo)
exec devpi-server --serverdir "$DIR" --host 0.0.0.0 --port 3141 \
  --outside-url "${DEVPI_OUTSIDE_URL:-http://localhost:3141}" --restrict-modify root
