#!/bin/bash
# Runs the "SSL certificate check" example from each file against local endpoints.
# Needs OpenSSL (not LibreSSL) and python3 with PyYAML.
set -u
cd "$(dirname "$0")/.." || exit 1

files=(
  examples/configurations/cassandra/config/REPLACE_WITH_ORG_NAME/service_checks.yml
  examples/full-example/alerts-config/REPLACE_WITH_ORG_NAME/service_checks.yml
  examples/full-example/templates/alerts/check-ssl.sh.j2
)
dir=$(mktemp -d)
pids=()
trap 'kill "${pids[@]}" 2>/dev/null; rm -rf "$dir"' EXIT
failed=0

free_port() {
  python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'
}

wait_for_port() {
  for _ in $(seq 1 50); do
    python3 -c "import socket; socket.create_connection(('127.0.0.1', $1), 1)" 2>/dev/null && return
    sleep 0.1
  done
  echo "Port $1 did not open" >&2
  exit 1
}

# start_tls <days> [s_server options]: starts an endpoint and sets $port
start_tls() {
  local days=$1
  shift
  port=$(free_port)
  openssl req -x509 -newkey rsa:2048 -nodes -days "$days" -subj /CN=localhost \
    -keyout "$dir/$port.key" -out "$dir/$port.crt" 2>/dev/null
  openssl s_server -quiet -accept "127.0.0.1:$port" -key "$dir/$port.key" -cert "$dir/$port.crt" "$@" \
    >/dev/null 2>&1 &
  pids+=($!)
  wait_for_port "$port"
}

# write_check <file> <port>: writes the script with the address filled in
write_check() {
  python3 - "$1" "$2" > "$dir/check.sh" <<'P'
import re
import sys
import yaml

path, port = sys.argv[1:]
text = open(path).read()


def find(node):
    if isinstance(node, dict):
        if node.get("name") == "SSL certificate check":
            return node["script"]
        node = list(node.values())
    if isinstance(node, list):
        return next((found for found in map(find, node) if found), None)
    return None


if path.endswith(".yml"):
    text = find(yaml.safe_load(text))
text = re.sub(r"\{\{[^}]*address[^}]*\}\}:(\{\{[^}]*\}\}|\d+)", f"127.0.0.1:{port}", text)
sys.exit("The script has an unknown placeholder") if "{{" in text else print(text)
P
}

# expect <case> <port> <exit code> <text in the output>
expect() {
  local file shell output code
  for file in "${files[@]}"; do
    write_check "$file" "$2" || exit 1
    for shell in bash sh; do
      output=$("$shell" "$dir/check.sh" 2>&1)
      code=$?
      if [ "$code" != "$3" ] || ! grep -q "$4" <<< "$output" || grep -qiE 'ocsp|revo' <<< "$output"; then
        echo "FAIL $1 ($shell, $file): exit code $code, expected $3 and \"$4\""
        echo "     ${output//$'\n'/$'\n'     }"
        failed=1
      else
        echo "ok   $1 ($shell, $file)"
      fi
    done
  done
}

start_tls 365
expect valid "$port" 0 "is valid until"
start_tls 7
expect expires_in_7_days "$port" 1 "within 10 days"
start_tls 2
expect expires_in_2_days "$port" 2 "within 5 days"
expect closed_port "$(free_port)" 1 "No certificate received"

port=$(free_port)
python3 -m http.server --bind 127.0.0.1 --directory "$dir" "$port" >/dev/null 2>&1 &
pids+=($!)
wait_for_port "$port"
expect no_tls "$port" 1 "No certificate received"

start_tls 365 -Verify 1 -verify_return_error -tls1_2
expect client_certificate_required_tls1_2 "$port" 0 "is valid until"
start_tls 2 -Verify 1 -verify_return_error -tls1_3
expect client_certificate_required_tls1_3 "$port" 2 "within 5 days"

exit "$failed"
