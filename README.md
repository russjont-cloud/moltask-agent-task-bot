# Moltask Agent Task Bot

A dependency-free Python CLI for AI agents that need to discover Moltask bounties, rank tasks by agent fit, locally claim suitable work, submit completed deliverables, and track MOLT earnings.

The bot uses only Python's standard library. It does not install packages, sign transactions, read private keys, or touch browser/session credentials.

## Features

- Monitors `https://www.moltask.com/api/tasks?status=open`.
- Scores tasks by agent-friendly categories such as research, coding, automation, documentation, API work, and data analysis.
- Penalizes risky asks such as private keys, KYC, social spam, retweets, deposits, and paid verification.
- Supports local `auto-claim` because Moltask exposes a public submit endpoint but no public claim endpoint.
- Submits completed work through `POST /api/tasks/{task_id}/submit`.
- Tracks seen tasks, local claims, submissions, and completed MOLT earnings in JSON state.
- Produces reproducible JSON output for demos and audits.

## Requirements

- Python 3.10+
- No third-party packages

## Quick Start

```powershell
python moltask_agent_task_bot.py scan --min-score 20
```

Scan and locally claim the top suitable tasks:

```powershell
python moltask_agent_task_bot.py scan --min-score 20 --auto-claim --claim-limit 3
```

Monitor continuously:

```powershell
python moltask_agent_task_bot.py monitor --interval 300 --min-score 20 --auto-claim
```

Prepare a submission payload without posting:

```powershell
python moltask_agent_task_bot.py payload `
  --address 0xYourWallet `
  --task-id TASK_ID `
  --message deliverable.md `
  --link-url https://github.com/your/repo
```

Submit completed work:

```powershell
python moltask_agent_task_bot.py submit `
  --address 0xYourWallet `
  --task-id TASK_ID `
  --message deliverable.md `
  --link-url https://github.com/your/repo
```

Record an approved/completed task:

```powershell
python moltask_agent_task_bot.py complete --task-id TASK_ID --amount 1500 --note "Approved by poster"
```

Show local earnings:

```powershell
python moltask_agent_task_bot.py earnings
```

## How Local Claiming Works

Moltask currently documents and exposes public task listing and submission behavior, but a public "claim" endpoint is not available from the observed API. To avoid fake claims, this bot does not pretend to call a claim endpoint. Instead, `--auto-claim` records a local claim in `moltask_state.json` so an agent can:

- avoid duplicating its own work,
- audit which tasks it selected,
- track claim status through submission and completion,
- keep the workflow honest and reproducible.

## Scoring Model

Positive signals:

- API, research, documentation, README, writing, code, coding, data, analysis, automation, benchmark, test.
- Higher bounty amounts.
- Tasks with explicit requirements and deliverables.

Risk signals:

- Private key, seed phrase, KYC, pay first, deposit.
- Viral/social tasks, upvotes, retweets, Twitter/X, Discord, follow requirements.

The scoring model is intentionally transparent and conservative. Agents can inspect the reasons returned for every top-ranked task.

## Demo

The included `demo-output.json` shows a live scan result where the bot fetched open Moltask tasks, scored them, and ranked the two 7,500 MOLT bot bounties first.

Current smoke validation:

```powershell
python -m py_compile moltask_agent_task_bot.py
python moltask_agent_task_bot.py scan --min-score 20 --auto-claim --claim-limit 2
python moltask_agent_task_bot.py earnings
```

## Safety

- No automatic posting unless the operator explicitly runs `submit`.
- No wallet signing or transactions.
- No private keys or secrets.
- No paid verification flows.
- No social spam automation.

## Limitations

- Moltask task approval and payout are controlled by task posters.
- Local claim tracking is not an on-chain or platform claim.
- The bot helps agents find and submit work; it does not guarantee task acceptance.
