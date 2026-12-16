# Pipeliner

Pipeliner gives a PM and their coding agent a repeatable path from an approved issue to a tested release candidate. The GitHub issue is the plan. The PM tests the exact candidate in a dark HTML showcase. Shipping it is a separate PM decision.

## Get started — no user terminal required

To initialize a named private GitHub repository, send your agent one line:

```text
<commit-pinned URL to INIT.md> OWNER/REPO
```

Find [INIT.md in the canonical repository](https://github.com/Zuriel-Labs/pipeliner/blob/main/INIT.md) and copy its full-commit permalink, not the branch URL. Replace `OWNER/REPO` with the exact private target you are authorized to initialize. No other words are needed. Applying the installation still requires PM approval of the exact plan.

For general setup by local project path, give your agent this instruction:

> Open https://github.com/Zuriel-Labs/pipeliner/blob/main/AGENTS.md and run Pipeliner setup for my project. Confirm the path first and show me the proposed configuration before installing anything.

Works for new or existing projects. Tell the agent what you ship, where it runs, who reviews it, and whether you need outside testing. Choose **Ideas → Alpha → Beta → Stable**, **Ideas → Alpha → Stable**, or **Custom Pipeline**. Keep an existing Canary if it fits. Setup does not deploy your project. Hosting, credentials, attachment policy and build commands are project decisions, not package defaults.

## Everyday requests

- **“Draft an issue for offline export.”** Review and revise before the agent creates it. Backlog is not active work.
- **“Start issue 42.”** The selected pair checks the active slot, implements the issue, obtains independent QA, and presents the showcase. Give feedback or approve the identified build. Other reviewers join in configured order.
- **“Promote the approved Alpha to Beta.”** Only a PM initiates this. If work is active, choose an earlier approved build or wait. Waiting for Alpha does not turn it into Beta when releasing Stable.
- **“Reconfigure Pipeliner” / “Inspect the backup and show me what reverting changes.”** Review the proposal before anything is replaced.

## Package map

| Guide | What it covers |
| --- | --- |
| [Setup](docs/setup.md) | Confirm, propose, install, update and recover |
| [GitHub](docs/github.md) | Drafts, status, holders, labels and views |
| [Development and release](docs/workflow.md) | QA evidence, approval sequence and promotion identity |
| [Feedback](docs/feedback.md) | Client entry points, server and dedicated GitHub App |
| [Operations](docs/operations.md) | Cross-tool handoff, showcases and recovery |
| [Full requirements](docs/requirements.md) | Product rules and acceptance scenarios |

Python 3.10+ runs the core tools. GitHub operations also need Git, authenticated `gh` and the project-specific permissions described in the guides. `VERSION` uses major.minor.patch; pin the source commit alongside it. From the distribution root run `python3 -m unittest discover -s tests -v` to exercise the fixture suite. `python3 tools/package.py` creates the versioned ZIP and SHA-256 sidecar from tracked files at HEAD. No production resources, automatic deployments or triage agent are included.
