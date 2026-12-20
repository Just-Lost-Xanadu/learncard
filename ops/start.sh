#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [ ! -e .env ]; then
    python3 - <<'PY'
import secrets
with open(".env", "x") as f:
    print("POSTGRES_PASSWORD=" + secrets.token_hex(24), file=f)
    print("JWT_SECRET=" + secrets.token_hex(48), file=f)
    print("LLM_API_KEY=", file=f)
PY
fi
chmod 600 .env
docker compose config -q
docker compose build backend
docker compose up -d --no-build --wait --wait-timeout 180 worker
# 先启动内部服务，再为仅监听回环地址的前端生成可信网关配置。
gw=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}' "$(docker compose ps -q backend)")
[[ "$gw" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo '无法识别唯一 IPv4 网关' >&2; exit 1; }
sed "/^server {/a\    set_real_ip_from $gw;\n    real_ip_header X-Forwarded-For;" frontend/nginx.template > frontend/nginx.conf
docker compose run --rm --no-deps frontend nginx -t
docker compose up -d --no-build --wait --wait-timeout 180 frontend
docker compose exec -T frontend nginx -s reload
docker compose ps
curl -fsS --retry 6 --retry-connrefused --retry-delay 2 http://127.0.0.1:5173/api/health
echo
