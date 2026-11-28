"""Собирает архив kulman-deploy.tar.gz для загрузки на сервер.

    .venv\\Scripts\\python.exe deploy\\pack.py

В архив попадают код, requirements.txt, .env (с токеном!) и копия базы data/bot.db.
Не отправляй этот архив другим людям: в нём токен бота и твои данные.
"""
import io
import sqlite3
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "kulman-deploy.tar.gz"
INCLUDE = ["bot", "deploy", "requirements.txt", "README.md", ".env"]
SKIP_DIRS = {"__pycache__"}


def _filter(info: tarfile.TarInfo):
    if any(part in SKIP_DIRS for part in Path(info.name).parts):
        return None
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    if info.isfile():
        info.mode = 0o755 if info.name.endswith(".sh") else 0o644
    elif info.isdir():
        info.mode = 0o755
    return info


def main() -> None:
    env = ROOT / ".env"
    if not env.exists() or "BOT_TOKEN=" not in env.read_text(encoding="utf-8-sig"):
        sys.exit("Нет файла .env с BOT_TOKEN — сначала заполни его.")
    with tarfile.open(OUT, "w:gz") as tar:
        for name in INCLUDE:
            path = ROOT / name
            if path.exists():
                tar.add(path, arcname=f"kulman/{name}", filter=_filter)
        db = ROOT / "data" / "bot.db"
        if db.exists():
            # Безопасная копия: учитывает незаписанные изменения из bot.db-wal.
            with tempfile.TemporaryDirectory() as tmp:
                copy = Path(tmp) / "bot.db"
                src, dst = sqlite3.connect(db), sqlite3.connect(copy)
                with dst:
                    src.backup(dst)
                src.close()
                dst.close()
                tar.add(copy, arcname="kulman/data/bot.db", filter=_filter)
    size = OUT.stat().st_size / 1024
    print(f"Готово: {OUT} ({size:.0f} КБ)")
    print("Не отправляй этот файл другим людям — в нём токен бота.")


if __name__ == "__main__":
    main()
