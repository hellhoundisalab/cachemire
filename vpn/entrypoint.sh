#!/bin/sh
# One OpenVPN connection from /vpn/client.ovpn (cleaned by the panel: no scripts, inline certs),
# with /vpn/auth.txt when the server wants a user and password. gost serves SOCKS5 on :1080.
#
# Kill switch: nothing leaves this container except through tun0, to the VPN servers themselves,
# and replies to the connections mihomo opens here. With the tunnel down, gost's connections fail
# (mihomo sees the proxy down and its groups fail over) instead of going out unprotected.
#
# What the panel reads: /vpn/state ("off", "connecting", "up <epoch>", "down <epoch> <reason>")
# and /vpn/log (the last 200 lines).
set -u
V=/vpn
state() { echo "$*" > "$V/state.tmp" && mv "$V/state.tmp" "$V/state"; }
log() { echo "$*" >&2; echo "$(date '+%F %T') $*" >> "$V/log"; tail -n 200 "$V/log" > "$V/log.tmp" 2>/dev/null && mv "$V/log.tmp" "$V/log"; }
trap 'state off; trap - TERM; kill 0 2>/dev/null; exit 0' TERM INT

if [ ! -s "$V/client.ovpn" ]; then
  state off
  log "no OpenVPN config: idle (add an OpenVPN proxy in the panel)"
  while :; do sleep 3600 & wait $!; done
fi

IPT=iptables
$IPT -L OUTPUT >/dev/null 2>&1 || IPT=iptables-legacy

# the VPN servers' current IPs may go out (on their port); looked up while only DNS is allowed out.
# Prints how many addresses are allowed in all.
allow_remotes() {
  awk '$1 == "remote" { print $2, ($3 == "" ? "1194" : $3), ($4 == "" ? "" : $4) }' "$V/client.ovpn" | while read -r host port proto; do
    case "$proto" in tcp*) p=tcp ;; udp*) p=udp ;; *) p=$(awk '$1 == "proto" { sub(/-client/, "", $2); print $2 }' "$V/client.ovpn" | tail -n 1) ;; esac
    [ -n "$p" ] || p=udp
    p=${p%4}; p=${p%6}
    if echo "$host" | grep -Eq '^[0-9.]+$'; then ips=$host; else ips=$(dig +short A "$host" | grep -E '^[0-9.]+$'); fi
    for ip in $ips; do
      $IPT -C OUTPUT -d "$ip" -p "$p" --dport "$port" -j ACCEPT 2>/dev/null && continue
      $IPT -A OUTPUT -d "$ip" -p "$p" --dport "$port" -j ACCEPT
      log "allowed out: $host ($ip) $p/$port"
    done
  done
  $IPT -S OUTPUT | grep -c -- '--dport'
}

lockdown() {
  $IPT -F OUTPUT
  $IPT -P OUTPUT DROP
  $IPT -A OUTPUT -o lo -j ACCEPT
  $IPT -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  $IPT -A OUTPUT -o tun+ -j ACCEPT
}

gost -L "socks5://:1080?udp=false" >/dev/null 2>&1 &

while :; do
  state connecting
  lockdown
  if [ "$(allow_remotes)" = 0 ]; then
    state "down $(date +%s) none of its servers resolves yet"
    sleep 10 & wait $!
    continue
  fi
  # a server's address can change while connected or retrying: allow the new one too
  ( while sleep 120; do allow_remotes >/dev/null; done ) &
  REFRESH=$!
  AUTH=""
  [ -s "$V/auth.txt" ] && AUTH="--auth-user-pass $V/auth.txt"
  # our own flags win over anything left in the file: no scripts, no IPv6, no daemon
  openvpn --config "$V/client.ovpn" $AUTH --auth-nocache --script-security 1 --verb 3 \
          --pull-filter ignore "route-ipv6" --pull-filter ignore "ifconfig-ipv6" --pull-filter ignore "block-outside-dns" 2>&1 |
  while IFS= read -r raw; do
    echo "$raw"
    line=$(echo "$raw" | sed 's/^[0-9]\{4\}-[0-9-]* [0-9:]* //')   # without OpenVPN's own timestamp
    case "$line" in
      *"Initialization Sequence Completed"*) state "up $(date +%s)"; log "tunnel up" ;;
      *"AUTH_FAILED"*) state "down $(date +%s) the server rejected the user or password"; log "$line" ;;
      *"SIGUSR1"*|*"SIGTERM"*|*"Connection reset"*|*"TLS Error"*|*"TLS key negotiation failed"*|*"VERIFY ERROR"*|*"Exiting due to fatal error"*|*"Cannot resolve"*|*"RESOLVE"*)
        # down with the reason, unless the server already said why (a rejected login stays the reason)
        grep -q 'rejected the user' "$V/state" 2>/dev/null || state "down $(date +%s) $line"; log "$line" ;;
      *ERROR*|*"Options error"*) log "$line" ;;
    esac
  done &
  wait $!
  kill "$REFRESH" 2>/dev/null
  grep -q '^down' "$V/state" 2>/dev/null || state "down $(date +%s) OpenVPN stopped"
  log "OpenVPN stopped; again in 10 s"
  sleep 10 & wait $!
done