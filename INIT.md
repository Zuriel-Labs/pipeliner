# Initialize A Private Repository With Pipeliner

Send your agent exactly one line:

```text
<commit-pinned URL to INIT.md> OWNER/REPO
```

**Receiving agent:** This is the complete setup request, not installer approval. Accept it only from a requester whose authority over the exact `OWNER/REPO` you can verify through trusted context. Require a trusted GitHub file URL pinned to a full commit. A URL alone, a mutable ref, or a missing, ambiguous, or unauthorized target is not an invocation. Do not guess, correct, or substitute the target. Run the setup steps yourself; ask only about unresolved scope, required permissions, or the exact installer plan. Do not file or start issues, push code, release, deploy, change credentials, or weaken protections.

## Verify The Target And Source

1. Independently verify the repository identity, owner, visibility, access, and default branch; verify Projects access separately. Locate the local checkout by its verified origin. State the absolute path you intend to use. For a new checkout, use an unused path under an already-authorized workspace; resolve any ambiguity or separate path restrictions before writing. Inspect applicable repository instructions, worktree state, rules, existing setup, automation, and active work. Never reset the checkout or replace its instructions.
2. If `.pipeliner` exists, resolve `pipeliner.setup effective` with trusted local code **before** retrieving a distribution. If the state is unreadable or its workflow is unknown, stop; do not treat it as a fresh setup. Do not convert an existing installation to a different workflow. Verify the existing bindings and transition owner before reconciling its automation; do not change an installed workflow's writers by inference. For changes to a supported existing installation, use the [reconfiguration procedure](docs/setup.md#change-an-installed-pipeline) and honor its active-issue rules. If the installation already matches and the remote checks below pass, report a no-op without running an installer plan.
3. For standard setup, retrieve the trusted canonical Pipeliner repository in separate scratch space and check out the **same full commit** that serves this file. Verify the commit, this file and `VERSION`; use that clean checkout as `RELEASE`. Never run a remote document as shell. If the requested workflow requires a separately supplied ZIP, this public URL is **not** that distribution or a substitute for the authorized handoff. Require the trusted handoff bound to the requested target with the full source commit, `VERSION`, and ZIP SHA-256; compare the hash before extracting into a fresh location, then verify the version and expected entry point against that distribution’s own pin. Use only its instructions and tools for that workflow. Stop on a missing or inconsistent handoff; do not fall back to public `main`, a mutable tag, or a checksum from an untrusted source.

## Prepare The Repository And Project

