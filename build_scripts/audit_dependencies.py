"""Run pip-audit dependency vulnerability scans and produce structured reports."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAX_DESCRIPTION_CHARS = 240


@dataclass
class VulnerabilityFinding:
    package: str
    version: str
    vuln_id: str
    fix_versions: list[str]
    aliases: list[str]
    description: str


@dataclass
class ScanResult:
    name: str
    label: str
    report_path: Path
    exit_code: int
    status: str  # "clean", "vulnerable", or "error"
    package_count: int = 0
    findings: list[VulnerabilityFinding] = field(default_factory=list)
    error_message: str = ""


def _truncate_single_line(text: str, limit: int = MAX_DESCRIPTION_CHARS) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 3].rstrip() + "..."


def _escape_markdown_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _parse_report(report_path: Path) -> tuple[int, list[VulnerabilityFinding]]:
    data = json.loads(report_path.read_text(encoding="utf-8"))
    dependencies = data.get("dependencies", [])
    findings: list[VulnerabilityFinding] = []
    for dep in dependencies:
        pkg_name = str(dep.get("name", "unknown"))
        pkg_version = str(dep.get("version", "unknown"))
        for vuln in dep.get("vulns", []):
            findings.append(
                VulnerabilityFinding(
                    package=pkg_name,
                    version=pkg_version,
                    vuln_id=str(vuln.get("id", "unknown")),
                    fix_versions=[str(v) for v in vuln.get("fix_versions", [])],
                    aliases=[str(a) for a in vuln.get("aliases", [])],
                    description=str(vuln.get("description", "")),
                )
            )
    return len(dependencies), findings


def run_scan(
    *,
    name: str,
    label: str,
    extra_args: list[str],
    output_dir: Path,
) -> ScanResult:
    report_path = output_dir / f"pip-audit-{name}.json"
    cmd = [
        sys.executable,
        "-m",
        "pip_audit",
        *extra_args,
        "--format",
        "json",
        "--output",
        str(report_path),
        "--progress-spinner",
        "off",
    ]
    completed = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )

    if completed.returncode not in (0, 1) or not report_path.exists():
        # Include only pip-audit stderr (truncated) without dumping environment state.
        detail = _truncate_single_line(completed.stderr or completed.stdout or "Unknown error", 500)
        return ScanResult(
            name=name,
            label=label,
            report_path=report_path,
            exit_code=completed.returncode,
            status="error",
            error_message=detail,
        )

    try:
        pkg_count, findings = _parse_report(report_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return ScanResult(
            name=name,
            label=label,
            report_path=report_path,
            exit_code=completed.returncode,
            status="error",
            error_message=f"Failed to parse audit report: {exc}",
        )

    status = "vulnerable" if findings or completed.returncode == 1 else "clean"
    return ScanResult(
        name=name,
        label=label,
        report_path=report_path,
        exit_code=completed.returncode,
        status=status,
        package_count=pkg_count,
        findings=findings,
    )


def format_markdown_summary(results: list[ScanResult]) -> str:
    lines: list[str] = ["## Dependency Vulnerability Scan (`pip-audit`)", ""]
    lines.append("| Scope | Status | Packages Audited | Findings |")
    lines.append("| :--- | :--- | ---: | ---: |")
    for res in results:
        status_label = {
            "clean": "Pass (no known vulnerabilities)",
            "vulnerable": "Fail (vulnerabilities found)",
            "error": "Error (scan failed)",
        }.get(res.status, res.status)
        lines.append(
            f"| {_escape_markdown_cell(res.label)} | {status_label} | {res.package_count} | {len(res.findings)} |"
        )
    lines.append("")

    for res in results:
        if res.status == "error":
            lines.append(f"### {res.label} — Scan Error")
            lines.append("")
            lines.append(f"Exit code: `{res.exit_code}`")
            if res.error_message:
                lines.append(f"Details: {res.error_message}")
            lines.append("")
        elif res.findings:
            lines.append(f"### {res.label} — Known Vulnerabilities")
            lines.append("")
            lines.append("| Package | Version | ID | Fix Versions | Summary |")
            lines.append("| :--- | :--- | :--- | :--- | :--- |")
            for item in res.findings:
                fixes = ", ".join(item.fix_versions) if item.fix_versions else "None available"
                summary = _escape_markdown_cell(_truncate_single_line(item.description))
                lines.append(
                    f"| `{_escape_markdown_cell(item.package)}` "
                    f"| `{_escape_markdown_cell(item.version)}` "
                    f"| `{_escape_markdown_cell(item.vuln_id)}` "
                    f"| {_escape_markdown_cell(fixes)} "
                    f"| {summary} |"
                )
            lines.append("")

    return "\n".join(lines)


def print_console_report(results: list[ScanResult]) -> None:
    print("Dependency Vulnerability Scan Summary (pip-audit)")
    print("=" * 50)
    for res in results:
        if res.status == "clean":
            print(f"[PASS] {res.label}: {res.package_count} packages checked, 0 vulnerabilities")
        elif res.status == "vulnerable":
            print(
                f"[FAIL] {res.label}: {res.package_count} packages checked, "
                f"{len(res.findings)} vulnerability finding(s)"
            )
            for item in res.findings:
                fixes = ", ".join(item.fix_versions) if item.fix_versions else "none available"
                print(
                    f"  - {item.package}=={item.version} | {item.vuln_id} | fix: {fixes}"
                )
        else:
            print(f"[ERROR] {res.label}: exit code {res.exit_code} - {res.error_message}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run pip-audit against CobaltKey dependency declarations and installed environment."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "audit-reports",
        help="Directory where JSON and Markdown audit reports are written.",
    )
    parser.add_argument(
        "--summary-file",
        type=Path,
        default=None,
        help="Optional Markdown summary file (defaults to $GITHUB_STEP_SUMMARY if set).",
    )
    args = parser.parse_args(argv)

    output_dir: Path = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    targets = [
        ("runtime", "Runtime (requirements.txt)", ["-r", "requirements.txt", "--strict"]),
        ("development", "Development (requirements-dev.txt)", ["-r", "requirements-dev.txt", "--strict"]),
        ("environment", "Installed Environment", []),
    ]

    results: list[ScanResult] = []
    for name, label, extra_args in targets:
        results.append(run_scan(name=name, label=label, extra_args=extra_args, output_dir=output_dir))

    print_console_report(results)

    markdown = format_markdown_summary(results)
    summary_path = output_dir / "summary.md"
    summary_path.write_text(markdown, encoding="utf-8")

    env_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    target_summary: Path | None = args.summary_file or (Path(env_summary) if env_summary else None)
    if target_summary is not None:
        with target_summary.open("a", encoding="utf-8") as fh:
            fh.write(markdown + "\n")

    has_issues = any(res.status != "clean" for res in results)
    return 1 if has_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
