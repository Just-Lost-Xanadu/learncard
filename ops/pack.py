"""Run after npm run build. Include only the runtime files and frontend build."""
from io import BytesIO
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]


def pack():
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("Build frontend/dist first")
    dest = ROOT / "learncard-cloud.tar.gz"
    with tarfile.open(dest, "w:gz") as archive:
        def add(path, name):
            if path.is_symlink() or not path.is_file():
                raise ValueError(path)
            if path.suffix in {".yml", ".sh", ".conf"}:
                data = path.read_bytes().replace(b"\r\n", b"\n")
                info = archive.gettarinfo(str(path), arcname=name)
                info.size = len(data)
                archive.addfile(info, BytesIO(data))
            else:
                archive.add(path, arcname=name, recursive=False)

        for file in ("docker-compose.yml", "start.sh", "backup.sh"):
            add(ROOT / "ops" / file, file)
        add(ROOT / "LICENSE", "LICENSE")
        add(ROOT / "frontend/nginx.conf", "frontend/nginx.template")
        for file in ("Dockerfile", "requirements.txt", "alembic.ini"):
            add(ROOT / "backend" / file, "backend/" + file)
        for directory in ("backend/app", "backend/migrations", "frontend/dist"):
            for path in sorted((ROOT / directory).rglob("*")):
                if path.is_dir() or any(p.startswith(".") for p in path.relative_to(ROOT).parts):
                    continue
                if directory.startswith("backend") and path.suffix not in {".py", ".mako"}:
                    continue
                add(path, path.relative_to(ROOT).as_posix())
    print(dest)


if __name__ == "__main__":
    pack()
