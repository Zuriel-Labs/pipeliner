# Reusable development & release pipelines

A portable, project-configured package for agent–PM partnerships, evidence-based delivery, and explicit release promotion.
**Decision status:** This PRD consolidates the agreed product requirements and is ready for PM review and sign-off. Implementation and project-specific details remain to be resolved during planning or setup; this document is not authorization to build. Spectrune informs the workflow but its project-specific implementation is not required.

## Purpose and scope

Enable teams to download a reusable package into new, existing, or older projects and establish development and release pipelines appropriate to their project types, targets, environments, and PM–agent partnerships.

Supported examples include web apps, standalone macOS and Linux applications, Android and iPhone apps, scripts, and projects spanning multiple targets. The package must not assume a particular stack or existing infrastructure.
**In scope:** reusable skills and instructions, dark-mode HTML templates, setup and reconfiguration, development and release workflows, GitHub coordination, and project-configured feedback intake.

## Roles, autonomy, and scope

- The GitHub issue is the specification and plan. The PM reviews the issue draft with a feedback loop before it is created; this approval occurs outside the development pipeline. The default development pipeline has one PM approval gate: the showcase.

- A project has one or more project managers (PMs), each partnered with exactly one agent. A QA subagent is not an additional PM–agent pair.

- Between configured approval gates, agents proceed autonomously to the next gate. When information is unclear or ambiguous, ask efficient questions—no more than five per round.

- Development work is tracked through GitHub issues; every spec has an issue. A PM-created issue does not determine which PM–agent pair starts it.

- In the two standard workflows, there is one active development issue per project. In progress, waiting for review, and in review occupy the active slot; other statuses do not. Conflicting active issues must be reported to the PM, and another issue must not start.

- For multiple targets, the usual expectation is all targets. An issue limited to fewer targets explicitly identifies them; the issue draft assesses the scope for approval by the requesting PM.

- All project phase transitions require PM initiation, including a PM-authorized automatic promotion after a wait. Agents never initiate or prompt for a phase transition.

## Package, setup, and updates

A versioned GitHub repository distributes the skills, templates and supporting materials. Use a common standard versioning style; the exact convention remains to be selected. `README.md` provides simple user instructions; `AGENTS.md` tells an agent how to retrieve the package and invoke setup. A user can give the agent the direct AGENTS.md URL; no user-run terminal command is required.

1. **Confirm the target.** If already in an identifiable project, ask whether to apply the pipeline there and show its path. If declined or unclear, ask where the new or existing project is or will be. Do not guess.

2. **Inspect and propose.** Inspect existing code, targets, environment, tools, instructions and workflows. Propose a project-specific configuration; distinguish observations from assumptions and ask about ambiguity.

3. **Discuss and approve.** The PM can request adjustments and must approve the final configuration before establishment. Initial setup retrieves the latest package; no separate update check is needed.

4. **Establish.** Configure project targets, one or more PM–agent pairs, release phases, build/deploy processes, GitHub Project and views, feedback intake, and other applicable elements. Inspect existing assets first; propose missing items for creation under the approved setup.

### Reconfiguration, update, and revert

The same setup skill detects initial setup versus reconfiguration. For an installed package, check for updates during setup/reconfiguration and let the PM choose whether to apply an available update. An accepted update follows the same proposal and approval process as reconfiguration.

- Keep one backup ZIP containing the previously approved installed pipeline package files, including project-specific configuration. Before applying an approved change, replace any existing backup with a ZIP of the current configuration.

- If an issue is active, after applying an approved change the PM decides whether it takes effect immediately or after that issue completes. If deferred, retain the previous configuration for the active issue.

- For a revert, inspect the backup, explain changes and impact, obtain PM approval, restore the prior configuration and verify it. Swap the prior current configuration into the single backup so the revert can itself be reversed. Preserve recoverability if the swap fails; do not overwrite unrelated project work.

