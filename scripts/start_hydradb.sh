#!/usr/bin/env bash
# Starts HydraDB locally with the official Docker image, exactly as documented in HydraDB's README.
set -euo pipefail
mkdir -p .hydradb/store
if [ ! -s .hydradb/auth-token ]; then umask 077; openssl rand -hex 32 > .hydradb/auth-token; fi
chmod 600 .hydradb/auth-token
docker rm -f hydradb >/dev/null 2>&1 || true
docker run -d --name hydradb \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$PWD/.hydradb/store:/data" \
  -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
  -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:latest
for i in $(seq 1 40); do curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1 && { echo "HydraDB READY on bolt://127.0.0.1:7687"; exit 0; }; sleep 1; done
echo "HydraDB did not become ready; check: docker logs hydradb" >&2; exit 1
