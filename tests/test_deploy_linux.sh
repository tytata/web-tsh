#!/usr/bin/env bash
set -Eeuo pipefail

repository_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
test_root="$(mktemp -d)"
if [[ "${KEEP_TEST_ARTIFACTS:-0}" == "1" ]]; then
    trap 'printf "Test artifacts: %s\n" "$test_root"' EXIT
else
    trap 'rm -rf -- "$test_root"' EXIT
fi

make_fixture() {
    local name="$1"
    local fixture="$test_root/$name"
    mkdir -p "$fixture/project" "$fixture/caddy" "$fixture/bin"
    cp -- "$repository_root/deploy-linux.sh" \
        "$repository_root/docker-compose.linux.yml" \
        "$repository_root/.env.linux.example" \
        "$fixture/project/"
    cat >"$fixture/caddy/docker-compose.yml" <<'EOF'
services:
  caddy:
    image: caddy:2
EOF
    cat >"$fixture/caddy/Caddyfile" <<'EOF'
https://{$PUBLIC_HOSTNAME}:8443 {
    @auth_core path /api/v1 /api/v1/* /user-management /user-management/*
    handle @auth_core {
        reverse_proxy api:8000
    }
}

https://{$PUBLIC_HOSTNAME} {
    reverse_proxy web:3000
}
EOF
    cat >"$fixture/bin/docker" <<'EOF'
#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\n' "$*" >>"$FAKE_DOCKER_LOG"

if [[ "$1" == "info" ]]; then
    exit 0
fi

if [[ "$1" == "network" && "$2" == "inspect" ]]; then
    exit 0
fi

if [[ "$1" == "inspect" ]]; then
    template="$3"
    if [[ "$template" == *"NetworkSettings.Networks"* ]]; then
        printf 'shared-network\n'
    elif [[ "$template" == *".Config.Env"* ]]; then
        printf 'PUBLIC_HOSTNAME=hoctruongsinhhoc.ddns.net\n'
    elif [[ "$template" == *".State.Health.Status"* ]]; then
        if [[ "${FAKE_HEALTH_FAIL:-0}" == "1" ]]; then
            printf 'unhealthy\n'
        else
            if [[ "${FAKE_EXPECT_OLD_CADDY:-1}" == "1" ]] &&
                grep -Fq 'reverse_proxy web:8000' "$FAKE_CADDYFILE"; then
                printf 'Caddy changed before web health check.\n' >&2
                exit 1
            fi
            printf 'healthy\n'
        fi
    else
        printf 'Unexpected docker inspect template: %s\n' "$template" >&2
        exit 1
    fi
    exit 0
fi

if [[ "$1" == "compose" ]]; then
    if [[ " $* " == *" version "* ]]; then
        printf 'Docker Compose version fixture\n'
        exit 0
    fi
    if [[ " $* " == *" ps -q caddy "* ]]; then
        printf 'caddy-container\n'
        exit 0
    fi
    if [[ " $* " == *" ps -q web "* ]]; then
        printf 'web-container\n'
        exit 0
    fi
    if [[ " $* " == *" caddy validate "* ]]; then
        if [[ "${FAKE_CADDY_VALIDATE_FAIL:-0}" == "1" ]]; then
            exit 1
        fi
        grep -Fq 'reverse_proxy web:8000' "$FAKE_CADDYFILE"
        grep -Fq 'reverse_proxy api:8000' "$FAKE_CADDYFILE"
        exit
    fi
    if [[ " $* " == *" caddy reload "* ]]; then
        if [[ "${FAKE_CADDY_RELOAD_FAIL:-0}" == "1" ]]; then
            exit 1
        fi
        exit 0
    fi
    if [[ " $* " == *" config --quiet "* ]]; then
        exit 0
    fi
    if [[ " $* " == *" up --build -d web "* ]]; then
        if [[ -n "${ADMIN_INITIAL_PASSWORD:-}" ]]; then
            printf 'bootstrap-password-present\n' >>"$FAKE_PASSWORD_STATE"
        else
            printf 'bootstrap-password-empty\n' >>"$FAKE_PASSWORD_STATE"
        fi
        exit 0
    fi
    if [[ " $* " == *" up -d --force-recreate web "* ]]; then
        if [[ -n "${ADMIN_INITIAL_PASSWORD:-}" ]]; then
            printf 'bootstrap-password-present\n' >>"$FAKE_PASSWORD_STATE"
        else
            printf 'bootstrap-password-empty\n' >>"$FAKE_PASSWORD_STATE"
        fi
        exit 0
    fi
fi

printf 'Unexpected fake docker command: %s\n' "$*" >&2
exit 1
EOF
    cat >"$fixture/bin/sleep" <<'EOF'
#!/usr/bin/env bash
:
EOF
    chmod +x "$fixture/bin/docker" "$fixture/bin/sleep"
    printf '%s\n' "$fixture"
}

run_deploy() {
    local fixture="$1"
    local status_file="$fixture/status"
    local output_file="$fixture/output"
    local password="${2-Linux-test-password-2026}"
    local extra_env="${3:-}"
    local use_saved_path="${4:-0}"

    python3 - "$fixture/project/deploy-linux.sh" \
        "$fixture/caddy/docker-compose.yml" "$fixture/bin" \
        "$fixture/caddy/Caddyfile" "$fixture/docker.log" \
        "$fixture/password-state" "$status_file" "$output_file" \
        "$password" "$extra_env" "$use_saved_path" <<'PY'
import os
import pty
import select
import subprocess
import sys
import time

(
    script,
    caddy_compose,
    fake_bin,
    caddyfile,
    docker_log,
    password_state,
    status_file,
    output_file,
    password,
    extra_env,
    use_saved_path,
) = sys.argv[1:]
environment = os.environ.copy()
environment["PATH"] = fake_bin + os.pathsep + environment["PATH"]
environment["FAKE_CADDYFILE"] = caddyfile
environment["FAKE_DOCKER_LOG"] = docker_log
environment["FAKE_PASSWORD_STATE"] = password_state
for item in extra_env.split():
    name, value = item.split("=", 1)
    environment[name] = value

master, slave = pty.openpty()
process = subprocess.Popen(
    ["bash", script] if use_saved_path == "1" else [
        "bash", script, "--caddy-compose", caddy_compose
    ],
    stdin=slave,
    stdout=slave,
    stderr=slave,
    env=environment,
    close_fds=True,
)
os.close(slave)
output = bytearray()
password_sent = False
confirmation_sent = False
deadline = time.monotonic() + 30

while process.poll() is None:
    if time.monotonic() > deadline:
        process.kill()
        raise SystemExit("Deployment fixture timed out.")
    readable, _, _ = select.select([master], [], [], 0.1)
    if not readable:
        continue
    try:
        chunk = os.read(master, 4096)
    except OSError:
        break
    if not chunk:
        break
    output.extend(chunk)
    if b"Initial admin password: " in output and not password_sent:
        time.sleep(0.1)
        os.write(master, password.encode() + b"\n")
        password_sent = True
    if b"Confirm initial admin password: " in output and not confirmation_sent:
        time.sleep(0.1)
        os.write(master, password.encode() + b"\n")
        confirmation_sent = True

while True:
    readable, _, _ = select.select([master], [], [], 0)
    if not readable:
        break
    try:
        chunk = os.read(master, 4096)
    except OSError:
        break
    if not chunk:
        break
    output.extend(chunk)

return_code = process.wait()
os.close(master)
open(output_file, "wb").write(output)
open(status_file, "w", encoding="ascii").write(str(return_code))
PY
}

success_fixture="$(make_fixture success)"
run_deploy "$success_fixture"
[[ "$(cat "$success_fixture/status")" == "0" ]]
grep -Fq 'https://hoctruongsinhhoc.ddns.net/' "$success_fixture/output"
grep -Fq 'https://hoctruongsinhhoc.ddns.net:8000/' "$success_fixture/output"
if grep -Fq 'Linux-test-password-2026' "$success_fixture/output" \
    "$success_fixture/docker.log"; then
    printf 'Bootstrap password was written to output or Docker command logs.\n' >&2
    exit 1
fi
[[ "$(cat "$success_fixture/password-state")" == \
    $'bootstrap-password-present\nbootstrap-password-empty' ]]
grep -Fq 'reverse_proxy web:8000' "$success_fixture/caddy/Caddyfile"
grep -Fq 'reverse_proxy api:8000' "$success_fixture/caddy/Caddyfile"
grep -Fq 'https://{$PUBLIC_HOSTNAME}:8443' "$success_fixture/caddy/Caddyfile"
[[ -f "$success_fixture/project/.env.linux" ]]
grep -Eq '^APP_SECRET_KEY=.{32,}$' "$success_fixture/project/.env.linux"
grep -Fqx "CADDY_COMPOSE_FILE=$success_fixture/caddy/docker-compose.yml" \
    "$success_fixture/project/.env.linux"
grep -Fq 'CADDY_NETWORK=shared-network' "$success_fixture/project/.env.linux"
[[ "$(stat -c '%a' "$success_fixture/project/.env.linux")" == "600" ]]
if grep -q '^ADMIN_INITIAL_PASSWORD=' "$success_fixture/project/.env.linux"; then
    printf 'Bootstrap password must not be stored in .env.linux.\n' >&2
    exit 1
fi
find "$success_fixture/caddy" -maxdepth 1 -name 'Caddyfile.backup.*' -print -quit |
    grep -q .
backup_count="$(find "$success_fixture/caddy" -maxdepth 1 -name 'Caddyfile.backup.*' | wc -l)"
run_deploy "$success_fixture" "" "FAKE_EXPECT_OLD_CADDY=0" "1"
[[ "$(cat "$success_fixture/status")" == "0" ]]
[[ "$(find "$success_fixture/caddy" -maxdepth 1 -name 'Caddyfile.backup.*' | wc -l)" == "$backup_count" ]]
if grep -Eq '^[[:space:]]*ports:' "$repository_root/docker-compose.linux.yml"; then
    printf 'Linux web Compose file must not publish host ports.\n' >&2
    exit 1
fi

preserve_fixture="$(make_fixture preserve-existing-env)"
existing_secret="existing-secret-that-is-long-enough-for-the-application"
printf 'APP_SECRET_KEY=%s\nCADDY_NETWORK=shared-network\n' "$existing_secret" \
    >"$preserve_fixture/project/.env.linux"
chmod 600 "$preserve_fixture/project/.env.linux"
run_deploy "$preserve_fixture"
grep -Fqx "APP_SECRET_KEY=$existing_secret" "$preserve_fixture/project/.env.linux"

validation_fixture="$(make_fixture validation-failure)"
original_caddyfile="$(cat "$validation_fixture/caddy/Caddyfile")"
run_deploy "$validation_fixture" "Linux-test-password-2026" \
    "FAKE_CADDY_VALIDATE_FAIL=1"
if [[ "$(cat "$validation_fixture/status")" == "0" ]]; then
    printf 'Deployment unexpectedly succeeded after Caddy validation failed.\n' >&2
    exit 1
fi
[[ "$(cat "$validation_fixture/caddy/Caddyfile")" == "$original_caddyfile" ]]
grep -Fq 'Caddy rejected the updated configuration.' "$validation_fixture/output"

reload_fixture="$(make_fixture reload-failure)"
original_caddyfile="$(cat "$reload_fixture/caddy/Caddyfile")"
run_deploy "$reload_fixture" "Linux-test-password-2026" \
    "FAKE_CADDY_RELOAD_FAIL=1"
if [[ "$(cat "$reload_fixture/status")" == "0" ]]; then
    printf 'Deployment unexpectedly succeeded after Caddy reload failed.\n' >&2
    exit 1
fi
[[ "$(cat "$reload_fixture/caddy/Caddyfile")" == "$original_caddyfile" ]]
grep -Fq 'Caddy could not reload the updated configuration.' "$reload_fixture/output"

printf 'Linux deployment launcher tests passed.\n'