## Development pipeline
Issue draft → PM approval → create issue (outside pipeline) → Alpha backlog → PM starts issue → implement → agent QA → PM showcase gate → approve / feedback loop

1. **Start:** PMs decide which pair starts. The selected PM asks their agent to begin a particular issue. The agent verifies the active slot before setting it in progress.

2. **Issue as plan:** The approved GitHub issue is the specification and plan, including acceptance criteria, tasks, target scope and verification. Issue drafting and PM approval happen before creation, outside the pipeline; no separate plan-approval gate occurs after the issue is started.

3. **Implement:** Implement planned items and use test-driven development during implementation or near its end. If unplanned work is discovered, return to the plan and tasks to document it and its direction, then continue; no additional PM plan approval is required.

4. **Agent QA:** A suitably equipped QA subagent reviews and tests, returning approval or feedback. Remediate and repeat until QA approves.

5. **PM testing:** Present a dark-mode HTML showcase for PM approval or feedback. PM feedback updates plan and tasks without another plan approval, then goes through implementation, agent QA and another showcase.

The showcase is the sole default PM approval gate within development. Issue-draft approval occurs before issue creation, outside the pipeline. Internal agent QA is a separate agent-only review loop. Build/deployment is defined per project and phase; exact placement relative to issue closure and promotion remains open.

## QA and human-readable packages

- Initial QA reviews the complete issue and all changes against acceptance criteria. Feedback-cycle QA covers the new changes and relevant areas they affect or interact with; it is not limited to changed lines.

- The first showcase covers the full issue. Later showcases cover feedback changes and relevant affected areas. The GitHub issue is the plan; no HTML plan package is needed. Showcase packages use consistent, repeatable, human-readable dark-mode HTML.

- Showcase baseline, derived from the reference workflow: agent-review findings and remediation first; expected outcome after approval; candidate/version/build and environment identity; concrete PM testing checklist; evidence and limitations; explicit approval or feedback. Record human findings separately.

- Distinguish observed checks from untested behavior. Candidate approvals must identify the changes actually reviewed.

## Multi-PM review and baton

With one PM–agent pair there is no baton handoff. The starting PM directs their agent to work the issue, reviews the showcase and approves it. For multiple pairs, hand off in the configured order: mark the next PM as holder — assign a PM with a GitHub account, add their configured holder label when they have none — and set the configured review status (for example, Needs Review). The next PM prompts their agent to start a full review; the agent investigates, makes needed QA fixes, and presents the candidate for PM testing and the showcase approval/feedback loop.

If agent QA or PM testing results in code changes, return the baton to the starting PM, mark them as holder in the configured review status, and begin the approval sequence again. Continue in order until the current changes have the required approvals without further code changes. Documentation-only changes do not restart the approval sequence. The starting PM is always included. By default all participating PM–agent pairs are required; setup or reconfiguration can instead set a smaller approval count and configure how the remaining PMs are chosen: random selection, round-robin, or selection by the starting PM. For PM selection, the agent asks the starting PM whom to choose when it is time to hand off. Setup or reconfiguration also determines whether a restarted sequence retains the same selected reviewers or selects again. A blocked holder retains the baton. Record and verify the candidate, handoffs and reviews. 

## Configurable phases
Idea → Alpha · development → Beta · external testing → Stable

The default is Idea → Alpha → Beta → Stable. Setup lets the PM choose the number, names and purposes of phases and reconfigure them later. During setup or reconfiguration, the agent asks the PM to choose from three options: Ideas → Alpha → Beta → Stable; Ideas → Alpha → Stable; or Custom Pipeline. The two established scenarios need no further phase-purpose explanation. Any other layout is customized: the PM provides an explanation or the agent proposes an explicitly identified assumption about each phase’s purpose and behavior; the PM approves or adjusts the explanation as part of setup or reconfiguration. A custom layout may include multiple development phases. The agent must ask the PM targeted questions to identify and resolve workflow breaks, gaps and interactions in the proposed configuration; it must not assume the default single-development-phase behavior applies. For example, a project may use Idea → Alpha → Stable when outside Beta testing is unnecessary; an existing Canary arrangement can be retained if the PM chooses. An existing Canary is not silently replaced: the approved configuration determines the transition.

