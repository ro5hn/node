#!/bin/bash
# Network precheck on the Mac before the TouchDesigner smoke test.
#   bash smoke_net.sh <iphone_ip> [engine_ip]
# Checks: same subnet, iPhone reachable, NDI sources advertised over mDNS, NDI TCP port open.
IPHONE=$1; ENGINE=$2
[ -z "$IPHONE" ] && { echo "usage: $0 <iphone_ip> [engine_ip]"; exit 1; }
IF=$(route -n get default 2>/dev/null | awk '/interface:/{print $2}')
ME=$(ipconfig getifaddr "$IF" 2>/dev/null)
echo "laptop: $ME on $IF ($(networksetup -getairportnetwork "$IF" 2>/dev/null | sed 's/.*: //'))"
[ "${ME%.*}" = "${IPHONE%.*}" ] && echo "PASS same /24 as iPhone" || echo "WARN iPhone $IPHONE not in laptop /24 - NDI discovery needs Ndiextraips"
ping -c 2 -t 3 "$IPHONE" >/dev/null 2>&1 && echo "PASS iPhone ping" || echo "WARN iPhone no ping reply (iPhones often ignore ping; trust the mDNS list below)"
echo "-- NDI sources advertised via mDNS (4 s):"
dns-sd -B _ndi._tcp local. & P=$!; sleep 4; kill $P 2>/dev/null
OPEN=""
for port in 5960 5961 5962 5963; do
  nc -z -G 2 "$IPHONE" $port 2>/dev/null && OPEN="$OPEN $port"
done
[ -n "$OPEN" ] && echo "PASS iPhone NDI TCP open:$OPEN" || echo "INFO no NDI TCP port answered a probe (not conclusive; the TD smoke test is the real check)"
if [ -n "$ENGINE" ]; then
  ping -c 2 -t 3 "$ENGINE" >/dev/null 2>&1 && echo "PASS engine ping $ENGINE" || echo "WARN engine $ENGINE no ping (may just block ICMP)"
fi
