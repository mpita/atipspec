"""Local fixtures only. No account, branch, remote or model is involved."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import tomllib
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from atipspec.cli import main
from atipspec.errors import AtipSpecError
from atipspec.harness import dashboard, mcp
from atipspec.harness.graph import search
from atipspec.harness.memory import remember
from atipspec.harness.service import execute
from atipspec.harness.store import connect, get, transaction
from atipspec.harness.workspace import MANIFEST, Workspace, decode, discover, local, save
from atipspec.install import init_project
from tests.enterprise_workspace import workspace_temp


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = workspace_temp()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.ws = Workspace.initialize(self.root)

    def write(self, name, content=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def command(self, op, **options):
        return execute(self.ws, op, **options)

    def cli(self, *args, stdin="", code=0):
        out, err = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            patch("sys.stdin", io.StringIO(stdin)),
        ):
            result = main(["workspace", "--root", str(self.root), *args])
        self.assertEqual(result, code, err.getvalue() + out.getvalue())
        return json.loads(out.getvalue()) if out.getvalue() else err.getvalue()

    def entity(self, name="users", kind="requirement", text="Read users", **fields):
        data = {"kind": kind, "id": name, "state": "current", "text": text, "scope": "workspace", **fields}
        return remember(self.ws, data)

    def register(self, name, *, knowledge=False, depends=(), partial=False):
        self.ws = self.ws.register(name, name, ["engineering"], list(depends), partial, knowledge)


class WorkspaceTests(Fixture):
    def test_discovery_coverage_and_no_duplicate_nested_owners(self):
        self.write("api/pyproject.toml")
        self.write("design/package.json")
        self.write("api/main.py")
        self.register("api", depends=["auth", "infra"], partial=True)
        self.register("auth")
        self.assertIn("Python", next(p for p in discover(self.root) if p["path"] == "api")["technologies"])
        result = self.command("index")
        self.assertEqual(result["coverage"]["auth"]["status"], "absent")
        self.assertIsNone(result["coverage"]["auth"]["dependencies"])
        self.assertEqual(result["coverage"]["infra"]["status"], "unregistered")
        self.assertEqual(result["coverage"]["api"]["status"], "partial")
        self.assertEqual(result["files"], 3)
        self.assertIn("file:api:main.py", result["added"])
        self.assertEqual(self.command("verify")["result"], "partial")

    def test_versioned_entity_replaces_same_file_knowledge_can_be_missing(self):
        self.register("knowledge", knowledge=True)
        with self.assertRaises(AtipSpecError):
            self.entity()
        (self.root / "knowledge").mkdir()
        path = self.entity(scope="organization")
        self.assertEqual(path, "knowledge/.atipspec/memory/users.json")
        self.command("index")
        self.assertEqual(self.entity(text="Read write archive"), path)
        self.assertEqual(len(list(self.ws.memory.iterdir())), 1)
        self.assertEqual(self.command("search", query="archive")[0]["id"], "mem:users")
        with self.assertRaises(AtipSpecError):
            self.entity(kind="decision")

    def test_confined_paths_links_and_duplicate_keys(self):
        for value in ("../external", "/absolute", "a/../b", "C:\\system", ".git/config"):
            with self.assertRaises(AtipSpecError):
                self.ws.register("bad", value, [], [], False, False)
        with self.assertRaises(AtipSpecError):
            decode('{"a":"one","a":"two"}')
        with self.assertRaises(AtipSpecError):
            self.entity(name="../a")
        with self.assertRaises(AtipSpecError):
            self.entity(transcript="never store")
        self.assertIn("Unsafe", self.cli("remember", "../outside", code=1))

    def test_a_file_that_goes_while_it_is_looked_at_is_not_outside(self):
        """In Windows, one that another process is deleting has for a moment a name that begins another way."""
        inside, outside = self.root / "a.db", self.root.parent / "other" / "a.db"
        for answers, allowed in (((inside,), True), ((outside, inside), True), ((outside, outside), False)):
            with self.subTest(answers), patch.object(Path, "resolve", side_effect=answers):
                if allowed:
                    self.assertEqual(local(self.root, "a.db"), inside)
                else:
                    with self.assertRaisesRegex(AtipSpecError, "Outside workspace"):
                        local(self.root, "a.db")

    def test_symlink_sidecars_and_memory_refused(self):
        target = self.write("target", "preserved")
        try:
            (self.root / ".atipspec/index.db-wal").symlink_to(target)
            self.ws.memory.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AtipSpecError):
            self.command("index")
        with self.assertRaises(AtipSpecError):
            self.entity()
        self.assertEqual(target.read_bytes(), b"preserved")

    def test_legacy_reversible_coexistence_and_observations(self):
        self.entity()
        before = (self.root / MANIFEST).read_bytes()
        with contextlib.redirect_stdout(io.StringIO()), patch("atipspec.ui.interactive", return_value=False):
            init_project(self.root, clients=[], name="Existing", language="en")
        self.write(".atipspec/specs/users.md", "# Users\n### REQ-001: Frobnicate\n")
        self.write(".atipspec/decisions/DEC-001.md", "---\nstatus: proposed\n---\nUnreleased")
        guided = (self.root / ".atipspec/config.yaml").read_bytes()
        self.cli("init")
        self.assertEqual((self.root / MANIFEST).read_bytes(), before)
        self.assertEqual((self.root / ".atipspec/config.yaml").read_bytes(), guided)
        self.assertTrue((self.ws.memory / "users.json").exists())
        self.assertEqual(self.cli("search", "Unreleased"), [])
        self.assertEqual(self.cli("search", "Unreleased", "--history")[0]["state"], "proposed")
        self.assertIn("observed", {r["state"] for r in self.cli("search", "Frobnicate")})
        self.assertIn("/index.db-*", (self.root / ".atipspec/.gitignore").read_text(encoding="utf-8"))

    def test_untracked_git_sparse_and_revision_fixtures(self):
        (self.root / ".git").mkdir()
        self.write("local.py", "x=1")
        self.write("missing.py")
        head = Mock(stdout=b"abcdef\n", returncode=0)
        files = Mock(stdout=b"? local.py\0S missing.py\0M conflict.py\0", returncode=0)
        with (
            patch("atipspec.harness.index.git", side_effect=[head, files] * 2),
            patch("shutil.which", return_value="git"),
        ):
            data = self.command("index")
        self.assertEqual(data["coverage"]["root"]["revision"], "abcdef")
        self.assertEqual(data["coverage"]["root"]["status"], "partial")
        self.assertEqual(data["added"], ["file:root:local.py"])
        self.assertIn("conflict", str(data["issues"]))


class IndexTests(Fixture):
    def test_status_sees_every_kind_of_change_with_and_without_git(self):
        import subprocess
        import time

        for use_git in (False, True):
            with self.subTest(git=use_git):
                if use_git:
                    git = ["git", "-c", "user.name=lab", "-c", "user.email=lab@example.invalid"]
                    subprocess.run(git + ["init", "-q"], cwd=self.root, check=True)
                    subprocess.run(git + ["add", "-A"], cwd=self.root, check=True)
                    subprocess.run(git + ["commit", "-qm", "base"], cwd=self.root, check=True)
                self.write("one.py", "def value(): return 1\n")
                first = self.command("status")["snapshot"]
                time.sleep(0.01)
                self.write("one.py", "def value(): return 2\n")  # same size, new content
                second = self.command("status")["snapshot"]
                self.assertNotEqual(first, second)
                self.write("two.py", "def other(): return 1\n")  # added
                third = self.command("status")["snapshot"]
                self.assertNotEqual(second, third)
                (self.root / "two.py").unlink()  # removed
                fourth = self.command("status")["snapshot"]
                self.assertNotEqual(third, fourth)
                self.assertEqual(self.command("status")["snapshot"], fourth)  # nothing changed: same
                if use_git:
                    subprocess.run(git + ["add", "-A"], cwd=self.root, check=True)
                    subprocess.run(git + ["commit", "-qm", "external"], cwd=self.root, check=True)
                    committed = self.command("status")
                    self.assertNotEqual(committed["snapshot"], fourth)  # external Git operation
                    subprocess.run(git + ["switch", "-qc", "other"], cwd=self.root, check=True)
                    switched = self.command("status")
                    self.assertEqual(switched["repositories"]["root"]["branch"], "other")
                    self.assertNotEqual(switched["snapshot"], committed["snapshot"])
                (self.root / "one.py").unlink()

    def test_fast_walk_selects_exactly_what_the_reference_inventory_selects(self):
        """status performance: the single-pass walk must equal inventory() + Confined.file()."""
        from atipspec.harness.index import Confined, _walk, inventory

        tree = ["a.py", "src/b.ts", "src/deep/c.py", ".hidden.py", ".github/workflows/ci.yml",
                "node_modules/x.js", "secrets/key.txt", "cert.pem", "credentials.json", "docs/readme.md",
                ".atipspec/memory/users.json", ".atipspec/specs/s.md", ".atipspec/decisions/d.md",
                ".atipspec/overview.md", ".atipspec/tmp/x.json", ".atipspec/state.db", "odd#name.py",
                "colon:name.py", "nested/inner.py", "build/out.py", "pkg/__pycache__/m.pyc"]
        for name in tree:
            self.write(name, "x = 1\n")
        os.symlink(self.root / "a.py", self.root / "link.py")
        os.symlink(self.root / "src", self.root / "linked-dir")
        os.symlink(self.root / "missing.py", self.root / "broken.py")
        nested = {self.root / "nested"}

        def key(item):
            name, checked = item
            if checked is None or "#" in name or ":" in name:
                return name, None
            return name, (checked[1].st_ino, checked[1].st_size, checked[1].st_mode)

        reference_info, fast_info = {"conflicts": []}, {"conflicts": []}
        safe = Confined(self.root)
        reference = [key((n, safe.file(n))) for n in inventory(self.root, nested, reference_info)]
        fast = [key(item) for item in _walk(self.root, nested, fast_info)]
        self.assertEqual(fast, reference)
        self.assertEqual(fast_info, reference_info)
        self.assertIn(("link.py", None), fast)  # a linked file is unsafe, never followed

    def test_fast_walk_stamps_keep_the_inode_on_windows(self):
        """On Windows os.scandir() entries report st_ino 0; the walk must still stamp the inode."""
        from atipspec.harness.index import Confined, _walk

        # A folder without .atipspec: the walk then builds no Path, which os.name "nt" would break here.
        root = self.root / "proj"
        self.write("proj/a.py", "x = 1\n")
        self.write("proj/src/b.py", "y = 2\n")
        real_scandir = os.scandir

        class WindowsEntry:
            def __init__(self, entry):
                self.entry = entry

            def __getattr__(self, name):
                return getattr(self.entry, name)

            def stat(self, *, follow_symlinks=True):
                s = self.entry.stat(follow_symlinks=follow_symlinks)
                return os.stat_result(
                    (s.st_mode, 0, 0, 0, s.st_uid, s.st_gid, s.st_size, int(s.st_atime), int(s.st_mtime),
                     int(s.st_ctime)),
                    {"st_atime_ns": s.st_atime_ns, "st_mtime_ns": s.st_mtime_ns, "st_ctime_ns": s.st_ctime_ns})

        @contextlib.contextmanager
        def windows_scandir(path):
            with real_scandir(path) as listing:
                yield [WindowsEntry(entry) for entry in listing]

        def stamps(items):
            return {name: (s.st_ino, s.st_size, s.st_mtime_ns) for name, (_, s) in items}

        safe = Confined(root)
        reference = stamps((name, safe.file(name)) for name in ("a.py", "src/b.py"))
        with patch("os.name", "nt"), patch("os.scandir", windows_scandir):
            walked = stamps(_walk(root, set(), {"conflicts": []}))
        self.assertEqual(walked, reference)
        self.assertTrue(all(ino for ino, _, _ in walked.values()))

    def test_unchanged_files_not_reparsed_or_read_again_and_renames(self):
        target = self.write("account.py", "def lookup(): pass\n")
        self.write("store.py", "from account import lookup\nlookup()\n")
        self.write("service.py", "import store\n")
        self.write(".env", "PRIVATE")
        self.write("node_modules/lib.js")
        self.assertEqual(self.command("index")["files"], 3)
        with patch("atipspec.harness.index.fingerprint", side_effect=AssertionError):
            self.assertFalse(self.command("index")["modified"])
        target.write_bytes(b"def replace(): pass\n")
        update = self.command("index")
        self.assertEqual(update["modified"], ["file:root:account.py"])
        self.assertEqual(update["invalidated"], ["file:root:service.py", "file:root:store.py"])
        self.assertEqual(self.command("search", query="lookup"), [])
        target.rename(self.root / "renamed.py")
        renamed = self.command("index")
        self.assertEqual(renamed["renames"], {"file:root:account.py": "file:root:renamed.py"})
        self.assertEqual(self.command("index", rebuild=True)["snapshot"], renamed["snapshot"])

    def test_failure_rolls_back_graph_search_and_snapshot(self):
        path = self.entity()
        self.write("item.py", "class Cart: pass")
        before = self.command("index")
        self.write("item.py", "class Changed: pass")
        self.write(path, "{")
        with self.assertRaises(ValueError):
            self.command("index")
        with connect(self.ws) as db:
            self.assertEqual(get(db, "snapshot"), before["snapshot"])
            self.assertTrue(search(db, "Cart"))
            self.assertFalse(search(db, "Changed"))

    def test_migration_and_fts_fallback(self):
        self.entity()
        with patch("atipspec.harness.store.fts_available", return_value=False):
            self.assertIn("FTS5", str(self.command("index")["limits"]))
            self.assertEqual(self.command("search", query="users")[0]["id"], "mem:users")
        self.assertEqual(self.command("events")[0]["topic"], "indexed")
        self.assertTrue(self.command("search", query="users"))

    def test_concurrent_reader_snapshot_and_serialized_writes(self):
        self.write("first.py")
        self.command("index")
        with connect(self.ws) as reader, transaction(reader):
            before = get(reader, "snapshot")
            self.write("second.py")
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: self.command("index"), range(2)))
            self.assertEqual(get(reader, "snapshot"), before)
        self.assertEqual(sum(len(x["added"]) for x in results), 1)
        self.assertNotEqual(results[0]["snapshot"], before)

    def test_graph_impact_cycles_and_confidence(self):
        self.write("orders.py", "from payments import pay\nclass Order:\n def submit(self): pay()\n")
        self.write("payments.py", "import orders\ndef pay(): pass\n")
        self.write("tests/test_order.py", "from payments import pay\ndef test_payment(): pay()\n")
        graph = self.command("graph", start="file:root:orders.py", depth=4)
        self.assertTrue(graph["cycles"])
        self.assertTrue(any(e["verified"] and e["type"] == "defines" for e in graph["edges"]))
        callers = self.command("graph", start="file:root:payments.py#pay", direction="in", relation="calls")
        self.assertEqual(len(callers["edges"]), 2)
        self.assertTrue(any(n["kind"] == "test" for n in callers["nodes"]))
        for edge in callers["edges"]:
            self.assertFalse(edge["verified"])
            self.assertEqual(len(edge["revision"]), 64)
            self.assertTrue(edge["provenance"].startswith("ast:"))
        self.assertTrue(self.command("graph", start="file:root:orders.py", direction="both", limit=1)["truncated"])

    def test_contract_impact_absent_consumer_and_drift_do_not_rewrite_policy(self):
        self.register("api")
        self.register("mobile", depends=["api"])
        self.write("api/schema.json", '{"create":"name"}')
        self.entity("signup", links=[{"type": "decided-by", "to": "mem:signup-format"}])
        self.entity("signup-format", "decision", links=[{"type": "specifies", "to": "mem:endpoint"}])
        path = self.entity(
            "endpoint",
            "contract",
            provider="api",
            source="schema.json",
            exports={"create": "name"},
            requires={"mobile": {"create": "name"}},
        )
        self.assertEqual(self.command("index")["issues"], [])
        original = (self.root / path).read_bytes()
        self.write("api/schema.json", '{"create":"email"}')
        changed = self.command("index")
        self.assertIn("incompatible create for mobile", str(changed["issues"]))
        self.assertEqual((self.root / path).read_bytes(), original)
        graph = self.command("graph", start="mem:signup", depth=3)
        self.assertIn("file:api:schema.json", {n["id"] for n in graph["nodes"]})
        self.assertEqual(self.command("verify")["result"], "failed")


class CoordinationTests(Fixture):
    def test_progressive_budget_cache_current_only_and_conflicts(self):
        self.entity("global", "constraint", "Protect all identities", scope="organization")
        self.entity("duplicate", "constraint", "Protect all identities", scope="repo:root")
        self.entity("previous", "decision", "Remove users", state="superseded")
        self.entity("later", "decision", "Remove users", state="proposed")
        self.entity("users", claim="access", links=[{"type": "decided-by", "to": "mem:choice"}])
        self.entity("choice", "decision", "Require identity", reason="Protect privacy")
        first = self.command("context", goal="users")
        self.assertIn("Protect privacy", first["text"])
        self.assertEqual(first["text"].count("Protect all identities"), 1)
        self.assertNotIn("Remove users", first["text"])
        self.assertTrue(self.command("context", goal="users")["cache_hit"])
        self.assertFalse(self.command("context", goal="users")["conflicts"])
        self.entity("conflicting", text="Deny users", claim="access")
        new = self.command("context", goal="users")
        self.assertFalse(new["cache_hit"])
        self.assertIn("conflicting current claim", str(new["conflicts"]))
        low = self.command("context", goal="users", budget=5)
        self.assertFalse(low["mandatory_complete"])
        self.assertLessEqual(low["estimated_tokens"], 5)
        self.assertEqual(low["strategy"], "handoff")
        self.assertEqual(
            self.command("context", goal="users", restart=True)["strategy"], "recommend-clean-session"
        )
        self.assertEqual(self.command("context", goal="users", independent=True)["strategy"], "delegate-research")
        self.assertNotIn("Protect privacy", json.dumps(self.command("events")))

    def test_adaptive_workflow_no_roles_or_delivery_required(self):
        self.write("calc.py", "def area(): pass")
        task = self.cli("task", "area", "--file", "file:root:calc.py")
        self.assertEqual(task["workflow"]["steps"], ["implement", "verify"])
        self.assertNotIn("role", task)
        ambiguous = self.cli("task", "area", "--factor", "ambiguous", "--role", "analyst", code=2)
        self.assertEqual(ambiguous["workflow"]["steps"][:2], ["clarify", "specify"])
        self.assertEqual(ambiguous["role"]["name"], "analyst")
        self.register("web", depends=["root"])
        self.write("web/main.ts", "export function area() {}")
        multi = self.cli("task", "area", "--file", "file:root:calc.py", "--file", "file:web:main.ts")
        self.assertEqual(multi["risk"]["level"], "MODERATE")
        self.assertIn("coordinate-contracts", multi["workflow"]["steps"])
        self.assertIn("verify-integration", multi["workflow"]["steps"])
        self.assertFalse((self.root / ".atipspec/deliveries").exists())

    def test_risk_floor_rule_order_and_scope(self):
        self.entity("guard", "policy", rules=[{"level": "LOW"}, {"action": "export", "level": "FORBIDDEN"}])
        # HIGH work is prepared; a person decides before it is integrated.
        self.assertIn(
            "decision-before-integration",
            self.cli("task", "edit", "--file", "file:root:login.py")["workflow"]["steps"],
        )
        self.assertEqual(
            self.cli("task", "edit", "--action", "integrate", code=2)["workflow"]["reason"],
            "authorization-required",
        )
        blocked = self.cli("task", "export", "--action", "export", code=2)
        self.assertEqual(blocked["risk"]["level"], "FORBIDDEN")
        self.assertFalse(blocked["workflow"]["steps"])
        self.assertEqual(
            self.cli("task", "private", "--file", "file:root:.env", code=2)["risk"]["level"], "FORBIDDEN"
        )
        self.assertEqual(self.cli("task", "migrate", "--action", "migrate", code=2)["risk"]["level"], "CRITICAL")
        self.assertEqual(
            self.cli("task", "not enough budget", "--budget", "1", code=2)["workflow"]["reason"],
            "insufficient-budget",
        )
        self.assertIn(
            "In a policy rule, level loW is not known here",
            self.cli(
                "remember",
                code=1,
                stdin=json.dumps(
                    {
                        "kind": "policy",
                        "state": "current",
                        "id": "invalid",
                        "text": "unsafe",
                        "scope": "workspace",
                        "rules": [{"level": "loW"}],
                    }
                ),
            ),
        )

    def test_high_and_critical_assessments_wait_for_a_person(self):
        self.write("table.sql", "select 1")
        assessed = self.command("task", goal="schema change", action="migrate", files=["file:root:table.sql"])
        self.assertEqual(assessed["risk"]["level"], "CRITICAL")
        self.assertEqual(assessed["workflow"]["reason"], "authorization-required")
        self.assertIn("request-authorization", assessed["workflow"]["steps"])
        self.assertFalse(assessed["authorization_verified"])

    def test_evidence_handoff_integrity_and_recovery(self):
        self.entity("decision", "decision", "Keep user names")
        self.write("users.py", "def users(): pass")
        report = ".atipspec/tmp/junit.xml"
        self.write(report, '<testsuite><testcase name="names"/></testsuite>')
        proof = self.cli("verify", "--report", report)
        state = {
            "scope": ["names"],
            "completed": ["implementation"],
            "pending": ["review"],
            "criteria": ["names persist"],
            "discarded": ["reset"],
            "risks": ["old clients"],
            "evidence": [proof["id"]],
            "decisions": ["mem:decision"],
        }
        checkpoint = self.cli("handoff", "user names", "--file", "file:root:users.py", stdin=json.dumps(state))
        self.cli("index", "--rebuild")
        loaded = self.cli("resume", checkpoint["id"])
        self.assertEqual(loaded["pending"], ["review"])
        self.assertIn("file:root:users.py", loaded["references"])
        self.assertEqual(self.cli("evidence", proof["id"])["result"], "passed")
        self.write(report, '<testsuite><testcase name="names"><failure/></testcase></testsuite>')
        self.assertIn("Altered JUnit", self.cli("resume", checkpoint["id"], code=1))
        self.assertEqual(self.cli("verify", "--report", report, code=1)["result"], "failed")
        self.write("users.py", "broken(")
        self.assertIn("Stale handoff", self.cli("resume", checkpoint["id"], code=1))
        self.assertIn("Stale evidence", self.cli("evidence", proof["id"], code=1))
        self.assertIn("parse error", str(self.cli("verify", code=1)["failures"]))
        self.write(checkpoint["path"], "{}")
        self.assertIn("Altered", self.cli("resume", checkpoint["id"], code=1))

    def test_guided_contract_checks(self):
        self.write(
            ".atipspec/contract.md",
            "# Rules\n~~~text\n~~~\n" + chr(96) * 3 + 'rules\nforbid-path "src/**"\n' + chr(96) * 3 + "\n",
        )
        self.write("src/forbidden.py")
        self.assertIn("forbidden path", str(self.command("verify")["failures"]))


def strings(value):
    """Every string inside a nested configuration value."""
    if isinstance(value, dict):
        return [s for item in value.values() for s in strings(item)]
    if isinstance(value, (list, tuple)):
        return [s for item in value for s in strings(item)]
    return [value] if isinstance(value, str) else []


class InterfaceTests(Fixture):
    def test_adapter_config_and_client_boundaries(self):
        for name in ("claude", "codex"):
            client = self.cli("provider", name)
            # Compare parsed values, not text (TOML escapes Windows backslashes). The configuration a
            # team may commit names no path of this machine.
            config = client["config"]
            config = tomllib.loads(config) if isinstance(config, str) else config
            self.assertNotIn(str(self.root), " ".join(strings(config)))
            self.assertIn("mcp", strings(config))
            self.assertTrue(client["capabilities"]["mcp"])
            self.assertFalse(client["capabilities"]["approvals"])
            self.assertEqual(len(client["capabilities"]), 10)
            self.assertEqual(self.cli("task", "x", "--client", name)["provider"], client)

    def test_mcp_session_tools_validation_and_no_shell(self):
        self.entity()
        out = io.StringIO()
        source = io.StringIO()
        methods = [
            ("initialize", {}),
            ("notifications/initialized", {}),
            ("tools/list", {}),
            ("tools/call", {"name": "search", "arguments": {"query": "users"}}),
            ("tools/call", {"name": "task", "arguments": {"goal": "edit", "approval": "direct"}}),
            ("tools/call", {"name": "remember"}),
            ("tools/call", {"name": "context", "arguments": {"goal": "users", "budget": True}}),
        ]
        for idx, (method, params) in enumerate(methods):
            msg = {"jsonrpc": "2.0", "method": method, "params": params}
            if idx != 1:
                msg["id"] = idx
            print(json.dumps(msg), file=source)
        source.seek(0)
        mcp.serve(self.root, source, out)
        responses = [json.loads(line)["result"] for line in out.getvalue().splitlines()]
        self.assertEqual(len(responses), 6)
        self.assertEqual(
            {tool["name"] for tool in responses[1]["tools"]},
            {
                "status",
                "search",
                "graph",
                "context",
                "task",
                "begin",
                "finish",
                "resume",
                "evidence",
                "tasks",
                "show",
                "agents",
                "review",
                "checkpoint",
            },
        )
        self.assertIn("mem:users", responses[2]["content"][0]["text"])
        self.assertTrue(all(item["isError"] for item in responses[3:]))

    def test_dashboard_response_and_origin_restriction(self):
        self.entity()
        self.command("index")
        self.assertEqual(dashboard.query(self.root, "/search", {"q": ["users"]})[0]["id"], "mem:users")
        self.assertTrue(dashboard.query(self.root, "/events", {})["snapshot"])

        async def response(path, host):
            reader = asyncio.StreamReader()
            reader.feed_data(f"GET {path} HTTP/1.1\r\nHost: {host}\r\n\r\n".encode())
            stream = io.BytesIO()

            class Writer:
                write = stream.write

                def get_extra_info(self, name):
                    return ("127.0.0.1", 8765)

                async def drain(self):
                    reader.feed_eof()

                def close(self):
                    pass

            with patch("atipspec.harness.dashboard.asyncio.sleep", new=fast_sleep):
                await dashboard.handle(self.root, reader, Writer())
            return stream.getvalue()

        async def fast_sleep(*args):
            pass

        self.assertIn(b"400 Bad Request", asyncio.run(response("/", "other.example")))
        for route, expected in (
            ("/", b"AtipSpec"),
            ("/events", b"data: "),
            ("/graph", b"edges"),
            ("/app.js", b"EventSource"),
            ("/style.css", b"grid"),
        ):
            self.assertIn(expected, asyncio.run(response(route, "127.0.0.1:8765")))


class ExecutionTests(Fixture):
    def test_edit_by_client_and_evidence_from_another_process(self):
        self.write("area.py", "area = 1")
        start = mcp.call(self.root, "begin", {"goal": "area", "files": ["file:root:area.py"], "client": "codex"})
        self.write("area.py", "area = 2")
        outside = self.write("outside.py")
        result = self.cli("finish", start["execution"], code=1)
        self.assertIn("outside the declared scope", str(result["failures"]))
        self.assertTrue(outside.exists())
        self.assertEqual(self.command("show", key=start["task_id"])["status"], "failed")
        outside.unlink()  # the person reverts the stray file; a failed verification can be retried
        result = self.cli("finish", start["execution"])
        self.assertEqual(result["execution"]["changed"], ["file:root:area.py"])
        self.assertEqual(result["result"], "passed")
        self.assertEqual(self.command("show", key=start["task_id"])["status"], "completed")
        # A completed task is closed: a later verification cannot reopen or overwrite it.
        self.assertIn("already completed", self.cli("finish", start["execution"], code=1))

    def test_additional_checks_and_refusal_without_checkpoint(self):
        denied = self.cli("begin", "private", "--file", "file:root:.env", code=2)
        self.assertNotIn("execution", denied)
        start = self.cli("begin", "area", "--file", "file:root:area.py", "--factor", "complex")
        self.write("area.py", "area = 2")
        result = self.cli("finish", start["execution"], code=1)
        self.assertIn("Additional checks", str(result["failures"]))
        self.write(".atipspec/tmp/area.xml", '<testsuite><testcase name="area"/></testsuite>')
        proof = mcp.call(self.root, "finish", {"key": start["execution"], "reports": [".atipspec/tmp/area.xml"]})
        self.assertEqual(proof["result"], "passed")
        with self.assertRaises(AtipSpecError):
            mcp.call(self.root, "finish", {"key": start["execution"], "reports": ["secret.xml"]})


class TraceabilityTests(Fixture):
    def test_requirement_to_test_and_local_evidence(self):
        self.write("checkout.py", "def total(): return 42\n")
        self.write("test_checkout.py", "from checkout import total\ndef test_total(): assert total()==42\n")
        self.entity("req", links=[{"type": "decided-by", "to": "mem:dec"}])
        self.entity("dec", "decision", links=[{"type": "specifies", "to": "mem:contract"}])
        self.entity(
            "contract",
            "contract",
            provider="root",
            exports={"total": "int"},
            requires={},
            links=[{"type": "implementation", "to": "file:root:checkout.py#total"}],
        )
        self.write(".atipspec/tmp/tests.xml", '<testsuite><testcase name="test_total"/></testsuite>')
        proof = self.command("verify", reports=[".atipspec/tmp/tests.xml"])
        self.assertEqual(proof["result"], "passed")
        graph = self.command("graph", start="mem:req", depth=5)
        types = {e["type"] for e in graph["edges"]}
        self.assertTrue({"decided-by", "specifies", "implementation", "tested-by", "recorded-in"} <= types)
        self.assertIn("evidence:" + proof["id"], {n["id"] for n in graph["nodes"]})
        self.write("checkout.py", "def total(): return 77")
        self.assertFalse(self.command("graph", start="evidence:" + proof["id"])["nodes"])

    def test_repository_scopes_and_missing_constraints(self):
        self.register("web")
        self.write("web/page.ts", "export const total = 100")
        self.entity("restricted", "policy", scope="repo:web", rules=[{"level": "FORBIDDEN", "action": "edit"}])
        self.assertEqual(self.cli("task", "test", "--file", "file:root:main.py")["risk"]["level"], "LOW")
        self.assertEqual(
            self.cli("task", "test", "--file", "file:web:page.ts", code=2)["risk"]["level"], "FORBIDDEN"
        )
        self.assertIn("TypeScript", self.command("status")["repositories"]["web"]["technologies"])

    def test_no_loading_all_documents_when_querying_unchanged_index(self):
        self.entity("users")
        self.command("index")
        with patch("atipspec.harness.index.diagnostics", side_effect=AssertionError):
            self.assertTrue(self.command("search", query="users"))

    def test_missing_knowledge_never_allows_mutating_work(self):
        self.register("knowledge", knowledge=True)
        self.assertFalse(
            self.cli("begin", "work", "--file", "file:root:x.py", code=2)["context"]["mandatory_complete"]
        )


class RecoveryTests(Fixture):
    def test_explicit_recovery_preserves_damaged_bytes(self):
        self.entity()
        damaged = b"unreadable index " * 90
        db = self.root / ".atipspec/index.db"
        db.write_bytes(damaged)
        self.assertIn("Damaged index", self.cli("status", code=1))
        self.assertEqual(db.read_bytes(), damaged)
        result = self.cli("index", "--rebuild")
        self.assertEqual((self.root / result["preserved"] / "index.db").read_bytes(), damaged)
        self.assertEqual(self.cli("search", "users")[0]["id"], "mem:users")

    def test_removed_symbol_and_memory_invalidate_reverse_dependencies(self):
        self.write("service.py", "def lookup(): pass\n")
        decision = self.entity(
            "design", "decision", links=[{"type": "implements", "to": "file:root:service.py#lookup"}]
        )
        requirement = self.entity("users", links=[{"type": "depends", "to": "mem:design"}])
        self.command("index")
        self.write("service.py", "def archive(): pass\n")
        changed = self.command("index")
        self.assertEqual(set(changed["invalidated"]), {"file:root:" + decision, "file:root:" + requirement})
        self.assertIn("unresolved current reference", str(changed["issues"]))
