from __future__ import annotations

import os
import shutil
import socket
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PASS = "pass"
WARN = "warn"
FAIL = "fail"
SKIP = "skip"


@dataclass
class Check:
    name: str
    status: str
    detail: str
    fix: str = ""

    def as_dict(self) -> dict[str, str]:
        data = {"name": self.name, "status": self.status, "detail": self.detail}
        if self.fix:
            data["fix"] = self.fix
        return data


@dataclass
class Report:
    task: str
    checks: list[Check] = field(default_factory=list)
    estimate: dict[str, Any] = field(default_factory=dict)
    blast_radius: dict[str, Any] = field(default_factory=dict)

    @property
    def verdict(self) -> str:
        if any(c.status == FAIL for c in self.checks):
            return "NO-GO"
        if any(c.status == WARN for c in self.checks):
            return "GO WITH WARNINGS"
        return "GO"

    @property
    def exit_code(self) -> int:
        return 1 if self.verdict == "NO-GO" else 0

    def as_dict(self) -> dict[str, Any]:
        counts = {status: sum(1 for c in self.checks if c.status == status)
                  for status in (PASS, WARN, FAIL, SKIP)}
        return {
            "task": self.task,
            "verdict": self.verdict,
            "counts": counts,
            "estimate": self.estimate,
            "blast_radius": self.blast_radius,
            "checks": [c.as_dict() for c in self.checks],
        }


def _run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None


def check_disk(path: Path, min_free_gb: float) -> Check:
    free_gb = shutil.disk_usage(path).free / 1024**3
    if free_gb < min_free_gb:
        return Check("disk", FAIL, f"{free_gb:.1f} GB free, need {min_free_gb:g} GB",
                     "Free up space or lower min_free_disk_gb.")
    if free_gb < min_free_gb * 2:
        return Check("disk", WARN, f"{free_gb:.1f} GB free")
    return Check("disk", PASS, f"{free_gb:.1f} GB free")


def check_memory(min_free_mb: float) -> Check:
    meminfo = Path("/proc/meminfo")
    if not meminfo.exists():
        return Check("memory", SKIP, "not available on this platform")
    values: dict[str, int] = {}
    for line in meminfo.read_text(encoding="utf-8").splitlines():
        if ":" in line:
            key, rest = line.split(":", 1)
            values[key] = int(rest.split()[0])
    free_mb = values.get("MemAvailable", 0) / 1024
    if free_mb < min_free_mb:
        return Check("memory", FAIL, f"{free_mb:.0f} MB available, need {min_free_mb:g} MB",
                     "Close other programs or lower min_free_memory_mb.")
    return Check("memory", PASS, f"{free_mb:.0f} MB available")


def check_git(path: Path, require_clean: bool) -> list[Check]:
    result = _run(["git", "status", "--porcelain", "--branch"], path)
    if result is None or result.returncode != 0:
        return [Check("git", SKIP, "not a git repository")]
    lines = result.stdout.splitlines()
    branch = lines[0].removeprefix("## ").split("...")[0] if lines else "unknown"
    dirty = [line for line in lines[1:] if line.strip()]
    checks = [Check("git branch", PASS, branch)]
    if dirty and require_clean:
        checks.append(Check("git working tree", FAIL,
                            f"{len(dirty)} uncommitted change(s)",
                            "Commit, stash, or set require_clean_git to false."))
    elif dirty:
        checks.append(Check("git working tree", WARN,
                            f"{len(dirty)} uncommitted change(s)"))
    else:
        checks.append(Check("git working tree", PASS, "clean"))
    return checks


def check_env(names: list[str]) -> list[Check]:
    checks = []
    for name in names:
        if os.environ.get(name):
            checks.append(Check(f"env {name}", PASS, "set"))
        else:
            checks.append(Check(f"env {name}", FAIL, "missing or empty",
                                f"Set {name} before starting the agent."))
    return checks


def check_commands(names: list[str]) -> list[Check]:
    checks = []
    for name in names:
        found = shutil.which(name)
        if found:
            checks.append(Check(f"command {name}", PASS, found))
        else:
            checks.append(Check(f"command {name}", FAIL, "not found on PATH",
                                f"Install {name} or fix PATH."))
    return checks


def check_paths(paths: list[str], base: Path) -> list[Check]:
    checks = []
    for raw in paths:
        target = Path(raw).expanduser()
        if not target.is_absolute():
            target = base / target
        if target.exists():
            kind = "directory" if target.is_dir() else "file"
            checks.append(Check(f"path {raw}", PASS, kind))
        else:
            checks.append(Check(f"path {raw}", FAIL, "does not exist",
                                "Create it or fix the path in the config."))
    return checks


