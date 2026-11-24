import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeliner import tracker


class TrackerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.config = root / "config.json"
        self.config.write_text(
            json.dumps(
                {
                    "pairs": [{"pm": "Ana", "agent": "a"}, {"pm": "Bo", "agent": "b"}],
                    "targets": ["web", "linux"],
                    "phases": [
                        {"name": "Alpha", "kind": "development"},
                        {"name": "Stable", "kind": "stable"},
                    ],
                    "github": {
                        "repo": "acme/demo",
                        "owner": "acme",
                        "number": 3,
                        "writer_dir": str(root / "state"),
                        "logins": {"Ana": "ana", "Bo": "bo"},
                    },
                }
            )
        )
        self.spec = root / "spec.json"
        self.spec.write_text(
            json.dumps(
                {
                    "title": "Export records",
                    "specification": "Export all records",
                    "tasks": ["Add export"],
                    "acceptance": ["Valid export"],
                    "verification": ["Run export test"],
                    "research": "Reviewed current exporter and prior issues",
                }
            )
        )

    def run_cli(self, *args):
        return tracker.run(["--config", str(self.config), *args])

    @patch("pipeliner.tracker.gh", return_value=[])
    def test_approval_binds_requester_and_exact_revision(self, remote):
        d = self.run_cli("draft", "export", "--pm", "Ana", "--spec", str(self.spec))
        self.assertIn("web, linux", d["body"])
        with self.assertRaises(ValueError):
            self.run_cli("approve", "export", "--pm", "Bo", "--digest", d["digest"])
        self.run_cli("approve", "export", "--pm", "Ana", "--digest", d["digest"])
        spec = json.loads(self.spec.read_text())
        spec["title"] = "Export revised records"
        self.spec.write_text(json.dumps(spec))
        revised = self.run_cli(
            "draft", "export", "--pm", "Ana", "--spec", str(self.spec)
        )
        self.assertNotEqual(d["digest"], revised["digest"])
        with self.assertRaisesRegex(ValueError, "approv"):
            self.run_cli("create", "export")
