# Kubernetes S3 CSI Mount for Models

## CSI Driver
- Driver: `s3.csi.k8s.io` (v1.0.0+)
- Source: https://github.com/kubernetes-sigs/s3-csi-driver

## Apply
```bash
kubectl apply -f secret.example.yaml
kubectl apply -f pv.yaml
kubectl apply -f pvc.yaml
kubectl apply -f pod-example.yaml
```

## Verify
```bash
kubectl -n cachemire get pods
kubectl -n cachemire logs model-verifier
# Should show: 'Write rejected: PASS'
```

## Cleanup (Preserves Export)
```bash
kubectl delete pod model-verifier
kubectl delete pvc cachemire-s3-pvc
# PV and S3 bucket remain intact
```

> **Note**: This requires a Kubernetes cluster with the S3 CSI driver installed. No local Kubernetes cluster is available on this Windows 11 host.