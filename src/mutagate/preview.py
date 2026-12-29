"""Read-only change planning, without calling a test runner."""

import json
import tempfile
from collections import Counter
from difflib import unified_diff
from pathlib import Path

from .diffscope import (
    changed_python_files,
    export_snapshot,
    is_mutable_python_path,
    resolve_commit,
    validate_repository,
)
from .engine import _collect_candidates
from .mutators.budget import allocate


def preview(repo, base, head, config, patches=False, strategy="random"):
    validate_repository(repo)
    start, end = (resolve_commit(repo, x) for x in (base, head))
    with tempfile.TemporaryDirectory(prefix="mutagate-plan-") as tmp:
        root = Path(tmp) / "head"
        export_snapshot(repo, end, root)
        pool = _collect_candidates(repo, root, start, end, config)
        selected, sampling = allocate(pool, config.max_mutants, config.seed, strategy)
        totals = Counter(c.file for c in pool)
        counts = Counter(c.file for c in selected)
        files = []
        for f in changed_python_files(repo, start, end):
            active = is_mutable_python_path(f.path, config.include, config.exclude)
            state = "excluded" if not active else "no_sites" if not totals[f.path] else "eligible"
            files.append(
                dict(
                    file=f.path,
                    lines=sorted(f.changed_lines),
                    status=state,
                    candidates=totals[f.path],
                    selected=counts[f.path],
                )
            )
        items = []
        sources = {}
        for c in selected:
            row = dict(
                id=c.mutant_id,
                file=c.file,
                line=c.line,
                col=c.col,
                operator=c.operator_id,
                original=c.original,
                mutated=c.mutated,
            )
            if patches:
                if c.file not in sources:
                    sources[c.file] = (root / c.file).read_text(encoding="utf8").splitlines()
                row["diff"] = "\n".join(
                    unified_diff(
                        sources[c.file],
                        c.mutated_source.splitlines(),
                        "a/" + c.file,
                        "b/" + c.file,
                        lineterm="",
                    )
                )
            items.append(row)
        return dict(
            base=start,
            head=end,
            files=files,
            sampling=sampling.to_dict(),
            operators=dict(sorted(Counter(c.operator_id for c in selected).items())),
            selected=items,
        )


def render(plan, fmt):
    if fmt == "json":
        return json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
    if fmt != "terminal":
        raise ValueError("plan supports terminal or json")
    lines = [f"PLAN {plan['base'][:8]}..{plan['head'][:8]}"]
    for f in plan["files"]:
        lines.append(f"{f['file']}  {f['status']}  {f['selected']}/{f['candidates']}")
    for row in plan["selected"]:
        lines.append(f"{row['id']}  {row['original']} → {row['mutated']}")
        if "diff" in row:
            lines.append(row["diff"])
    return "\n".join(lines) + "\n"
