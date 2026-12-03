"""Safely find and remove duplicate deterministic experiment runs.

Default mode is preview-only. The tool reads the cached experiment index and
inspects only runs that share a condition fingerprint. It does not run during
simulation and does not change the experiment runner's hot path.

Examples:
    python -m tools.deduplicate_results
    python -m tools.deduplicate_results --apply
    python -m tools.deduplicate_results --apply --yes
    python -m tools.deduplicate_results --verify
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shutil
import sys
from typing import Any

from experiments.run_manager import SimulationRunManager, calculate_condition_fingerprint


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = PROJECT_ROOT / "results" / "experiments"
TERMINAL_STATUSES = {
    "success_same_cell",
    "success_adjacent",
    "success_diagonal",
    "unreachable",
    "timeout",
}
REQUIRED_RUN_FILES = (
    "experiment_metadata.json",
    "summary.json",
    "steps.jsonl",
    "trajectory.csv",
    "map_snapshot.map",
)
REPORT_FIELDS = [
    "condition_fingerprint",
    "run_id",
    "relative_path",
    "decision",
    "reason",
    "kept_run_id",
    "status",
    "algorithm_seed",
    "created_at",
    "steps",
    "bytes_in_run",
]


@dataclass
class RunCandidate:
    record: dict[str, Any]
    directory: Path
    conditions_json: str
    output_signature: str
    bytes_in_run: int

    @property
    def run_id(self) -> str:
        return str(self.record.get("run_id") or "")

    @property
    def fingerprint(self) -> str:
        return str(self.record.get("condition_fingerprint") or "")


@dataclass
class DeduplicationPlan:
    records: list[dict[str, Any]]
    duplicates: list[tuple[RunCandidate, RunCandidate, str]]
    report_rows: list[dict[str, Any]]
    stale_run_ids: set[str]
    conflict_count: int
    skipped_count: int


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stable_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """Keep scientific outcomes, excluding wall-clock timing and timestamps."""
    fields = (
        "status", "success", "steps", "max_steps", "initial_distance",
        "final_distance", "map_width", "map_height", "map_free_cells",
        "agent_a", "agent_b",
    )
    return {key: summary.get(key) for key in fields if key in summary}


def _directory_size(directory: Path) -> int:
    total = 0
    for path in directory.rglob("*"):
        if path.is_file() and not path.is_symlink():
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return total


def _safe_run_directory(root: Path, relative_path: str) -> Path:
    if not relative_path:
        raise ValueError("Index record has an empty relative_path.")
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Indexed run path must be a relative path inside the result root.")
    root_resolved = root.resolve()
    original = root
    for part in relative.parts:
        original = original / part
        if original.is_symlink():
            raise ValueError("Refusing to process a path containing symlinks.")
    directory = original.resolve()
    try:
        directory.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError("Indexed run path escapes the result root.") from exc
    if directory == root_resolved:
        raise ValueError("Indexed run path points to the result root itself.")
    return directory


def _load_index(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    index_path = root / "experiment_index.json"
    if not index_path.is_file():
        raise FileNotFoundError(
            f"Experiment index not found: {index_path}\n"
            "Run with --verify once to rebuild the index from existing result folders."
        )
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"Cannot read {index_path}: {exc}. Run with --verify to rebuild it."
        ) from exc
    records = payload.get("experiments")
    if not isinstance(records, list):
        raise ValueError("The experiment index does not contain an experiments list.")
    return payload, [item for item in records if isinstance(item, dict)]


def _inspect_candidate(
    root: Path,
    record: dict[str, Any],
) -> tuple[RunCandidate | None, str | None]:
    run_id = str(record.get("run_id") or "<missing run_id>")
    try:
        directory = _safe_run_directory(root, str(record.get("relative_path") or ""))
    except (ValueError, OSError) as exc:
        return None, f"unsafe or invalid path: {exc}"
    if not directory.is_dir():
        return None, "run directory is missing"

    file_paths = {name: directory / name for name in REQUIRED_RUN_FILES}
    symlinked = [name for name, path in file_paths.items() if path.is_symlink()]
    if symlinked:
        return None, "required files contain symlinks: " + ", ".join(symlinked)
    missing = [name for name, path in file_paths.items() if not path.is_file()]
    if missing:
        return None, "missing required files: " + ", ".join(missing)

    try:
        metadata = json.loads(file_paths["experiment_metadata.json"].read_text(encoding="utf-8"))
        summary = json.loads(file_paths["summary.json"].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"metadata or summary cannot be read: {exc}"

    if metadata.get("run_id") != record.get("run_id"):
        return None, "run_id does not match the index"
    fingerprint = str(record.get("condition_fingerprint") or "")
    if not fingerprint or metadata.get("condition_fingerprint") != fingerprint:
        return None, "condition fingerprint does not match the index"

    conditions = metadata.get("experiment_conditions")
    if not isinstance(conditions, dict) or not conditions:
        return None, "experiment_conditions is missing; cannot prove exact identity"
    try:
        conditions_json = _canonical_json(conditions)
        calculated = calculate_condition_fingerprint(conditions)
    except (TypeError, ValueError) as exc:
        return None, f"experiment conditions are not canonical JSON: {exc}"
    if calculated != fingerprint:
        return None, "stored condition fingerprint does not match experiment_conditions"

    # Random Walk and future stochastic policies are only safely deduplicated
    # when all actual policy seeds are explicitly recorded.
    seed_values = (
        metadata.get("algorithm_seed"),
        metadata.get("agent_a_algorithm_seed"),
        metadata.get("agent_b_algorithm_seed"),
    )
    if any(value is None for value in seed_values):
        return None, "algorithm seed is null; reproducibility cannot be guaranteed"

    status = str(metadata.get("status") or record.get("status") or "")
    if status not in TERMINAL_STATUSES:
        return None, f"run is not a completed terminal result (status={status or 'unknown'})"
    if str(summary.get("status") or "") != status:
        return None, "summary status and metadata status differ"
    if str(record.get("status") or "") != status:
        return None, "index status and metadata status differ; run --verify"

    try:
        digest = hashlib.sha256()
        for filename in ("map_snapshot.map", "steps.jsonl", "trajectory.csv"):
            digest.update(filename.encode("utf-8"))
            digest.update(_sha256_file(file_paths[filename]).encode("ascii"))
        digest.update(_canonical_json(_stable_summary(summary)).encode("utf-8"))
        output_signature = digest.hexdigest()
        size = _directory_size(directory)
    except (OSError, TypeError, ValueError) as exc:
        return None, f"cannot verify result contents: {exc}"

    return RunCandidate(
        record=record,
        directory=directory,
        conditions_json=conditions_json,
        output_signature=output_signature,
        bytes_in_run=size,
    ), None


def build_plan(root: Path, records: list[dict[str, Any]]) -> DeduplicationPlan:
    grouped: dict[str, list[dict[str, Any]]] = {}
    stale_run_ids: set[str] = set()
    report_rows: list[dict[str, Any]] = []
    duplicates: list[tuple[RunCandidate, RunCandidate, str]] = []
    conflict_count = 0
    skipped_count = 0

    for record in records:
        fingerprint = str(record.get("condition_fingerprint") or "")
        if fingerprint:
            grouped.setdefault(fingerprint, []).append(record)

    for fingerprint, group_records in sorted(grouped.items()):
        if len(group_records) < 2:
            # Singleton groups need no filesystem access. The cached index is
            # the fast path; --verify is the explicit full-folder consistency scan.
            continue

        candidates: list[RunCandidate] = []
        group_skips: list[tuple[dict[str, Any], str]] = []
        for record in group_records:
            candidate, reason = _inspect_candidate(root, record)
            if candidate is None:
                group_skips.append((record, reason or "not eligible"))
                if reason == "run directory is missing":
                    stale_run_ids.add(str(record.get("run_id") or ""))
                continue
            candidates.append(candidate)

        condition_values = {candidate.conditions_json for candidate in candidates}
        if len(condition_values) > 1:
            conflict_count += 1
            for candidate in candidates:
                report_rows.append(_report_row(
                    candidate, "conflict", "same SHA-256 fingerprint but conditions differ", ""
                ))
            for record, reason in group_skips:
                report_rows.append(_report_row_from_record(record, "skipped", reason, ""))
                skipped_count += 1
            continue

        # A fingerprint group can contain more than one observed trajectory.
        # Deduplicate only byte-identical outcomes; retain every distinct
        # outcome and report it as a reproducibility conflict.
        by_output: dict[str, list[RunCandidate]] = {}
        for candidate in candidates:
            by_output.setdefault(candidate.output_signature, []).append(candidate)

        if len(by_output) > 1:
            conflict_count += 1

        for signature, same_output in sorted(by_output.items()):
            same_output.sort(key=lambda item: (
                str(item.record.get("finished_at") or ""),
                str(item.record.get("created_at") or ""),
                item.run_id,
            ))
            keeper = same_output[0]
            report_rows.append(_report_row(
                keeper,
                "conflict_keep" if len(by_output) > 1 else "keep",
                (
                    "same conditions produced different outputs; retained this output variant"
                    if len(by_output) > 1
                    else "earliest completed run with this exact condition and output"
                ),
                keeper.run_id,
            ))
            for duplicate in same_output[1:]:
                duplicates.append((duplicate, keeper, signature))
                report_rows.append(_report_row(
                    duplicate,
                    "delete" if len(by_output) == 1 else "delete_exact_duplicate",
                    "same conditions and byte-identical deterministic output",
                    keeper.run_id,
                ))

        if len(by_output) > 1:
            for candidate in candidates:
                if not any(row.get("run_id") == candidate.run_id for row in report_rows):
                    report_rows.append(_report_row(
                        candidate, "conflict", "same conditions produced different output; retained", ""
                    ))
        for record, reason in group_skips:
            report_rows.append(_report_row_from_record(record, "skipped", reason, ""))
            skipped_count += 1

    # Include missing/unindexed condition rows from singleton groups above.
    records_by_id = {str(item.get("run_id") or ""): item for item in records}
    for run_id in sorted(stale_run_ids):
        stale_record = records_by_id.get(run_id, {"run_id": run_id})
        report_rows.append(_report_row_from_record(
            stale_record,
            "stale_index_record",
            "candidate folder is missing or unsafe; removed from index on --apply",
            "",
        ))

    return DeduplicationPlan(
        records=records,
        duplicates=duplicates,
        report_rows=report_rows,
        stale_run_ids=stale_run_ids,
        conflict_count=conflict_count,
        skipped_count=skipped_count,
    )


def _report_row(
    candidate: RunCandidate,
    decision: str,
    reason: str,
    kept_run_id: str,
) -> dict[str, Any]:
    record = candidate.record
    return {
        "condition_fingerprint": candidate.fingerprint,
        "run_id": candidate.run_id,
        "relative_path": record.get("relative_path", ""),
        "decision": decision,
        "reason": reason,
        "kept_run_id": kept_run_id,
        "status": record.get("status", ""),
        "algorithm_seed": record.get("algorithm_seed", ""),
        "created_at": record.get("created_at", ""),
        "steps": record.get("steps", ""),
        "bytes_in_run": candidate.bytes_in_run,
    }


def _report_row_from_record(
    record: dict[str, Any], decision: str, reason: str, kept_run_id: str
) -> dict[str, Any]:
    return {
        "condition_fingerprint": record.get("condition_fingerprint", ""),
        "run_id": record.get("run_id", ""),
        "relative_path": record.get("relative_path", ""),
        "decision": decision,
        "reason": reason,
        "kept_run_id": kept_run_id,
        "status": record.get("status", ""),
        "algorithm_seed": record.get("algorithm_seed", ""),
        "created_at": record.get("created_at", ""),
        "steps": record.get("steps", ""),
        "bytes_in_run": "",
    }


def _write_report(root: Path, rows: list[dict[str, Any]], custom_path: Path | None) -> Path:
    # Keep one rolling report by default. Explicit --report paths are available
    # when the user wants to archive a particular cleanup session.
    report_path = custom_path or (root / "deduplication_report.csv")
    resolved_report = report_path.expanduser().resolve()
    protected_paths = {
        (root / "experiment_index.json").resolve(),
        (root / "experiment_index.csv").resolve(),
    }
    if resolved_report in protected_paths:
        raise ValueError("The audit report path cannot overwrite an experiment index.")
    report_path = resolved_report
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return report_path


def _format_bytes(value: int) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    amount = float(value)
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            return f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.1f} TB"


def _print_plan(plan: DeduplicationPlan) -> None:
    duplicate_bytes = sum(item.bytes_in_run for item, _, _ in plan.duplicates)
    print("\n========== EXPERIMENT DEDUPLICATION ==========")
    print(f"Indexed runs: {len(plan.records)}")
    print(f"Exact duplicate folders found: {len(plan.duplicates)}")
    print(f"Potentially reclaimable space: {_format_bytes(duplicate_bytes)}")
    print(f"Condition/output conflicts: {plan.conflict_count}")
    print(f"Skipped records: {plan.skipped_count}")
    print(f"Stale index records: {len(plan.stale_run_ids)}")
    if plan.duplicates:
        print("\nPlanned removals:")
        for duplicate, keeper, _ in plan.duplicates:
            print(f"  DELETE {duplicate.run_id} -> keep {keeper.run_id}")
            print(f"         {duplicate.record.get('relative_path', '')}")
    else:
        print("\nNo safe exact duplicates were found.")
    if plan.conflict_count:
        print("\nWarning: some identical condition fingerprints produced different outputs.")
        print("Those distinct outputs are retained; inspect the deduplication report.")


def _ensure_no_running_runs(records: list[dict[str, Any]]) -> None:
    running = [
        str(record.get("run_id") or "unknown")
        for record in records
        if str(record.get("status") or "") == "running"
    ]
    if running:
        sample = ", ".join(running[:5])
        raise RuntimeError(
            "An experiment is currently marked as running. Stop all experiments "
            f"before applying cleanup. Running run IDs: {sample}"
        )


def apply_plan(
    root: Path,
    manager: SimulationRunManager,
    plan: DeduplicationPlan,
) -> tuple[int, int]:
    deleted_ids: set[str] = set()
    deleted_count = 0
    try:
        for duplicate, keeper, expected_signature in plan.duplicates:
            # Re-check the exact folder and output immediately before deletion.
            current, reason = _inspect_candidate(root, duplicate.record)
            if current is None:
                raise RuntimeError(
                    f"Refusing to delete {duplicate.run_id}: it is no longer eligible ({reason})."
                )
            if current.output_signature != expected_signature:
                raise RuntimeError(
                    f"Refusing to delete {duplicate.run_id}: its result changed after preview."
                )
            if current.conditions_json != keeper.conditions_json:
                raise RuntimeError(
                    f"Refusing to delete {duplicate.run_id}: experiment conditions changed."
                )
            shutil.rmtree(current.directory)
            deleted_ids.add(duplicate.run_id)
            deleted_count += 1
    finally:
        # Keep the cached indexes consistent even if a later folder deletion
        # fails after earlier duplicate folders have already been removed.
        removed_ids = deleted_ids | plan.stale_run_ids
        remaining_records = [
            record for record in plan.records
            if str(record.get("run_id") or "") not in removed_ids
        ]
        manager.replace_index_records(remaining_records)
    return deleted_count, len(plan.stale_run_ids)



def _summary_file_info(path: Path) -> tuple[str | None, str | None, int]:
    """Return batch fingerprint, stable outcome signature, and row count."""
    import hashlib as _hashlib
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or "batch_fingerprint" not in reader.fieldnames:
                return None, None, 0
            rows = list(reader)
    except (OSError, UnicodeError, csv.Error):
        return None, None, 0
    if not rows:
        return None, None, 0
    fingerprints = {row.get("batch_fingerprint", "") for row in rows}
    statuses = {row.get("batch_status", "") for row in rows}
    if len(fingerprints) != 1 or not next(iter(fingerprints)):
        return None, None, len(rows)
    # Incomplete/error batches are not candidates for automatic summary deletion.
    if statuses != {"completed"}:
        return next(iter(fingerprints)), None, len(rows)
    ignored = {
        "batch_name", "batch_fingerprint", "batch_status", "run_id",
        "started_at", "finished_at", "elapsed_seconds", "run_directory",
        "case_index", "case_name", "batch_started_at", "batch_finished_at",
    }
    stable_rows = []
    for row in rows:
        stable_rows.append({key: value for key, value in row.items() if key not in ignored})
    stable_rows.sort(key=lambda row: json.dumps(
        row, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ))
    signature = _hashlib.sha256(json.dumps(
        stable_rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    return next(iter(fingerprints)), signature, len(rows)


def manage_batch_summaries(root: Path, *, apply: bool, yes: bool) -> int:
    """Preview/delete parameter-identical and outcome-identical batch CSV summaries."""
    root = root.expanduser().resolve()
    if not root.is_dir():
        print(f"Batch summary directory does not exist: {root}")
        return 0
    groups: dict[str, list[tuple[Path, str, int]]] = {}
    skipped = 0
    for path in sorted(root.glob("batch_*.csv")):
        batch_fp, output_sig, row_count = _summary_file_info(path)
        if not batch_fp or not output_sig:
            skipped += 1
            continue
        groups.setdefault(batch_fp, []).append((path, output_sig, row_count))

    planned: list[tuple[Path, Path]] = []
    conflicts = 0
    for batch_fp, items in sorted(groups.items()):
        if len(items) < 2:
            continue
        by_output: dict[str, list[tuple[Path, str, int]]] = {}
        for item in items:
            by_output.setdefault(item[1], []).append(item)
        if len(by_output) > 1:
            conflicts += 1
            continue
        same = next(iter(by_output.values()))
        same.sort(key=lambda item: (item[0].stat().st_mtime, item[0].name))
        keeper = same[0][0]
        for duplicate, _, _ in same[1:]:
            planned.append((duplicate, keeper))

    print("\n========== BATCH SUMMARY DEDUPLICATION ==========")
    print(f"汇总表目录：{root}")
    print(f"可安全删除的重复汇总表：{len(planned)}")
    print(f"参数相同但结果不同的冲突批次：{conflicts}（全部保留）")
    print(f"无效、不完整或失败汇总表：{skipped}（跳过）")
    for duplicate, keeper in planned:
        print(f"  DELETE {duplicate.name} -> KEEP {keeper.name}")
    if not apply:
        print("仅预览：没有删除任何汇总表。使用 --summaries --apply 执行。")
        return 0
    if not planned:
        print("没有可安全删除的重复汇总表。")
        return 0
    if not yes:
        if not sys.stdin.isatty():
            print("非交互删除需要同时指定 --yes。", file=sys.stderr)
            return 2
        answer = input(f"\n确认删除 {len(planned)} 份重复汇总表？输入 DELETE：").strip()
        if answer != "DELETE":
            print("已取消，没有删除文件。")
            return 0
    deleted = 0
    for duplicate, keeper in planned:
        # Re-read both files immediately before deletion to avoid stale preview decisions.
        dup_fp, dup_sig, _ = _summary_file_info(duplicate)
        keep_fp, keep_sig, _ = _summary_file_info(keeper)
        if not duplicate.is_file() or not keeper.is_file() or dup_fp != keep_fp or dup_sig != keep_sig:
            print(f"跳过已变化文件：{duplicate.name}")
            continue
        duplicate.unlink()
        deleted += 1
    print(f"已删除重复批量汇总表：{deleted}")
    return 0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preview or remove exact duplicate deterministic experiment runs."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Experiment result root (default: results/experiments).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete exact duplicates and update both experiment indexes.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip the interactive confirmation; only valid together with --apply.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Rebuild the cached index from folders, then exit without deleting anything.",
    )
    parser.add_argument(
        "--summaries", action="store_true",
        help="Manage duplicate batch summary CSV files instead of individual experiment runs.",
    )
    parser.add_argument(
        "--summary-root", type=Path,
        default=PROJECT_ROOT / "results" / "batch_summaries",
        help="Batch summary directory used together with --summaries.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help=(
            "Optional CSV report output path. By default, preview creates no report; "
            "a successful cleanup overwrites results/experiments/deduplication_report.csv."
        ),
    )
    args = parser.parse_args(argv)
    if args.yes and not args.apply:
        parser.error("--yes requires --apply.")
    if args.verify and args.apply:
        parser.error("Use --verify separately; it only repairs the index and never deletes.")
    if args.summaries and args.verify:
        parser.error("--verify applies only to experiment indexes, not batch summaries.")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.summaries:
        return manage_batch_summaries(args.summary_root, apply=args.apply, yes=args.yes)
    root = args.root.expanduser().resolve()
    manager = SimulationRunManager(root)

    if args.verify:
        json_path, csv_path = manager.rebuild_index()
        payload, records = _load_index(root)
        print("Index verification/rebuild completed.")
        print(f"Indexed runs: {len(records)}")
        print(f"JSON index: {json_path}")
        print(f"CSV index:  {csv_path}")
        return 0

    try:
        _, records = _load_index(root)
        if args.apply:
            _ensure_no_running_runs(records)
        plan = build_plan(root, records)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    _print_plan(plan)

    if not args.apply:
        if args.report is not None:
            report_path = _write_report(root, plan.report_rows, args.report)
            print(f"\nOptional preview report: {report_path}")
        else:
            print("\nPreview only: no report file was created.")
        print("No experiment folders or indexes were changed.")
        print("Use --apply to delete the listed exact duplicates.")
        return 0

    if not plan.duplicates and not plan.stale_run_ids:
        if args.report is not None:
            report_path = _write_report(root, plan.report_rows, args.report)
            print(f"Optional report: {report_path}")
        print("Nothing to delete; no report was generated and indexes were left unchanged.")
        return 0

    if not args.yes:
        if not sys.stdin.isatty():
            print("ERROR: non-interactive deletion requires --yes.", file=sys.stderr)
            return 2
        answer = input(
            f"\nDelete {len(plan.duplicates)} duplicate run folders and update indexes? "
            "Type DELETE to confirm: "
        ).strip()
        if answer != "DELETE":
            print("Cancelled. No folders were deleted, no indexes were changed, and no report was created.")
            return 0

    try:
        deleted, stale = apply_plan(root, manager, plan)
    except Exception as exc:  # keep a clear CLI error; never hide it in the report
        print(f"ERROR during deletion: {exc}", file=sys.stderr)
        return 3

    for row in plan.report_rows:
        if row.get("decision") in {"delete", "delete_exact_duplicate"}:
            row["decision"] = "deleted"
        elif row.get("decision") == "stale_index_record":
            row["decision"] = "stale_index_removed"
    report_path = _write_report(root, plan.report_rows, args.report)

    print("\nCleanup completed.")
    print(f"Deleted duplicate run folders: {deleted}")
    print(f"Removed stale index rows: {stale}")
    print(f"Updated JSON index: {manager.index_json_path}")
    print(f"Updated CSV index:  {manager.index_csv_path}")
    print(f"Audit report (overwritten on next cleanup): {report_path}")
    print("The experiment runner and its output format were not changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
