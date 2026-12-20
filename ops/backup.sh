#!/usr/bin/env bash
# 在发布目录执行。只读生产库和上传卷，恢复测试使用一次性离线容器。
set -euo pipefail
cd "$(dirname "$0")"
umask 077
base=/var/backups/learncard
mkdir -p "$base"
out=$(mktemp -d "$base/$(date -u +%Y%m%dT%H%M%SZ)-XXXX")
echo "path=$out"
docker compose exec -T postgres pg_dump -U learncard -d learncard -Fc --no-owner > "$out/db.dump"
docker compose exec -T backend tar -C /app -czf - uploads > "$out/uploads.tar.gz"
cd "$out"
tar -tzf uploads.tar.gz >/dev/null
sha256sum db.dump uploads.tar.gz > SHA256SUMS
sha256sum -c SHA256SUMS
docker run --rm -i --network none --user postgres --entrypoint sh postgres:16-alpine -ec '
d=$(mktemp -d)
cat > "$d/copy.dump"
initdb -D "$d/db" -A trust --no-locale -E UTF8 >/dev/null
pg_ctl -D "$d/db" -o "-k $d -h 127.0.0.1" -l "$d/log" -w start >/dev/null
export PGHOST="$d"
pg_restore -e -O -x -d postgres "$d/copy.dump"
psql -v ON_ERROR_STOP=1 -At -d postgres -c "select file_path from document where length(file_path)>0"
' < db.dump > filelist
python3 - <<'PY'
import tarfile
from pathlib import Path

files = [s.removeprefix('/app/') for s in Path('filelist').read_text().splitlines() if s]
with tarfile.open('uploads.tar.gz') as archive:
    names = {p.name for p in archive if p.isfile()}
missing = set(files) - names
print('Restored attachments:', len(files), 'missing:', len(missing))
if missing:
    raise SystemExit(1)
PY
echo VERIFIED > VERIFIED
