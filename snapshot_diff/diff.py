"""Core snapshot diffing: added / removed / changed rows by primary key."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .loader import Snapshot


@dataclass
class ChangedRow:
    key: dict
    changes: dict[str, tuple]  # column -> (old_value, new_value)


@dataclass
class DiffResult:
    key_columns: list[str]
    added: list[dict] = field(default_factory=list)
    removed: list[dict] = field(default_factory=list)
    changed: list[ChangedRow] = field(default_factory=list)
    unchanged_count: int = 0
    columns_added: list[str] = field(default_factory=list)
    columns_removed: list[str] = field(default_factory=list)
    before_count: int = 0
    after_count: int = 0

    @property
    def has_differences(self) -> bool:
        return bool(
            self.added or self.removed or self.changed
            or self.columns_added or self.columns_removed
        )

    @property
    def most_changed_columns(self) -> list[tuple[str, int]]:
        counter: Counter[str] = Counter()
        for row in self.changed:
            counter.update(row.changes.keys())
        return counter.most_common()

    def summary(self) -> dict:
        return {
            "key_columns": self.key_columns,
            "before_rows": self.before_count,
            "after_rows": self.after_count,
            "added": len(self.added),
            "removed": len(self.removed),
            "changed": len(self.changed),
            "unchanged": self.unchanged_count,
            "columns_added": self.columns_added,
            "columns_removed": self.columns_removed,
            "most_changed_columns": [
                {"column": col, "rows_changed": n}
                for col, n in self.most_changed_columns
            ],
        }


def _normalize(value, *, strip: bool, empty_as_null: bool, ignore_case: bool):
    if isinstance(value, str):
        if strip:
            value = value.strip()
        if empty_as_null and value == "":
            return None
        if ignore_case:
            value = value.casefold()
    return value


def _values_equal(old, new, numeric_tolerance: float) -> bool:
    if old == new:
        return True
    if old is None or new is None:
        return False
    # Compare numerically when both sides parse as numbers, so "1.0" vs 1
    # (CSV vs JSON) and small float noise don't show up as changes.
    try:
        return abs(float(old) - float(new)) <= numeric_tolerance
    except (TypeError, ValueError):
        return False


def _index(snapshot: Snapshot, key_columns: list[str], label: str, **norm) -> dict:
    missing = [c for c in key_columns if c not in snapshot.columns]
    if missing:
        raise ValueError(
            f"{label} snapshot is missing key column(s) {missing}; "
            f"available columns: {snapshot.columns}"
        )
    index: dict[tuple, dict] = {}
    duplicates: list[tuple] = []
    for row in snapshot.rows:
        key = tuple(
            _normalize(row.get(c), **norm) for c in key_columns
        )
        # Keys must be hashable and comparable across formats: stringify
        # numbers so CSV "42" matches JSON 42.
        key = tuple(str(k) if k is not None else None for k in key)
        if any(k is None for k in key):
            raise ValueError(f"{label} snapshot has a row with a null key: {row}")
        if key in index:
            duplicates.append(key)
        index[key] = row
    if duplicates:
        shown = duplicates[:5]
        raise ValueError(
            f"{label} snapshot has {len(duplicates)} duplicate key(s), "
            f"e.g. {shown}. A snapshot diff needs a unique primary key."
        )
    return index


def diff_snapshots(
    before: Snapshot,
    after: Snapshot,
    key_columns: list[str],
    *,
    ignore_columns: list[str] | None = None,
    numeric_tolerance: float = 0.0,
    strip_whitespace: bool = True,
    empty_as_null: bool = False,
    ignore_case: bool = False,
) -> DiffResult:
    """Diff two snapshots by primary key.

    Rows present only in ``after`` are *added*, only in ``before`` are
    *removed*, and rows in both with differing compared columns are
    *changed* (with per-column old -> new values). Columns that exist on
    only one side are reported as schema changes rather than as a change
    on every row.
    """
    if not key_columns:
        raise ValueError("At least one key column is required")
    ignore = set(ignore_columns or [])
    norm = dict(strip=strip_whitespace, empty_as_null=empty_as_null,
                ignore_case=ignore_case)

    before_index = _index(before, key_columns, "before", **norm)
    after_index = _index(after, key_columns, "after", **norm)

    result = DiffResult(
        key_columns=list(key_columns),
        before_count=len(before.rows),
        after_count=len(after.rows),
        columns_added=[c for c in after.columns if c not in before.columns],
        columns_removed=[c for c in before.columns if c not in after.columns],
    )

    compare_columns = [
        c for c in before.columns
        if c in after.columns and c not in key_columns and c not in ignore
    ]

    for key in sorted(after_index.keys() - before_index.keys()):
        result.added.append(after_index[key])
    for key in sorted(before_index.keys() - after_index.keys()):
        result.removed.append(before_index[key])

    for key in sorted(before_index.keys() & after_index.keys()):
        old_row, new_row = before_index[key], after_index[key]
        changes = {}
        for col in compare_columns:
            old = _normalize(old_row.get(col), **norm)
            new = _normalize(new_row.get(col), **norm)
            if not _values_equal(old, new, numeric_tolerance):
                changes[col] = (old_row.get(col), new_row.get(col))
        if changes:
            result.changed.append(
                ChangedRow(
                    key={c: new_row.get(c) for c in key_columns},
                    changes=changes,
                )
            )
        else:
            result.unchanged_count += 1

    return result
