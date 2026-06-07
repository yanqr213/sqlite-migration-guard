from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .core import DriftFinding, MigrationResult, Plan, findings_to_dict, plan_to_dict, results_to_dict


def write_json(data: Any, output: str | Path | None = None) -> str:
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if output:
        Path(output).write_text(text, encoding="utf-8")
    return text


def render_plan_markdown(plan: Plan) -> str:
    data = plan_to_dict(plan)
    lines = [
        "# SQLite Migration Plan",
        "",
        f"- Database: `{data['database']}`",
        f"- Migrations: `{data['migrations_dir']}`",
        f"- Status: {'OK' if data['ok'] else 'DRIFT DETECTED'}",
        "",
        "## Pending",
        "",
        "| Version | Name | Action | Reason |",
        "| --- | --- | --- | --- |",
    ]
    if data["pending"]:
        for item in data["pending"]:
            lines.append(f"| {item['version']} | {item['name']} | {item['action']} | {item['reason']} |")
    else:
        lines.append("| - | - | - | No pending migrations. |")

    lines.extend(["", "## Applied", "", "| Version | Name | Applied at | Execution ms |", "| --- | --- | --- | --- |"])
    if data["applied"]:
        for item in data["applied"]:
            lines.append(f"| {item['version']} | {item['name']} | {item['applied_at']} | {item['execution_ms']} |")
    else:
        lines.append("| - | - | - | - |")

    lines.extend(["", "## Drift", "", "| Type | Version | Name | Detail |", "| --- | --- | --- | --- |"])
    drift_rows = False
    for item in data["checksum_mismatches"]:
        drift_rows = True
        lines.append(f"| checksum | {item['version']} | {item['name']} | expected `{item['expected']}`, found `{item['found']}` |")
    for item in data["missing_files"]:
        drift_rows = True
        lines.append(f"| missing-file | {item['version']} | {item['name']} | applied migration file is missing |")
    if not drift_rows:
        lines.append("| - | - | - | No drift detected. |")
    return "\n".join(lines) + "\n"


def render_results_markdown(results: list[MigrationResult]) -> str:
    lines = ["# SQLite Migration Apply Results", "", "| Version | Name | Applied | Execution ms | Error |", "| --- | --- | --- | --- | --- |"]
    if not results:
        lines.append("| - | - | - | - | No migrations selected. |")
    for item in results_to_dict(results):
        lines.append(
            f"| {item['version']} | {item['name']} | {str(item['applied']).lower()} | {item['execution_ms']} | {item['error'] or ''} |"
        )
    return "\n".join(lines) + "\n"


def render_drift_markdown(findings: list[DriftFinding]) -> str:
    lines = ["# SQLite Schema Drift", "", "| Severity | Code | Object | Message |", "| --- | --- | --- | --- |"]
    if not findings:
        lines.append("| - | - | - | No schema drift detected. |")
    for item in findings_to_dict(findings):
        lines.append(f"| {item['severity']} | {item['code']} | {item['object_name']} | {item['message']} |")
    return "\n".join(lines) + "\n"
