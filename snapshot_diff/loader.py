"""Load table snapshots from CSV, JSON, or JSONL files.

A snapshot is just a list of row dicts plus the ordered list of column
names seen in the file. Keeping loading separate from diffing means the
diff engine can be unit-tested with plain in-memory rows.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Snapshot:
    rows: list[dict]
    columns: list[str]
    source: str = ""


def _columns_of(rows: list[dict]) -> list[str]:
    """Ordered union of keys across rows (first-seen order)."""
    seen: dict[str, None] = {}
    for row in rows:
        for key in row:
            seen.setdefault(key, None)
    return list(seen)


def load_snapshot(path: str | Path) -> Snapshot:
    """Load a snapshot from a .csv, .json (array of objects), or .jsonl file."""
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                return Snapshot(rows=[], columns=[], source=str(path))
            rows = [dict(row) for row in reader]
            return Snapshot(rows=rows, columns=list(reader.fieldnames), source=str(path))

    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise ValueError(f"{path}: expected a JSON array of objects")
        return Snapshot(rows=data, columns=_columns_of(data), source=str(path))

    if suffix in (".jsonl", ".ndjson"):
        rows = []
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{lineno}: expected a JSON object per line")
            rows.append(row)
        return Snapshot(rows=rows, columns=_columns_of(rows), source=str(path))

    raise ValueError(
        f"Unsupported snapshot format {suffix!r} for {path}; use .csv, .json, or .jsonl"
    )