### Promotion trigger

The sole default PM approval gate within the pipelines is showcase approval; issue-draft approval occurs before issue creation, outside the pipeline. The PM’s explicit request triggers Alpha → Beta or Beta → Stable; any participating PM may make that request, without a separate agreement or approval gate from the other PMs. Only changes that have completed the existing development approvals are eligible for promotion. If the PM chooses automatic promotion after an active issue completes, that choice directs the pending promotion without another trigger.

### Active issue at a requested transition

When a PM requests Alpha → Beta or a Stable release while an Alpha issue is active, the agent asks whether to wait or promote the last fully approved eligible build. If the PM chooses to wait, the agent asks whether to promote automatically when the issue is complete or require a fresh explicit PM trigger. For Beta → Stable, automatic promotion after the wait uses the latest approved Beta, not the newly completed Alpha build; it does not automatically promote Alpha into Beta. Automatic promotion is authorized by the PM's choice; an agent must not independently propose a phase transition.

### Default operating model

- **Idea:** PMs choose issues. On entering Alpha, the PM can select all or a subset for the backlog; ideas may be added to Alpha later.

- **Alpha:** The only development phase in the default model. Use the current Alpha code when ahead; start from the latest Beta baseline where applicable, otherwise Stable. Plan, implement, QA and PM review use the full development pipeline, including work originating in Beta.

- **Beta:** The PM explicitly promotes the latest fully approved Alpha build for testing outside the developers. If an Alpha issue is active when the PM requests promotion, the agent asks whether to wait for it to complete or promote the last fully approved Alpha build; the active issue is not included in that earlier candidate. Beta is not independently developed or changed. Findings enter feedback intake; selected items are worked in Alpha. The PM may later promote another fully approved Alpha build to Beta.

- **Stable:** A finished release is made available by explicit PM direction. With no Beta, the PM can direct the approved Alpha build to Stable. If an Alpha issue is active when Stable is requested, ask the PM whether to wait until it completes or promote the last fully approved eligible build; the active issue is not included in that earlier candidate. The eligible source phase follows the configured release path.

- Build commands are determined by the agent for the project and can be adjusted by the PM. During setup or reconfiguration the agent asks the PM about deployment targets and can offer suggestions. GitHub hosts the project; any required feedback server hosting remains to be specified. An agent never proposes or initiates promotion.

## GitHub issues, views, and feedback

### Issues and views

A separate issue-creation skill researches and checks for duplicates, drafts a consistent issue including its specification and acceptance context, and presents the draft to the PM for approval or a feedback loop. Only the PM who requested the issue reviews and approves its draft; other PMs need not review it before creation. Only after that approval is the GitHub issue created; this approval is outside the development pipeline. Creating backlog issues is distinct from starting work and does not consume the active slot.

- Use the GitHub Project **Status field** for workflow lanes, including Done; use issue labels for origin and attributes. On completion, close the issue and set status Done while retaining its other labels.

- Default view proposal: Beta feedback = `beta-feedback` without `alpha`; Stable feedback = `stable-feedback` without `alpha`; Alpha backlog = `alpha`, whether or not either feedback-origin label is also present. Scope views to appropriate open/status states; exact filter configuration remains to be verified.

- The PM directs which triaged feedback enters Alpha. Add `alpha` and retain its origin label. PMs can add feedback to backlog while another issue is active; only starting work consumes the slot.

### Feedback intake

Each feedback-enabled project uses one dedicated, least-privileged GitHub App for both Stable and, when configured, Beta feedback. Default to including Beta; Stable always exists. A project-specific secure server-side component receives submissions and creates issues; app private keys and credentials must not be embedded in public clients or a static site.

