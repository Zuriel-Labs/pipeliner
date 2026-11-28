# Workflow ledger: operating contract

The ledger coordinates one project’s active issue, approvals and release decisions. It **does not** authenticate people, contact GitHub, run checks, or deploy. Supply real PM instructions, QA reports and readback receipts; actor flags and free text are attestations, not access control or proof. Keep credentials out of evidence. The GitHub issue remains the specification and task list.

## Point every operator at the same state

Resolve the issue-effective **package** and **config** through `pipeliner.setup effective` (see [setup](setup.md)). Every command, including `status` and `history`, requires an explicit absolute `--db` path on one trusted coordinator. There is no working-directory default. Choose a location outside both the package and the entire managed `.pipeliner` tree, such as `/srv/project-state/workflow.sqlite3`. The CLI resolves symlinks and rejects managed destinations before creating directories or opening SQLite. Do not put separate copies in each checkout or use a shared filesystem without reliable SQLite locking. Restrict directory access to trusted operators. From the effective package directory, for example in a POSIX shell:

```sh
wf() { python3 -B -m pipeliner.workflow --config "$CONFIG" --db "$LEDGER" "$@"; }
wf status
wf history
```

`CONFIG` is the returned JSON file path; `LEDGER` is the agreed project database path. Global options precede the subcommand. Every successful mutation returns the new JSON state, increments `revision`, and appends a timestamped `history` entry in the same SQLite transaction. `wf --expect 12 ...` performs a compare-and-set against revision 12. **Use the observed revision for writes**, especially after a handoff or external action. On contention or uncertain completion, read again. Read commands may initialize an empty database; verify the path before interpreting revision zero as an empty project.

Config keys: `pairs` (ordered objects with `pm`, `agent`), `targets` (names), `phases` (ordered `name`, `kind`, `purpose`), `review` (`count`, `selection`, `restart`). `start` copies these fields into the issue. Other issue commands use this frozen policy; a changed config on disk never silently changes active reviewers. After an approved **immediate** reconfiguration, use the new effective `--config` and `configure-active --pm STARTER --issue ID --note RECEIPT`. This restarts review from the starter against the same artifact and full scope. Resolve outstanding waits first. If the starter, targets or active phase no longer fit, stop and reconcile the proposed configuration; do not silently map an active issue to another phase. For a deferred change keep using the prior issue-effective package/config until `finish`; subsequent starts use the new config. Before changing phase identities, reconcile release heads and outstanding intents with the actual environments. Never reuse an old phase name for an unrelated environment.

## From PM start to verified completion

1. Check the *entire* GitHub Project for active Status values, the local slot, approved issue, phase, targets and chosen pair. Use [the issue skill](../skills/issues/SKILL.md) and the configured tracker. Stop and report conflicts; one slot covers all pairs/targets and all three active lanes. Within the serialized operator queue, start and verify the tracker card first, then reserve the same issue in the local ledger; read both back before development. Other issues may enter backlog throughout.
2. Register the exact build or immutable manifest for all in-scope targets. Use a **new** immutable build ID on every code or artifact change; version, branch, tag or environment alone is not a build identity. Record the source revision, per-target digests, baseline, observed build/run and limitations in the issue/evidence referenced by `--note`.
3. Perform independent QA, then deliver the dark HTML showcase. Record which exact candidate the PM tested, what they observed and their explicit disposition. These examples illustrate syntax, not evidence to copy:

```sh
wf start --pm Ana --issue 42 --phase Alpha                 # optional repeated --target NAME
wf note --agent Dev --issue 42 --note "$BASELINE_AND_ISSUE_PLAN_REF"
wf candidate --agent Dev --issue 42 --build "$ID" --version "$VERSION" --environment "$ENV" --note "$MANIFEST"
wf qa --agent Dev --reviewer "$QA_AGENT" --issue 42 --build "$ID" --result approve --evidence "$QA_REPORT"
wf showcase --pm Ana --issue 42 --build "$ID" --result approve --evidence "$PM_REPLY_AND_SHOWCASE"
```

`active.step` is the next local action. `qa` or `showcase` with `--result feedback` returns to implementation; update the issue’s tasks and evidence. On code change, register the new `candidate` immediately. All earlier approvals are invalid, regardless of who found or fixed the problem. For documentation-only remediation with an unchanged candidate, use `docs-ready --agent ... --issue ... --note ...`, then QA and showcase again without resetting earlier approvals. Use `note` to record unplanned work/checks that do not change the step. A documentation edit that changes the distributed artifact is an artifact change. Use the first full showcase even if QA feedback preceded it.

