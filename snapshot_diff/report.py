"""Render a DiffResult as text, JSON, or Markdown."""

from __future__ import annotations

import json

from .diff import DiffResult


def _fmt(value) -> str:
    return "NULL" if value is None else str(value)


def _key_str(key: dict) -> str:
    return ", ".join(f"{col}={_fmt(val)}" for col, val in key.items())


def to_dict(result: DiffResult, limit: int | None = None) -> dict:
    added = result.added[:limit] if limit else result.added
    removed = result.removed[:limit] if limit else result.removed
    changed = result.changed[:limit] if limit else result.changed
    return {
        "summary": result.summary(),
        "added": added,
        "removed": removed,
        "changed": [
            {
                "key": row.key,
                "changes": {
                    col: {"old": old, "new": new}
                    for col, (old, new) in row.changes.items()
                },
            }
            for row in changed
        ],
    }


def render_json(result: DiffResult, limit: int | None = None) -> str:
    return json.dumps(to_dict(result, limit=limit), indent=2, default=str)


def render_text(result: DiffResult, limit: int | None = 20) -> str:
    s = result.summary()
    lines = [
        f"Snapshot diff (key: {', '.join(result.key_columns)})",
        f"  before: {s['before_rows']} rows   after: {s['after_rows']} rows",
        f"  added: {s['added']}   removed: {s['removed']}   "
        f"changed: {s['changed']}   unchanged: {s['unchanged']}",
    ]
    if result.columns_added:
        lines.append(f"  columns added: {', '.join(result.columns_added)}")
    if result.columns_removed:
        lines.append(f"  columns removed: {', '.join(result.columns_removed)}")
    if result.most_changed_columns:
        top = ", ".join(f"{c} ({n})" for c, n in result.most_changed_columns[:5])
        lines.append(f"  most changed columns: {top}")
    if not result.has_differences:
        lines.append("No differences.")
        return "\n".join(lines)

    def section(title: str, rows: list, render) -> None:
        if not rows:
            return
        lines.append("")
        lines.append(f"{title} ({len(rows)}):")
        shown = rows[:limit] if limit else rows
        lines.extend(render(r) for r in shown)
        if limit and len(rows) > limit:
            lines.append(f"  ... and {len(rows) - limit} more")

    section("Added rows", result.added,
            lambda r: "  + " + ", ".join(f"{k}={_fmt(v)}" for k, v in r.items()))
    section("Removed rows", result.removed,
            lambda r: "  - " + ", ".join(f"{k}={_fmt(v)}" for k, v in r.items()))

    def render_changed(row) -> str:
        parts = [f"  ~ {_key_str(row.key)}"]
        for col, (old, new) in row.changes.items():
            parts.append(f"      {col}: {_fmt(old)} -> {_fmt(new)}")
        return "\n".join(parts)

    section("Changed rows", result.changed, render_changed)
    return "\n".join(lines)


def render_markdown(result: DiffResult, limit: int | None = 20) -> str:
    s = result.summary()
    lines = [
        "# Snapshot diff",
        "",
        f"Key: `{', '.join(result.key_columns)}`",
        "",
        "| | Rows |",
        "|---|---|",
        f"| Before | {s['before_rows']} |",
        f"| After | {s['after_rows']} |",
        f"| Added | {s['added']} |",
        f"| Removed | {s['removed']} |",
        f"| Changed | {s['changed']} |",
        f"| Unchanged | {s['unchanged']} |",
        "",
    ]
    if result.columns_added:
        lines.append(f"Columns added: {', '.join(f'`{c}`' for c in result.columns_added)}")
    if result.columns_removed:
        lines.append(
            f"Columns removed: {', '.join(f'`{c}`' for c in result.columns_removed)}"
        )
    if result.changed:
        lines += ["", "## Changed rows", "",
                  "| Key | Column | Old | New |", "|---|---|---|---|"]
        shown = result.changed[:limit] if limit else result.changed
        for row in shown:
            for col, (old, new) in row.changes.items():
                lines.append(
                    f"| {_key_str(row.key)} | {col} | {_fmt(old)} | {_fmt(new)} |"
                )
        if limit and len(result.changed) > limit:
            lines.append(f"\n_... and {len(result.changed) - limit} more changed rows_")
    if not result.has_differences:
        lines.append("No differences.")
    return "\n".join(lines)
