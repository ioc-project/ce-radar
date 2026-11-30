#!/bin/sh
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Run by the nginx image before nginx starts: writes the UI's settings, read from the container's
# environment (IOCCE_UI_*), to runtime-config.js, which index.html loads before the app. Values are
# written as JSON strings, escaped, so a setting can never inject script.
set -eu

target="${RADAR_RUNTIME_CONFIG:-/usr/share/nginx/html/runtime-config.js}"

# A JSON string: backslash, double quote, control characters and angle brackets escaped. One character
# at a time, because awk implementations (busybox, BSD, GNU) differ on backslashes in gsub replacements.
json_string() {
  JSON_VALUE="$1" awk 'BEGIN {
    s = ENVIRON["JSON_VALUE"]; bs = sprintf("%c", 92); out = ""
    for (i = 1; i <= length(s); i++) {
      c = substr(s, i, 1)
      if (c == bs) out = out bs bs
      else if (c == "\"") out = out bs "\""
      else if (c == "\n") out = out bs "n"
      else if (c == "\r") out = out bs "r"
      else if (c == "\t") out = out bs "t"
      else if (c == "<") out = out bs "u003c"
      else if (c == ">") out = out bs "u003e"
      else out = out c
    }
    printf "\"%s\"", out
  }'
}

{
  printf 'window.__RADAR_CONFIG__ = {'
  printf '"scopeApiUrl":%s,' "$(json_string "${IOCCE_UI_SCOPE_API_URL:-}")"
  printf '"mgmtApiUrl":%s,' "$(json_string "${IOCCE_UI_MGMT_API_URL:-}")"
  printf '"storeNamespace":%s,' "$(json_string "${IOCCE_UI_STORE_NAMESPACE:-}")"
  printf '"ceName":%s,' "$(json_string "${IOCCE_UI_CE_NAME:-}")"
  printf '"pollIntervalSeconds":%s' "$(json_string "${IOCCE_UI_POLL_INTERVAL_SECONDS:-}")"
  printf '};\n'
} >"$target"
