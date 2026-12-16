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

Route every pair to **one writer service/operator queue on one host**, including the workflow ledger. Reserve that queue across each compound workflow+tracker transition until both reads agree. The CLI takes a SQLite `BEGIN IMMEDIATE` lock around the full remote read/check/write/readback and uses a separate durable SQLite journal for in-flight work. This protects cooperating tracker invocations, not independent clones, GitHub UI writers or automation. Use [automation reconciliation](#reconcile-automation) to resolve competing writers. Polling after writes does not provide a distributed lock. No silent retries on permission/rate failures.

## Discover, propose, establish

1. Inspect the exact repository, Issues setting and intake/templates, owner Projects, repo links, labels and views: `gh repo view OWNER/REPO`, `gh project list --owner OWNER`, `gh label list -R OWNER/REPO --limit 1000`, and `gh project field-list NUMBER --owner OWNER --format json`. Read all relevant pages, including the active lanes outside the PM queue view. Verify actual Project automation and its scope, including auto-add defaults and close-to-Done rules. Confirm which existing assets to adopt; a title alone is not identity. Never create a replacement because a read failed. Agree on issue intake (problem/outcome, scope, acceptance checks and evidence) without filing a test issue.
2. With authority for the exact GitHub changes, provision only the agreed Project, actual repository link, labels (`alpha`, `stable-feedback`, and `beta-feedback` when testing is configured), and needed fields/views. For a new private setup verify Project visibility before linking. Map `backlog`, `progress`, `waiting`, `review`, and `done` to five distinct existing Status options, using Backlog, In Progress, Waiting for Review, In Review and Done for a fresh board when available. Progress, waiting and review occupy the active slot. For a fresh PM queue, use a single-select Priority field (High, Normal, Low; unset is untriaged) and a repository-scoped view showing Status and Priority. Adopt compatible existing fields and views; do not rename meanings underneath active work. Allow only one writer for each transition; do not disable shared automation that affects other repositories. Read back the exact repo, Project owner/number/ID, visibility and link (not just a default repo or item membership), fields, view, access and automation. `tracker inspect` reports identity, missing labels/options, view differences and active issues without GitHub writes, but it writes local tracker state and does not replace those independent reads.
   Follow [Default Board For New Projects](#default-board-for-new-projects) for every Project created during setup. For general setup, wait for setup approval before provisioning; the named private repository flow defines its own scoped GitHub authorization in `INIT.md`. Neither grants access the agent does not already have.
3. `tracker views` prints expected and observed views; `tracker views --apply` creates only missing named table views and verifies layout+filter by rereading the Project. It refuses a duplicate/mismatched existing view; resolve in the UI under the setup approval and rerun inspection. If an API is unavailable/forbidden or a view-create reply was lost, inspect the actual project's views before any retry; if definitely absent, create the exact proposed view manually then rerun. Do not delete unmanaged views. Test the filters with **existing** representative issues in the UI; record any examples not available, rather than creating test issues in production.
4. A saved view only sees project members. Configure approved auto-add or use `tracker attach N` for open Beta/Stable reports; this must not select them for Alpha. Triage separately. The PM chooses which reports/ideas enter development; `intake` adds `alpha` without removing origin labels. Archiving active cards or manually changing lane/labels can invalidate the shared state; reconcile under the same writer.

Default filters, with `is:issue is:open repo:OWNER/REPO` prepended to each:

| Table view | Filter |
|---|---|
| Beta feedback (when a testing phase exists) | `label:beta-feedback -label:alpha -status:"Done"` |
| Stable feedback | `label:stable-feedback -label:alpha -status:"Done"` |
| Alpha backlog | `label:alpha status:"Backlog"` |

Replace Status names with configured values. Origin survives selection and closure. These are the two standard workflow adapters; for custom phase/target layouts explicitly resolve backlog/slot and feedback-view semantics at setup. Do not represent multiple independent development slots using these commands without another approved adapter.

### Reconcile Automation

The receiving agent performs this step; neither `setup plan` nor `tracker inspect` reconciles GitHub settings. For named INIT, finish it **before** the installer plan. Otherwise this procedure does not change the general setup approval order: inventory first and write only under verified GitHub setup/repair authority.

Use the single setup writer and coordinate a quiet change window with the existing operator if there is live work. A local lock cannot exclude GitHub writers. If safe timing cannot be established, or collateral drift is observed, stop; have the responsible owner resolve the exact discrepancy and establish a fresh verified baseline before resuming. A reversal receipt is not authority to restore unrelated state.

1. **Establish ownership.** Record the canonical repo, its default ref and commit, the private Project's owner/number/node ID, actual links, and the authorized writer. Read the board's unfiltered scope and active work, and any effective installation and pending transitions. Identify who owns Status/admission, add/remove/archive, close/reopen and holder labels/assignments for these issues. A shared Project, a legacy writer, or active/pending operations are not disposable; stop if ownership, impact or safe timing cannot be established. An empty Project or sole repo link does not prove exclusive use; check repository filters/settings, unfiltered items and the intended scope with trusted setup context.
2. **Read both inventories before any repair.** Record stable identities, current state, effective triggers, filters/repo and item scope, written fields/values, and evidence for each control. Scan and classify all potentially relevant writers, not just matches by name:
   - **Project:** Open the exact Project's [Workflows UI](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-built-in-automations). Inspect every built-in rule, including each auto-add and archive rule, event-to-Status rules (item added, closed/reopened, PR merged or linked to an issue), Auto-close issue, and **Sync with issue status** separately. An On/Off list alone cannot establish what a rule does. Sync and built-in workflows can act independently. Even a blank Board can have default writers. Inspect the effective result of auto-add together with Item Added; preserve only authorized intake that does not admit work or bypass the agreed writer (e.g., feedback restricted to this repo, landing unset or in Backlog).
   - **Repository:** Read [automatic closing of issues](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/managing-auto-closing-issues) in **Settings → General → Issues**. Read all pages of `gh api --paginate --slurp "repos/$REPO/actions/workflows?per_page=100"` with `REPO` set to the verified `OWNER/REPO`; reconcile counts and identities against the pinned `.github/workflows/` tree. Where an active workflow can run other refs, inspect those definitions as relevant too. Follow actual triggers, calls, scripts, reusable workflows, and repo-local bot/integration configuration; check for Project item/field writes, issue state and holder writes, imports, and other admission paths. Do not infer effect from YAML names, permission declarations or grep alone. Read effective branch/check requirements and consumers before deciding an Action can be disabled without taking away CI or another contract. Note other evidenced writers (e.g., an installed app); do not change shared app settings or credentials. If an inventory or possible writer's effect is not verifiable, stop with that gap, not an empty inventory.
3. **Repair only confirmed conflicts.** Classify each relevant control as interfering, compatible, inactive, or unresolved. Don't change compatible or already-disabled controls, or change source to fix an issue in settings. Stop before writes if the inventory leaves an unresolved writer or the repair would affect another repo, board, unrelated job or existing workflow contract. For each authorized fix, record the target ID, conflict, prior setting/filter, desired state and inverse operation in a private credential-free receipt **before** writing; reread identity, configuration and state immediately before the write. If they drifted, re-inventory, don't apply the old decision. Use only documented controls:
   - In **Project → Workflows**, turn off the specific conflicting rule or use its supported editor to narrow its scope where that preserves the authorized, unrelated behavior. Turn off **Sync with issue status** there (or via Status settings) if it competes and the switch is exclusive to this setup. A fresh dedicated Board's close-to-Done rule should be off if Pipeliner owns closeout; do not disable a PR-only rule that cannot affect managed work. Do not change views or cards to work around automation. If narrowing cannot be done without changing shared scope, stop.
   - In the repo's **Settings → General → Issues**, uncheck **Auto-close issues with merged linked pull requests** if it bypasses the agreed closeout and the whole setting is in scope. If other unrelated issue flows depend on it, don't toggle it globally.
   - For an Action whose **entire** behavior is a confirmed, repo-local conflict with no unrelated caller or required check, use [`gh workflow disable`](https://cli.github.com/manual/gh_workflow_disable): `gh workflow disable "$WORKFLOW_ID" --repo "$REPO"` with its verified numeric ID. Reverse, only if authorized, with `gh workflow enable "$WORKFLOW_ID" --repo "$REPO"`. Check for in-flight runs (including queued/waiting) before the write and again on readback; disabling the workflow does not establish that an earlier run cannot still write. Do not cancel runs; wait for a verified safe point or report the blocker. A mixed workflow or config without a supported, target-only runtime control is a blocker, not authority to disable an entire integration, edit or push workflow files, alter protections, or invent an endpoint. A supported target-only switch may be used only if its effect is verifiable and within the same write authority.
4. **Read back and resume safely.** Reload the exact Project/repo UI after saving or GET the exact Action by `gh api "repos/$REPO/actions/workflows/$WORKFLOW_ID"`; require the specific Action's `disabled_manually` state. For a narrowed rule verify the entire saved filter/action, not just On/Off. Verify unaffected rules, workflows, adopted views, repo links and item/active state against the baseline. After a timeout, reread before any retry: if exactly correct, record it and do not repeat; if unknown or denied, stop; if confirmed unchanged, resume only once the failure is understood and authority and scope still match. Never retry a permission denial using other credentials or a different write surface. If any readback fails, report the first blocking resource, operation, observed state, owner and exact dependency, alongside completed receipts. Do not silently undo verified fixes or proceed on partial success. Re-inventory on retry and before installer apply, not just the controls changed. Never create an issue, change a real card, or dispatch a workflow to test setup.

### Default Board For New Projects

1. Before creating, verify the authorized writer can use GitHub's Projects UI for this owner. Choose [Start from scratch → Board](https://docs.github.com/en/issues/planning-and-tracking-with-projects/creating-projects/creating-a-project), not Table or a copied Project. Do not import repository items. Record the identity of the private Project created by this setup. Never apply this default to an adopted Project: inspect existing views without changing layout, column field, or order. On retry, read before writing. Skip an already-correct Board; resume missing changes only on the Project whose creation by this same setup is recorded. If a create response was lost and identity or provenance is uncertain, stop rather than creating again or editing a likely match.
2. On the new, empty Project, configure the mapped Status options in pipeline order (backlog, progress, waiting, review, done). [Read the first tab by position](#read-back-the-first-view) before editing it. Use that tab's **View → Layout → Board** if it is not already a Board, and [**View → Column field**](https://docs.github.com/en/issues/planning-and-tracking-with-projects/customizing-views-in-your-project/customizing-the-board-layout) to select the mapped Status single-select field, not the swimlane grouping. Show all five mapped columns and [save changes](https://docs.github.com/en/issues/planning-and-tracking-with-projects/customizing-views-in-your-project/managing-your-views). Do this before adding any separate queue or feedback views. Do not add a second Board as a workaround.
3. Verify the saved first tab using the readback below. Repeat after adding any auxiliary views. If the writer cannot use the authorized UI, or cannot verify the saved default, report the missing capability or observed mismatch and stop; have the authorized Project owner complete the necessary UI step and reread before continuing. Do not call internal endpoints or change credentials.

The supported UI is the creation route for this default. [REST](https://docs.github.com/en/rest/projects/views?apiVersion=2026-03-10) can create a Board view with `vertical_group_by`, but that alone doesn't set the first view. [GraphQL](https://docs.github.com/en/graphql/reference/projects) can read position and change a view's layout, but its view update input does not set the column field or tab position. [Templates and copies](https://docs.github.com/en/issues/planning-and-tracking-with-projects/creating-projects/copying-an-existing-project) carry other configuration and are not a guarantee of the intended first view.

#### Read Back The First View

Set `PROJECT_ID` to the independently verified Project node ID and `STATUS_FIELD` to the exact mapped field name (normally `Status`). Read by **position**, not by view number:

```sh
gh api graphql -f project="$PROJECT_ID" -f status="$STATUS_FIELD" -f query='
  query($project: ID!, $status: String!) {
    node(id: $project) {
      ... on ProjectV2 {
        id number url public
        statusField: field(name: $status) {
          ... on ProjectV2SingleSelectField { id name options { id name } }
        }
        views(first: 1, orderBy: {field: POSITION, direction: ASC}) {
          nodes {
            id number name layout
            verticalGroupByFields(first: 2) {
              totalCount
              nodes { __typename ... on ProjectV2SingleSelectField { id name } }
            }
          }
        }
      }
    }
  }'
```

Require a successful query for the exact private Project, one first view with `layout: BOARD_LAYOUT`, and the mapped Status options. The view's column field (`verticalGroupByFields`, not `groupByFields`) must be the mapped Status field: one node with the same ID as `statusField.id`. If the response reports no explicit column field, independently verify the saved **Column field** selection in the reopened UI; a conflicting field in the API is not success. Reopen the plain Project URL in an authorized browser session without a remembered view selection; verify it opens that first Board and displays the five saved lanes in order. Return `<project url>/views/<verified first view number>`; don't assume `/views/1`. No test card is needed.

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
