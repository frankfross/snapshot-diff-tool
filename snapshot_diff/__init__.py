"""snapshot-diff-tool: diff two table snapshots by primary key."""

from .diff import ChangedRow, DiffResult, diff_snapshots
from .loader import Snapshot, load_snapshot

__version__ = "0.1.0"
__all__ = [
    "ChangedRow",
    "DiffResult",
    "Snapshot",
    "diff_snapshots",
    "load_snapshot",
    "__version__",
]
