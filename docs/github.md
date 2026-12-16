# GitHub coordination runbook

The issue body is the spec. **Project Status** is the workflow lane. Labels describe attributes/origin; a closed issue keeps them. The workflow ledger, not the board, decides review order, candidate eligibility and release authority. See the [issue skill](../skills/issues/SKILL.md) for the cross-tool sequence and [operations](operations.md) for interruption handling.

## Set up the private local writer

The journal and SQLite store are private to one runtime. Do not grant peer systems access to those files. Publish code and evidence in the remote repo, verified decision receipts on issues, and stage on the Project board. For a GitHub-only consumer, use its remote workflow rather than the legacy tracker/workflow commands; this release does not implement a GitHub-native approval backend.

Use Python 3.10+, a GitHub.com Projects v2 project and a recent `gh` supporting `gh api --paginate --slurp`. Run `gh auth status` and verify the exact repository and owner/project are visible. The coordinating account needs issues write and project write, including visibility of **all** project items and assignable configured PM logins. General `gh project` OAuth usage needs `project`; use only the repository access required. Creating organization-owned views with a fine-grained token needs organization Projects write; GitHub documents different token support for user-owned views. Don't broaden permissions implicitly: a human project administrator can create the proposed views in the UI. Keep the submission App separate with no Projects access.

In the approved config, use `github.repo` (canonical `owner/repo`), `owner` (project owner), `number` (positive project number), one holder indicator per PM — `logins` (GitHub login) or `holder_labels` (label) — and `writer_dir` (private, absolute **local** directory on the designated coordination host, separate from package installs/backup). See `examples/config.json`. Optional `statuses` maps `backlog`, `progress`, `waiting`, `review`, `done` to five distinct existing Status option names. Optional `intake_from` is a JSON list of distinct, nonblank, exact Status names (e.g. `["Todo"]`) from which intake may move a card into backlog. Unset and backlog are always accepted. Do not configure an active or Done auto-add default. Do not share SQLite over a network filesystem, copy writer databases between independent running agents, or delete a lock to force a retry. Back up the local journal independently while the writer is stopped.

## PMs without GitHub accounts use holder labels

The baton is a **holder indicator**, not an assignment feature. By default a PM holds it through GitHub assignment, which needs an assignable account. When a participating PM has no GitHub account and cannot be given an organization seat, configure their baton as a repository label instead:

```json
"github": {
  "owner": "example-org", "repo": "example-org/example-web", "number": 1,
  "logins": {"Chris": "example-pm"},
  "holder_labels": {"Angel": "pm:angel"}
}
```

Rules:

- Every configured PM has **exactly one** indicator: a login in `logins` **or** a label in `holder_labels`, never both and never neither.
- Holder labels are lowercase-safe, distinct, up to 50 characters (`[A-Za-z0-9][A-Za-z0-9_.:-]*`) and must not be `alpha`, `stable-feedback` or `beta-feedback`. Use one per PM, e.g. `pm:chris`, `pm:angel`. Create them in the repository during setup and read them back; `tracker inspect` reports them under `missing_labels`.
- A transition sets the new holder's indicator and clears every other holder label while preserving all unrelated labels (origin, phase, feedback). A PM with a login is still assigned, so assignment and labels stay in sync with the ledger.
- Readback requires exactly one holder: the configured indicator of the named PM and no other PM login or holder label. `tracker card NUMBER` reports the resolved holder in `holder` alongside raw `assignees` and `labels`.
- The label **is** the notification. No agent may watch GitHub assignment to decide who holds an issue, and no automation may add or remove holder labels outside the tracker.
- Holder labels are state, not attributes: the writer excludes them from the preserved-label baseline and keeps them out of the journal's unrelated-label set. On `complete` the last holder indicator is retained, as assignment is, so a closed issue still shows who held it. A stale holder label is cleared by the next transition.
- Project views may filter on holder labels (e.g. `label:"pm:angel"` for one PM's queue). Do not use them to infer review order or approval; the ledger decides that.

The coordinating account needs issues write and project write, including visibility of **all** project items and assignable configured PM logins. Account-less PMs need no GitHub identity, no seat and no access; they interact only through the project's agreed channel, and their agent is responsible for authenticating them there.

Route every pair to **one writer service/operator queue on one host**, including the workflow ledger. Reserve that queue across each compound workflow+tracker transition until both reads agree. The CLI takes a SQLite `BEGIN IMMEDIATE` lock around the full remote read/check/write/readback and uses a separate durable SQLite journal for in-flight work. This protects cooperating tracker invocations, not independent clones, GitHub UI writers or automation. Remove other status writers, automatic close-to-Done rules and label-removal automation, or stop and resolve the conflict with the PM. Polling after writes does not provide a distributed lock. No silent retries on permission/rate failures.

## Discover, propose, establish

1. Inspect the exact repository, Issues setting and intake/templates, owner Projects, repo links, labels and views: `gh repo view OWNER/REPO`, `gh project list --owner OWNER`, `gh label list -R OWNER/REPO --limit 1000`, and `gh project field-list NUMBER --owner OWNER --format json`. Read all relevant pages, including the active lanes outside the PM queue view. Verify actual Project automation and its scope, including auto-add defaults and close-to-Done rules. Confirm which existing assets to adopt; a title alone is not identity. Never create a replacement because a read failed. Agree on issue intake (problem/outcome, scope, acceptance checks and evidence) without filing a test issue.
2. With authority for the exact GitHub changes, provision only the agreed Project, actual repository link, labels (`alpha`, `stable-feedback`, and `beta-feedback` when testing is configured), and needed fields/views. For a new private setup verify Project visibility before linking. Map `backlog`, `progress`, `waiting`, `review`, and `done` to five distinct existing Status options, using Backlog, In Progress, Waiting for Review, In Review and Done for a fresh board when available. Progress, waiting and review occupy the active slot. For a fresh PM queue, use a single-select Priority field (High, Normal, Low; unset is untriaged) and a repository-scoped view showing Status and Priority. Adopt compatible existing fields and views; do not rename meanings underneath active work. Allow only one writer for each transition; do not disable shared automation that affects other repositories. Read back the exact repo, Project owner/number/ID, visibility and link (not just a default repo or item membership), fields, view, access and automation. `tracker inspect` reports identity, missing labels/options, view differences and active issues without GitHub writes, but it writes local tracker state and does not replace those independent reads.
   For general setup, wait for setup approval before provisioning; the named private repository flow defines its own scoped GitHub authorization in `INIT.md`. Neither grants access the agent does not already have.
3. `tracker views` prints expected and observed views; `tracker views --apply` creates only missing named table views and verifies layout+filter by rereading the Project. It refuses a duplicate/mismatched existing view; resolve in the UI under the setup approval and rerun inspection. If an API is unavailable/forbidden or a view-create reply was lost, inspect the actual project's views before any retry; if definitely absent, create the exact proposed view manually then rerun. Do not delete unmanaged views. Test the filters with **existing** representative issues in the UI; record any examples not available, rather than creating test issues in production.
4. A saved view only sees project members. Configure approved auto-add or use `tracker attach N` for open Beta/Stable reports; this must not select them for Alpha. Triage separately. The PM chooses which reports/ideas enter development; `intake` adds `alpha` without removing origin labels. Archiving active cards or manually changing lane/labels can invalidate the shared state; reconcile under the same writer.

Default filters, with `is:issue is:open repo:OWNER/REPO` prepended to each:

| Table view | Filter |
|---|---|
| Beta feedback (when a testing phase exists) | `label:beta-feedback -label:alpha -status:"Done"` |
| Stable feedback | `label:stable-feedback -label:alpha -status:"Done"` |
| Alpha backlog | `label:alpha status:"Backlog"` |

Replace Status names with configured values. Origin survives selection and closure. These are the two standard workflow adapters; for custom phase/target layouts explicitly resolve backlog/slot and feedback-view semantics at setup. Do not represent multiple independent development slots using these commands without another approved adapter.

## Commands and recovery

`tracker` means `python3 -m pipeliner.tracker --config /absolute/effective.json`. Run `--help` on the module or any subcommand. Use the exact effective configuration, including any deferred active-issue policy. All output is JSON on success; an error is not evidence that no mutation occurred.

| Command | Result and retry rule |
|---|---|
| `draft KEY --pm PM --spec FILE` / `show KEY` | Local exact draft, search hits, requester and digest. A new revision removes approval. No remote writes. |
| `approve KEY --pm PM --digest SHA` / `create KEY` | Only after that requester approves this revision. Durable attempt marker precedes POST. After timeout retry `create` on the **same key**: locate the exact marker across all pages of open/closed issues; verify title/body, issue identity, labels and project lane. No automatic second POST. |
| `retry-create KEY --pm PM --digest SHA --evidence TEXT` | Exceptional recovery **only** after the first POST is proven not applied (e.g., definite validation rejection), the cause is fixed and requester authorizes retry. Give a non-secret evidence/message reference; zero search matches alone is not proof. The command cross-checks absence, records evidence and makes one new attempt. On ambiguity do not use it. |
| `attach N` / `intake N --pm PM` | Attach feedback with no admission, or admit a PM-selected issue to backlog. Read current card/labels; resume missing steps. Neither consumes a slot. |
| `card N` / `active` / `start N --pm PM` | Inspect all current project cards, not just this repo or an open-only query. In-progress, waiting and in-review occupy the slot. Incomplete or inaccessible board/schema blocks starts; report conflicts to the PM. |
| `handoff N --pm NEXT` / `review N --pm HOLDER` / `progress N --pm HOLDER` | Mirror the ledger, including restart to starter. Replace the partnered holder indicator (assignment for a PM with a GitHub account, holder label for one without), preserve unrelated assignees and labels, verify holder and Status. `review` checks the existing holder. |
| `complete N` | After the approved build reaches `verify-done`, close as completed and set Done, retaining labels. Verify remote state **before** local `finish`. |

Before the first remote mutation, the writer journals existing unrelated labels and assignees; holder labels are state and are re-derived each attempt, never treated as unrelated. `active` shows the pending operation. A missing holder indicator fails readback; an identical retry restores missing unrelated assignees and labels without removing newly observed ones. Finish pending operations before upgrading from a writer that did not record the label and assignee baselines: the new writer cannot reconstruct them. Retry the identical command; read/skip already-applied steps and verify completion. Never pick a different holder/issue to clear a journal. After external drift, stop, compare both systems, restore the authorized expected state with the PM, then retry. Do not erase the DB, blindly replay POSTs, or clear someone else's reservation. If a journaled operation and the workflow disagree, do not implement, rotate the baton, release the slot or promote until reconciled.

**Official references (GitHub.com):** [Project filter syntax](https://docs.github.com/en/issues/planning-and-tracking-with-projects/customizing-views-in-your-project/filtering-projects), [Projects GraphQL types](https://docs.github.com/en/graphql/reference/projects), [create an organization- or user-owned view](https://docs.github.com/en/rest/projects/views?apiVersion=2026-03-10), [REST issues](https://docs.github.com/en/rest/issues/issues), [gh API pagination](https://cli.github.com/manual/gh_api), [gh project](https://cli.github.com/manual/gh_project). The test fixture exercises remote effects at the `gh` boundary; it does not certify a particular account, token, API deployment, view membership or live Project.