| Step | Who acts / what to do |
|---|---|
| `implement`, `qa` | Holder’s agent implements and arranges QA by a different, suitably equipped subagent. Record report and independent reviewer identity. |
| `showcase` | Current PM tests the exact build and approves or gives feedback. Neither passing tests nor handoff is PM approval. |
| `choose` | Starting PM selects `count − 1` colleagues using repeated `--reviewer` with `choose --pm ... --issue ...`. Asked at handoff, not at issue start. |
| `await-review` | Mark the returned holder — assign a PM with a GitHub account, set a holder label for one without — and set the configured waiting-review Project Status. Read holder and Status back. Only on that PM’s prompt run `review --pm ... --issue ...`, set/read back the configured in-review Status, and conduct QA and showcase. |
| `verify-done` | All required PMs approved the same build. Fulfil configured checks, close the GitHub issue and set Done without removing labels; read back all three. `finish --agent ... --issue ... --build ... --evidence ...` records those receipts and clears the active slot. This is not another PM gate. |

The starting PM always reviews first. With `all` the sequence follows configured pair order cyclically from the starter. `random` samples distinct colleagues; `round-robin` rotates selection per starter across issues/selections; `starting-pm` asks at handoff. Selected colleagues review in configured cyclic order. `retain` keeps the set on restart; `reselect` runs the configured selection again (not a guarantee of different people). One required PM never hands off. `block` and `resume` require current `--pm`, `--issue` and a `--note`; blocking never frees the slot or transfers the baton.

## Promotion is an intent, then an observed release

Only act on a participating PM’s explicit request. With the appropriate effective config, use `wf promote --pm PM --to PHASE --authority PM_MESSAGE_REF` for the next adjacent release stage. A development head exists only after `finish`; a testing head exists only after verification at the destination. `release` pins the source issue, exact candidate, target scope, PM and path. No eligible source means no release. Ideas-to-backlog is a PM-directed tracker operation, not an artifact promotion. Custom pipelines may have several development phases: approve their baselines, interactions, destinations and verification during setup. The ledger implements a **linear adjacent path and one active issue**, not a branching release graph. It refuses an incoming promotion into a phase actively developing another issue. Stop rather than approximating an unsupported workflow.

With an active issue, record the PM’s choice via `--mode`:

- `last`: select the source phase’s latest fully approved build now, excluding in-flight work.
- `wait-auto`: on verified issue completion select the then-eligible head of the requested **source phase**. Dev→Beta includes the newly approved Dev build; Beta→Stable uses verified Beta, never newly finished Dev. Records one release intent for the operator to execute; no daemon is required.
- `wait-fresh`: clear the wait on completion without issuing a release. Stop until a new PM request. No reminders or invitations to promote.

Only one pending request/release is allowed. Execute the project’s authorized distribution process for the pinned artifact. Read the destination’s real environment/build identifier and all intended targets back. Only then record `wf --expect REV confirm-release --to PHASE --build "$ID" --evidence "$DESTINATION_RECEIPT"`. The destination head changes only upon confirmation. If build/deployment failed, keep the intent and report failure; never mark a failure confirmed. On explicit cancellation by the requesting PM use `cancel-release --pm PM --note REASON` only after reconciling the destination; it does not roll back a live release.

## Recovery and manual synchronization

Local SQLite, GitHub and deployment platforms are separate systems, not a distributed transaction. Serialize operations on the shared coordinator. Read the local `status`/`history` plus the actual issue number, holder (assignment, holder label or both as configured), Project Status, open/closed state, labels, and artifact destination as applicable. Use the project’s configured Status names (not labels) for in-progress, waiting, in-review and Done. At every handoff or restart match the local holder and candidate to the GitHub holder indicator and review evidence. A PM configured with a `holder_labels` entry is marked by that label; one configured with a login is assigned. Both forms are read back and only one may be present. For a confirmed remote change with a missing local receipt, finish the missing local step against its observed revision. If a local transition succeeded but a remote update failed, apply only the missing authorized remote change and verify it. If outcomes conflict or are unknown, halt mutations; retain the slot/holder or pinned intent and escalate with the exact observed states. Never invent an approval, delete a lock, replay a deploy blindly, or substitute a newer build.

Back up the database separately from the installer package using SQLite’s online backup or a quiescent copy with every writer stopped and journal state accounted for. Test restoration on a **separate** path with `status` and `history`. Before resuming writes, compare restored candidate, holder, approvals, revision, heads and pending release against GitHub, PM receipts and actual deployed identities. An empty database cannot establish the provenance of an existing release: reconcile independently before enrolling a project, and do not promote an unrecorded build as if it had completed these approvals.
