# Docker FUSE Mount for S3 Model Storage

## Versions
- rclone: v1.67.0
- Docker: 24.0.7+
- OS: Linux only (Windows WSL2 not supported for FUSE)

## Mount Command

Export S3 credentials:
```bash
export S3_ENDPOINT="https://s3.invalid"
export S3_BUCKET="cachemire-models"
export S3_ACCESS_KEY="your-access-key"
export S3_SECRET_KEY="your-secret-key"
```

Mount:
```bash
chmod +x mount-models.sh
./mount-models.sh
```

Run llama.cpp with read-only model access:
```bash
docker run -v /mnt/cachemire-models:/models:ro --network none \
  ghcr.io/ggerganov/llama.cpp:latest \
  -m /models/mistral-7b.Q4_K_M.gguf \
  -n 256
```

## Unmount

```bash
./mount-models.sh umount
```

> **Note**: This setup requires a Linux host. FUSE is not available on native Windows 11. Use WSL2 with kernel support enabled.