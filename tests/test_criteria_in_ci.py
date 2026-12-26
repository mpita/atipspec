"""What a pipeline can prove with the repository and its own reports: each criterion, the same answer every time, by exit code or JSON."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.cli import main
from atipspec.harness import criteria, index
from atipspec.harness.store import connect
from atipspec.harness.workspace import Workspace

HEAD = "---\ncapability: {name}\n{more}---\n\n# {name}\n\n## Requirements\n\n### REQ-001: One\n\n"
LONG_AGO = 1_600_000_000


def page(*its, name="fees", more=""):
    """A specification with these criteria: (id, test or None, or "manual")."""
    lines = []
    for key, test in its:
        lines.append(f"- {key}{' [manual]' * (test == 'manual')}: when it is asked, the system shall answer {key}")
        lines += [f"  - Test: {test}"] * bool(test and test != "manual") + ["  - Code: fees.py"]
    return HEAD.format(name=name, more=more) + "\n".join(lines) + "\n"


def case(name="test_fee", where="tests.test_fees", body="", **more):
    return f'<testcase classname="{where}" name="{name}"{"".join(f" {k}=" + chr(34) + v + chr(34) for k, v in more.items())}>{body}</testcase>'


FAILED, SKIPPED = "<failure/>", "<skipped/>"


class Pipeline(unittest.TestCase):
    TESTS = "def test_fee():\n    pass\n\n\ndef test_zero():\n    pass\n"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        Workspace.initialize(self.root)
        self.commit({"fees.py": "x = 1\n", "tests/test_fees.py": self.TESTS})

    def git(self, *args, at=None, when=LONG_AGO):
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_COMMITTER_DATE": f"{when} +0000", "GIT_AUTHOR_DATE": f"{when} +0000"}
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=at or self.root, env=env, check=True, capture_output=True)

    def write(self, files, at=None):
        for name, text in files.items():
            path = (at or self.root) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def commit(self, files, at=None, when=LONG_AGO):
        self.write(files, at)
        if not ((at or self.root) / ".git").exists():
            self.git("init", "-q", at=at)
        self.git("add", "-A", at=at)
        self.git("commit", "-qm", "x", "--allow-empty", at=at, when=when)

    def spec(self, *its, file="fees", **more):
        self.commit({f".atipspec/specs/{file}.md": page(*its, name=file, **more)})

    def report(self, *cases, name=".atipspec/tmp/junit.xml", suite="", stamp=True):
        ran = f' timestamp="{time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())}+00:00"' if stamp is True else f' timestamp="{stamp}"' if stamp else ""
        self.write({name: f"<testsuite{ran}{suite}>{''.join(cases)}</testsuite>"})
        return name

    def cli(self, *argv, at=None):
        out = io.StringIO()
        with patch.object(Path, "cwd", return_value=at or self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(["verify", *argv])
        return code, out.getvalue()

    def verify(self, *reports, at=None):
        """(exit code, {criterion: state}, the evaluation)."""
        code, text = self.cli(*(word for report in reports for word in ("--report", report)), "--json", at=at)
        found = json.loads(text)["criteria"]
        return code, {one["id"]: one["state"] for its in found["specifications"] for one in its["criteria"]}, found


class EachCriterion(Pipeline):
    def test_all_proven_and_what_only_a_person_checks_is_listed_and_never_passed(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"), ("AC-002", "manual"))
        code, states, found = self.verify(self.report(case()))
        self.assertEqual((code, states), (0, {"AC-001": "PASSED", "AC-002": "MANUAL"}))
        self.assertEqual((found["summary"]["PASSED"], found["summary"]["MANUAL"]), (1, 1))
        code, text = self.cli("--report", ".atipspec/tmp/junit.xml")
        self.assertRegex(text, r"^passed  1 of 1 criteria proven by 1 reports, in 1 specifications\nFor a person to check \(1\)\n  - \S+ AC-002: ")

    def test_each_state_and_its_exit_code(self):
        two = ("AC-002", "tests/test_fees.py::test_zero")
        for name, its, cases, state, code in (
            ("failed", two, [case("test_zero", body=FAILED)], "FAILED", 1),
            ("an error", two, [case("test_zero", body="<error/>")], "FAILED", 1),
            ("skipped", two, [case("test_zero", body=SKIPPED)], "SKIPPED", 2),
            ("not in the report", two, [], "NOT_RUN", 2),
            ("not in the code", ("AC-002", "tests/test_fees.py::test_gone"), [case("test_gone")], "GONE", 2),
            ("no file", ("AC-002", "tests/test_other.py::test_zero"), [case("test_zero", "tests.test_other")], "GONE", 2),
            ("names no test", ("AC-002", None), [], "NO_TEST", 2),
            ("a repository that is not here", ("AC-002", "web:tests/test_a.py::test_zero"), [case("test_zero", "tests.test_a")], "ABSENT", 2),
        ):
            with self.subTest(name):
                self.spec(("AC-001", "tests/test_fees.py::test_fee"), its)
                self.assertEqual(self.verify(self.report(case(), *cases))[:2], (code, {"AC-001": "PASSED", "AC-002": state}))

    def test_a_criterion_with_several_tests_is_as_good_as_the_worst(self):
        self.commit({".atipspec/specs/fees.md": page(("AC-001", "tests/test_fees.py::test_fee")).replace(
            "  - Code", "  - Test: tests/test_fees.py::test_zero\n  - Code")})
        self.assertEqual(self.verify(self.report(case()))[1], {"AC-001": "NOT_RUN"})
        self.assertEqual(self.verify(self.report(case(), case("test_zero", body=FAILED)))[1], {"AC-001": "FAILED"})
        self.assertEqual(self.verify(self.report(case(), case("test_zero")))[1], {"AC-001": "PASSED"})

    def test_the_parameters_of_a_test_count_all(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        for cases, state in (([case("test_fee[1]"), case("test_fee[2]")], "PASSED"), ([case("test_fee[1]"), case("test_fee[2]", body=FAILED)], "FAILED"),
                             ([case("test_fee[1]"), case("test_fee[2]", body=SKIPPED)], "SKIPPED")):
            self.assertEqual(self.verify(self.report(*cases))[1], {"AC-001": state})

    def test_other_tests_that_fail_fail_it_and_others_that_are_skipped_do_not(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        self.assertEqual(self.verify(self.report(case(), case("test_zero", body=SKIPPED)))[0], 0)
        code, states, _ = self.verify(self.report(case(), case("test_zero", body=FAILED)))
        self.assertEqual((code, states), (1, {"AC-001": "PASSED"}))
        self.assertIn("Failed (1)", self.cli("--report", ".atipspec/tmp/junit.xml")[1])

    def test_without_a_report_nothing_is_proven(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        self.assertEqual(self.verify()[:2], (2, {"AC-001": "NOT_RUN"}))


class WhichTestItIs(Pipeline):
    def test_the_same_name_in_two_packages(self):
        self.commit({f"{p}/tests/test_fees.py": self.TESTS for p in ("one", "two")})
        self.spec(("AC-001", "one/tests/test_fees.py::test_fee"))
        self.git("rm", "-q", "tests/test_fees.py")
        self.git("commit", "-qm", "x")
        code, states, found = self.verify(self.report(case()))  # it can be of any of the two
        self.assertEqual((code, states), (2, {"AC-001": "AMBIGUOUS"}))
        self.assertEqual(len(found["specifications"][0]["criteria"][0]["tests"][0]["results"]), 1)
        self.assertEqual(self.verify(self.report(case(where="one.tests.test_fees")))[1], {"AC-001": "PASSED"})
        self.assertEqual(self.verify(self.report(case(where="two.tests.test_fees")))[1], {"AC-001": "NOT_RUN"})
        self.assertEqual(self.verify(self.report(case(), name="one/junit.xml"))[1], {"AC-001": "PASSED"})
        self.assertEqual(self.verify(self.report(case(), name="two/junit.xml"))[1], {"AC-001": "NOT_RUN"})

    def test_a_name_without_a_file_in_another_language(self):
        same = "test('adds', () => { expect(1).toBe(1) })\n"
        self.commit({"web/a.test.js": same, "web/b.test.js": "test('other', () => {})\n"})
        self.spec(("AC-001", "web/a.test.js::adds"))
        self.assertEqual(self.verify(self.report(case("adds", "sum adds")))[1], {"AC-001": "PASSED"})
        self.commit({"web/b.test.js": same})
        self.assertEqual(self.verify(self.report(case("adds", "sum adds")))[1], {"AC-001": "AMBIGUOUS"})
        self.assertEqual(self.verify(self.report(case("adds", "sum adds", file="web/a.test.js")))[1], {"AC-001": "PASSED"})

    def test_the_same_result_twice_and_two_reports_that_do_not_agree(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        good, bad = self.report(case(), name="ci/a.xml"), self.report(case(body=FAILED), name="ci/b.xml")
        self.assertEqual(self.verify(good, good)[:2], (0, {"AC-001": "PASSED"}))
        for order in ((good, bad), (bad, good)):
            self.assertEqual(self.verify(*order)[:2], (1, {"AC-001": "FAILED"}))
        self.assertEqual(self.verify("ci")[1], {"AC-001": "FAILED"})  # a folder is every report in it


    JS = "describe('sum', () => {\n  test('adds', () => {})\n})\ndescribe('sub', () => {\n  test('adds', () => {})\n  test('never adds', () => {})\n  test('adds (negative)', () => {})\n})\n"
    JAVA = "class FeesTest {\n  class Weekend { @Test void charges() {} }\n  class Weekday { @Test void charges() {} }\n}\n"

    def proves(self, files, test, *cases, name=".atipspec/tmp/junit.xml"):
        """The state of a criterion with this test, when these results are all that there is."""
        self.setUp()
        self.commit(files)
        self.spec(("AC-001", test))
        code, states, _ = self.verify(self.report(*cases, name=name))
        self.assertEqual(code == 0, states["AC-001"] == "PASSED")
        return states["AC-001"]

    def test_another_test_that_passed_never_proves_it(self):
        """Each one of these said PASSED, with a test that did not run."""
        two = {f"{p}/FeesTests.cs": "class FeesTests { [Fact] public void Charges() {} }\n" for p in ("Billing.Tests", "Shipping.Tests")}
        rust = {f"src/{p}.rs": "mod tests { #[test] fn works() {} }\n" for p in ("a", "b")}
        php = {f"tests/{p}/FeesTest.php": "class FeesTest { public function testFee() {} }\n" for p in ("Unit", "Feature")}
        kotlin = {f"{p}/src/test/kotlin/FeesTest.kt": "class FeesTest { fun charges() {} }\n" for p in ("a", "b")}
        python = {"tests/test_fees.py": self.TESTS + "\n\nclass TestOther:\n    def test_fee(self):\n        pass\n"}
        for name, files, test, one, state in (
            ("a longer title", {"web/a.test.js": self.JS}, "web/a.test.js::adds", case("never adds", "sub never adds"), "NOT_RUN"),
            ("and its file", {"web/a.test.js": self.JS}, "web/a.test.js::adds", case("never adds", "sub", file="web/a.test.js"), "NOT_RUN"),
            ("a title with brackets", {"web/a.test.js": self.JS}, "web/a.test.js::adds", case("adds (negative)", "web/a.test.js"), "NOT_RUN"),
            ("another group", {"web/a.test.js": self.JS}, "web/a.test.js::sum::adds", case("adds", "sub", file="web/a.test.js"), "AMBIGUOUS"),
            ("one group of two", {"web/a.test.js": self.JS}, "web/a.test.js::adds", case("sub &gt; adds", "web/a.test.js"), "AMBIGUOUS"),
            ("another class inside", {"src/test/java/FeesTest.java": self.JAVA}, "src/test/java/FeesTest.java::Weekend::charges", case("charges", "FeesTest$Weekday"), "AMBIGUOUS"),
            ("another class", python, "tests/test_fees.py::test_fee", case("test_fee", "tests.test_fees.TestOther"), "AMBIGUOUS"),
            ("another project", two, "Billing.Tests/FeesTests.cs::Charges", case("Charges", "Shipping.Tests.FeesTests"), "NOT_RUN"),
            ("another module", rust, "src/a.rs::tests::works", case("b::tests::works", "fees"), "NOT_RUN"),
            ("another suite", php, "tests/Unit/FeesTest.php::testFee", case("testFee", "Tests.Feature.FeesTest"), "NOT_RUN"),
            ("a module that is not said", kotlin, "a/src/test/kotlin/FeesTest.kt::charges", case("charges", "com.acme.FeesTest"), "AMBIGUOUS"),
            ("a package", {f"{p}/x_test.go": "func TestNew(t *testing.T) {}\n" for p in ("a", "other/a")}, "a/x_test.go::TestNew", case("TestNew", "acme.com/m/other/a"), "NOT_RUN"),
            ("a folder with a dot", {"v1.0/tests/test_fees.py": self.TESTS}, "tests/test_fees.py::test_fee", case("test_fee", "v1.0.tests.test_fees"), "NOT_RUN"),
            ("a copy that Git ignores", {".gitignore": "build/\n", "build/tests/test_fees.py": self.TESTS}, "tests/test_fees.py::test_fee", case("test_fee", "build.tests.test_fees"), "NOT_RUN"),
        ):
            with self.subTest(name):
                self.assertEqual(self.proves(files, test, one), state)
        with self.subTest("the report is beside another one"):
            self.assertEqual(self.proves({"api/tests/test_fees.py": self.TESTS}, "tests/test_fees.py::test_fee", case("test_fee", "api.tests.test_fees"), name="tests/junit.xml"), "NOT_RUN")

    def test_the_work_that_wrote_it_is_told_the_same(self):
        """What `finish` takes as proven is not taken back later by the pipeline, but for what a report leaves in doubt."""
        self.commit({"web/a.test.js": self.JS})
        with connect(Workspace.load(self.root)) as db:
            index.refresh(db, ws := Workspace.load(self.root))
            for test, name, said in (("web/a.test.js::adds", "sub never adds", []), ("web/a.test.js::never adds", "sub never adds", ["passed"]),
                                     ("web/a.test.js::adds", "sum adds", ["passed"]), ("api:tests/test_a.py::test_x", "test_x", []),
                                     ("tests/test_x.py::fees::test_x", "tests.test_x.fees.test_x", ["passed"])):  # a file that is not in the index
                where, _, last = name.rpartition(".")
                one = {"id": name, "name": last, "classname": where, "status": "passed"}
                self.assertEqual(criteria.of_a_work(criteria.Files(ws, db), "root", test, [(".atipspec/tmp/junit.xml", [one])]), said, (test, name))

    def test_its_own_result_proves_it_as_each_runner_writes_it(self):
        web, java = {"web/a.test.js": self.JS}, {"src/test/java/com/acme/FeesTest.java": self.JAVA}
        two = {f"{p}/src/test/java/com/acme/FeesTest.java": "class FeesTest { @Test void charges() {} }\n" for p in ("a", "b")}
        packages = {f"{p}/x_test.go": "func TestNew(t *testing.T) {}\n" for p in ("a", "b")}
        for name, files, test, cases, more in (
            ("group and title", web, "web/a.test.js::sum::adds", [case("sum adds", "sum adds")], {}),
            ("file, group and title", web, "web/a.test.js::sum::adds", [case("sum &gt; adds", "web/a.test.js")], {}),
            ("the whole path", web, "web/a.test.js::sum::adds", [case("sum adds", "adds", file="/app/web/a.test.js")], {}),
            ("without its group, when all ran", web, "web/a.test.js::adds", [case("sum adds"), case("sub adds"), case("sub never adds")], {}),
            ("a class inside", java, "src/test/java/com/acme/FeesTest.java::Weekend::charges", [case("charges", "com.acme.FeesTest$Weekend")], {}),
            ("with parameters", java, "src/test/java/com/acme/FeesTest.java::Weekend::charges", [case("charges(int)[1]", "com.acme.FeesTest$Weekend")], {}),
            ("the report of its module", two, "a/src/test/java/com/acme/FeesTest.java::charges", [case("charges", "com.acme.FeesTest")], {"name": "a/target/surefire-reports/TEST-x.xml"}),
            ("one name in two packages", packages, "a/x_test.go::TestNew", [case("TestNew", "acme.com/m/a"), case("TestNew", "acme.com/m/b")], {}),
            ("a file of tests has the name too", {"src/a.rs": "mod tests { fn works() {} }\n", "tests/it.rs": "fn works() {}\n"}, "src/a.rs::tests::works", [case("a::tests::works", "fees")], {}),
            ("a package with the name of a file", {"src/a.rs": "mod tests { fn works() {} }\n", "src/fees.rs": "fn x() {}\n"}, "src/a.rs::tests::works", [case("a::tests::works", "fees")], {}),
            ("a title that begins alike in another file", {"web/a.test.js": "test('adds 5', f)\n", "web/b.test.js": "test('adds 50', f)\n"}, "web/a.test.js::adds 5", [case("adds 5", "sum")], {}),
            ("a specification in Ruby", {"spec/fees_spec.rb": "it 'charges' do\nend\n"}, "spec/fees_spec.rb::charges", [case("Fees charges", "spec.fees_spec", file="./spec/fees_spec.rb")], {}),
        ):
            with self.subTest(name):
                self.assertEqual(self.proves(files, test, *cases, **more), "PASSED")

    def test_the_same_name_in_the_repository_around(self):
        """A report of the main folder with a test of `api` proved the one of the main folder."""
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        self.commit({"tests/test_fees.py": self.TESTS}, at=self.root / "api")
        Workspace.load(self.root).register("api", "api", [], [], False, False)
        self.commit({})
        self.assertEqual(self.verify(self.report(case("test_fee", "api.tests.test_fees")))[:2], (2, {"AC-001": "NOT_RUN"}))
        self.assertEqual(self.verify(self.report(case()))[:2], (0, {"AC-001": "PASSED"}))


class EachReport(Pipeline):
    def setUp(self):
        super().setUp()
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))

    def test_one_that_cannot_count_is_said_in_the_json_and_proves_nothing(self):
        self.write({"ci/cut.xml": "<testsuite><testcase name='test_fee'", "ci/other.xml": "not xml"})
        for name, report, problem in (
            ("not there", "ci/none.xml", "missing"), ("cut", "ci/cut.xml", "invalid"), ("no xml", "ci/other.xml", "invalid"),
            ("empty", self.report(name="ci/empty.xml"), "empty"),
            ("old", self.report(case(), name="ci/old.xml", stamp="2001-01-01T00:00:00+00:00"), "stale"),
        ):
            with self.subTest(name):
                code, states, found = self.verify(report)
                self.assertEqual((code, states, found["reports"][0]["problem"]), (2, {"AC-001": "NOT_RUN"}, problem))
                self.assertNotIn(str(self.root), json.dumps(found))

    def test_a_run_that_was_cut_short_is_not_all_proven(self):
        for suite in (' tests="3"', ' tests="1" errors="1"'):
            code, states, found = self.verify(self.report(case(), suite=suite))
            self.assertEqual((code, states, found["reports"][0]["problem"]), (2, {"AC-001": "PASSED"}, "incomplete"))
        self.assertEqual(self.verify(self.report(case(), suite=' tests="1" failures="0" errors="0"'))[0], 0)

    def test_a_failure_is_one_however_it_is_written(self):
        for name, one, suite, code, state in (
            ("not run, by an attribute", case(status="notrun", result="suppressed"), "", 2, "SKIPPED"),
            ("failed, by an attribute", case(status="Failed"), "", 1, "FAILED"), ("ran, by an attribute", case(status="run", result="completed"), "", 0, "PASSED"),
            ("with a prefix", '<a:testcase xmlns:a="urn:x" classname="tests.test_fees" name="test_fee"><a:failure/></a:testcase>', "", 1, "FAILED"),
            ("outside of any test", case() + "<error/>", "", 2, "PASSED"),
        ):
            with self.subTest(name):
                self.assertEqual(self.verify(self.report(one, suite=suite))[:2], (code, {"AC-001": state}))
        now = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
        for counts in ('failures="1"', 'errors="1"', 'tests="2"'):  # only the outer one says it
            self.write({"ci/a.xml": f'<testsuites {counts}><testsuite timestamp="{now}+00:00" tests="1">{case()}</testsuite></testsuites>'})
            self.assertEqual(self.verify("ci/a.xml")[2]["reports"][0]["problem"], "incomplete", counts)

    def test_the_subtests_of_pytest_are_no_missing_tests(self):
        """It counts each one, and writes only the test: as pytest 9.1 left it."""
        self.write({"ci/a.xml": '<testsuites name="pytest tests"><testsuite name="pytest" errors="0" failures="0" skipped="0" tests="4">' + case() + "</testsuite></testsuites>"})
        self.assertEqual(self.verify("ci/a.xml")[:2], (0, {"AC-001": "PASSED"}))
        self.write({"ci/a.xml": '<testsuites name="pytest tests"><testsuite name="pytest" errors="1" failures="0" skipped="0" tests="4">' + case() + "</testsuite></testsuites>"})
        self.assertEqual(self.verify("ci/a.xml")[0], 2)

    def test_what_is_not_seen_by_git_alone(self):
        def problem(report, at=None):
            return self.verify(report, at=at)[2]["reports"][0]["problem"]

        self.assertEqual(problem(self.report(case(), stamp="2099-01-01T00:00:00+00:00")), "invalid")
        report = self.report(case(), stamp=False)
        old = time.time() - 60
        os.utime(self.root / report, (old, old))
        for folder in (self.root, self.root / "tests"):
            os.utime(folder, (old - 60, old - 60))
        (self.root / "fees.py").unlink()
        self.assertEqual(problem(report), "stale")  # it was removed, without a commit
        self.git("checkout", "--", "fees.py")
        away = tempfile.TemporaryDirectory()  # what Git writes is read-only, and Windows does not let it be deleted
        self.addCleanup(away.cleanup)
        (self.root / ".git").rename(Path(away.name) / "git")
        for path in self.root.rglob("*.py"):
            os.utime(path, (old - 60, old - 60))
        self.assertIsNone(problem(report))
        for git in (False, True):  # without Git, and without a commit
            if git:
                self.git("init", "-q")
            os.utime(self.root / "fees.py", (old + 30, old + 30))
            self.assertEqual(problem(report), "stale")
            os.utime(self.root / "fees.py", (old - 60, old - 60))

    def test_one_that_is_kept_in_git_and_has_no_date(self):
        self.report(case(), name="ci/a.xml", stamp=False)
        self.commit({})
        self.commit({"fees.py": "x = 'broken'\n"}, when=int(time.time()) - 5)
        with tempfile.TemporaryDirectory() as folder:
            clone = Path(folder).resolve() / "clone"
            self.git("clone", "-q", str(self.root), str(clone))
            self.assertEqual(self.verify("ci/a.xml", at=clone)[2]["reports"][0]["problem"], "stale")

    def test_two_reports_in_a_folder_of_tests(self):
        first, second = (self.report(case(name), name=f"tests/reports/{name}.xml") for name in ("test_fee", "test_zero"))
        os.utime(self.root / first, (time.time() - 30,) * 2)
        for path in (self.root / "tests", self.root / "tests/reports"):
            os.utime(path, (time.time() - 60,) * 2)
        self.assertEqual(self.verify(first, second)[:2], (0, {"AC-001": "PASSED"}))

    def test_however_its_path_is_written(self):
        report = self.report(case(), name="ci/a.xml")
        for given in (f"./{report}", str(self.root / report), "ci/", str(self.root / "ci")):
            self.assertEqual(self.verify(given)[0], 0, given)
        for given in ("../a.xml", "/a.xml", ""):
            code, states, found = self.verify(given)
            self.assertEqual((code, states, found["reports"][0]["problem"]), (2, {"AC-001": "NOT_RUN"}, "invalid"), given)

    def test_what_could_not_be_looked_at_is_no_failed_test(self):
        report = self.report(case())
        # As in a container with another user, where no settings of Git trust the folder.
        with patch.dict(os.environ, {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}):
            code, text = self.cli("--report", report, "--json")
        self.assertEqual((code, json.loads(text.split("\n")[0])["result"]), (2, "error"))
        with patch("atipspec.harness.store._open", side_effect=sqlite3.OperationalError("attempt to write a readonly database")):
            code, text = self.cli("--report", report, "--json")
        self.assertEqual((code, json.loads(text.split("\n")[0])["result"]), (2, "error"))
        self.assertNotIn(str(self.root), text)

    def test_what_changed_after_the_tests_ran(self):
        report = self.report(case())
        self.assertEqual(self.verify(report)[0], 0)
        later = int(time.time()) + 60
        self.commit({"fees.py": "x = 2\n"}, when=later)
        self.assertEqual(self.verify(report)[2]["reports"][0]["problem"], "stale")

    def test_a_change_that_is_not_committed_counts_and_what_the_tests_leave_does_not(self):
        report = self.report(case())
        self.write({"coverage.xml": "<x/>"})
        self.assertEqual(self.verify(report)[0], 0)
        self.write({"fees.py": "x = 3\n"})
        os.utime(self.root / "fees.py", (time.time() + 60, time.time() + 60))
        self.assertEqual(self.verify(report)[2]["reports"][0]["problem"], "stale")

    def test_a_report_that_does_not_say_when_it_ran(self):
        self.assertEqual(self.verify(self.report(case(), stamp=False))[0], 0)
        self.assertIsNone(self.verify(self.report(case(), stamp=False))[2]["reports"][0]["ran"])


class EachSpecification(Pipeline):
    def test_retired_unreadable_empty_and_with_code_that_is_gone(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        report = self.report(case())
        self.spec(("AC-009", "tests/test_gone.py::test_x"), file="old", more="status: retired\n")
        code, states, found = self.verify(report)
        self.assertEqual((code, states, found["summary"]["retired"]), (0, {"AC-001": "PASSED"}, 1))
        for name, text in (("nothing", HEAD.format(name="none", more="")), ("not as they are written", "# Fees\n\n## AC-007 Some\n\nWhen.\n"),
                           ("twice", page(("AC-001", None), ("AC-001", None), name="none")),
                           ("a conflict of Git", page(("AC-001", "tests/test_fees.py::test_fee"), name="none") + "<<<<<<< a\n=======\n>>>>>>> b\n")):
            with self.subTest(name):
                self.commit({".atipspec/specs/none.md": text})
                code, _, found = self.verify(report)
                self.assertNotEqual(code, 0)
                self.assertEqual(found["summary"]["unreadable"], 1, found)
        self.git("rm", "-q", ".atipspec/specs/none.md")
        self.git("mv", "fees.py", "money.py")
        self.git("commit", "-qm", "x")
        code, _, found = self.verify(report)
        self.assertEqual((code, [its["lost_code"] for its in found["specifications"] if not its["retired"]]), (0, [["fees.py"]]))

    def test_what_was_proven_is_that_text(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        report = self.report(case())
        before = self.verify(report)[2]["specifications"][0]["sha256"]
        self.commit({".atipspec/specs/fees.md": page(("AC-001", "tests/test_fees.py::test_fee")).replace("answer", "say")})
        self.assertNotEqual(self.verify(report)[2]["specifications"][0]["sha256"], before)

    def test_a_project_without_any(self):
        code, text = self.cli("--report", self.report(case()))
        self.assertEqual(code, 0)
        self.assertIn("no specifications here", text)


class SeveralRepositories(Pipeline):
    def setUp(self):
        super().setUp()
        self.ws = Workspace.load(self.root)
        for name in ("api", "web"):
            self.commit({"tests/test_a.py": "def test_x():\n    pass\n", "fees.py": "x = 1\n",
                         ".atipspec/specs/its.md": page(("AC-001", "tests/test_a.py::test_x"), name=name)}, at=self.root / name)
            self.ws = self.ws.register(name, name, [], [], False, False)

    def states(self, *reports):
        code, _, found = self.verify(*reports)
        return code, {its["repository"]: its["criteria"][0]["state"] for its in found["specifications"]}

    def test_a_report_is_of_the_repository_whose_folder_it_is_in(self):
        api, web = (self.report(case("test_x", "tests.test_a"), name=f"{name}/junit.xml") for name in ("api", "web"))
        self.assertEqual(self.states(api), (2, {"api": "PASSED", "web": "NOT_RUN"}))
        self.assertEqual(self.states(api, web), (0, {"api": "PASSED", "web": "PASSED"}))

    def test_one_report_for_all_has_to_say_where_each_test_is(self):
        self.assertEqual(self.states(self.report(case("test_x", "tests.test_a"))), (2, {"api": "AMBIGUOUS", "web": "AMBIGUOUS"}))
        self.assertEqual(self.states(self.report(case("test_x", "api.tests.test_a"))), (2, {"api": "PASSED", "web": "NOT_RUN"}))
        self.assertEqual(self.states(self.report(case("test_x", "api.tests.test_a"), case("test_x", "web.tests.test_a", FAILED))),
                         (1, {"api": "PASSED", "web": "FAILED"}))

    def test_a_criterion_that_another_repository_tests(self):
        self.commit({".atipspec/specs/its.md": page(("AC-001", "web:tests/test_a.py::test_x"), name="api")}, at=self.root / "api")
        web = self.report(case("test_x", "tests.test_a"), name="web/junit.xml")
        self.assertEqual(self.states(web), (0, {"api": "PASSED", "web": "PASSED"}))

    def test_one_repository_alone_and_one_that_is_missing(self):
        """A pipeline of one repository has only that one, and no settings of the workspace around it."""
        api = self.report(case("test_x", "tests.test_a"), name="api/junit.xml")
        code, states, found = self.verify("junit.xml", at=self.root / "api")
        self.assertEqual((code, states), (0, {"AC-001": "PASSED"}))
        self.assertFalse((self.root / "api/.atipspec/workspace.json").exists())
        (self.root / "web").rename(self.root.parent / f"{self.root.name}-web")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root.parent / f"{self.root.name}-web", ignore_errors=True))
        code, _, found = self.verify(api)
        self.assertEqual((code, found["absent_repositories"]), (2, ["web"]))


class ForAnyPipeline(Pipeline):
    def test_the_same_files_give_the_same_answer(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"), ("AC-002", "tests/test_fees.py::test_zero"), ("AC-003", "manual"))
        reports = [self.report(case(), name="ci/b.xml"), self.report(case("test_zero", body=SKIPPED), name="ci/a.xml")]
        first = json.dumps(self.verify(*reports)[2])
        for path in (self.root / ".atipspec").glob("*.db*"):
            path.unlink()
        self.assertEqual(json.dumps(self.verify(*reports)[2]), first)

    def test_every_state_is_in_the_summary_and_in_the_words_of_the_module(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        summary = self.verify(self.report(case()))[2]["summary"]
        for state in (*criteria.STATES, criteria.MANUAL):
            self.assertIn(state, summary)
            self.assertIn(f"``{state}``", criteria.__doc__)

    def test_it_needs_no_other_tool_or_credential(self):
        self.spec(("AC-001", "tests/test_fees.py::test_fee"))
        report = self.report(case())
        with patch.dict(os.environ, {k: "" for k in os.environ if k.startswith(("GITHUB_", "GITLAB_", "CI"))}):
            self.assertEqual(self.verify(report)[0], 0)


if __name__ == "__main__":
    unittest.main()