- Web apps offer a button or dedicated page; mobile, tablet and desktop apps offer a Settings feedback area; scripts or unsuitable products can use a simple GitHub Pages form. Configure the appropriate entry point at setup.

- Support feedback attachments where practical for the project; text-only feedback is acceptable when attachments are not feasible. Attachment handling is determined during setup.

- If feedback submission is unavailable, tell the person the report could not be submitted and to try again later; do not offer a local save-for-retry mechanism.

- One-way dropbox: do not rely on contacting the sender. Feedback text is user-provided and unstructured; personal information entered there is the submitter’s responsibility. Automatically collected metadata is limited to the application version for now. System specifications may be included only by opt-in: display exactly what will be received in a confirmation window, and send them only after the submitter approves.

- Capture the human-readable release version, especially Beta, and the exact build identifier whenever the product can provide it. If version or build identity is unavailable, record Unknown rather than guessing; work from the supplied report and identify the Beta currently being tested as context, not as a confirmed identity.

- Feedback may include bugs, concerns and feature requests. The PM controls movement into the development backlog. Feedback is handed off for separately scheduled triage; triage agent design and implementation are outside this work.

## Safety and evidence

- Keep project documentation aligned with code changes, new features and bug fixes as part of development. 

- Discover the real project and preserve unrelated files and existing work. Do not assume access, accounts, branch layout, hosting, or a specific operating system.

- Use least privilege and server-side credential storage for feedback intake. Do not automatically collect personal or sensitive personal information; unstructured user-provided feedback is the submitter’s responsibility.

- Record issue, candidate/build identity, phase, checks, findings, approval, current holder and next action sufficiently to resume and audit work. Do not report unobserved testing as passed.

- Handle build, deployment, privacy and integration failures honestly. Exact retry, interruption, and recovery policy remains open.

## Scenarios to validate

1. A new or existing project is identified by explicit path confirmation; setup proposes a configuration and waits for PM approval.

2. A multi-target project records issue target scope; an active issue in any of the three active states blocks a second active issue, while backlog intake continues.

3. A PM reviews an issue draft, requests revisions, and approves it before creation; the approved GitHub issue is the specification and plan. When the issue is started, the agent implements without a separate plan gate; newly discovered work is documented in the issue plan/tasks.

4. A QA subagent reviews the entire issue initially, then changes and affected areas on feedback. PM testing uses the same scope pattern in a dark HTML showcase.

5. The starting pair approves, then subsequent pairs review in configured order. Any agent- or PM-driven code change returns the baton to the starting PM and restarts the required approval sequence; a configured smaller approval count always includes the starting PM.

6. Reconfiguration creates one ZIP backup, applies only after PM approval, respects the PM’s active-issue timing choice, and a verified revert swaps current and backup.

7. The PM initiates promotion of a fully approved Alpha build to Beta. Feedback becomes an issue, is available to the PM for Alpha, and the resulting approved Alpha build can be directed back to Beta. No independent Beta development occurs.

8. In a no-Beta configuration, the PM directs an approved Alpha build to Stable using configured project-specific deployment.

9. Beta and Stable feedback views retain origin labels when issues move into Alpha and retain labels when Done.

## Implementation and project-specific details

1. Release artifact identity and verification details, including how a pending promotion identifies the eligible build.

2. GitHub App server hosting, permissions, provisioning, costs, rate limits and creation feasibility for the chosen project. No assumption that a static page can hold secrets.

3. Package repository, versioning, distribution, verification, backup file inventory, conflict handling, safe restore and update migration.

4. Exact project-specific requirements for branch baselines, release artifact promotion, issue closure, GitHub Project automation, and recovery.

These are implementation and project-specific details, not additional PM approval gates. Resolve them during implementation planning or project setup as appropriate. This PRD does not authorize implementation.
