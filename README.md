<p align="center">
  <img src="assets/banner.svg" alt="Agent Preflight banner" width="100%">
</p>

<p align="center">
  <a href="https://github.com/moorvem/agent-preflight/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/moorvem/agent-preflight/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
  <img alt="Zero dependencies" src="https://img.shields.io/badge/dependencies-0-brightgreen">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-green"></a>
</p>

<p align="center">
  <b>Your agent ran for two hours, then died because a login had expired.</b><br>
  Agent Preflight checks the boring stuff first and gives you a plain GO or NO-GO.
</p>

---

## Why

Long agent tasks fail in dull ways. The disk fills up. A token is missing. Git has uncommitted work the agent is about to overwrite. The API is down, the budget estimate is already over the limit, or nobody noticed the job sends messages to real people.

None of that needs a smarter model. It needs a checklist that runs in a second, before the expensive part starts. Pilots do this before every flight. Agents should too.

## What it checks

| Check | What it tells you |
|---|---|
| Disk and memory | Enough room for the job, or it stops now |
| Git | Current branch, uncommitted changes, clean tree if you require it |
| Environment variables | Present or missing. Values are never printed |
| Commands | `ffmpeg`, `node`, `ssh`, anything the job needs on PATH |
| Paths | Files and folders that must exist, folders that must be writable |
| DNS and URLs | Services reachable before the agent depends on them |
| Budget and time | Your estimate against your limit |
| Blast radius | Writes, deletes, messages, money, publishing, production |

Every failure comes with a fix line. The exit code is `1` on NO-GO, so scripts and CI can stop the launch on their own.

## Install

Python 3.10 or newer. There are no dependencies.

```bash
git clone https://github.com/moorvem/agent-preflight.git
cd agent-preflight
pip install .
```

Or run it straight from the clone, no install step:

```bash
python3 -m agent_preflight check
```

## Quick start

Create a config in your project:

```bash
agent-preflight init
```

That writes `.agent-preflight.json`. Edit it for the job, then check:

```bash
agent-preflight check
```

```text
Agent Preflight: deploy the telegram bot

  ✓ disk                                    128.9 GB free
  - git                                     not a git repository
  ✗ env TELEGRAM_BOT_TOKEN                  missing or empty
      fix: Set TELEGRAM_BOT_TOKEN before starting the agent.
  ✓ command git                             /usr/bin/git
  ✓ command ssh                             /usr/bin/ssh
  ✓ writable .                              writable
  ✓ dns api.telegram.org                    resolves
  ✓ url https://api.telegram.org            HTTP 200
  ✓ budget                                  estimated $0.5 of $3
  ✓ time                                    estimated 15 of 60 min
  ! blast radius: writes files              declared in config, confirm before launch
  ! blast radius: sends messages to people  declared in config, confirm before launch
  ! blast radius: touches production        declared in config, confirm before launch

  8 passed, 3 warnings, 1 failed, 1 skipped
  Verdict: NO-GO
```

Better to learn about the missing token now than after the deploy script has been running for an hour.

## Config

One JSON file per project. Every field is optional.

```json
{
  "task": "render a 60 second explainer video",
  "min_free_disk_gb": 5,
  "min_free_memory_mb": 2048,
  "require_clean_git": true,
  "env": ["OPENAI_API_KEY"],
  "commands": ["ffmpeg", "node"],
  "paths": ["package.json"],
  "writable_paths": ["."],
  "dns": ["api.openai.com"],
  "urls": ["https://api.openai.com"],
  "estimate": {
    "estimated_cost_usd": 1.2,
    "max_cost_usd": 5,
    "estimated_minutes": 90,
    "max_minutes": 180
  },
  "blast_radius": {
    "writes_files": true,
    "deletes_files": false,
    "sends_messages": false,
    "spends_money": false,
    "publishes": true,
    "touches_production": false
  }
}
```

Two ready-made configs live in [`examples/`](examples/): one for rendering a video, one for deploying a bot.

### Field notes

`env` lists variable names only. The check confirms each one is set and never prints or stores the value.

`urls` sends a HEAD request. A `401` or `403` counts as a warning, since the service answered and your agent may hold credentials this check does not.

`blast_radius` is a declaration, not a detector. You state what the job may touch, and each true flag shows up as a warning so a human confirms it before launch. That pause is the point.

`estimate` compares numbers you provide. Agent Preflight does not guess what a model will charge you.

## Use it in scripts and CI

```bash
agent-preflight check && ./start-agent.sh
```

For other tools, ask for JSON:

```bash
agent-preflight check --json
```

```json
{
  "task": "deploy the telegram bot",
  "verdict": "NO-GO",
  "counts": { "pass": 8, "warn": 3, "fail": 1, "skip": 1 },
  "checks": [
    { "name": "env TELEGRAM_BOT_TOKEN", "status": "fail",
      "detail": "missing or empty",
      "fix": "Set TELEGRAM_BOT_TOKEN before starting the agent." }
  ]
}
```

## Use it with your agent

Paste this into `AGENTS.md`, `CLAUDE.md`, or your system prompt:

```md
Before starting any task that may run longer than 10 minutes, spend money,
send messages, publish, or touch production, run `agent-preflight check`.
If the verdict is NO-GO, stop and report the failed checks with their fix
lines. Do not work around a failed check without asking.
```

That one paragraph has saved more than one long run already.

## Commands

```text
agent-preflight check [-c CONFIG] [--json]   run the checks
agent-preflight init  [-c CONFIG] [--force]  write a starter config
agent-preflight --version
```

Without a config file, `check` still runs a quick pass over disk and git in the current folder.

## Privacy

Everything runs locally. The only network traffic is the DNS lookups and HEAD requests you list in your own config. No accounts, no telemetry, no uploads. Secret values are never printed.

## Roadmap

Ideas people have asked about, in no promised order: quota checks for common APIs, a `--watch` mode for scheduled agents, per-agent presets for Claude Code and Codex, and a small HTML report you can share with a team.

Open an issue if your agent died in a way a checklist could have caught. Those stories are the spec.

## Contributing

Bug reports and small pull requests are welcome. Run the tests before you send one:

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT. Use it, fork it, ship it with your agent.
