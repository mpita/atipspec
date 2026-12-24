import json

from atipspec.check import check_delivery
from atipspec.delivery import load_evidence
from atipspec.deliver import deliver
from atipspec.errors import AtipSpecError
from atipspec.project import Project
from atipspec.reporting import report_data, render_report
from tests.helpers import ProjectCase


class AssuranceTests(ProjectCase):
    """Evidence and the acceptance dossier of a verified and reviewed delivery
    whose result the human has not accepted yet."""

    def prepare(self):
        self.write_contract('require-command "true"')
        self.commit("accepted architecture")
        self.new_delivery()
        self.write_spec()
        self.write_plan()
        self.commit("implementation [password-reset:T1,T2]")
        self.project = Project.find(self.root)
        code, out, err = self.run_cli("verify", "password-reset")
        self.assertEqual(code, 0, out + err)
        self.write_review(self.project.fingerprint())

    def test_local_is_checked_and_cannot_deliver(self):
        self.prepare()
        report = check_delivery(self.project, "password-reset")
        self.assertEqual(report.status, "checked")
        with self.assertRaises(AtipSpecError):
            deliver(self.project, "password-reset")

    def test_fabricated_evidence_and_tampering_fail(self):
        self.prepare()
        evidence, _ = load_evidence(self.delivery() / "evidence")
        path = evidence["T1"].path
        original = path.read_text()
        for change in ({"commands": []}, {"result": "pass", "commands": [{"command": "false", "exit_code": 1}]},
                       {"delivery": "different"}, {"tree_after": "other"}):
            data = json.loads(original)
            data.update(change)
            path.write_text(json.dumps(data))
            report = check_delivery(self.project, "password-reset")
            self.assertFalse(report.ok, report.render())

    def test_report_escapes_html(self):
        self.prepare()
        data = report_data(self.project, "password-reset")
        data["title"] = "<script>alert(1)</script>"
        rendered = render_report(data, "html")
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)

    def test_output_log_tampering_blocks_acceptance(self):
        self.prepare()
        records, _ = load_evidence(self.delivery() / "evidence")
        record = records["T1"]
        log = record.path.parent / record.commands[0]["output_path"]
        log.write_text("fabricated output")
        report = check_delivery(self.project, "password-reset")
        self.assertTrue(any("output log" in e for e in report.errors))
        self.assertFalse(report.ok, report.render())

    def test_unknown_test_mapping_fails(self):
        self.prepare()
        plan = self.delivery() / "plan.md"
        plan.write_text(plan.read_text().replace("Tests: AC-003", "Tests: AC-999"))
        report = check_delivery(self.project, "password-reset")
        self.assertTrue(any("AC-999" in e for e in report.errors), report.render())

    def test_export_does_not_invalidate_candidate(self):
        self.prepare()
        code, out, err = self.run_cli("report", "password-reset", "--format", "html", "--out", ".atipspec/tmp/report.html")
        self.assertEqual(code, 0, err)
        self.assertTrue(check_delivery(self.project, "password-reset").ok)
        code, _, err = self.run_cli("report", "password-reset", "--out", "source-changing-report.md")
        self.assertEqual(code, 1)
        self.assertIn("do not invalidate", err)
