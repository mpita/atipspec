"""Policy, context, incremental knowledge and receipt regressions on synthetic local files."""

from __future__ import annotations

import json
from unittest.mock import Mock, patch

from atipspec.harness.records import verify
from atipspec.harness.store import connect
from atipspec.trust import digest
from tests.test_workspace import Fixture


class RetrievalFixture(Fixture):
    def result(self, operation: str, **options) -> dict:
        data = self.command(operation, **options)
        assert isinstance(data, dict)
        return data

    def events(self) -> list[dict]:
        data = self.command("events")
        assert isinstance(data, list)
        return data


class RetrievalTests(RetrievalFixture):
    def test_selective_scope_bidirectional_and_history(self):
        self.register("api")
        self.register("web")
        self.write("api/users.py", "def lookup(): pass\n")
        self.write("api/other.py")
        self.write("web/index.ts")
        self.entity("auth", "constraint", "Protect identities", scope="repo:api")
        self.entity("styles", "constraint", "Use monochrome", scope="repo:web")
        self.entity("previous", "decision", "Use legacy auth", state="superseded")
        self.entity(
            "identity",
            "decision",
            "Use Keycloak",
            links=[
                {"type": "supersedes", "to": "mem:previous"},
                {"type": "implements", "to": "file:api:users.py#lookup"},
            ],
        )
        packet = self.result("context", goal="lookup", refs=["file:api:users.py"], depth=2)
        self.assertIn("mem:auth", packet["sections"]["mandatory"])
        self.assertIn("mem:identity", packet["sections"]["expandable"])
        self.assertNotIn("other.py", packet["text"])
        self.assertNotIn("Use monochrome", packet["text"])
        self.assertNotIn("Use legacy auth", packet["text"])
        self.assertFalse(packet["conflicts"])
        self.assertFalse(self.result("graph", start="mem:previous")["nodes"])
        history = self.result("context", goal="lookup", refs=["mem:identity"], history=True)
        self.assertIn("mem:previous", history["sections"]["historical"])
        self.assertIn("Use legacy auth", history["text"])
        self.assertIn("superseded", history["text"])

    def test_budget_is_fail_closed_and_never_appears_complete(self):
        self.entity("guard", "policy", "Cannot export", scope="organization", rules=[{"level": "HIGH"}])
        self.entity("second", "constraint", "Review every external action")
        packet = self.result("context", goal="goal", budget=10)
        self.assertFalse(packet["mandatory_complete"])
        self.assertEqual(packet["text"], "")
        self.assertGreater(packet["required_tokens"], packet["budget"])
        self.assertEqual(packet["recommendation"], "CHECKPOINT")
        exact = self.result("context", goal="goal", budget=packet["required_tokens"])
        self.assertTrue(exact["mandatory_complete"])
        self.assertIn("Review every external action", exact["text"])
        self.assertIn("Cannot export", exact["text"])
        events = self.events()
        self.assertIn("budget.exceeded", [e["topic"] for e in events])
        self.assertNotIn("Cannot export", json.dumps(events))

    def test_recommendations_and_no_unrequested_delegation(self):
        self.entity("roles", text="Grant archive")
        for expected, params in [
            ("CONTINUE", {}),
            ("FRESH_CONTEXT", {"goal_changed": True}),
            ("CHECKPOINT", {"budget": 1}),
            ("ISOLATE_RESEARCH", {"independent": True}),
            ("DELEGATE", {"independent": True, "can_delegate": True}),
        ]:
            with self.subTest(expected):
                packet = self.result("context", goal="archive", **params)
                self.assertEqual(packet["recommendation"], expected)
        self.entity("auth", "decision", "Keycloak", claim="issuer")
        self.entity("current", "architecture", "Legacy SSO", claim="issuer")
        packet = self.result("context", goal="issuer")
        self.assertEqual(packet["recommendation"], "ISOLATE_RESEARCH")
        self.assertTrue(packet["conflicts"])

    def test_inverse_cache_invalidation_and_unrelated_lookups_stay_hot(self):
        self.entity("anchor", text="Camellia")
        self.entity("other", text="Lily")
        self.result("context", goal="camellia")
        self.entity("other", text="Rose")
        packet = self.result("context", goal="camellia")
        self.assertTrue(packet["cache_hit"])
        self.entity("other", text="Garden", links=[{"type": "includes", "to": "mem:anchor"}])
        packet = self.result("context", goal="camellia")
        self.assertFalse(packet["cache_hit"])
        self.assertIn("Garden", packet["text"])
        self.entity("other", text="Rose")
        self.assertNotIn("Garden", self.result("context", goal="camellia")["text"])
        events = self.events()
        self.assertTrue(
            {"file.changed", "context.invalidated", "context.retrieved"} <= {e["topic"] for e in events}
        )

    def test_symbol_pin_and_removed_or_substituted_decisions(self):
        source = self.write("users.py", "def names(): return []")
        self.entity(
            "dec",
            "decision",
            "Return empty list",
            links=[
                {"type": "implementation", "to": "file:root:users.py#names", "sha256": digest(source.read_bytes())}
            ],
        )
        self.entity("spec", "specification", "User names", links=[{"type": "decided-by", "to": "mem:dec"}])
        self.assertFalse(self.result("index")["issues"])
        self.write("users.py", "def names(): return ['x']")
        self.assertIn("pinned content changed", str(self.result("index")["issues"]))
        self.entity("dec", "decision", "No longer in use", state="superseded")
        self.assertIn("superseded", str(self.result("index")["issues"]))
        self.assertNotIn("No longer in use", self.result("context", goal="User names")["text"])
        (self.ws.memory / "dec.json").rename(self.root / ".retired.json")
        self.assertIn("missing", str(self.result("index")["issues"]))

    def test_external_branch_and_revision_change_preserve_untouched_sources(self):
        head = self.write(".git/HEAD", "ref: refs/heads/a\n")
        self.write("app.py", "def app(): pass\n")
        revision = Mock(stdout=b"abcdef\n", returncode=0)
        files = Mock(stdout=b"H app.py\0", returncode=0)
        with (
            patch("atipspec.harness.index.git", side_effect=[revision, files] * 4),
            patch("shutil.which", return_value="git"),
        ):
            first = self.result("index")
            head.write_bytes(b"ref: refs/heads/b\n")
            with patch("atipspec.harness.index.fingerprint", side_effect=AssertionError):
                second = self.result("index")
                revision.stdout = b"abc123\n"
                third = self.result("index")
        self.assertEqual(second["coverage"]["root"]["branch"], "b")
        self.assertEqual(len({result["snapshot"] for result in (first, second, third)}), 3)
        self.assertFalse(third["modified"])


