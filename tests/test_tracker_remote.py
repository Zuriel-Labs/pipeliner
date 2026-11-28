"""Behavior at the CLI/gh boundary; no live writes or credentials."""

import json
import re
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from pipeliner import tracker


class GitHub:
    def __init__(self):
        self.issues = {}
        self.cards = {}
        self.views = []
        self.posts = 0
        self.options = [
            "Backlog",
            "In progress",
            "Waiting for review",
            "In review",
            "Done",
        ]
        self.truncate = self.lose_create = self.lose_edit = self.ignore_edit = False
        self.add(1, "Backlog", ["alpha", "stable-feedback"])
        self.add(2, "Backlog", ["alpha"])

    def add(self, n, lane=None, labels=()):
        url = f"https://github.com/acme/demo/issues/{n}"
        self.issues[n] = {
            "number": n,
            "html_url": url,
            "body": None,
            "state": "open",
            "labels": [{"name": l} for l in labels],
            "assignees": [],
        }
        if lane is not None:
            self.cards[url] = lane
        return self.issues[n]

    def __call__(self, *args, payload=None):
        if args[:2] == ("issue", "list"):
            return []
        if args[:2] == ("project", "view"):
            return {"id": "project"}
        if args[:2] == ("project", "item-add"):
            self.cards[args[args.index("--url") + 1]] = None
            return {}
        if args[:2] == ("project", "item-edit"):
            time.sleep(0.005)
            if not self.ignore_edit:
                self.cards[args[args.index("--id") + 1]] = args[
                    args.index("--single-select-option-id") + 1
                ]
            if self.lose_edit:
                self.lose_edit = False
                raise ValueError("lost edit response")
            return {}
        if args[:2] == ("api", "graphql"):
            query = args[-1]
            if "views(" in query:
                field, nodes = "views", deepcopy(self.views)
            elif "fields(" in query:
                field, nodes = (
                    "fields",
                    [
                        {
                            "id": "status",
                            "name": "Status",
                            "options": [{"name": v, "id": v} for v in self.options],
                        }
                    ],
                )
            else:
                field, nodes = (
                    "items",
                    [
                        {
                            "id": url,
                            "type": "ISSUE",
                            "isArchived": False,
                            "fieldValueByName": {"name": v} if v else None,
                            "content": {"__typename": "Issue", "url": url},
                        }
                        for url, v in self.cards.items()
                    ],
                )
            return [
                {
                    "data": {
                        "node": {
                            field: {
                                "totalCount": len(nodes) + int(self.truncate),
                                "nodes": nodes,
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                            }
                        }
                    }
                }
            ]
        if args[0] == "api" and "--paginate" in args:
            if "/labels?" in args[1]:
                return [[{"name": "alpha"}]]
            return [deepcopy(list(self.issues.values()))]
        if "-X" in args and args[args.index("-X") + 1] != "GET":
            assert payload is not None
        method = args[args.index("-X") + 1]
        path = args[args.index("-X") + 2]
        if path == "users/acme":
            return {"type": "Organization", "id": 123}
        if method == "POST" and path == "orgs/acme/projectsV2/3/views":
            self.views.append(
                {
                    "id": "view" + str(len(self.views)),
                    "number": len(self.views) + 1,
                    "name": payload["name"],
                    "filter": payload["filter"],
                    "layout": "TABLE_LAYOUT",
                }
            )
            return {}
        if method == "POST" and path == "repos/acme/demo/issues":
            self.posts += 1
            issue = self.add(10, labels=payload["labels"])
            issue.update(title=payload["title"], body=payload["body"])
            if self.lose_create:
                raise ValueError("lost create response")
            return deepcopy(issue)
        m = re.fullmatch(r"repos/acme/demo/issues/(\d+)(/labels)?", path)
        assert m, path
        issue = self.issues[int(m[1])]
        if method == "POST" and m[2]:
            issue["labels"].extend({"name": l} for l in payload["labels"])
            return None
        if method == "PUT" and m[2]:
            issue["labels"] = [{"name": l} for l in payload["labels"]]
            return deepcopy(issue)
        if method == "PATCH":
            changes = deepcopy(payload)
            if "assignees" in changes:
                changes["assignees"] = [{"login": v} for v in changes["assignees"]]
            issue.update(changes)
        return deepcopy(issue)


class RemoteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "config.json"
        self.settings = {
            "pairs": [{"pm": "A", "agent": "aa"}, {"pm": "B", "agent": "bb"}],
            "targets": ["web"],
            "phases": [{"name": "Beta", "kind": "testing"}],
            "github": {
                "repo": "acme/demo",
                "owner": "acme",
                "number": 3,
                "writer_dir": str(self.root / "writer"),
                "logins": {"A": "ana", "B": "bo"},
            },
        }
        self.save()
        self.gh = GitHub()
        p = patch.object(tracker, "gh", self.gh)
        p.start()
        self.addCleanup(p.stop)

    def save(self):
        self.config.write_text(json.dumps(self.settings))

    def cli(self, *args):
        return tracker.run(["--config", str(self.config), *args])

    def approved_draft(self):
        spec = self.root / "spec"
        spec.write_text(
            json.dumps(
                {
                    "title": "Test",
                    "specification": "Do it",
                    "research": "Checked",
                    "tasks": ["Build"],
                    "verification": ["Test"],
                    "acceptance": ["Works"],
                }
            )
        )
        rev = self.cli("draft", "id", "--pm", "B", "--spec", str(spec))
        self.cli("approve", "id", "--pm", "B", "--digest", rev["digest"])
        return rev

    def test_lost_create_response_reconciles_without_repost(self):
        self.approved_draft()
        self.gh.lose_create = True
        with self.assertRaisesRegex(ValueError, "lost create"):
            self.cli("create", "id")
        result = self.cli("create", "id")
        self.assertEqual(result["status"], "Backlog")
        self.assertEqual(self.gh.posts, 1)
        self.cli("start", "10", "--pm", "A")
        self.cli("create", "id")
        self.assertEqual(self.gh.cards[result["url"]], "In progress")

    def test_ambiguous_create_requires_evidence_and_requester_to_retry(self):
        rev = self.approved_draft()
        original = self.gh.__call__

        def reject(*args, payload=None):
            if "POST" in args:
                raise ValueError("validation rejected")
            return original(*args, payload=payload)

        with (
            patch.object(tracker, "gh", reject),
            self.assertRaisesRegex(ValueError, "validation"),
        ):
            self.cli("create", "id")
        with self.assertRaisesRegex(ValueError, "ambiguous create"):
            self.cli("create", "id")
        retry = (
            "--digest",
            rev["digest"],
            "--evidence",
            "PM confirmed rejection and retry",
        )
        with self.assertRaisesRegex(ValueError, "requester"):
            self.cli("retry-create", "id", "--pm", "A", *retry)
        self.cli("retry-create", "id", "--pm", "B", *retry)
        self.assertEqual(self.gh.posts, 1)
        self.assertEqual(self.cli("card", "10")["status"], "Backlog")

    def test_all_active_lanes_block_a_start_but_not_intake(self):
        self.gh.issues[2]["labels"] = [{"name": "beta-feedback"}]
        for lane in ("In progress", "Waiting for review", "In review"):
            self.gh.cards["https://github.com/another/repo/issues/2"] = lane
            with self.assertRaisesRegex(ValueError, "another/repo/issues/2"):
                self.cli("start", "1", "--pm", "A")
            self.cli("intake", "2", "--pm", "A")
            self.assertEqual(
                [x["name"] for x in self.gh.issues[2]["labels"]],
                ["beta-feedback", "alpha"],
            )

    def test_simultaneous_starts_only_one_acquires_remote_slot(self):
        def start(n):
            try:
                return self.cli("start", str(n), "--pm", "A")["issue"]
            except ValueError as e:
                self.assertIn("active slot conflict", str(e))
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(start, [1, 2]))
        self.assertEqual(results.count(None), 1)
        self.assertEqual(len(self.cli("active")["active"]), 1)

    def test_retry_preserves_holder_labels_and_never_completes_on_false_readback(self):
        self.gh.lose_edit = True
        with self.assertRaisesRegex(ValueError, "lost edit"):
            self.cli("start", "1", "--pm", "A")
        self.cli("start", "1", "--pm", "A")
        self.cli("handoff", "1", "--pm", "B")
        with self.assertRaisesRegex(ValueError, "baton"):
            self.cli("review", "1", "--pm", "A")
        self.cli("review", "1", "--pm", "B")
        self.assertEqual(self.gh.issues[1]["assignees"], [{"login": "bo"}])
        self.gh.ignore_edit = True
        with self.assertRaisesRegex(ValueError, "readback"):
            self.cli("complete", "1")
        self.assertIsNotNone(self.cli("active")["pending"])
        self.gh.ignore_edit = False
        self.cli("complete", "1")
        self.cli("complete", "1")
        self.assertIsNone(self.cli("active")["pending"])
        self.assertEqual(self.gh.issues[1]["state"], "closed")
        self.assertEqual(
            self.gh.issues[1]["labels"],
            [{"name": "alpha"}, {"name": "stable-feedback"}],
        )

    def test_partial_assignment_keeps_journal_and_retry_restores_outsiders(self):
        issue = self.gh.issues[1]
        self.cli("start", "1", "--pm", "A")
        issue["assignees"].append({"login": "helper"})

        def drop_helper(*args, payload=None):
            response = self.gh(*args, payload=payload)
            if payload and "assignees" in payload:
                issue["assignees"] = [{"login": "bo"}]
            return response

        with (
            patch.object(tracker, "gh", drop_helper),
            self.assertRaisesRegex(ValueError, "readback"),
        ):
            self.cli("handoff", "1", "--pm", "B")
        self.assertIn("helper", self.cli("active")["pending"]["outsiders"])
        issue["assignees"].append({"login": "new-helper"})
        self.cli("handoff", "1", "--pm", "B")
        self.assertCountEqual(
            [u["login"] for u in issue["assignees"]], ["helper", "new-helper", "bo"]
        )
        self.assertIsNone(self.cli("active")["pending"])

    def test_missing_options_or_partial_read_fail_closed(self):
        self.gh.truncate = True
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.cli("start", "2", "--pm", "B")
        self.gh.truncate = False
        self.gh.options.remove("In review")
        with self.assertRaisesRegex(ValueError, "Status schema"):
            self.cli("start", "2", "--pm", "B")
        self.assertFalse(self.gh.issues[2]["assignees"])

    def test_intake_from_requires_distinct_nonblank_status_names(self):
        for invalid in (
            "Todo",
            {"Todo": True},
            None,
            ["Todo", "Todo"],
            [" "],
            [3],
            [[]],
        ):
            with self.subTest(invalid=invalid):
                self.settings["github"]["intake_from"] = invalid
                self.save()
                with self.assertRaisesRegex(ValueError, "intake_from"):
                    self.cli("intake", "1", "--pm", "A")
        self.settings["github"]["intake_from"] = ["Todo", "Ideas"]
        self.save()
        self.gh.cards[self.gh.issues[1]["html_url"]] = "Ideas"
        self.assertEqual(self.cli("intake", "1", "--pm", "A")["status"], "Backlog")

    def test_views_inspect_apply_and_drift(self):
        planned = self.cli("views")
        self.assertFalse(any(v["verified"] for v in planned.values()))
        self.assertIn(
            "label:beta-feedback -label:alpha", planned["Beta feedback"]["filter"]
        )
        self.assertIn('status:"Backlog"', planned["Alpha backlog"]["filter"])
        self.assertEqual(
            self.cli("inspect")["missing_labels"], ["beta-feedback", "stable-feedback"]
        )
        self.assertTrue(
            all(v["verified"] for v in self.cli("views", "--apply").values())
        )
        self.cli("views", "--apply")
        self.assertEqual(len(self.gh.views), 3)
        self.gh.views[0]["filter"] = "custom"
        with self.assertRaisesRegex(ValueError, "view differs"):
            self.cli("views", "--apply")
        self.assertEqual(self.gh.views[0]["filter"], "custom")
        self.settings["phases"] = []
        self.save()
        self.assertNotIn("Beta feedback", self.cli("views"))

    def test_pm_without_a_github_account_holds_the_baton_by_label(self):
        self.settings["github"] = {
            "repo": "acme/demo",
            "owner": "acme",
            "number": 3,
            "writer_dir": str(self.root / "writer"),
            "logins": {"A": "ana"},
            "holder_labels": {"B": "pm:bee"},
        }
        self.save()
        self.gh.issues[1]["labels"] = [{"name": "alpha"}]

        self.cli("start", "1", "--pm", "A")
        self.assertEqual(self.gh.issues[1]["assignees"], [{"login": "ana"}])
        self.assertEqual([l["name"] for l in self.gh.issues[1]["labels"]], ["alpha"])

        self.cli("handoff", "1", "--pm", "B")
        self.assertEqual(self.gh.issues[1]["assignees"], [])
        self.assertEqual(
            sorted(l["name"] for l in self.gh.issues[1]["labels"]),
            ["alpha", "pm:bee"],
        )
        self.assertEqual(self.cli("card", "1")["holder"], ["B"])

        with self.assertRaisesRegex(ValueError, "baton"):
            self.cli("review", "1", "--pm", "A")
        self.cli("review", "1", "--pm", "B")

        self.cli("handoff", "1", "--pm", "A")
        self.assertEqual(self.gh.issues[1]["assignees"], [{"login": "ana"}])
        self.assertEqual([l["name"] for l in self.gh.issues[1]["labels"]], ["alpha"])
        self.assertEqual(self.cli("card", "1")["holder"], ["A"])

        self.cli("handoff", "1", "--pm", "B")
        self.cli("complete", "1")
        self.assertEqual(self.gh.issues[1]["state"], "closed")
        self.assertEqual(
            sorted(l["name"] for l in self.gh.issues[1]["labels"]),
            ["alpha", "pm:bee"],
        )
        self.assertIsNone(self.cli("active")["pending"])

    def test_a_stale_holder_label_is_cleared_by_the_next_transition(self):
        self.settings["github"] = {
            "repo": "acme/demo",
            "owner": "acme",
            "number": 3,
            "writer_dir": str(self.root / "writer"),
            "logins": {"A": "ana"},
            "holder_labels": {"B": "pm:bee"},
        }
        self.save()
        self.cli("start", "1", "--pm", "A")
        self.gh.issues[1]["labels"].append({"name": "pm:bee"})
        self.cli("progress", "1", "--pm", "A")
        self.assertEqual(
            sorted(l["name"] for l in self.gh.issues[1]["labels"]),
            ["alpha", "stable-feedback"],
        )
        self.assertEqual(self.cli("card", "1")["holder"], ["A"])

    def test_feedback_appears_on_project_without_being_admitted_to_alpha(self):
        issue = self.gh.add(5, labels=["stable-feedback"])
        self.cli("attach", "5")
        self.assertIn(issue["html_url"], self.gh.cards)
        self.assertEqual(issue["labels"], [{"name": "stable-feedback"}])
