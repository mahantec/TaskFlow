"""SQLite backup helper used by the local API."""
import sqlite3
from datetime import datetime
from pathlib import Path


def create_backup(database: Path, directory: Path) -> Path:
    if not database.exists():
        raise FileNotFoundError("The application database does not exist yet.")
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    destination = directory / f"focusflow-{stamp}.sqlite3"
    with sqlite3.connect(database) as source, sqlite3.connect(destination) as target:
        source.backup(target)
    return destination