class RiskTests(RetrievalFixture):
    def test_minimal_adaptive_flow(self):
        self.write("math.py", "def area(): pass")

        def plan(**options):
            return self.result("task", goal="area", files=["file:root:math.py"], **options)["workflow"]

        self.assertEqual(plan()["mode"], "DIRECT")
        self.assertEqual(plan()["steps"], ["implement", "verify"])
        standard = plan(factors=["functional"])
        self.assertEqual(standard["mode"], "STANDARD")
        self.assertEqual(standard["steps"][-1], "propose-memory-update")
        complex_plan = plan(factors=["architecture"])
        self.assertEqual(complex_plan["mode"], "COMPLEX")
        self.assertIn("minimal-plan", complex_plan["steps"])
        critical = plan(action="deploy")
        self.assertEqual(critical["mode"], "CRITICAL")
        self.assertEqual(critical["status"], "blocked")
        self.assertLess(critical["steps"].index("request-authorization"), critical["steps"].index("deploy"))

    def test_strictest_rule_per_scope_and_symbol_impact(self):
        self.register("api")
        self.register("web")
        self.write("api/item.py", "def item(): pass")
        self.write("web/index.ts")
        self.entity("guard", "policy", scope="organization", rules=[{"action": "edit", "level": "HIGH"}])
        self.entity("default", "policy", rules=[{"level": "LOW"}])
        self.entity("site", "policy", scope="repo:web", rules=[{"path": "item.py", "level": "FORBIDDEN"}])
        self.entity(
            "endpoint",
            "contract",
            provider="api",
            exports={},
            requires={},
            links=[{"type": "implements", "to": "file:api:item.py#item"}],
        )
        result = self.result("task", goal="item", files=["file:api:item.py", "file:web:index.ts"])
        self.assertEqual(result["risk"]["level"], "HIGH")
        self.assertEqual(result["risk"]["contracts"], ["mem:endpoint"])
        self.assertIn("organization", [layer["scope"] for layer in result["risk"]["layers"]])
        self.assertEqual(set(result["risk"]["controls"].values()), {"ADVISORY", "EXTERNAL", "ENFORCED"})
        self.entity("site", "policy", scope="repo:web", rules=[{"path": "index.ts", "level": "FORBIDDEN"}])
        self.assertEqual(
            self.result("task", goal="site", files=["file:web:index.ts"])["risk"]["level"], "FORBIDDEN"
        )

    def test_contract_observation_events(self):
        self.entity(
            "endpoint",
            "contract",
            provider="root",
            exports={"roles": "string[]"},
            requires={},
            source="schema.json",
        )
        self.write("schema.json", '{"roles":"string[]"}')
        self.result("index")
        self.write("schema.json", '{"roles":"string"}')
        self.assertTrue(self.result("index")["issues"])
        changes = [e for e in self.events() if e["topic"] == "contract.changed"]
        self.assertEqual(changes[0]["metrics"]["contracts"], ["mem:endpoint"])


class VerificationTests(RetrievalFixture):
    def test_failed_or_skipped_required_checks_never_complete(self):
        self.result("index")
        with connect(self.ws) as db:
            execution = {
                "quality": [{"name": "tests", "required": True, "status": "SKIPPED", "detail": "Not run"}]
            }
            record = verify(db, self.ws, execution=execution)
            self.assertEqual(record["result"], "failed")
            stored = dict(record["quality"][0])
            self.assertEqual(stored.pop("basis"), "deterministic")  # every check states what it rests on
            self.assertEqual(stored, execution["quality"][0])
        self.write(".atipspec/tmp/skipped.xml", '<testsuite><testcase name="x"><skipped/></testcase></testsuite>')
        result = self.result("verify", reports=[".atipspec/tmp/skipped.xml"])
        self.assertEqual(result["result"], "failed")
        self.assertIn("SKIPPED", [c["status"] for c in result["quality"]])

    def test_changed_junit_invalidates_projection_without_mutating_sources(self):
        path = ".atipspec/tmp/report.xml"
        self.write(path, '<testsuite><testcase name="a"/></testsuite>')
        proof = self.result("verify", reports=[path])
        key = "evidence:" + proof["id"]
        self.assertTrue(self.result("graph", start=key)["nodes"])
        self.write(path, '<testsuite><testcase name="b"/></testsuite>')
        self.assertFalse(self.result("graph", start=key)["nodes"])
        self.assertEqual(self.result("status")["snapshot"], proof["snapshot"])
        topics = {e["topic"] for e in self.events()}
        self.assertTrue(
            {"verification.started", "verification.completed", "evidence.recorded", "evidence.invalidated"}
            <= topics
        )
