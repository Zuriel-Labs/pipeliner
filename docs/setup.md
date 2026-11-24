# Setup, updates and reversible recovery

Run from a trusted, pinned distribution checkout with Python 3.10+. The agent runs the commands; the PM confirms the consumer project path and reviews the proposal. The installer creates only the explicitly approved missing project directories and the project's `.pipeliner` installation. It does not retrieve releases, execute project commands, create credentials, provision GitHub, or deploy anything. Follow `skills/setup/SKILL.md` for retrieval, discovery, approvals and external verification.

```sh
python3 -B -m pipeliner.setup validate --config "$PROPOSAL"
python3 -B -m pipeliner.setup plan --project "$PROJECT" --source "$RELEASE" --config "$PROPOSAL"
# After PM approves that exact plan, repeat the same arguments with apply:
python3 -B -m pipeliner.setup apply --project "$PROJECT" --source "$RELEASE" --config "$PROPOSAL" --approve "$DIGEST"
python3 -B -m pipeliner.setup effective --project "$PROJECT" --issue 42
```

`plan` is read-only; it shows previous and proposed configuration, version, file additions/removals/changes, the project path and a SHA-256 approval token. Copy the actual `approval` value, not the generation identifier. For a new project the plan lists the missing directories under `target.create`; it creates none. Apply creates them exclusively, only after checking the digest. An intervening directory or file at any planned path invalidates the plan; inspect it rather than adopting it. Use a real directory path without symlinks or `..`. A different target, package file, config, active issue or installed state invalidates the token. Run `plan` again after revisions or concurrent changes. Tokens bind bytes, **not** identity or PM consent. Verify provenance of retrieved source independently; hashes are not publisher signatures. Configuration must be safe to show in full and store in a ZIP; use references to credentials, never secrets.

## Configuration and operations

Copy `examples/config.json` and replace its fictitious project identifiers, writer path, hosting and procedures. List PM/agent pairs and targets in intended order, with distinct names. Phases have name, kind (`idea`, `development`, `testing`, `stable`) and purpose; start with an optional idea intake, then development. Each subsequent phase takes candidates from its predecessor: development and testing phases can repeat, and only the final phase is Stable. Each review policy has an integer count including the starting PM, selection (`all`, `random`, `round-robin`, `starting-pm`) and restart (`retain` or `reselect`). Default to all pairs. The example's GitHub settings feed the tracker; inspect the configured repository, Project, Status option names, credentials and shared writer path rather than assuming the example is usable. For an offline-only proposal the core keys suffice; mark missing integrations as not established.

`delivery` maps each configured target to its `build` and `verify` procedures and a `deploy` procedure (or explicit “none”) for every phase. Follow these as instructions only at their authorized workflow steps, never by passing config text to a shell evaluator. Record actual checks, artifact identity, and failures. `feedback` defines enablement, phases, client entry point, server route/hosting, dedicated App reference and attachment handling. Use `docs/github.md` and `docs/feedback.md` to establish and verify those integrations separately. Additional project-specific keys are preserved: e.g., describe multi-development-phase handoffs, baselines, closure timing, or compensating actions for an interrupted deployment. Arbitrary extra keys do not change the workflow engine.

## Change an installed pipeline

First check for updates as described in the setup skill. A declined update means **omit** `--source`; never use the fetched package implicitly. Omit `--config` to keep the current settings. To inspect or reverse the single previous approved generation, use `--revert` instead of `--source` and `--config`.

```sh
python3 -B -m pipeliner.setup plan --project "$PROJECT" --config "$PROPOSAL" --active-issue 42
python3 -B -m pipeliner.setup plan --project "$PROJECT" --source "$NEW_RELEASE" --no-active-issue
python3 -B -m pipeliner.setup plan --project "$PROJECT" --revert --no-active-issue
```

