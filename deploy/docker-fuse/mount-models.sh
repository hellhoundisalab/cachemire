#!/bin/bash

# Mount S3 bucket via rclone FUSE
# Requires: rclone, Docker, and env vars: S3_ENDPOINT, S3_BUCKET, S3_ACCESS_KEY, S3_SECRET_KEY

MOUNT_POINT="/mnt/cachemire-models"

if [ "$1" = "umount" ]; then
    echo "Unmounting $MOUNT_POINT..."
    fusermount -u "$MOUNT_POINT" 2>/dev/null || echo "Already unmounted or not mounted."
    exit 0
fi

if [ ! -d "$MOUNT_POINT" ]; then
    mkdir -p "$MOUNT_POINT"
fi

if [ -z "$S3_ENDPOINT" ] || [ -z "$S3_BUCKET" ] || [ -z "$S3_ACCESS_KEY" ] || [ -z "$S3_SECRET_KEY" ]; then
    echo "Error: Required env vars not set: S3_ENDPOINT, S3_BUCKET, S3_ACCESS_KEY, S3_SECRET_KEY"
    exit 1
fi

echo "Mounting $S3_BUCKET from $S3_ENDPOINT to $MOUNT_POINT..."
rclone mount \
  --read-only \
  --allow-other \
  --vfs-cache-mode writes \
  --daemon \
  "s3:$S3_BUCKET" \
  "$MOUNT_POINT" \
  --config=/dev/null \
  --s3-endpoint="$S3_ENDPOINT" \
  --s3-access-key-id="$S3_ACCESS_KEY" \
  --s3-secret-access-key="$S3_SECRET_KEY"

sleep 2

if mountpoint -q "$MOUNT_POINT"; then
    echo "Successfully mounted at $MOUNT_POINT"
else
    echo "Mount failed. Check rclone logs."
    exit 1
fi