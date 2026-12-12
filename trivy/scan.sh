#!/bin/sh
# GET /cgi-bin/scan?ref=reg-hub:5000/library/python@sha256:... (the panel sends it unencoded)
printf 'Content-Type: application/json\r\n\r\n'
ref=$(echo "$QUERY_STRING" | tr '&' '\n' | sed -n 's/^ref=//p' | head -n 1 | sed 's/%3[Aa]/:/g; s|%2[Ff]|/|g; s/%40/@/g')
if ! echo "$ref" | grep -Eq '^(reg-[a-z]+:5000|cache-panel:8098|panel:8098|oidc:8098)/[a-z0-9][a-z0-9._/-]*@sha256:[0-9a-f]{64}$'; then
  echo '{"error": "only images of the stack, by digest"}'
  exit 0
fi
exec 9>/tmp/scan.lock
flock 9
# Go ignores HTTP_PROXY under CGI (httpoxy) and errors instead; the stack's registries are plain
# http and need no proxy, the database download is https (HTTPS_PROXY stays)
unset HTTP_PROXY http_proxy REQUEST_METHOD GATEWAY_INTERFACE SERVER_SOFTWARE
if trivy image --quiet --insecure --format json --scanners vuln --cache-dir /cache --timeout 30m "$ref" > /tmp/out 2> /tmp/err; then
  cat /tmp/out
else
  tail -n 5 /tmp/err | jq -Rs '{error: .}'
fi