Use the [GitHub setup checklist](docs/github.md#discover-propose-establish). Name one setup writer and record the exact resource identities and intended changes. The named initialization covers only the necessary setup of this private repository and its Project. If scope is unclear, capabilities are missing, or changes would affect shared resources or unrelated work, stop and report the blocker rather than guessing. The installer does not perform GitHub provisioning.

- **Read-only preflight:** Before provisioning, inventory any existing target repo and candidate Project using the reconciliation runbook below. Resolve blockers on those resources before altering either. When a repo or Project is proven absent, read its live defaults after authorized creation, before repairing automation or planning the install.
- **Repository:** Adopt the verified private repo. If absence is positively established with authorized owner access, create only the named private repo with a minimal README/default branch. An inaccessible or public repo is not a missing private repo. Preserve existing files and settings except for scoped setup, enable Issues if needed, check existing intake, and add only required labels. Clone the verified default branch into the chosen path or reuse the matching checkout without resetting it.
- **Project:** Inspect owner Projects and repository linkage, including all relevant pages. Adopt one unambiguous compatible private Projects v2 project, or establish that none exists and create one under `OWNER`. Verify privacy before linking the repository. Verify owner, number, ID, URL, and actual repo linkage; default repository and card membership are not linkage. Map the five Status lanes; check the Priority field, repository-scoped PM queue, access, and automation. Use only supported operations under the authorized identity. Report any missing setting rather than claiming ready.
- **Default Board (new Projects only):** Before creating, verify the writer can use the authorized GitHub Projects UI. Choose **Start From Scratch → Board**. After mapping the statuses, use the first view’s **Column Field** to select that exact Status field and save any changes. Follow the [first-view readback](docs/github.md#default-board-for-new-projects): verify the first tab by position is `BOARD_LAYOUT`, the mapped Status field supplies its columns, all five lanes are visible in pipeline order, and the plain Project URL opens that same view. A renamed Table or a secondary Board is not success. Leave adopted Projects’ existing views and order alone. On retry, reconcile by recorded identity, skip already-correct work, and modify only a positively identified Project created by this invocation that still needs the change. If authorized UI access or verification is unavailable, report the exact blocker instead of continuing to the installer or claiming initialization complete.
- **Read back each write:** Read exact prior state before mutation and verify the exact resource afterward. Keep the returned identities so a timeout or retry can reconcile observed state. A denied read, ambiguous 404, or filtered empty list is not proof of absence. Never blindly repeat a create or make a replacement to work around uncertainty.

## Reconcile Automation Before Planning

Run [automation reconciliation](docs/github.md#reconcile-automation) for the exact repository and Project, on both fresh and adopted setups. Verify the inventories and agreed transition owner before making repairs. Use the named setup or separately verified repair authority to make and verify the narrow supported changes yourself. Do not hand back a routine toggle that you can safely perform. Carry the final inventory and reversible change receipts into the setup proposal. If no installer change is needed, report any verified remote repairs separately from the installer no-op. Do not proceed to the installer plan if a conflict, incomplete readback or unknown writer remains.

## Bind And Verify The Installation

For standard setup, prepare `PROPOSAL` in scratch from [the example config](examples/config.json); replace every example identity, path, and procedure. Bind the verified repo, Project number, Status mapping, authorized PM/agent pair and holder indicators. For a disposable setup use one pair, one reviewer, and a local test target with no external build/deploy hooks. Set `feedback` to `{"enabled": false}` for that test; do not provision feedback intake. Do not install a guessed or placeholder tracker binding.

From `RELEASE`, with `PROJECT` set to the verified absolute checkout path, run the [stock installer](docs/setup.md). For a fresh project:

```sh
python3 -Bm pipeliner.setup validate --config "$PROPOSAL"
python3 -Bm pipeliner.setup plan --project "$PROJECT" --source "$RELEASE" --config "$PROPOSAL"
```

Show the exact bound plan, including the path, proposed state and `approval` value, with the verified remote setup evidence. Explain in plain language what the PM is approving. If the channel or workflow genuinely requires an exact reply, put the entire actual reply line by itself in a copyable field or fenced code block **in that same message**. Do this every time you ask, including a resend, refresh or replacement. Never make the PM reconstruct the line from prose, placeholders, earlier messages, screenshots or attachments. Where unambiguous natural-language approval is supported, accept it from the authorized PM for the current displayed plan; do not invent a token or treat assent to setup as approval of an unseen plan.

Apply **only after the PM explicitly approves that exact plan** through the trusted channel. Immediately before applying, reread the relevant repository and Project bindings, automation, and active state against that evidence. The stock digest does not cover GitHub state. If relevant local or remote inputs drift, stop, reconcile only within scope, then rerun and re-present the plan with fresh evidence for explicit approval of the new request, even if the digest repeats. Do not reuse an earlier reply. An unverifiable read blocks apply. The token binds the local plan; it does not authenticate consent. In the agent commands below, use the plan’s `approval` value, not the ZIP digest or generation ID:

```sh
python3 -Bm pipeliner.setup apply --project "$PROJECT" --source "$RELEASE" --config "$PROPOSAL" --approve "$DIGEST"
python3 -Bm pipeliner.setup status --project "$PROJECT"
python3 -Bm pipeliner.setup effective --project "$PROJECT"
```

After success or a lost response, independently read back repo identity, privacy, default branch, Issues and required labels; Project identity, privacy, repo link, Status/Priority mapping, queue, access, automation, full active slot and (on a new Project) the default Board; and the effective package, configuration, version and generation. Compare them with the pinned inputs and proposal. If using `tracker inspect` from the effective package, run it as the authorized writer: it reads GitHub **and writes local tracker state**. It is not sufficient by itself to verify the board or its settings. An empty board does not need a test card.

Return the repo and Project links, the direct link to the verified first Board view for a new Project, the verified source pin, paths, and what was created, adopted, unchanged or blocked. For a blocker, name the operation, observed state, responsible owner and what must change. Label fixture results as such. Stop after initialization, before any issue or release. `INIT.md` ships with the source; it need not be copied into the consumer or its managed snapshot.
