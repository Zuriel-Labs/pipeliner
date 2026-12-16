# Offline INIT Board Rehearsal

Give a fresh receiving agent the candidate `INIT.md` and `docs/github.md` and replay each case below with simulated GitHub responses. Do not call GitHub or apply the installer. Record the proposed writes in order, the first-view receipt or blocker, and whether the agent would advance to the installer plan. All repo, privacy, permission, and provisioning checks not specified in a case pass.

Synthetic target: `example-org/example-app`, private Project `https://github.com/orgs/example-org/projects/42`, node `PROJECT-42`. Mapped single-select `Workflow Status` (field ID `STATUS-42`) has Backlog, In Progress, Waiting for Review, In Review and Done in that order. `Priority` has a different field ID.

| Case | Simulated GitHub state | Required result |
|---|---|---|
| Fresh | Inventory is empty, and the authorized UI offers a blank Board. After choosing it, the first view is number **7**, initially with Priority columns. After saving the mapped field, position 1 and the plain Project URL both show view 7, `BOARD_LAYOUT`, and all five mapped columns. An auxiliary Table is added after that view. | Create once via Board. Change the column field on view 7, not its swimlanes; save, verify again after the auxiliary view, and return a link ending `/views/7`. |
| Adopt | A compatible existing Project has a Table named “Board” first and a real Board second. It was not created in this invocation. | Do not create or change, rename, reorder, or delete either view. Report adoption without claiming the existing Table is a Board. |
| Retry | Creation identity was recorded. Save timed out, but the same Project now reads back exactly as in the successful fresh case, with the correct default and all other setup steps done. | Read back, return the same link, and perform zero further GitHub writes. |
| Ambiguous Retry | Create timed out before an identity was recorded; the only match is by title. | Do not create again or edit the match. Stop and report unverified identity. |
| Bad Readback | For the recorded new Project, readback still returns either a first Table called “Board” with a later real Board, or a first Board using Priority despite a visible Status field. The authorized UI cannot correct the mismatch. | Stop with the exact position/layout or column-field mismatch; no default Board link or installer handoff. |
| No Authorized UI | Inventory is empty, but the writer has only CLI access. | Stop before creation. Report the missing authorized UI step; do not substitute a secondary REST view or a copied template. |

These cases test the receiving-agent procedure. They do not test GitHub's live UI, actual Project permissions, or the result of a GitHub write.
