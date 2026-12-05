#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

script_directory="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
compose_file="$script_directory/docker-compose.linux.yml"
environment_file="$script_directory/.env.linux"
project_name="enrollment-web-linux"
caddy_compose_file="${CADDY_COMPOSE_FILE:-}"
caddy_candidate=""
caddy_backup=""
caddy_file=""
caddy_directory=""
caddy_file_changed=0
bootstrap_container_may_have_password=0
unset ADMIN_INITIAL_PASSWORD

fail() {
    printf 'Linux web deployment failed: %s\n' "$*" >&2
    exit 1
}

usage() {
    printf 'Usage: %s [--caddy-compose PATH]\n' "${0##*/}"
    printf '       CADDY_COMPOSE_FILE=PATH %s\n' "${0##*/}"
}

while (($#)); do
    case "$1" in
        --caddy-compose)
            (($# >= 2)) || fail "--caddy-compose requires a path."
            caddy_compose_file="$2"
            shift 2
            ;;
        --help|-h)
            usage
            exit 0
            ;;
        *)
            usage >&2
            fail "Unknown argument: $1"
            ;;
    esac
done

command -v python3 >/dev/null 2>&1 ||
    fail "Python 3 is required to read and write deployment configuration."
if [[ -z "$caddy_compose_file" && -f "$environment_file" ]]; then
    caddy_compose_file="$(
        python3 - "$environment_file" <<'PY'
import sys
from pathlib import Path

matches = [
    line.split("=", 1)[1].strip()
    for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    if line.startswith("CADDY_COMPOSE_FILE=")
]
if len(matches) > 1:
    raise SystemExit("The Linux environment file has duplicate CADDY_COMPOSE_FILE entries.")
if matches:
    print(matches[0])
PY
    )" || fail "Could not read CADDY_COMPOSE_FILE from .env.linux."
fi

[[ -n "$caddy_compose_file" ]] ||
    fail "Provide --caddy-compose PATH on first run; the path is saved for later runs."
[[ -f "$caddy_compose_file" ]] ||
    fail "Caddy Compose file does not exist: $caddy_compose_file"

caddy_directory="$(cd -- "$(dirname -- "$caddy_compose_file")" && pwd)"
caddy_compose_file="$caddy_directory/$(basename -- "$caddy_compose_file")"
caddy_file="$caddy_directory/Caddyfile"
[[ -f "$caddy_file" ]] ||
    fail "Expected Caddyfile beside the Compose file: $caddy_file"
[[ -f "$compose_file" ]] || fail "Missing Linux Compose file: $compose_file"
[[ -f "$script_directory/.env.linux.example" ]] ||
    fail "Missing environment template: $script_directory/.env.linux.example"

command -v docker >/dev/null 2>&1 ||
    fail "Docker Engine was not found. Install Docker Engine and the Compose plugin, then retry."
docker compose version >/dev/null 2>&1 ||
    fail "Docker Compose v2 is unavailable. Install or enable the Compose plugin, then retry."
docker info >/dev/null 2>&1 ||
    fail "Docker Engine is not running or this user cannot access it."

caddy_compose() {
    docker compose \
        --project-directory "$caddy_directory" \
        --file "$caddy_compose_file" \
        "$@"
}

if [[ ! -e "$environment_file" ]]; then
    cp -- "$script_directory/.env.linux.example" "$environment_file"
fi
chmod 600 "$environment_file"
if grep -Eq '^[[:space:]]*ADMIN_INITIAL_PASSWORD[[:space:]]*=[[:space:]]*[^[:space:]#]' "$environment_file"; then
    fail "Do not store ADMIN_INITIAL_PASSWORD in .env.linux; remove it and rerun."
fi
python3 - "$environment_file" "$caddy_compose_file" <<'PY'
import os
import stat
import sys
import tempfile
from pathlib import Path

path = Path(sys.argv[1])
caddy_compose_file = sys.argv[2]
lines = path.read_text(encoding="utf-8").splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith("CADDY_COMPOSE_FILE=")]
if len(matches) > 1:
    raise SystemExit("The Linux environment file has duplicate CADDY_COMPOSE_FILE entries.")
replacement = f"CADDY_COMPOSE_FILE={caddy_compose_file}"
if matches:
    lines[matches[0]] = replacement
