#!/bin/sh
# WE5927 read-only outage snapshot. Fixed probes, no config/service changes.
# Works with legacy LEDE and modern OpenWrt; unsupported tools report unknown.
export LC_ALL=C
board=$(cat /tmp/sysinfo/board_name 2>/dev/null)
case "$board" in zbt-we5927|zbtlink,zbt-we5927) ;; *) echo "unsupported_board"; exit 2;; esac
echo "schema=we5927-outage-v1"
printf 'board=%s\n' "$board"
printf 'utc=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf 'kernel=%s\n' "$(uname -r)"
grep -E '^DISTRIB_(RELEASE|REVISION)=' /etc/openwrt_release 2>/dev/null || :
flag() { if ! command -v "$1" >/dev/null 2>&1; then echo unsupported; elif "$@" >/dev/null 2>&1; then echo pass; else echo failed; fi; }
num() { case "$1" in ''|*[!0-9]*) echo unknown;; *) printf '%s\n' "$1";; esac; }
printf 'uptime_s=%s\n' "$(num "$(cut -d. -f1 /proc/uptime 2>/dev/null)")"
printf 'netifd_count=%s\n' "$(if command -v pidof >/dev/null 2>&1; then pidof netifd 2>/dev/null | awk '{print NF} END{if(NR==0)print 0}'; else echo unknown; fi)"
carrier=$(cat /sys/class/net/usb0/carrier 2>/dev/null)
case "$carrier" in 0|1) ;; *) carrier=unknown;; esac
printf 'usb_carrier=%s\n' "$carrier"
printf 'usb_ipv4=%s\n' "$(if command -v ip >/dev/null 2>&1; then ip -4 addr show dev usb0 2>/dev/null | grep -q 'inet ' && echo present || echo absent_or_unknown; else echo unknown; fi)"
gw=$(ip -4 route show default dev usb0 2>/dev/null | awk '/^default via /{print $3;exit}')
case "$gw" in ''|*[!0-9.]*) gw=;; esac
printf 'lte_default_gateway=%s\n' "$(if [ -n "$gw" ]; then echo present; else echo absent_or_unknown; fi)"
selected=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<NF;i++)if($i=="dev"){print $(i+1);exit}}')
case "$selected" in usb0) route=lte;; '') route=unknown;; *) route=other_interface;; esac
printf 'public_route_selection=%s\n' "$route"
printf 'lan_bridge=%s\n' "$(if [ -d /sys/class/net/br-lan ]; then echo present; else echo absent; fi)"
for k in count max; do printf 'conntrack_%s=%s\n' "$k" "$(num "$(cat /proc/sys/net/netfilter/nf_conntrack_$k 2>/dev/null)")"; done
printf 'memory_available_kib=%s\n' "$(num "$(awk '/^MemAvailable:/ {print $2;exit}' /proc/meminfo 2>/dev/null)")"
bool_value() { case "$1" in 0|1) printf '%s\n' "$1";; *) echo unknown;; esac; }
printf 'ipv4_forwarding=%s\n' "$(bool_value "$(cat /proc/sys/net/ipv4/ip_forward 2>/dev/null)")"
printf 'dnsmasq_count=%s\n' "$(if command -v pidof >/dev/null 2>&1; then pidof dnsmasq 2>/dev/null | awk '{print NF} END{if(NR==0)print 0}'; else echo unknown; fi)"
if command -v uci >/dev/null 2>&1; then
 printf 'lte_peerdns=%s\n' "$(bool_value "$(uci -q get network.lte.peerdns 2>/dev/null)")"
 printf 'configured_software_offload=%s\n' "$(bool_value "$(uci -q get 'firewall.@defaults[0].flow_offloading' 2>/dev/null)")"
 printf 'configured_hardware_offload=%s\n' "$(bool_value "$(uci -q get 'firewall.@defaults[0].flow_offloading_hw' 2>/dev/null)")"