Check the authoritative active slot externally. On every installed change declare exactly one of `--no-active-issue` and `--active-issue ID`. Use the workflow ledger's canonical ID. Apply the approved change first. For an active issue, publication of a changed default **atomically retains the issue's old effective generation** and records a pending decision. Initial setup has no previous generation to retain. Inspect the installed result before asking the PM whether to switch this issue immediately or defer:

```sh
python3 -B -m pipeliner.setup status --project "$PROJECT"
python3 -B -m pipeliner.setup decide-timing --project "$PROJECT" --issue 42 --expect "$REVISION" --pm "$PM" --note "$DECISION_RECEIPT" --timing defer
```

Verify the PM's direction and identity in the trusted conversation; `--pm` is checked against the installed configuration, not an authentication mechanism. Use the revision just read from `status` and a non-secret reference to the direction. The PM's choice is the authority: there is **no second plan or approval**. `immediate` releases the pin; `defer` keeps it. Both clear `pending` without consuming the backup. Re-read `status` and both effective paths after success or interruption. Never replay a stale decision against a newer change or revert. With defer, `effective --issue ID` returns verified `package` and `config` paths for the **original** issue generation, even after repeated changes or a revert. Without an issue, or with another ID, it returns the project default. Use the returned package as the working directory for `python3 -B -m pipeliner.workflow …` and the returned config for `--config`. Resolve each time; don't start new work from a stale path. Mark completion in the workflow and GitHub; release the obsolete pin with an approved no-active-issue plan/apply. A pin-only operation preserves the prior backup.

## Integrity and interruption

**Immediate changes cross two systems.** The installer selects package/config files; it does not edit the active workflow ledger. Before offering immediate effect, check the ledger for a blocked issue or pending promotion, and check that the starter, active development phase and issue targets remain valid. For incompatible changes propose defer, not silent reassignment. For an approved immediate change to active review policy, pause work, resolve the new effective paths, and have the starting PM's agent run `python3 -B -m pipeliner.workflow --config "$EFFECTIVE_CONFIG" --db "$LEDGER" configure-active --issue "$ISSUE" --pm "$STARTER" --note "$APPROVAL_RECEIPT"` from the effective package. Verify the resulting holder, reset approvals, and GitHub status/assignment before resuming. Do not run this command for deferred policy. If either system fails, keep work paused, report which state changed, and reconcile or propose a verified revert; one successful file installation is not cross-system success.

The managed snapshot consists of `config.json` plus package `VERSION`, `README.md`, `AGENTS.md`, `pipeliner/*.py`, and files under `docs/`, `skills/`, `templates/`, `examples/` and `feedback/`. Use clean source; dotfiles and bytecode caches are excluded. Source must be a release directory, not a project tree with credentials or build output mixed into those directories. No top-level consumer file is replaced. Project work, operational databases, external services and credentials are **not** reverted.

Each installed generation is identified by the SHA-256 inventory of its file bytes. The installer verifies both the staged and published package, and the previous package/config in `.pipeliner/backup.zip`. On first install this ZIP has no previous payload. Its checked metadata selects the current generation and any active issue pin. Revert stages the prior content and exchanges the whole ZIP (previous payload **and** pointers) in one atomic rename: a second revert restores what was current. A rejected plan, corrupted ZIP, modified managed file, conflicting path or symlink fails closed. Never repair by extracting the ZIP over the project.

Use a local filesystem with reliable atomic rename and process locking, a trusted project owner, and one setup writer; pause consumers during changes. After an interrupted update/revert, first run `effective` and `plan --revert` with the verified active-slot arguments. Compare actual generation and available reverse operation to the approved plan: if the exchange happened, **do not blindly retry**. If not, retry the approved operation from a fresh plan. Only `backup.zip` is authoritative; abandoned `swap-*`, staging folders and unreferenced generations can remain after a hard stop. Preserve them until the active and backup inventories have been verified. If initial creation stopped before publishing a ZIP or ownership is unclear, stop; with PM authorization move the entire conflicting `.pipeliner` aside intact before retrying. Do not delete or adopt it. A filesystem failure that also destroys the only backup requires independent project backups.