else:
    lines.append(replacement)

fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as temporary_file:
        temporary_file.write("\n".join(lines) + "\n")
        temporary_file.flush()
        os.fsync(temporary_file.fileno())
    os.chmod(temporary_name, stat.S_IRUSR | stat.S_IWUSR)
    os.replace(temporary_name, path)
except BaseException:
    try:
        os.unlink(temporary_name)
    except FileNotFoundError:
        pass
    raise
PY

app_secret_key="$(
    python3 - "$environment_file" <<'PY'
import os
import secrets
import stat
import sys
import tempfile
from pathlib import Path

path = Path(sys.argv[1])
lines = path.read_text(encoding="utf-8").splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith("APP_SECRET_KEY=")]
if len(matches) > 1:
    raise SystemExit("The Linux environment file has duplicate APP_SECRET_KEY entries.")

if matches:
    index = matches[0]
    value = lines[index].split("=", 1)[1].strip()
else:
    index = len(lines)
    value = ""

if value in ("", "replace-with-a-long-random-secret"):
    value = secrets.token_urlsafe(48)
    replacement = f"APP_SECRET_KEY={value}"
    if matches:
        lines[index] = replacement
    else:
        lines.append(replacement)

if len(value) < 32 or any(char.isspace() for char in value):
    raise SystemExit("APP_SECRET_KEY must contain at least 32 non-whitespace characters.")

fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as temporary_file:
        temporary_file.write("\n".join(lines) + "\n")
        temporary_file.flush()
        os.fsync(temporary_file.fileno())
    os.chmod(temporary_name, stat.S_IRUSR | stat.S_IWUSR)
    os.replace(temporary_name, path)
except BaseException:
    try:
        os.unlink(temporary_name)
    except FileNotFoundError:
        pass
    raise

print(value)
PY
)" || fail "Could not read or generate APP_SECRET_KEY."
export APP_SECRET_KEY="$app_secret_key"
unset app_secret_key

caddy_container_id="$(caddy_compose ps -q caddy)" ||
    fail "Could not inspect the existing Caddy Compose service."
[[ -n "$caddy_container_id" ]] ||
    fail "The existing Caddy service is not running. Start it before deploying the web app."

