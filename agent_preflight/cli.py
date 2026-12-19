from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import FAIL, PASS, SKIP, WARN, Report, run_preflight

ICONS = {PASS: "✓", WARN: "!", FAIL: "✗", SKIP: "-"}
DEFAULT_CONFIG = ".agent-preflight.json"

STARTER = {
    "task": "describe the job the agent is about to do",
    "min_free_disk_gb": 2,
    "min_free_memory_mb": 512,
    "require_clean_git": False,
    "env": [],
    "commands": ["git"],
    "paths": [],
    "writable_paths": ["."],
    "dns": [],
    "urls": [],
    "estimate": {
        "estimated_cost_usd": 1.0,
        "max_cost_usd": 5.0,
        "estimated_minutes": 30,
        "max_minutes": 120,
    },
    "blast_radius": {
        "writes_files": True,
        "deletes_files": False,
        "sends_messages": False,
        "spends_money": False,
        "publishes": False,
        "touches_production": False,
    },
}


def render(report: Report) -> str:
    lines = [f"Agent Preflight: {report.task}", ""]
    width = max((len(c.name) for c in report.checks), default=0)
    for check in report.checks:
        lines.append(f"  {ICONS[check.status]} {check.name:<{width}}  {check.detail}")
        if check.fix and check.status in (FAIL, WARN):
            lines.append(f"      fix: {check.fix}")
    data = report.as_dict()
    counts = data["counts"]
    lines += [
        "",
        f"  {counts[PASS]} passed, {counts[WARN]} warnings, "
        f"{counts[FAIL]} failed, {counts[SKIP]} skipped",
        f"  Verdict: {report.verdict}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-preflight",
        description="Check logins, quota, disk, git, network, budget, and blast "
                    "radius before an AI agent starts a long task.",
    )
    parser.add_argument("--version", action="version",
                        version=f"agent-preflight {__version__}")
    sub = parser.add_subparsers(dest="command")

    check_parser = sub.add_parser("check", help="run the checks (default)")
    check_parser.add_argument("-c", "--config", default=DEFAULT_CONFIG,
                              help=f"config file (default: {DEFAULT_CONFIG})")
    check_parser.add_argument("--json", action="store_true",
                              help="print machine-readable JSON")

    init_parser = sub.add_parser("init", help="write a starter config")
    init_parser.add_argument("-c", "--config", default=DEFAULT_CONFIG)
    init_parser.add_argument("--force", action="store_true",
                             help="overwrite an existing config")

    args = parser.parse_args(argv)
    command = args.command or "check"
    config_path = Path(getattr(args, "config", DEFAULT_CONFIG))

    if command == "init":
        if config_path.exists() and not args.force:
            print(f"{config_path} already exists. Use --force to overwrite.",
                  file=sys.stderr)
            return 2
        config_path.write_text(json.dumps(STARTER, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {config_path}. Edit it, then run: agent-preflight check")
        return 0

    if config_path.exists():
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"{config_path} is not valid JSON: {exc}", file=sys.stderr)
            return 2
        base = config_path.resolve().parent
    else:
        config = {"task": "quick check, no config file"}
        base = Path.cwd()

    report = run_preflight(config, base)
    if getattr(args, "json", False):
        print(json.dumps(report.as_dict(), indent=2))
    else:
        print(render(report))
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
