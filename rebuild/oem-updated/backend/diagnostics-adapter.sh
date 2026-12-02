#!/bin/sh
# Bounded OEM diagnostic translation. No arbitrary command or raw AT.
set -ef
umask 077
. /usr/share/libubox/jshn.sh
fail() { json_init; json_add_string code -4; json_add_string reason "$1"; json_dump; exit 0; }
[ "$#" = 4 ] || fail "invalid request"
op="$1"; host="$2"; version="$3"; session="$4"
case "$session" in ''|*[!0-9a-f]*|00000000000000000000000000000000) fail "invalid session";; esac
[ "${#session}" = 32 ] || fail "invalid session"
case "$version" in 4|6) ;; *) fail "invalid IP version";; esac
# One bounded diagnostic at a time, avoid competing scans/probes on 64 MiB target.
exec 9>/var/lock/oem-diagnostics.lock
flock -n 9 || fail "diagnostic busy"

if [ "$op" = site_survey ]; then
    json_init; json_add_string ubus_rpc_session "$session"; json_add_string scope ubus
    json_add_string object veci.v2.wifi; json_add_string function survey
    permit="$(ubus -t 3 call session access "$(json_dump)" | jsonfilter -e '@.access')" || fail "permission unavailable"
    [ "$permit" = true ] || fail "permission denied"
    native="$(ubus -t 18 call veci.v2.wifi survey '{}')" || fail "survey unavailable"
    # Parse the native inventory once. Expect zero to 100 rows, including hidden SSIDs.
    json_set_namespace SURVEY_
    json_load "$native" || fail "survey inventory invalid"
    json_get_type typ ok && [ "$typ" = boolean ] && json_get_var ok ok && [ "$ok" = 1 ] || fail "native survey refused"
    json_get_type typ networks && [ "$typ" = array ] && json_select networks || fail "survey inventory invalid"
    json_get_keys rows
    set -- $rows
    [ "$#" -le 100 ] || fail "survey inventory too large"
    json_set_namespace ""
    json_init; json_add_string code 1; json_add_string reason "native Wi-Fi survey"
    json_add_array data
    for index in "$@"; do
        json_set_namespace SURVEY_
        json_get_type typ "$index" && [ "$typ" = object ] && json_select "$index" || fail "invalid survey row"
        json_get_type typ bssid && [ "$typ" = string ] && json_get_var bssid bssid || fail "missing BSSID"
        printf "%s\n" "$bssid" | grep -Eiq '^[0-9a-f]{2}(:[0-9a-f]{2}){5}$' || fail "invalid BSSID"
        json_get_type typ frequency_mhz && [ "$typ" = int ] && json_get_var freq frequency_mhz || fail "invalid frequency"
        json_get_type typ ssid && [ "$typ" = string ] && json_get_var ssid ssid || fail "invalid SSID"
        json_get_type typ signal_dbm || fail "signal unavailable"
        case "$typ" in
            int|double) json_get_var signal signal_dbm ;;
            null) signal="" ;;
            *) fail "invalid signal" ;;
        esac
        json_select ..
        json_set_namespace ""
        if [ "$freq" = 2484 ]; then channel=14
        else
            [ "$freq" -ge 2412 ] && [ "$freq" -le 2472 ] && [ $(( (freq-2407)%5 )) = 0 ] || fail "unsupported frequency"
            channel=$(( (freq-2407)/5 ))
        fi
        json_add_object ""
        json_add_string bssid "$bssid"
        json_add_string ssid "$ssid"
        json_add_string channel "$channel"
        json_add_string signal "$signal"
        json_add_string enc "unknown"
        json_close_object
    done
    json_close_array; json_dump; exit 0
fi
# Domain or IP literal only; never accept flags, URLs or shell fragments.
case "$host" in ''|-*|.*|*[!a-zA-Z0-9.:-]*) fail "invalid host";; esac
[ "${#host}" -le 253 ] || fail "host too long"
command -v timeout >/dev/null 2>&1 || fail "diagnostic timeout unavailable"
case "$op" in
    test_ping)
        if [ "$version" = 4 ]; then tool=ping; else tool=ping6; fi
        set -- 10 "$tool" -c 4 -W 2 "$host" ;;
    test_nslookup)
        tool=nslookup
        set -- 10 "$tool" "$host" ;;
    test_traceroute)
        if [ "$version" = 4 ]; then tool=traceroute; else tool=traceroute6; fi
        set -- 15 "$tool" -m 5 -q 1 -w 2 "$host" ;;
    *) fail "unsupported diagnostic";;
esac
command -v "$tool" >/dev/null 2>&1 || fail "diagnostic applet unavailable"
# Stream at most 4096 bytes into the shell. Drain the rest so a full pipe
# cannot turn a successful command into a SIGPIPE error.
status_file="$(mktemp /tmp/oem-diagnostic-status.XXXXXX)" || fail "diagnostic status unavailable"
trap 'rm -f "$status_file"' EXIT
output="$(
    {
        rc=0
        timeout "$@" 2>&1 || rc=$?
        printf '%s\n' "$rc" > "$status_file"
    } | { head -c 4096 && cat >/dev/null; }
)" || fail "diagnostic output unavailable"
IFS= read -r rc < "$status_file" || fail "diagnostic status unavailable"
case "$rc" in ''|*[!0-9]*) fail "invalid diagnostic status";; esac
json_init; json_add_string code 1
if [ "$rc" = 0 ]; then json_add_string reason "diagnostic command completed"
else json_add_string reason "diagnostic command failed or timed out"; fi
json_add_int exit_code "$rc"
json_add_string data "$output"
json_dump
