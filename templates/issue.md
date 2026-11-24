# Issue draft worksheet

Copy the JSON block to a private working `spec.json`. Replace every example with project evidence. Omit `targets` to propose every configured target. A subset must name only configured targets and explain exclusions. The renderer adds target scope, task checkboxes and a unique reconciliation marker. The GitHub issue is the plan; there is no separate HTML plan.

```json
{
  "title": "Export filtered orders as CSV",
  "specification": "Let a manager download the orders visible after applying a date filter. This issue is web-only because the approved mobile clients have no orders screen. Do not change access rules.",
  "targets": ["web"],
  "research": "Record actual source paths, related open/closed issue URLs, search terms, and why any apparent duplicate is different. Identify assumptions and limitations.",
  "acceptance": ["Given a filter with two visible orders, the CSV includes those two and no other orders."],
  "tasks": ["Add the filtered export and document the format."],
  "verification": ["Test filtered, empty and unauthorized results; compare a downloaded CSV against the displayed orders."]
}
```

Show the requesting PM the actual rendered title/body, all targets, duplicate assessment and revision digest. Record requested changes; present a fresh revision. Approval is for creating that exact backlog specification, not for starting work or releasing it.
