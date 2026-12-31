#!/bin/sh
# First launch or repeatable update. Never print the admin password.
set -eu
cd "$(dirname "$0")/.."
waf=0
prebuilt=0
for arg do
    case "$arg" in
        --waf) waf=1 ;;
        --prebuilt) prebuilt=1 ;;
        *) echo "Usage: sh scripts/start.sh [--waf] [--prebuilt]" >&2; exit 2 ;;
    esac
done

docker compose version >/dev/null
docker info >/dev/null 2>&1 || { echo 'Docker daemon unavailable.' >&2; exit 1; }
mkdir -p keys
if [ -z "${CE_ADMIN_SECRET:-}" ] && [ ! -e .env ]; then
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
docker compose "$@" config --quiet
if [ "$prebuilt" = 1 ]; then
    test -f frontend/dist/index.html || { echo 'Build frontend/dist first.' >&2; exit 1; }
    docker compose "$@" build --build-arg FRONTEND=prebuilt community
else
    docker compose "$@" build community
fi
docker compose "$@" up -d --no-build --wait --wait-timeout 120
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
if [ "$waf" = 1 ]; then
    echo "WAF demo: http://$(docker compose "$@" port gateway 8080)"
fi