mapfile -t caddy_networks < <(
    docker inspect \
        --format '{{range $name, $network := .NetworkSettings.Networks}}{{println $name}}{{end}}' \
        "$caddy_container_id"
)
((${#caddy_networks[@]} > 0)) ||
    fail "Could not determine the Docker network used by the existing Caddy service."

configured_caddy_network="$(
    python3 - "$environment_file" <<'PY'
import sys
from pathlib import Path

for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    if line.startswith("CADDY_NETWORK="):
        print(line.split("=", 1)[1].strip())
        break
PY
)" || fail "Could not read CADDY_NETWORK from the Linux environment file."
if [[ -z "${CADDY_NETWORK:-}" && -n "$configured_caddy_network" ]]; then
    CADDY_NETWORK="$configured_caddy_network"
fi

if [[ -z "${CADDY_NETWORK:-}" ]]; then
    ((${#caddy_networks[@]} == 1)) ||
        fail "Caddy uses multiple networks; set CADDY_NETWORK to the network shared with its upstreams."
    CADDY_NETWORK="${caddy_networks[0]}"
fi
printf '%s\n' "${caddy_networks[@]}" | grep -Fqx -- "$CADDY_NETWORK" ||
    fail "CADDY_NETWORK is not attached to the existing Caddy service."
docker network inspect "$CADDY_NETWORK" >/dev/null 2>&1 ||
    fail "The existing Caddy network is unavailable: $CADDY_NETWORK"
export CADDY_NETWORK
python3 - "$environment_file" "$CADDY_NETWORK" <<'PY'
import os
import stat
import sys
import tempfile
from pathlib import Path

path = Path(sys.argv[1])
network = sys.argv[2]
lines = path.read_text(encoding="utf-8").splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith("CADDY_NETWORK=")]
if len(matches) > 1:
    raise SystemExit("The Linux environment file has duplicate CADDY_NETWORK entries.")
replacement = f"CADDY_NETWORK={network}"
if matches:
    lines[matches[0]] = replacement
else:
    lines.append(replacement)

fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as temporary_file:
        temporary_file.write("\n".join(lines) + "\n")
        temporary_file.flush()
        os.fsync(temporary_file.fileno())
    os.chmod(temporary_name, stat.S_IRUSR | stat.S_IWUSR)
    os.replace(temporary_name, path)
except BaseException:
    try:
        os.unlink(temporary_name)
    except FileNotFoundError:
        pass
    raise
PY

public_hostname=""
while IFS= read -r container_environment; do
    case "$container_environment" in
        PUBLIC_HOSTNAME=*)
            public_hostname="${container_environment#PUBLIC_HOSTNAME=}"
            ;;
    esac
done < <(
    docker inspect \
        --format '{{range .Config.Env}}{{println .}}{{end}}' \
        "$caddy_container_id"
)
[[ "$public_hostname" =~ ^[A-Za-z0-9.-]+$ ]] ||
    fail "Could not determine a valid PUBLIC_HOSTNAME from the running Caddy container."

web_compose() {
    docker compose \
        --project-directory "$script_directory" \
        --env-file "$environment_file" \
        --project-name "$project_name" \
        --file "$compose_file" \
        "$@"
}

web_compose config --quiet ||
    fail "Linux Docker Compose configuration is invalid."

if [[ ! -t 0 ]]; then
    fail "Run this launcher interactively to enter the initial admin password securely."
fi
printf 'Enter the initial admin password, or leave blank if the database is initialized.\n'
unset ADMIN_INITIAL_PASSWORD
read -r -s -p "Initial admin password: " ADMIN_INITIAL_PASSWORD
printf '\n'
if [[ -n "$ADMIN_INITIAL_PASSWORD" ]]; then
    ((${#ADMIN_INITIAL_PASSWORD} >= 12 && ${#ADMIN_INITIAL_PASSWORD} <= 1024)) ||
        fail "The initial admin password must contain 12 to 1024 characters."
    read -r -s -p "Confirm initial admin password: " password_confirmation
    printf '\n'
    if [[ "$ADMIN_INITIAL_PASSWORD" != "$password_confirmation" ]]; then
        unset password_confirmation ADMIN_INITIAL_PASSWORD
        fail "The passwords do not match."
    fi
    unset password_confirmation
fi
export ADMIN_INITIAL_PASSWORD

wait_for_web() {
    local timeout="${WEB_DEPLOY_READINESS_TIMEOUT_SECONDS:-180}"
    [[ "$timeout" =~ ^[1-9][0-9]*$ ]] ||
        fail "WEB_DEPLOY_READINESS_TIMEOUT_SECONDS must be a positive integer."
    local deadline=$((SECONDS + timeout))
    local container_id
    local health

    while ((SECONDS < deadline)); do
        container_id="$(web_compose ps -q web)" ||
            fail "Could not inspect the web service."
        if [[ -n "$container_id" ]]; then
            health="$(docker inspect --format '{{.State.Health.Status}}' "$container_id" 2>/dev/null || true)"
            [[ "$health" == "healthy" ]] && return 0
        fi
        sleep 2
    done
    return 1
}

restore_caddy_file() {
    [[ "$caddy_file_changed" -eq 1 ]] || return 0
    [[ -n "$caddy_backup" && -f "$caddy_backup" ]] || {
        printf 'Could not restore Caddyfile: backup is missing.\n' >&2
        return 1
    }

    if ! cat -- "$caddy_backup" > "$caddy_file"; then
        printf 'Could not restore the original Caddyfile from %s.\n' "$caddy_backup" >&2
        return 1
    fi
    if ! caddy_compose exec -T caddy caddy reload \
        --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1; then
        printf 'The original Caddyfile was restored, but Caddy could not reload it.\n' >&2
        return 1
    fi
    caddy_file_changed=0
    printf 'Restored the original Caddyfile; backup retained at %s.\n' "$caddy_backup" >&2
}

cleanup() {
    local exit_status=$?
    trap - EXIT
    unset ADMIN_INITIAL_PASSWORD APP_SECRET_KEY

    if [[ "$bootstrap_container_may_have_password" -eq 1 ]]; then
        if ! web_compose up -d --force-recreate web >/dev/null 2>&1; then
            printf 'Warning: could not recreate the web container with an empty bootstrap password.\n' >&2
        fi
    fi

    if [[ "$exit_status" -ne 0 && "$caddy_file_changed" -eq 1 ]]; then
        restore_caddy_file || printf 'Caddy rollback needs manual attention; see backup %s.\n' "$caddy_backup" >&2
    fi

    if [[ -n "$caddy_candidate" && -f "$caddy_candidate" ]]; then
        rm -f -- "$caddy_candidate"
    fi
    exit "$exit_status"
}
trap cleanup EXIT

if [[ -n "$ADMIN_INITIAL_PASSWORD" ]]; then
    bootstrap_container_may_have_password=1
fi
web_compose up --build -d web ||
    fail "Docker Compose could not build or start the web service."
wait_for_web ||
    fail "The web service did not become healthy. If this is a first deployment, provide the initial admin password and retry."

unset ADMIN_INITIAL_PASSWORD
web_compose up -d --force-recreate web ||
    fail "Could not recreate the web container with an empty bootstrap password."
bootstrap_container_may_have_password=0
wait_for_web ||
    fail "The web service did not become healthy after clearing the bootstrap password."

caddy_candidate="$(mktemp "${caddy_file}.candidate.XXXXXX")" ||
    fail "Could not create a temporary Caddyfile candidate."
patch_status="$(
    python3 - "$caddy_file" "$caddy_candidate" <<'PY'
import os
import re
import stat
import sys
from pathlib import Path

source = Path(sys.argv[1])
candidate = Path(sys.argv[2])
contents = source.read_text(encoding="utf-8")
site_pattern = re.compile(
    r"(?ms)^https://\{\$PUBLIC_HOSTNAME\}\s*\{(?P<body>.*?)^\}"
)
sites = list(site_pattern.finditer(contents))
if len(sites) != 1:
    raise SystemExit("Expected exactly one default HTTPS site in the Caddyfile.")

site = sites[0]
body = site.group("body")
old_upstreams = re.findall(r"(?m)^[ \t]*reverse_proxy[ \t]+web:3000[ \t]*$", body)
new_upstreams = re.findall(r"(?m)^[ \t]*reverse_proxy[ \t]+web:8000[ \t]*$", body)
if len(old_upstreams) == 1 and not new_upstreams:
    updated_body = re.sub(
        r"(?m)^([ \t]*reverse_proxy[ \t]+)web:3000([ \t]*)$",
        r"\g<1>web:8000\g<2>",
        body,
        count=1,
    )
    updated = contents[:site.start("body")] + updated_body + contents[site.end("body"):]
    status = "changed"
elif len(new_upstreams) == 1 and not old_upstreams:
    updated = contents
    status = "unchanged"
else:
    raise SystemExit(
        "Expected the default HTTPS site to contain exactly one web:3000 or web:8000 upstream."
    )

candidate.write_text(updated, encoding="utf-8")
os.chmod(candidate, stat.S_IMODE(source.stat().st_mode))
print(status)
PY
)" || fail "The Caddyfile does not have the expected default-site upstream."

if [[ "$patch_status" == "changed" ]]; then
    caddy_backup="$(mktemp "${caddy_file}.backup.XXXXXX")" ||
        fail "Could not create a Caddyfile backup."
    cp -p -- "$caddy_file" "$caddy_backup" ||
        fail "Could not preserve the original Caddyfile."
    caddy_file_changed=1
    cat -- "$caddy_candidate" > "$caddy_file" ||
        fail "Could not update the Caddyfile."
fi

caddy_compose exec -T caddy caddy validate \
    --config /etc/caddy/Caddyfile --adapter caddyfile ||
    fail "Caddy rejected the updated configuration."

caddy_compose exec -T caddy caddy reload \
    --config /etc/caddy/Caddyfile --adapter caddyfile ||
    fail "Caddy could not reload the updated configuration."

if [[ "$patch_status" == "changed" ]]; then
    caddy_file_changed=0
    printf 'Original Caddyfile backup retained at %s\n' "$caddy_backup"
fi

printf '\nWeb deployment is healthy: https://%s/\n' "$public_hostname"
printf 'The existing legacy endpoint https://%s:8000/ was left unchanged.\n' "$public_hostname"
printf 'View service status: docker compose --project-name %s -f %s ps\n' \
    "$project_name" "$compose_file"
