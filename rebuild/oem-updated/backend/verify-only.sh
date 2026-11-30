#!/bin/sh
# OEM lab UI must never expose installation or stable-channel apply.
[ "${QUERY_STRING:-}" = "" ] || {
  printf 'Status: 403 Forbidden\r\nContent-Type: application/json\r\nCache-Control: no-store\r\n\r\n{"error":"installation_locked"}\n'
  exit 0
}
VECI_OEM_VERIFY_ONLY=1
export VECI_OEM_VERIFY_ONLY
exec /usr/libexec/oem-updated/shared-verify
