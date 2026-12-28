import json

import pytest

from snapshot_diff import Snapshot, diff_snapshots, load_snapshot
from snapshot_diff.cli import main
from snapshot_diff.report import render_json, render_markdown, render_text


def snap(rows, columns=None):
    if columns is None:
        columns = list(rows[0]) if rows else []
    return Snapshot(rows=rows, columns=columns)


BEFORE = snap([
    {"id": "1", "name": "Ana", "plan": "free"},
    {"id": "2", "name": "Ben", "plan": "pro"},
    {"id": "3", "name": "Chen", "plan": "pro"},
])
AFTER = snap([
    {"id": "1", "name": "Ana", "plan": "pro"},
    {"id": "2", "name": "Ben", "plan": "pro"},
    {"id": "4", "name": "Dana", "plan": "free"},
])


def test_added_removed_changed_unchanged():
    result = diff_snapshots(BEFORE, AFTER, ["id"])
    assert [r["id"] for r in result.added] == ["4"]
    assert [r["id"] for r in result.removed] == ["3"]
    assert result.unchanged_count == 1
    assert len(result.changed) == 1
    assert result.changed[0].key == {"id": "1"}
    assert result.changed[0].changes == {"plan": ("free", "pro")}
    assert result.has_differences


def test_identical_snapshots_have_no_differences():
    result = diff_snapshots(BEFORE, BEFORE, ["id"])
    assert not result.has_differences
    assert result.unchanged_count == 3
    assert "No differences." in render_text(result)


def test_composite_key():
    before = snap([
        {"region": "us", "sku": "a", "qty": "1"},
        {"region": "eu", "sku": "a", "qty": "2"},
    ])
    after = snap([
        {"region": "us", "sku": "a", "qty": "5"},
        {"region": "eu", "sku": "a", "qty": "2"},
    ])
    result = diff_snapshots(before, after, ["region", "sku"])
    assert len(result.changed) == 1
    assert result.changed[0].key == {"region": "us", "sku": "a"}
    assert result.unchanged_count == 1


def test_ignore_columns():
    before = snap([{"id": "1", "plan": "free", "updated_at": "2026-12-01"}])
    after = snap([{"id": "1", "plan": "free", "updated_at": "2026-12-08"}])
    assert diff_snapshots(before, after, ["id"]).changed
    result = diff_snapshots(before, after, ["id"], ignore_columns=["updated_at"])
    assert not result.has_differences


def test_schema_changes_reported_separately():
    before = snap([{"id": "1", "name": "Ana", "legacy": "x"}])
    after = snap([{"id": "1", "name": "Ana", "segment": "smb"}])
    result = diff_snapshots(before, after, ["id"])
    assert result.columns_added == ["segment"]
    assert result.columns_removed == ["legacy"]
    assert result.changed == []  # not a change on every row
    assert result.has_differences


def test_duplicate_keys_rejected():
    dup = snap([{"id": "1", "v": "a"}, {"id": "1", "v": "b"}])
    with pytest.raises(ValueError, match="duplicate key"):
        diff_snapshots(dup, AFTER, ["id"])


def test_missing_key_column_rejected():
    with pytest.raises(ValueError, match="missing key column"):
        diff_snapshots(BEFORE, AFTER, ["customer_id"])


def test_null_key_rejected():
    bad = snap([{"id": None, "v": "a"}])
    with pytest.raises(ValueError, match="null key"):
        diff_snapshots(bad, snap([{"id": "1", "v": "a"}]), ["id"])


def test_numeric_tolerance_and_cross_format_numbers():
    before = snap([{"id": "1", "spend": "49.00"}])
    after = snap([{"id": 1, "spend": 49.004}])  # JSON-style types
    assert diff_snapshots(before, after, ["id"]).changed
    result = diff_snapshots(before, after, ["id"], numeric_tolerance=0.01)
    assert not result.changed


def test_empty_as_null_and_ignore_case():
    before = snap([{"id": "1", "city": "", "plan": "Pro"}])
    after = snap([{"id": "1", "city": None, "plan": "pro"}])
    assert diff_snapshots(before, after, ["id"]).changed
    result = diff_snapshots(before, after, ["id"],
                            empty_as_null=True, ignore_case=True)
    assert not result.changed


def test_whitespace_stripped_by_default():
    before = snap([{"id": "1", "name": " Ana "}])
    after = snap([{"id": "1", "name": "Ana"}])
    assert not diff_snapshots(before, after, ["id"]).changed


def test_most_changed_columns():
    before = snap([
        {"id": "1", "a": "x", "b": "x"},
        {"id": "2", "a": "x", "b": "x"},
    ])
    after = snap([
        {"id": "1", "a": "y", "b": "y"},
        {"id": "2", "a": "y", "b": "x"},
    ])
    result = diff_snapshots(before, after, ["id"])
    assert result.most_changed_columns == [("a", 2), ("b", 1)]


def test_load_csv_json_jsonl(tmp_path):
    csv_file = tmp_path / "a.csv"
    csv_file.write_text("id,name\n1,Ana\n2,Ben\n")
    assert load_snapshot(csv_file).columns == ["id", "name"]
    assert len(load_snapshot(csv_file).rows) == 2

    json_file = tmp_path / "a.json"
    json_file.write_text(json.dumps([{"id": 1, "name": "Ana"}]))
    assert load_snapshot(json_file).rows == [{"id": 1, "name": "Ana"}]

    jsonl_file = tmp_path / "a.jsonl"
    jsonl_file.write_text('{"id": 1}\n\n{"id": 2}\n')
    assert len(load_snapshot(jsonl_file).rows) == 2

    with pytest.raises(ValueError, match="Unsupported"):
        load_snapshot(tmp_path / "a.parquet")


def test_reports_render():
    result = diff_snapshots(BEFORE, AFTER, ["id"])
    text = render_text(result)
    assert "added: 1" in text and "plan: free -> pro" in text

    payload = json.loads(render_json(result))
    assert payload["summary"]["changed"] == 1
    assert payload["changed"][0]["changes"]["plan"] == {"old": "free", "new": "pro"}

    md = render_markdown(result)
    assert "| Changed | 1 |" in md and "free" in md


def test_report_limit_truncates():
    before = snap([{"id": str(i), "v": "a"} for i in range(5)])
    after = snap([{"id": str(i), "v": "b"} for i in range(5)])
    text = render_text(diff_snapshots(before, after, ["id"]), limit=2)
    assert "... and 3 more" in text


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    return str(path)


def test_cli_end_to_end_and_fail_on_diff(tmp_path, capsys):
    before = _write(tmp_path, "before.csv", "id,plan\n1,free\n2,pro\n")
    after = _write(tmp_path, "after.csv", "id,plan\n1,pro\n2,pro\n")

    assert main([before, after, "--key", "id"]) == 0
    assert "changed: 1" in capsys.readouterr().out

    assert main([before, after, "--key", "id", "--fail-on-diff"]) == 1
    capsys.readouterr()

    assert main([before, before, "--key", "id", "--fail-on-diff"]) == 0
    assert "No differences." in capsys.readouterr().out


def test_cli_json_output_and_error_exit_code(tmp_path, capsys):
    before = _write(tmp_path, "before.csv", "id,plan\n1,free\n")
    after = _write(tmp_path, "after.csv", "id,plan\n1,pro\n")
    assert main([before, after, "--key", "id", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["changed"] == 1

    assert main([before, after, "--key", "nope"]) == 2
    assert "missing key column" in capsys.readouterr().err