else
 echo lte_peerdns=unknown
 echo configured_software_offload=unknown
 echo configured_hardware_offload=unknown
fi
# Count only matching messages, never print raw logs or client identifiers.
if command -v logread >/dev/null 2>&1; then
 events=$(logread 2>/dev/null | tail -n 200 | awk 'BEGIN{a=b=c=0} /nf_conntrack.*table full/{a++} /out of memory|Out of memory|oom-kill/{b++} /usb.*disconnect|USB disconnect|rndis.*error/{c++} END{printf "%d %d %d",a,b,c}')
 set -- $events
 printf 'recent_conntrack_full_messages=%s\nrecent_oom_messages=%s\nrecent_usb_error_messages=%s\n' "$(num "${1:-}")" "$(num "${2:-}")" "$(num "${3:-}")"
else
 echo recent_conntrack_full_messages=unknown
 echo recent_oom_messages=unknown
 echo recent_usb_error_messages=unknown
fi
for k in rx_errors tx_errors rx_dropped tx_dropped; do printf 'usb_%s=%s\n' "$k" "$(num "$(cat /sys/class/net/usb0/statistics/$k 2>/dev/null)")"; done
if [ -n "$gw" ]; then printf 'gateway_icmp=%s\n' "$(flag ping -I usb0 -c 1 -W 2 "$gw")"; else echo gateway_icmp=unknown; fi
printf 'lte_public_icmp_1=%s\n' "$(flag ping -I usb0 -c 1 -W 2 1.1.1.1)"
printf 'lte_public_icmp_2=%s\n' "$(flag ping -I usb0 -c 1 -W 2 8.8.8.8)"
# A numeric HTTP response indicates some transport reachability, not Internet proof.
http_probe() {
 if ! command -v curl >/dev/null 2>&1; then echo unsupported; return; fi
 code=$(curl -q --ipv4 --noproxy '*' --interface usb0 --connect-timeout 3 --max-time 5 --silent --output /dev/null --write-out '%{http_code}' "$@" 2>/dev/null)
 rc=$?
 case "$code" in [0-9][0-9][0-9]) ;; *) code=unknown;; esac
 printf 'curl_rc_%s_http_%s\n' "$rc" "$code"
}
printf 'numeric_http=%s\n' "$(http_probe http://1.1.1.1/)"
printf 'dns_bypassed_tls=%s\n' "$(http_probe --resolve one.one.one.one:443:1.1.1.1 https://one.one.one.one/)"
printf 'normal_tls=%s\n' "$(http_probe https://one.one.one.one/)"
# BusyBox old/new timeout syntax. No unbounded DNS lookup.
bounded() {
 if timeout 1 true >/dev/null 2>&1; then timeout 6 "$@"
 elif timeout -t 1 true >/dev/null 2>&1; then timeout -t 6 "$@"
 else return 125
 fi
}
dns_probe() {
 if ! command -v nslookup >/dev/null 2>&1 || ! command -v timeout >/dev/null 2>&1; then echo unsupported; return; fi
 out=$(bounded nslookup example.com "$@" 2>/dev/null); rc=$?
 if [ "$rc" -eq 125 ]; then echo unsupported
 elif [ "$rc" -eq 0 ] && printf '%s\n' "$out" | awk 'BEGIN{found=0} /^Name:[[:space:]]*example[.]com[.]?[[:space:]]*$/ {found=1;next} found && /^Address([[:space:]]+[0-9]+)?:[[:space:]]*[0-9a-fA-F:.]+/ {ok=1} END{exit !ok}'; then echo resolved
 else echo failed_or_unverified; fi
}
printf 'router_dns=%s\n' "$(dns_probe)"
printf 'public_dns=%s\n' "$(dns_probe 1.1.1.1)"
if [ -n "$gw" ]; then printf 'modem_gateway_dns=%s\n' "$(dns_probe "$gw")"; else echo modem_gateway_dns=unknown; fi
echo client_forwarding=not_tested
echo configuration_modified=no
