#!/bin/sh
# Release-only maintenance transport. Development images never ship the ROM
# acceptance files. This gateway cannot mint them or alter update policy.
set -eu
umask 077
export LC_ALL=C
reply() {
  printf 'Status: %s\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n\r\n%s\n' "$1" "$2"
  exit 0
}
deny() { reply '403 Forbidden' '{"error":"access_denied"}'; }
locked() { reply '403 Forbidden' '{"error":"release_acceptance_required"}'; }
bad() { reply '400 Bad Request' '{"error":"invalid_request"}'; }
busy() { reply '409 Conflict' '{"error":"maintenance_busy"}'; }
[ "${HTTPS:-}" = on ] || deny
[ "$(cat /tmp/sysinfo/board_name 2>/dev/null || :)" = zbtlink,zbt-we5927 ] || locked
session="${HTTP_X_OEM_SESSION:-}"
case "$session" in ''|*[!0-9a-f]*|00000000000000000000000000000000) deny;; esac
[ "${#session}" = 32 ] || deny
authorize() {
  access=$(ubus -t 3 call session access "{\"ubus_rpc_session\":\"$session\",\"scope\":\"ubus\",\"object\":\"$1\",\"function\":\"$2\"}" | jsonfilter -e '@.access') || deny
  [ "$access" = true ] || deny
}
authorize oem.updated read
read_upgrade_release() {
  # Exact, root-managed release metadata lives in the signed read-only ROM.
  # Do not trust overlay /etc, query strings, request headers or environment.
  policy=/rom/etc/oem-maintenance-upgrade-approved
  [ -f "$policy" ] && [ ! -L "$policy" ] || return 1
  [ "$(wc -c < "$policy")" -le 256 ] || return 1
  IFS=' ' read -r version digest approved_size tag asset extra < "$policy" || return 1
  [ "$version" = WE5927_OEM_UPGRADE_ACCEPTED_V1 ] && [ -z "$extra" ] || return 1
  [ "${#digest}" = 64 ] || return 1
  case "$digest" in *[!0-9a-f]*) return 1;; esac
  case "$approved_size" in ''|0*|*[!0-9]*) return 1;; esac
  [ "${#approved_size}" -le 7 ] && [ "$approved_size" -le 7995392 ] || return 1
  for item in "$tag" "$asset"; do
    case "$item" in ''|.*|*[!a-zA-Z0-9._-]*) return 1;; esac
  done
  [ "$(cat "$policy")" = "$version $digest $approved_size $tag $asset" ] && [ "$(wc -l < "$policy")" = 1 ] || return 1
  [ "$(cat /etc/veci2-update-policy 2>/dev/null || :)" = manual ] || return 1
}
reset_release() {
  policy=/rom/etc/oem-maintenance-reset-approved
  [ -f "$policy" ] && [ ! -L "$policy" ] &&
  [ "$(wc -c < "$policy")" -le 64 ] &&
  [ "$(cat "$policy")" = WE5927_OEM_RESET_RECOVERY_DEFAULTS_ACCEPTED_V1 ]
}
boot_id() {
  id=$(cat /proc/sys/kernel/random/boot_id) || return 1
  printf '%s\n' "$id" | grep -Eq '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' || return 1
  printf '%s' "$id"
}
reset_layout() {
  # Check both the exact firmware geometry and the unique rootfs_data device
  # that is actually mounted as a writable JFFS2 overlay.
  data=$(awk '$4=="\"firmware\"" {
      f++; if (NF==4 && $1~/^mtd[0-9]+:$/ && tolower($2)=="007a0000" && $3=="00010000") good++
    } $4=="\"rootfs_data\"" {
      d++; if (NF==4 && $1~/^mtd[0-9]+:$/ && $2~/^[0-9a-fA-F]+$/ && $2!="00000000" && $3=="00010000") {sub(/^mtd/,"",$1);sub(/:$/,"",$1);device=$1}
    } END {if(f==1 && good==1 && d==1 && device!="") print device;else exit 1}' /proc/mtd) || return 1
  [ -x /sbin/factoryreset ] || return 1
  awk -v dev="/dev/mtdblock$data" '$2=="/overlay" {n++;if($1==dev && $3=="jffs2" && $4~/(^|,)rw(,|$)/) good++} END{exit !(n==1 && good==1)}' /proc/mounts
}
lock_maintenance() {
  exec 7</usr/libexec/veci2-verify-image || return 1
  flock -n 7 || return 1
  exec 8>/var/run/veci2-restore.action.lock || return 1
  flock -n 8 || return 1
  exec 9</usr/libexec/rpcd/veci.v2.system || return 1
  flock -n 9 || return 1
  [ ! -e /var/run/veci2-reboot-requested ] && [ ! -L /var/run/veci2-reboot-requested ]
}
case "${QUERY_STRING:-}" in
  status)
    [ "${REQUEST_METHOD:-}" = GET ] || bad
    boot=$(boot_id) || locked
    up=false; reset=false; release=null
    if read_upgrade_release; then
      up=true
      release="{\"sha256\":\"$digest\",\"size\":$approved_size,\"tag\":\"$tag\",\"asset\":\"$asset\"}"
    fi
    if reset_release && reset_layout && (lock_maintenance); then reset=true; fi
    reply '200 OK' "{\"ok\":true,\"upgrade_release_available\":$up,\"release\":$release,\"reset_release_available\":$reset,\"boot_id\":\"$boot\",\"physical_uat\":\"not_reported_by_request\"}" ;;
  manual-verify|manual-apply|ota-verify|ota-apply)
    [ "${REQUEST_METHOD:-}" = POST ] && [ "${CONTENT_TYPE:-}" = application/octet-stream ] || bad
    read_upgrade_release || locked
    case "$QUERY_STRING" in
      manual-verify) QUERY_STRING=;;
      manual-apply) QUERY_STRING=apply;;
      ota-verify) QUERY_STRING=stable;;
      ota-apply) QUERY_STRING=stable-apply;;
    esac
    # The shared CGI independently authorizes its body session and verifies
    # the signed image. These pins are set here, not by the browser.
    VECI_OEM_VERIFY_ONLY=0
    VECI_OEM_RELEASE_SHA256="$digest"
    VECI_OEM_RELEASE_SIZE="$approved_size"
    VECI_OEM_RELEASE_TAG="$tag"
    VECI_OEM_RELEASE_ASSET="$asset"
    VECI_OEM_RELEASE_SESSION="$session"
    export QUERY_STRING VECI_OEM_VERIFY_ONLY VECI_OEM_RELEASE_SHA256 VECI_OEM_RELEASE_SIZE VECI_OEM_RELEASE_TAG VECI_OEM_RELEASE_ASSET VECI_OEM_RELEASE_SESSION
    exec /usr/libexec/oem-updated/shared-verify ;;
  reset)
    [ "${REQUEST_METHOD:-}" = POST ] && [ "${CONTENT_TYPE:-}" = application/json ] || bad
    authorize oem.updated factoryReset
    reset_release || locked
    size="${CONTENT_LENGTH:-}"
    case "$size" in ''|*[!0-9]*|0*) bad;; esac
    [ "${#size}" -le 3 ] && [ "$size" -le 160 ] || bad
    request=$(timeout 5 head -c "$size") || bad
    [ "$(printf %s "$request" | wc -c)" = "$size" ] || bad
    expected=$(printf '%s' "$request" | jsonfilter -e '@.boot_id') || bad
    confirm=$(printf '%s' "$request" | jsonfilter -e '@.confirmation') || bad
    [ "$confirm" = ERASE_WE5927_CONFIGURATION ] || bad
    [ "$expected" = "$(boot_id)" ] && [ -n "$expected" ] || bad
    lock_maintenance || busy
    reset_release && reset_layout || locked
    authorize oem.updated factoryReset
    [ "$expected" = "$(boot_id)" ] || bad
    marker=/var/run/veci2-reboot-requested
    (set -C; printf '%s\n' "$expected" > "$marker") || busy
    # Native fstools factoryreset -y erases overlay without reboot. Use the
    # native procd reboot only after successful erase. Keep the marker on
    # failure/uncertainty; never retry destructive work on this boot.
    (sleep 1
      if /sbin/factoryreset -y; then sync; ubus -t 5 call system reboot '{}' || logger -t oem-maintenance 'reset reboot unconfirmed'
      else logger -t oem-maintenance 'factory reset failed or partial; no retry'; fi
    ) </dev/null >/dev/null 2>&1 &
    reply '202 Accepted' "{\"accepted\":true,\"previous_boot_id\":\"$expected\",\"reset_verified\":false}" ;;
  *) bad;;
esac
