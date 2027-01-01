#!/bin/sh
# First launch or repeatable update for AibotOps Community (R34 / V1.0.7).
set -eu
cd "$(dirname "$0")/.."
prebuilt=0
rollback=0
for arg do
    case "$arg" in
        --waf) echo "Note: WAF management is now built into the unified console; starting normally." >&2 ;;
        --prebuilt) prebuilt=1 ;;
        --rollback) rollback=1 ;;
        *) echo "Usage: sh scripts/start.sh [--prebuilt] [--rollback]" >&2; exit 2 ;;
    esac
done

docker compose version >/dev/null
docker info >/dev/null 2>&1 || { echo 'Docker daemon unavailable.' >&2; exit 1; }
export CE_IMAGE_REPO="${CE_IMAGE_REPO:-aibotops-community}"
export CE_PORT="${CE_PORT:-8180}"
case "$CE_IMAGE_REPO" in *[!a-z0-9._-]*|[.-]*) echo 'Use a local image repository name.' >&2; exit 2;; esac
image="$CE_IMAGE_REPO:local"
previous="$CE_IMAGE_REPO:previous"
docker compose -f compose.yaml config --quiet
running=$(docker compose -f compose.yaml ps -q community)
old=''
if [ -n "$running" ]; then
    old=$(docker inspect -f '{{.Image}}' "$running")
fi
if [ "$rollback" = 1 ]; then
    docker image inspect "$previous" >/dev/null
    docker tag "$previous" "$image"
elif [ "$prebuilt" = 1 ]; then
    test -f frontend/dist/index.html || { echo 'Build frontend/dist first.' >&2; exit 1; }
    docker compose -f compose.yaml build --build-arg FRONTEND=prebuilt community
else
    docker compose -f compose.yaml build community
fi
if [ "$rollback" = 0 ] && [ -n "$old" ] && [ "$old" != "$(docker image inspect -f '{{.Id}}' "$image")" ]; then
    docker tag "$old" "$previous"
fi
launch() {
docker compose -f compose.yaml up -d --no-build --wait --wait-timeout 120 || return 1
docker compose -f compose.yaml exec -T community python3 -B - <<'PY'
import json, time, urllib.request
for _ in range(25):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2) as r:
            d = json.loads(r.read())
            if d.get('status') == 'ok':
                break
    except OSError:
        pass
    time.sleep(1)
else:
    raise SystemExit('Console API not ready. Check docker compose logs community')
with urllib.request.urlopen('http://127.0.0.1:8000/', timeout=3) as r:
    if r.status != 200 or b'AibotOps' not in r.read():
        raise SystemExit('Console frontend not ready.')
PY
}
if ! launch; then
    if [ -n "$old" ]; then
        echo 'Update failed. Restoring the previous image without reverting volumes.' >&2
        docker tag "$old" "$image"
        launch || { echo 'Recovery failed. Inspect compose logs.' >&2; exit 1; }
    fi
    exit 1
fi
if [ "$rollback" = 1 ]; then echo 'Restored previous local image. Data volume unchanged.'; fi
echo "Console ready: http://127.0.0.1:${CE_PORT}/"
echo "First-time setup: open the console and click Register to create the initial administrator account."
