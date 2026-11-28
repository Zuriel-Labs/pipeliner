"""Single-writer coordination for GitHub.com issues and Projects v2."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import uuid4

DEFAULT_STATUS = {
    "backlog": "Backlog",
    "progress": "In progress",
    "waiting": "Waiting for review",
    "review": "In review",
    "done": "Done",
}
ACTIVE = ("progress", "waiting", "review")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def gh(*args, payload=None) -> Any:
    """Only network boundary. No shell, automatic mutations, or interactive prompts."""
    env = {
        **os.environ,
        "GH_HOST": "github.com",
        "GH_PROMPT_DISABLED": "1",
        "GH_NO_UPDATE_NOTIFIER": "1",
    }
    proc = subprocess.run(
        ["gh", *args],
        input=json.dumps(payload) if payload is not None else "",
        check=False,
        text=True,
        capture_output=True,
        env=env,
        timeout=120,
    )
    if proc.returncode:
        raise ValueError(
            "gh failed; inspect access/rate limits and reconcile before retry: "
            + proc.stderr.strip()
        )
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def api(path, method="GET", payload=None):
    args = [
        "api",
        "--hostname",
        "github.com",
        "-H",
        "X-GitHub-Api-Version: 2026-03-10",
        "-X",
        method,
        path,
    ]
    if payload is not None:
        args.extend(["--input", "-"])
    return gh(*args, payload=payload)


def text(value):
    require(isinstance(value, str) and value.strip(), "expected nonempty text")
    return value.strip()


def texts(values):
    require(isinstance(values, list) and values, "expected nonempty list")
    return [text(v) for v in values]


def validate_intake_from(values):
    """Validate the optional GitHub intake allowlist without I/O."""
    require(
        isinstance(values, list)
        and all(isinstance(name, str) and name.strip() for name in values)
        and len(values) == len(set(values)),
        "github.intake_from must be a list of distinct nonblank Status names",
    )
    return values


class Store:
    def __init__(self, db):
        self.db = db
        db.execute(
            "CREATE TABLE IF NOT EXISTS records (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )

    def get(self, key) -> Any:
        row = self.db.execute(
            "SELECT value FROM records WHERE key=?", (key,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key, value):
        self.db.execute(
            "INSERT OR REPLACE INTO records VALUES (?, ?)", (key, json.dumps(value))
        )


class Project:
    def __init__(self, config):
        self.config = config
        g = config["github"]
        self.repo, self.owner, self.number = g["repo"], g["owner"], g["number"]
        ident = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
        require(
            re.fullmatch(ident + "/" + ident, self.repo)
            and re.fullmatch(ident, self.owner),
            "invalid GitHub identity",
        )
        require(
            type(self.number) is int and self.number > 0,
            "positive project number required",
        )
        self.status = {**DEFAULT_STATUS, **g.get("statuses", {})}
        intake_from = validate_intake_from(g.get("intake_from", []))
        self.intake_lanes = {None, self.status["backlog"], *intake_from}
        require(
            not self.intake_lanes.intersection(
                self.status[k] for k in (*ACTIVE, "done")
            ),
            "intake_from may not include active or Done",
        )
        require(
            set(self.status) == set(DEFAULT_STATUS)
            and len(set(self.status.values())) == len(DEFAULT_STATUS),
            "invalid Status mapping",
        )
        for value in self.status.values():
            require(
                text(value) == value and not re.search(r'["\\\r\n]', value),
                "invalid option name",
            )
        self.pms = {pair["pm"] for pair in config["pairs"]}
        logins = g.get("logins", {})
        holder_labels = g.get("holder_labels", {})
        require(
            isinstance(logins, dict) and isinstance(holder_labels, dict),
            "github.logins and github.holder_labels must be objects",
        )
        require(
            set(logins) | set(holder_labels) == self.pms
            and not set(logins) & set(holder_labels),
            "map each PM to exactly one holder: a GitHub login or a holder label",
        )
        require(
            len({v.lower() for v in logins.values()}) == len(logins)
            and all(re.fullmatch(ident, v) for v in logins.values()),
            "map each GitHub-account PM to a distinct login",
        )
        label = r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,49}"
        reserved = {"alpha", "stable-feedback", "beta-feedback"}
        require(
            all(re.fullmatch(label, v) for v in holder_labels.values())
            and len({v.lower() for v in holder_labels.values()}) == len(holder_labels)
            and not {v.lower() for v in holder_labels.values()} & reserved,
            "holder labels must be distinct valid label names, not workflow labels",
        )
        self.logins = logins
        self.pm_logins = {v.lower() for v in logins.values()}
        self.label_for = {pm: v.lower() for pm, v in holder_labels.items()}
        self.holder_labels = {v.lower(): pm for pm, v in holder_labels.items()}
        self.path = f"repos/{self.repo}/issues"
        self._id = None

    @property
    def id(self):
        if not self._id:
            self._id = gh(
                "project",
                "view",
                str(self.number),
                "--owner",
                self.owner,
                "--format",
                "json",
            )["id"]
        return self._id

    def nodes(self, collection, fields):
        query = (
            "query($id:ID!, $endCursor:String){node(id:$id){... on ProjectV2 {"
            + collection
            + "(first:100,after:$endCursor){totalCount nodes{"
            + fields
            + "} pageInfo{hasNextPage endCursor}}}}}"
        )
        pages = gh(
            "api",
            "graphql",
            "--paginate",
            "--slurp",
            "-f",
            "id=" + self.id,
            "-f",
            "query=" + query,
        )
        require(
            pages and not any(page.get("errors") for page in pages),
            "incomplete project read",
        )
        connections = [page["data"]["node"][collection] for page in pages]
        nodes = [node for c in connections for node in c["nodes"]]
        require(
            not connections[-1]["pageInfo"]["hasNextPage"]
            and all(c["totalCount"] == len(nodes) for c in connections)
            and len({n["id"] for n in nodes}) == len(nodes),
            "incomplete/changing project; retry the read",
        )
        return nodes

    def board(self):
        items = self.nodes(
            "items",
            'id type isArchived fieldValueByName(name:"Status"){... on ProjectV2ItemFieldSingleSelectValue{name}} content{__typename ... on Issue{url}}',
        )
        board = {}
        for item in items:
            if item["isArchived"]:
                continue
            c = item["content"]
            require(
                c and item["type"] != "REDACTED",
                "unreadable project item; cannot prove active slot",
            )
            lane = (item["fieldValueByName"] or {}).get("name")
            if c["__typename"] != "Issue":
                require(
                    lane not in [self.status[k] for k in ACTIVE],
                    "non-issue in active lane; resolve with PM",
                )
                continue
            require(c["url"] not in board, "duplicate issue card")
            board[c["url"]] = (item["id"], lane)
        return board

    def url(self, number):
        return f"https://github.com/{self.repo}/issues/{number}"

    def issue(self, number):
        doc = api(f"{self.path}/{number}")
        require(
            "pull_request" not in doc
            and doc["html_url"].lower() == self.url(number).lower(),
            "wrong repository or not an issue",
        )
        return doc

    def holder_pms(self, issue):
        """Configured PMs this issue currently marks as baton holder.

        A PM with a GitHub account is marked by assignment; a PM without one is
        marked by their holder label. Both forms are state, not attributes.
        """
        assignees = {u["login"].lower() for u in issue["assignees"]}
        labels = {l["name"].lower() for l in issue["labels"]}
        held = {pm for pm, login in self.logins.items() if login.lower() in assignees}
        return held | {self.holder_labels[name] for name in labels & self.holder_labels.keys()}

    def lane_ids(self):
        fields = self.nodes(
            "fields",
            "... on Node{id} ... on ProjectV2SingleSelectField{name options{id name}}",
        )
        pairs = [
            (opt["name"], (f["id"], opt["id"]))
            for f in fields
            if f.get("name") == "Status"
            for opt in f["options"]
        ]
        ids = dict(pairs)
        require(
            len(pairs) == len(ids) and set(self.status.values()) <= ids.keys(),
            "incomplete or ambiguous Status schema; reconcile with PM",
        )
        return ids

    def set_lane(self, item, lane):
        field, option = self.lane_ids()[lane]
        gh(
            "project",
            "item-edit",
            "--project-id",
            self.id,
            "--id",
            item,
            "--field-id",
            field,
            "--single-select-option-id",
            option,
            "--format",
            "json",
        )

    def intake(self, number):
        issue = self.issue(number)
        require(issue["state"] == "open", "backlog issue must be open")
        url = issue["html_url"]
        board = self.board()
        labels = {label["name"] for label in issue["labels"]}
        if url in board:
            require(
                board[url][1] in self.intake_lanes,
                "intake cannot reset an existing lane",
            )
        if "alpha" not in labels:
            api(f"{self.path}/{number}/labels", "POST", {"labels": ["alpha"]})
        if url not in board:
            gh(
                "project",
                "item-add",
                str(self.number),
                "--owner",
                self.owner,
                "--url",
                url,
                "--format",
                "json",
            )
            board = self.board()
        require(url in board, "item-add not verified; reconcile")
        card, lane = board[url]
        if lane != self.status["backlog"]:
            # Project auto-add may choose a default non-active lane for a new card.
            require(
                lane in self.intake_lanes,
                "conflicting automatic lane; inspect intake_from configuration",
            )
            self.set_lane(card, self.status["backlog"])
        verified = self.issue(number)
        require(
            verified["state"] == "open"
            and labels | {"alpha"} <= {l["name"] for l in verified["labels"]}
            and self.board().get(url) == (card, self.status["backlog"]),
            "backlog readback mismatch",
        )
        return {"issue": number, "url": url, "status": self.status["backlog"]}

    def active(self, board):
        return [
            url
            for url, (_, lane) in board.items()
            if lane in [self.status[k] for k in ACTIVE]
        ]

    def coordinate(self, a, store):
        issue = self.issue(a.issue)
        url = issue["html_url"]
        board = self.board()
        self.lane_ids()  # Do not infer an empty slot from renamed/missing options.
        active = self.active(board)
        cmd = a.command
        require(url in board, "not on this project")
        card, current = board[url]
        pm = getattr(a, "pm", None)
        require(not (set(active) - {url}), "active slot conflict: " + ", ".join(active))
        target = {
            "start": "progress",
            "progress": "progress",
            "handoff": "waiting",
            "review": "review",
            "complete": "done",
        }[cmd]
        lane = self.status[target]
        labels = sorted(l["name"] for l in issue["labels"])
        args = [cmd, a.issue, pm]
        assignees = {u["login"].lower() for u in issue["assignees"]}
        outsiders = assignees - self.pm_logins
        holders = self.holder_pms(issue)
        keep = {name for name in labels if name.lower() not in self.holder_labels}
        pending = store.get("pending")
        require(
            not pending or pending["args"] == args, "unfinished write: " + str(pending)
        )
        if not pending:
            last = store.get("last:" + str(a.issue))
            if (
                last == args
                and current == lane
                and (
                    (
                        pm
                        and issue["state"] == "open"
                        and holders == {pm}
                    )
                    or (
                        not pm
                        and issue["state"] == "closed"
                        and issue.get("state_reason") == "completed"
                    )
                )
            ):
                return {"issue": a.issue, "status": lane, "holder": pm}
            allowed = {
                "start": ["backlog"],
                "progress": list(ACTIVE),
                "handoff": list(ACTIVE),
                "review": ["waiting", "progress"],
                "complete": list(ACTIVE),
            }[cmd]
            require(
                issue["state"] == "open"
                and "alpha" in labels
                and current in [self.status[k] for k in allowed],
                "not eligible from current issue state/Status",
            )
            if cmd == "review":
                require(pm in holders, "not the baton holder")
            pending = {
                "args": args,
                "labels": labels,
                "keep": sorted(keep),
                "from": current,
                "to": lane,
            }
        else:
            require(
                "outsiders" in pending and "keep" in pending,
                "legacy pending write lacks holder baseline; reconcile with PM before upgrading",
            )
            # Keep the original baseline and anyone added between attempts.
            outsiders.update(pending["outsiders"])
            keep.update(pending["keep"])
            keep = {name for name in keep if name.lower() not in self.holder_labels}
            require(
                not outsiders & self.pm_logins, "PM logins changed during retry; reconcile"
            )
        require(
            current in (pending["from"], lane) and pending["to"] == lane,
            "unexpected lane changed during retry",
        )
        require(
            issue["state"] == "open" or cmd == "complete", "issue closed during retry"
        )
        pending["outsiders"] = sorted(outsiders)
        pending["keep"] = sorted(keep)
        store.put("pending", pending)
        desired = (
            outsiders | ({self.logins[pm].lower()} if pm in self.logins else set())
            if pm
            else assignees
        )
        if assignees != desired:
            api(f"{self.path}/{a.issue}", "PATCH", {"assignees": sorted(desired)})
        desired_labels = (
            keep | ({self.label_for[pm]} if pm in self.label_for else set())
            if pm
            else set(labels)
        )
        if {name.lower() for name in labels} != {name.lower() for name in desired_labels}:
            api(
                f"{self.path}/{a.issue}/labels",
                "PUT",
                {"labels": sorted(desired_labels)},
            )
        if cmd == "complete" and issue["state"] != "closed":
            api(
                f"{self.path}/{a.issue}",
                "PATCH",
                {"state": "closed", "state_reason": "completed"},
            )
        if current != lane:
            self.set_lane(card, lane)
        verified = self.issue(a.issue)
        board = self.board()
        verified_assignees = {u["login"].lower() for u in verified["assignees"]}
        verified_labels = {l["name"].lower() for l in verified["labels"]}
        holders = self.holder_pms(verified)
        require(
            board.get(url) == (card, lane)
            and outsiders <= verified_assignees
            and {name.lower() for name in keep} <= verified_labels
            and set(self.active(board)) == ({url} if pm else set())
            and (
                (
                    pm
                    and holders == {pm}
                    and verified["state"] == "open"
                )
                or (
                    not pm
                    and verified["state"] == "closed"
                    and verified.get("state_reason") == "completed"
                )
            ),
            "coordination readback mismatch; retry the identical command",
        )
        store.put("last:" + str(a.issue), args)
        store.put("pending", None)
        return {"issue": a.issue, "status": lane, "holder": pm}

    def views(self, apply, store):
        q = "is:issue is:open repo:" + self.repo
        wanted = {
            "Alpha backlog": q + ' label:alpha status:"' + self.status["backlog"] + '"',
            "Stable feedback": q
            + ' label:stable-feedback -label:alpha -status:"'
            + self.status["done"]
            + '"',
        }
        if any(p["kind"] == "testing" for p in self.config["phases"]):
            wanted["Beta feedback"] = (
                q
                + ' label:beta-feedback -label:alpha -status:"'
                + self.status["done"]
                + '"'
            )
        views = self.nodes("views", "id name layout filter number")
        result = {}

        def matches(views, name):
            return [v for v in views if v["name"] == name]

        for name, filt in wanted.items():
            key = "view:" + name
            if apply and not matches(views, name):
                require(
                    not store.get(key),
                    "ambiguous prior view create; reconcile in Projects UI before retry",
                )
                owner = api("users/" + self.owner)
                base = (
                    "orgs/" + self.owner
                    if owner["type"] == "Organization"
                    else "users/" + str(owner["id"])
                )
                store.put(key, True)
                api(
                    f"{base}/projectsV2/{self.number}/views",
                    "POST",
                    {"name": name, "layout": "table", "filter": filt},
                )
                views = self.nodes("views", "id name layout filter number")
            match = matches(views, name)
            ok = (
                len(match) == 1
                and match[0]["layout"].upper() == "TABLE_LAYOUT"
                and match[0]["filter"] == filt
            )
            result[name] = {"filter": filt, "verified": ok, "actual": match}
            if apply:
                require(
                    ok,
                    "view differs: "
                    + name
                    + "; inspect/edit manually; no existing view overwritten",
                )
                store.put(key, None)
        return result


def draft(a, p, store, key):
    old = store.get(key)
    require(
        not old or (old["pm"] == a.pm and not old.get("attempted")),
        "different requester or draft already submitted",
    )
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    targets = texts(spec.get("targets", p.config["targets"]))
    require(
        set(targets) <= set(p.config["targets"]) and len(set(targets)) == len(targets),
        "unknown or repeated target",
    )
    title = text(spec["title"])
    sections = [
        ("Specification", text(spec["specification"])),
        ("Target scope", ", ".join(targets)),
    ]
    for field, heading in [
        ("acceptance", "Acceptance criteria"),
        ("tasks", "Tasks"),
        ("verification", "Verification"),
    ]:
        sections.append((heading, "\n".join("- [ ] " + v for v in texts(spec[field]))))
    sections.append(("Research and duplicate assessment", text(spec["research"])))
    duplicates = gh(
        "issue",
        "list",
        "--repo",
        p.repo,
        "--state",
        "all",
        "--search",
        title,
        "--limit",
        "100",
        "--json",
        "number,title,url,state",
    )
    marker = old["marker"] if old else "<!-- pipeliner-draft:" + str(uuid4()) + " -->"
    body = "\n\n".join("## " + h + "\n" + v for h, v in sections) + "\n\n" + marker
    digest = hashlib.sha256(
        json.dumps(
            [p.repo, p.owner, p.number, a.pm, title, body], ensure_ascii=False
        ).encode()
    ).hexdigest()
    record = {
        "title": title,
        "body": body,
        "marker": marker,
        "digest": digest,
        "pm": a.pm,
        "approved": False,
        "duplicates": duplicates,
    }
    store.put(key, record)
    return record


def marker_matches(p, d):
    pages = gh("api", p.path + "?state=all&per_page=100", "--paginate", "--slurp")
    return [
        i
        for page in pages
        for i in page
        if "pull_request" not in i and d["marker"] in (i["body"] or "")
    ]


def publish(p, store, key, d):
    require(d["approved"], "requesting PM approval required")
    if not d.get("number"):
        if d.get("attempted"):
            matches = marker_matches(p, d)
            require(
                len(matches) == 1,
                "ambiguous create: do not repost; inspect all issues for the draft marker",
            )
            number = matches[0]["number"]
        else:
            d["attempted"] = True
            store.put(key, d)
            number = api(
                p.path,
                "POST",
                {"title": d["title"], "body": d["body"], "labels": ["alpha"]},
            )["number"]
        d["number"] = number
        store.put(key, d)
    issue = p.issue(d["number"])
    if d.get("published"):
        return {
            "issue": d["number"],
            "url": issue["html_url"],
            "published": True,
            "state": issue["state"],
        }
    require(
        issue["title"] == d["title"] and issue["body"] == d["body"],
        "approved issue readback mismatch",
    )
    result = p.intake(d["number"])
    d["published"] = True
    store.put(key, d)
    return result


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config", required=True)
    sub = cli.add_subparsers(dest="command", required=True)
    for name in [
        "draft",
        "approve",
        "show",
        "create",
        "retry-create",
        "attach",
        "intake",
        "start",
        "progress",
        "handoff",
        "review",
        "complete",
        "active",
        "views",
        "inspect",
        "card",
    ]:
        cmd = sub.add_parser(name)
        if name in ("draft", "approve", "show", "create", "retry-create"):
            cmd.add_argument("key")
        if name in (
            "attach",
            "card",
            "intake",
            "start",
            "progress",
            "handoff",
            "review",
            "complete",
        ):
            cmd.add_argument("issue", type=int)
        if name in (
            "draft",
            "approve",
            "retry-create",
            "intake",
            "start",
            "progress",
            "handoff",
            "review",
        ):
            cmd.add_argument("--pm", required=True)
        if name == "draft":
            cmd.add_argument("--spec", required=True)
        if name in ("approve", "retry-create"):
            cmd.add_argument("--digest", required=True)
        if name == "retry-create":
            cmd.add_argument("--evidence", required=True)
        if name == "views":
            cmd.add_argument("--apply", action="store_true")
    return cli


def run(argv=None) -> Any:
    a = parser().parse_args(argv)
    config = json.loads(Path(a.config).read_text(encoding="utf-8"))
    p = Project(config)
    require(not hasattr(a, "pm") or a.pm in p.pms, "unknown configured PM")
    require(not hasattr(a, "issue") or a.issue > 0, "positive issue number required")
    root = Path(config["github"]["writer_dir"])
    require(root.is_absolute(), "writer_dir must be an absolute shared-writer path")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (
        closing(sqlite3.connect(root / "tracker-lock.sqlite3", timeout=1)) as lock,
        closing(sqlite3.connect(root / "tracker.sqlite3", isolation_level=None)) as db,
    ):
        lock.execute("BEGIN IMMEDIATE")
        store = Store(db)
        identity = [p.repo, p.owner, p.number]
        require(
            store.get("identity") in (None, identity),
            "writer_dir belongs to a different project",
        )
        store.put("identity", identity)
        cmd = a.command
        if cmd == "views":
            return p.views(a.apply, store)
        if cmd == "inspect":
            fields = p.nodes(
                "fields",
                "... on Node{id} ... on ProjectV2SingleSelectField{name options{id name}}",
            )
            options = {
                o["name"]
                for f in fields
                if f.get("name") == "Status"
                for o in f["options"]
            }
            labels = {
                l["name"]
                for page in gh(
                    "api",
                    f"repos/{p.repo}/labels?per_page=100",
                    "--paginate",
                    "--slurp",
                )
                for l in page
            }
            expected = {"alpha", "stable-feedback"} | set(
                config["github"].get("holder_labels", {}).values()
            )
            if any(ph["kind"] == "testing" for ph in config["phases"]):
                expected.add("beta-feedback")
            return {
                "project_id": p.id,
                "missing_statuses": sorted(set(p.status.values()) - options),
                "missing_labels": sorted(expected - labels),
                "views": p.views(False, store),
                "active": p.active(p.board()),
            }
        if cmd == "card":
            issue = p.issue(a.issue)
            card = p.board().get(issue["html_url"])
            return {
                "url": issue["html_url"],
                "issue": a.issue,
                "state": issue["state"],
                "state_reason": issue.get("state_reason"),
                "status": card[1] if card else None,
                "on_project": card is not None,
                "assignees": [u["login"] for u in issue["assignees"]],
                "holder": sorted(p.holder_pms(issue)),
                "labels": [l["name"] for l in issue["labels"]],
            }
        if cmd == "active":
            p.lane_ids()
            active = p.active(p.board())
            return {
                "active": active,
                "conflict": len(active) > 1,
                "pending": store.get("pending"),
            }
        if hasattr(a, "key"):
            key = "draft:" + text(a.key)
            if cmd == "draft":
                return draft(a, p, store, key)
            d = store.get(key)
            require(d, "unknown draft")
            if cmd == "show":
                return d
            if cmd == "approve":
                require(
                    a.pm == d["pm"]
                    and a.digest == d["digest"]
                    and not d.get("attempted"),
                    "approval must match requester and current digest",
                )
                d["approved"] = True
                store.put(key, d)
                return d
            if cmd == "retry-create":
                require(
                    d["approved"]
                    and a.pm == d["pm"]
                    and a.digest == d["digest"]
                    and d.get("attempted")
                    and not d.get("number"),
                    "only requester can rearm an unresolved exact draft",
                )
                require(
                    not marker_matches(p, d),
                    "existing marker: use create to reconcile without reposting",
                )
                d.setdefault("recovery", []).append(text(a.evidence))
                d["attempted"] = False
                store.put(key, d)
            return publish(p, store, key, d)
        if cmd == "attach":
            issue = p.issue(a.issue)
            url = issue["html_url"]
            require(
                issue["state"] == "open"
                and {"stable-feedback", "beta-feedback"}.intersection(
                    l["name"] for l in issue["labels"]
                ),
                "not an open feedback report",
            )
            if url not in p.board():
                gh(
                    "project",
                    "item-add",
                    str(p.number),
                    "--owner",
                    p.owner,
                    "--url",
                    url,
                    "--format",
                    "json",
                )
            board = p.board()
            require(
                url in board
                and board[url][1] not in [p.status[k] for k in (*ACTIVE, "done")],
                "feedback membership/Status mismatch",
            )
            return {"issue": a.issue, "url": url, "status": board[url][1]}
        if cmd == "intake":
            return p.intake(a.issue)
        return p.coordinate(a, store)


def main():
    try:
        print(json.dumps(run(), ensure_ascii=True, indent=2))
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        sqlite3.Error,
        subprocess.TimeoutExpired,
    ) as exc:
        sys.exit("tracker: " + str(exc))


if __name__ == "__main__":
    main()
