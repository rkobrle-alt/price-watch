"""Bounded weekly database care without deleting source observations."""

import gzip
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta


def _write(file, data):
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), "utf8")
    tmp.replace(file)


def _maintain(path, now):
    folder = path.parent / "automatic-care"
    folder.mkdir(exist_ok=True)
    file = folder / "status.json"
    previous = json.loads(file.read_text("utf8")) if file.exists() else {}
    size = path.stat().st_size
    stats = dict(size=size, growth=size - previous.get("size", size))
    if previous and now < datetime.fromisoformat(previous["at"]) + timedelta(days=7):
        return {**previous, **stats}
    if shutil.disk_usage(folder).free < size * 3 + 128 * 1024**2:
        return dict(**stats, status="space")
    temp = folder / "backup.tmp"
    archive = folder / "archive.tmp"
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
            with closing(sqlite3.connect(temp)) as copy:
                db.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Database integrity check failed")
                count = 0
                cutoff = now - timedelta(days=90)
                with gzip.open(archive, "wb", compresslevel=3) as out:
                    for raw, in copy.execute("SELECT snapshot FROM observations ORDER BY sequence"):
                        if datetime.fromisoformat(json.loads(raw)["timestamp"]) < cutoff:
                            out.write(raw.encode("utf8") + b"\n")
                            count += 1
            with gzip.open(archive, "rb") as stream:
                if sum(1 for _ in stream) != count:
                    raise ValueError("Archive verification failed")
            temp.replace(folder / "catalog.sqlite3")
            archive.replace(folder / "history.jsonl.gz")
            db.execute("PRAGMA optimize").fetchall()
            db.commit()
        result = dict(**stats, status="ok", archived=count, at=now.isoformat())
        _write(file, result)
        return result
    finally:
        temp.unlink(missing_ok=True)
        archive.unlink(missing_ok=True)
