# snapshot-diff-tool

Diff two snapshots of a table by primary key and see exactly what changed:
rows **added**, rows **removed**, and rows **changed** (with per-column
old → new values), plus schema changes (columns added/removed).

This is the check I kept wanting after a pipeline reload or a backfill:
"did the table change the way I expected, and only that way?" It works on
local CSV / JSON / JSONL extracts — no warehouse connection or credentials
needed. It's a small local utility, built to demonstrate the diffing logic
cleanly, not a production data platform.

## Quickstart

No runtime dependencies (Python ≥ 3.10, standard library only).

```bash
git clone https://github.com/frankfross/snapshot-diff-tool.git
cd snapshot-diff-tool

python -m snapshot_diff examples/customers_before.csv examples/customers_after.csv \
    --key customer_id --ignore updated_at
```

Output:

```
Snapshot diff (key: customer_id)
  before: 5 rows   after: 5 rows
  added: 1   removed: 1   changed: 2   unchanged: 2
  most changed columns: plan (1), monthly_spend (1), city (1)

Added rows (1):
  + customer_id=6, name=Farah Iqbal, city=Boston, plan=free, monthly_spend=0.00, updated_at=2026-12-08

Removed rows (1):
  - customer_id=4, name=Dana Osei, city=Denver, plan=free, monthly_spend=0.00, updated_at=2026-12-01

Changed rows (2):
  ~ customer_id=1
      plan: free -> pro
      monthly_spend: 0.00 -> 49.00
  ~ customer_id=3
      city: Seattle -> Portland
```

Or install it to get the `snapshot-diff` command:

```bash
pip install .
snapshot-diff before.csv after.csv --key customer_id
```

## Usage

```
snapshot-diff BEFORE AFTER --key COLUMN[,COLUMN...] [options]
```

| Option | Purpose |
|---|---|
| `--key id` / `--key region,sku` | Primary key; comma-separated for a composite key (required) |
| `--ignore updated_at,loaded_at` | Columns to exclude from comparison (audit timestamps, load metadata) |
| `--numeric-tolerance 0.01` | Treat numeric values within this absolute difference as equal |
| `--empty-as-null` | Treat `""` and `NULL` as the same value |
| `--ignore-case` | Compare strings case-insensitively |
| `--format text\|json\|markdown` | Report format (default `text`) |
| `--limit N` | Max rows shown per section, `0` = no limit (default 20) |
| `--output report.md` | Write the report to a file |
| `--fail-on-diff` | Exit `1` if anything differs — handy as a pipeline/CI gate |

Exit codes: `0` = ran (and, with `--fail-on-diff`, no differences),
`1` = differences found with `--fail-on-diff`, `2` = bad input
(missing/duplicate/null key, unreadable file).

Inputs can be mixed formats — e.g. a CSV extract from yesterday against a
JSONL extract from today. Keys and numbers are compared across formats, so
CSV `"42"` matches JSON `42`, and `"49.00"` matches `49.0`.

## Library use

```python
from snapshot_diff import load_snapshot, diff_snapshots

before = load_snapshot("customers_before.csv")
after = load_snapshot("customers_after.csv")
result = diff_snapshots(before, after, ["customer_id"], ignore_columns=["updated_at"])

print(result.summary())
for row in result.changed:
    print(row.key, row.changes)   # {'customer_id': '1'} {'plan': ('free', 'pro'), ...}
```

## Design notes

- **Key-based, not positional.** Rows are matched by primary key, so row
  reordering between snapshots produces no noise. Duplicate or null keys
  are a hard error — a diff on a non-unique key would silently lie.
- **Schema changes are reported separately.** A column that exists on only
  one side shows up once under "columns added/removed", not as a change on
  every row. Only columns present in both snapshots are compared per row.
- **Normalization is explicit and opt-in.** Whitespace is stripped by
  default; empty-as-null, case-insensitivity, and numeric tolerance are
  flags, because whether `""` equals `NULL` (or `Pro` equals `pro`) is a
  data-semantics decision the caller should make, not the tool.
- **In-memory by design.** Both snapshots are loaded and indexed in dicts,
  which is simple and fast for extracts up to a few hundred thousand rows.
  For warehouse-scale tables you'd push the same logic into SQL
  (`FULL OUTER JOIN` on the key + per-column `IS DISTINCT FROM` checks);
  the semantics here mirror that query.
- **Loader / diff / report are separate modules** (`loader.py`, `diff.py`,
  `report.py`), so the diff engine is testable with plain in-memory rows
  and new formats or renderers don't touch the core logic.

## Tests

```bash
pip install pytest
python -m pytest
```

17 tests covering added/removed/changed detection, composite keys,
ignored columns, schema changes, duplicate/null/missing-key errors,
numeric tolerance, normalization flags, all three loaders, all three
report formats, and the CLI exit codes.