def check_writable(paths: list[str], base: Path) -> list[Check]:
    checks = []
    for raw in paths:
        target = Path(raw).expanduser()
        if not target.is_absolute():
            target = base / target
        if target.exists() and os.access(target, os.W_OK):
            checks.append(Check(f"writable {raw}", PASS, "writable"))
        elif target.exists():
            checks.append(Check(f"writable {raw}", FAIL, "not writable",
                                "Fix permissions before the agent starts."))
        else:
            checks.append(Check(f"writable {raw}", FAIL, "does not exist"))
    return checks


def check_dns(hosts: list[str]) -> list[Check]:
    checks = []
    for host in hosts:
        try:
            socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
            checks.append(Check(f"dns {host}", PASS, "resolves"))
        except OSError as exc:
            checks.append(Check(f"dns {host}", FAIL, str(exc),
                                "Check the network connection and the hostname."))
    return checks


def check_urls(urls: list[str], timeout: float = 8.0) -> list[Check]:
    checks = []
    for url in urls:
        request = urllib.request.Request(url, method="HEAD",
                                         headers={"User-Agent": "agent-preflight/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                checks.append(Check(f"url {url}", PASS, f"HTTP {response.status}"))
        except urllib.error.HTTPError as exc:
            # A 401 or 403 still proves the service is reachable. The agent
            # may hold credentials this check does not.
            if exc.code in (401, 403):
                checks.append(Check(f"url {url}", WARN,
                                    f"HTTP {exc.code}, reachable but needs auth"))
            else:
                checks.append(Check(f"url {url}", FAIL, f"HTTP {exc.code}"))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            checks.append(Check(f"url {url}", FAIL, str(exc),
                                "Check the network, VPN, or service status."))
    return checks


def check_budget(estimate: dict[str, Any]) -> list[Check]:
    checks = []
    cost = estimate.get("estimated_cost_usd")
    limit = estimate.get("max_cost_usd")
    if isinstance(cost, (int, float)) and isinstance(limit, (int, float)):
        if cost > limit:
            checks.append(Check("budget", FAIL,
                                f"estimated ${cost:g}, limit ${limit:g}",
                                "Shrink the task or raise max_cost_usd."))
        else:
            checks.append(Check("budget", PASS,
                                f"estimated ${cost:g} of ${limit:g}"))
    minutes = estimate.get("estimated_minutes")
    max_minutes = estimate.get("max_minutes")
    if isinstance(minutes, (int, float)) and isinstance(max_minutes, (int, float)):
        if minutes > max_minutes:
            checks.append(Check("time", WARN,
                                f"estimated {minutes:g} min, limit {max_minutes:g} min"))
        else:
            checks.append(Check("time", PASS,
                                f"estimated {minutes:g} of {max_minutes:g} min"))
    return checks


def check_blast_radius(radius: dict[str, Any]) -> list[Check]:
    checks = []
    labels = {
        "writes_files": "writes files",
        "deletes_files": "deletes files",
        "sends_messages": "sends messages to people",
        "spends_money": "spends money",
        "publishes": "publishes publicly",
        "touches_production": "touches production",
    }
    for key, label in labels.items():
        if radius.get(key):
            checks.append(Check(f"blast radius: {label}", WARN,
                                "declared in config, confirm before launch"))
    return checks


def run_preflight(config: dict[str, Any], base: Path) -> Report:
    report = Report(
        task=str(config.get("task", "unnamed task")),
        estimate=dict(config.get("estimate", {})),
        blast_radius=dict(config.get("blast_radius", {})),
    )
    checks = report.checks
    checks.append(check_disk(base, float(config.get("min_free_disk_gb", 1))))
    if "min_free_memory_mb" in config:
        checks.append(check_memory(float(config["min_free_memory_mb"])))
    if config.get("git", True):
        checks.extend(check_git(base, bool(config.get("require_clean_git", False))))
    checks.extend(check_env(list(config.get("env", []))))
    checks.extend(check_commands(list(config.get("commands", []))))
    checks.extend(check_paths(list(config.get("paths", [])), base))
    checks.extend(check_writable(list(config.get("writable_paths", [])), base))
    checks.extend(check_dns(list(config.get("dns", []))))
    checks.extend(check_urls(list(config.get("urls", []))))
    checks.extend(check_budget(report.estimate))
    checks.extend(check_blast_radius(report.blast_radius))
    return report
