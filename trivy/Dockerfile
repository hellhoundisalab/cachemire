# Image scans for the panel: Trivy behind one CGI endpoint (busybox httpd, :8080).
# GET /cgi-bin/scan?ref=<registry>/<repo>@sha256:<digest> runs `trivy image` against the stack's
# own registries only (plain http on the stack network: reg-*:5000, the panel's pull-through), one
# scan at a time, and answers Trivy's JSON (or {"error": ...}). Its database lives in /cache.
ARG TRIVY_VERSION=0.76.2
FROM aquasec/trivy:${TRIVY_VERSION}
RUN apk add --no-cache busybox-extras jq util-linux-misc
COPY scan.sh /www/cgi-bin/scan
RUN chmod 755 /www/cgi-bin/scan
EXPOSE 8080
ENTRYPOINT ["busybox-extras", "httpd", "-f", "-v", "-p", "8080", "-h", "/www"]