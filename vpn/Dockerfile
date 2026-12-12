# The OpenVPN slot of the egress: OpenVPN, and gost serving SOCKS5 on :1080 whose
# traffic leaves only through the tunnel (a kill switch in iptables). The panel writes the config
# into /vpn (${CACHE_DATA}/panel/vpn) and restarts this container; mihomo uses it as a proxy.
ARG ALPINE_VERSION=3.24
FROM alpine:${ALPINE_VERSION}
RUN apk add --no-cache openvpn iptables iptables-legacy gost bind-tools
COPY entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh
EXPOSE 1080
ENTRYPOINT ["/entrypoint.sh"]