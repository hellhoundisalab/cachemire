#!/usr/bin/env bash
# Run from the repository root. No compose interpolation, host ports or deployment volumes.
set -eu
export MSYS_NO_PATHCONV=1
panel=$(cd panel && (pwd -W 2>/dev/null || pwd))
image=${PANEL_TEST_IMAGE:-cachemire-review-tests:latest}
project=cachemire-export-restart-$(python -c 'import uuid; print(uuid.uuid4().hex)' | tr -d '\r')
net=$(docker network create --internal "$project")
server=
cleanup() {
    if [[ -n "$server" ]]; then docker rm -fv "$server" >/dev/null; fi
    docker network rm "$net" >/dev/null
}
trap cleanup EXIT
server=$(docker run -d --name "$project-s3" --network "$net" --network-alias fixture \
    --tmpfs /data:rw,mode=1777,size=1g -e RUSTFS_ACCESS_KEY=testpublisher \
    -e RUSTFS_SECRET_KEY=disposable-secret rustfs/rustfs:1.0.3)
docker run --rm --name "$project-panel" --network "$net" -v "$panel:/srv:ro" \
    -e PYTHONPATH=/srv --entrypoint python "$image" tests/export_restart.py
