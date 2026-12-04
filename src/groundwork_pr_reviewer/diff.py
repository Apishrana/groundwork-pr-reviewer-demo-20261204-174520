"""Extract added-line locations from a unified diff."""

from __future__ import annotations

import re
from collections import defaultdict

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def added_lines(diff_text: str) -> dict[str, frozenset[int]]:
    """Return added line numbers for each new-side file in a unified diff.

    Context lines advance the new-file line number, deletions do not, and added
    lines are recorded. This first prototype accepts citations on added lines.
    """
    changed: dict[str, set[int]] = defaultdict(set)
    current_file: str | None = None
    new_line: int | None = None

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            current_file = None
            new_line = None
            continue

        if line.startswith("+++ ") and new_line is None:
            path = line[4:].strip()
            if path == "/dev/null":
                current_file = None
            elif path.startswith("b/"):
                current_file = path[2:]
            else:
                current_file = path
            new_line = None
            continue

        if line.startswith("@@ "):
            match = _HUNK.match(line)
            if match:
                new_line = int(match.group(3))
            continue

        if current_file is None or new_line is None or not line:
            continue

        marker = line[0]
        if marker == "+":
            changed[current_file].add(new_line)
            new_line += 1
        elif marker == " ":
            new_line += 1
        elif marker == "-":
            continue

    return {path: frozenset(lines) for path, lines in changed.items()}
