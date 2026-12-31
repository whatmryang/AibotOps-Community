#!/bin/sh
# First launch or repeatable update. Never print the admin password.
set -eu
cd "$(dirname "$0")/.."
waf=0
prebuilt=0
rollback=0
for arg do
    case "$arg" in
        --waf) waf=1 ;;
        --prebuilt) prebuilt=1 ;;
        --rollback) rollback=1 ;;
        *) echo "Usage: sh scripts/start.sh [--waf] [--prebuilt] [--rollback]" >&2; exit 2 ;;
    esac
done

docker compose version >/dev/null
docker info >/dev/null 2>&1 || { echo 'Docker daemon unavailable.' >&2; exit 1; }
mkdir -p keys
if [ -z "${CE_ADMIN_SECRET:-}" ] && [ ! -e .env ]; then
    [ "$rollback" = 0 ] || { echo 'Missing existing .env or CE_ADMIN_SECRET.' >&2; exit 1; }
    (
        umask 077
        secret=$(openssl rand -hex 32)
        [ "${#secret}" -eq 64 ]
        set -C
        printf 'CE_ADMIN_SECRET=%s\n' "$secret" > .env
    )
    echo 'Created .env with a random CE_ADMIN_SECRET. Keep this file private.'
fi
set -- -f compose.yaml
if [ "$waf" = 1 ]; then set -- "$@" -f compose.waf.yaml; fi
export CE_IMAGE_REPO="${CE_IMAGE_REPO:-aibotops-community}"
case "$CE_IMAGE_REPO" in *[!a-z0-9._-]*|[.-]*) echo 'Use a local image repository name.' >&2; exit 2;; esac
image="$CE_IMAGE_REPO:local"
previous="$CE_IMAGE_REPO:previous"
docker compose "$@" config --quiet
running=$(docker compose "$@" ps -q community)
old=''
if [ -n "$running" ]; then
    old=$(docker inspect -f '{{.Image}}' "$running")
    if [ "$waf" = 0 ] && [ -n "$(docker compose -f compose.yaml -f compose.waf.yaml ps -q policy)" ]; then
        echo 'This stack includes WAF. Repeat with --waf.' >&2
        exit 1
    fi
fi
if [ "$rollback" = 1 ]; then
    docker image inspect "$previous" >/dev/null
    docker tag "$previous" "$image"
elif [ "$prebuilt" = 1 ]; then
    test -f frontend/dist/index.html || { echo 'Build frontend/dist first.' >&2; exit 1; }
    docker compose "$@" build --build-arg FRONTEND=prebuilt community
else
    docker compose "$@" build community
fi
if [ "$rollback" = 0 ] && [ -n "$old" ] && [ "$old" != "$(docker image inspect -f '{{.Id}}' "$image")" ]; then
    docker tag "$old" "$previous"
fi
launch() {
docker compose "$@" up -d --no-build --wait --wait-timeout 120 || return 1
docker compose "$@" exec -T community python - <<'PY'
import time
from urllib.request import Request, build_opener, ProxyHandler
from urllib.parse import urlsplit
from os import environ

opener = build_opener(ProxyHandler({}))
req = Request('http://127.0.0.1:8180/', headers={'Host': urlsplit(environ['CE_ORIGIN']).netloc})
for attempt in range(20):
    try:
        with opener.open(req, timeout=2) as response:
            if response.status == 200 and b'AibotOps' in response.read():
                break
    except OSError:
        pass
    time.sleep(1)
else:
    raise SystemExit('Console not ready. Check docker compose logs community')
print('Console:', environ['CE_ORIGIN'])
PY
}
if ! launch "$@"; then
    if [ -n "$old" ]; then
        echo 'Update failed. Restoring the running image without reverting volumes.' >&2
        docker tag "$old" "$image"
        launch "$@" || { echo 'Recovery failed. Inspect compose logs.' >&2; exit 1; }
    fi
    exit 1
fi
if [ "$rollback" = 1 ]; then echo 'Restored previous local image. Database volumes unchanged.'; fi
if [ "$waf" = 1 ]; then
    echo "WAF demo: http://$(docker compose "$@" port gateway 8080)"
fi
