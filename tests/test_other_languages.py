"""Tests written in any language: what is taken out of them is said, to rename or move them is nothing, and what cannot be
compared never says that it passed."""

from __future__ import annotations

import unittest
from pathlib import Path

from atipspec.harness.render import VIEWS
from tests.test_risk_and_approval import git_in
from tests.test_stabilization import Clients

ROOT = Path(__file__).resolve().parents[1]
GO = """package calc

import "testing"

func TestAdd(t *testing.T) {
	got := Add(1, 2)
	if got != 3 {
		t.Errorf("got %d, want 3", got)
	}
	if err := Check(got); err != nil {
		t.Fatal(err)
	}
}

func TestSub(t *testing.T) {
	assert.Equal(t, 1, Sub(3, 2))
}
"""
JAVA = """package calc;

import static org.junit.jupiter.api.Assertions.assertEquals;

class CalcTest {
    // the usual ones
    @Test
    void shouldAdd() {
        assertEquals(3, Calc.add(1, 2));
        assertThat(Calc.add(2, 2)).isEqualTo(4);
    }

    @Test
    void shouldSubtract() {
        assertThrows(IllegalArgumentException.class, () -> Calc.sub(null));
    }
}
"""
KOTLIN = """package calc

class CalcTest {
    @Test
    fun `should add`() {
        assertEquals(3, add(1, 2))
        add(2, 2) shouldBe 4
    }

    @Test
    fun subtracts() = assertEquals(1, sub(3, 2))
}
"""
CSHARP = """using Xunit;

namespace Calc.Tests;

public class CalcTests
{
    [Fact]
    public void Adds()
    {
        Assert.Equal(3, Calc.Add(1, 2));
        Calc.Add(2, 2).Should().Be(4);
    }

    [Fact]
    public void Subtracts() => Assert.Equal(1, Calc.Sub(3, 2));
}
"""
PHP = """<?php
use PHPUnit\\Framework\\TestCase;

final class CalcTest extends TestCase
{
    public function testAdd(): void
    {
        $this->assertSame(3, add(1, 2));
        self::assertEquals(4, add(2, 2)); # twice
    }

    /** @test */
    public function subtracts(): void
    {
        $this->expectException(TypeError::class);
        sub(null);
    }
}
"""
RUBY = """require "spec_helper"

RSpec.describe Calc do
  it "should add" do
    expect(add(1, 2)).to eq(3)
    expect(add(2, 2)).to eq 4 # twice
  end

  it "subtracts" do
    expect { sub(nil) }.to raise_error(TypeError)
  end
end
"""
RUST = """pub fn add(a: i32, b: i32) -> i32 {
    assert!(a < 1000);
    a + b
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn adds() {
        assert_eq!(add(1, 2), 3);
        assert_eq!(add(2, 2), 4);
    }

    #[test]
    fn grows() {
        assert!(add(1, 1) > 1);
    }
}
"""


def without(text, part):
    """The text without the lines that hold this."""
    assert part in text, part
    return "".join(line for line in text.splitlines(True) if part not in line)


def test_of(text, start, end):
    """One whole test, from the line that holds ``start`` to the next that is ``end``."""
    lines = text.splitlines(True)
    first = next(n for n, line in enumerate(lines) if start in line)
    last = next(n for n in range(first, len(lines)) if lines[n].rstrip("\n") == end)
    return "".join(lines[first:last + 1])


# {language: (file, text, a line that asserts, that line made a constant, made weaker, made a skip, renamed, a test to move)}
LANGUAGES = {
    "go": ("calc_test.go", GO, "assert.Equal", ("assert.Equal(t, 1, Sub(3, 2))", "assert.True(t, true)"),
           ("assert.Equal(t, 1, Sub(3, 2))", "assert.NotNil(t, Sub(3, 2))"), ("	got := Add(1, 2)", '	t.Skip("later")\n	got := Add(1, 2)'),
           ("TestSub(", "TestSubtracts("), ("func TestSub", "}")),
    "java": ("src/test/java/CalcTest.java", JAVA, "assertEquals(3", ("assertEquals(3, Calc.add(1, 2))", "assertTrue(true)"),
             ("assertEquals(3, Calc.add(1, 2))", "assertNotNull(Calc.add(1, 2))"), ("    @Test\n    void shouldAdd", "    @Disabled\n    @Test\n    void shouldAdd"),
             ("shouldAdd(", "adds("), ("@Test\n    void shouldS".split("\n")[1].strip(), "    }")),
    "kotlin": ("src/test/kotlin/CalcTest.kt", KOTLIN, "shouldBe 4", ("assertEquals(3, add(1, 2))", "assertTrue(true)"),
               ("assertEquals(3, add(1, 2))", "assertNotNull(add(1, 2))"), ("    @Test\n    fun `", "    @Ignore\n    @Test\n    fun `"),
               ("`should add`", "`it adds`"), ("fun subtracts", "    fun subtracts() = assertEquals(1, sub(3, 2))")),
    "c#": ("Calc/CalcTests.cs", CSHARP, "Should().Be(4)", ("Assert.Equal(3, Calc.Add(1, 2))", "Assert.True(true)"),
           ("Assert.Equal(3, Calc.Add(1, 2))", "Assert.NotNull(Calc.Add(1, 2))"), ("    [Fact]\n    public void Adds", '    [Fact(Skip = "later")]\n    public void Adds'),
           ("void Adds(", "void ShouldAdd("), ("public void Subtracts", "    public void Subtracts() => Assert.Equal(1, Calc.Sub(3, 2));")),
    "php": ("tests/CalcTest.php", PHP, "assertSame", ("$this->assertSame(3, add(1, 2))", "$this->assertTrue(true)"),
            ("$this->assertSame(3, add(1, 2))", "$this->assertNotNull(add(1, 2))"), ("        $this->assertSame", "        $this->markTestSkipped();\n        $this->assertSame"),
            ("testAdd(", "testShouldAdd("), ("/** @test */", "    }")),
    "ruby": ("spec/calc_spec.rb", RUBY, "eq(3)", ("expect(add(1, 2)).to eq(3)", "expect(true).to be(true)"),
             ("expect(add(1, 2)).to eq(3)", "expect(add(1, 2)).to be_truthy"), ("    expect(add(1, 2))", "    skip\n    expect(add(1, 2))"),
             ('"should add"', '"adds"'), ('it "subtracts"', "  end")),
    "rust": ("src/calc.rs", RUST, "add(2, 2)", ("assert_eq!(add(1, 2), 3)", "assert!(true)"),
             ("assert_eq!(add(1, 2), 3)", "assert!(add(1, 2) > 0)"), ("    #[test]\n    fn adds", "    #[test]\n    #[ignore]\n    fn adds"),
             ("fn adds(", "fn it_adds("), ("fn grows", "    }")),
}
MARK = {"java": "    @Test\n", "kotlin": "    @Test\n", "c#": "    [Fact]\n", "rust": "    #[test]\n"}
COMMENT = {"ruby": "# "}
FIRST = {**MARK, "go": "func TestAdd", "php": "    public function testAdd", "ruby": '  it "should add"'}


class Languages(Clients):
    def setUp(self):
        super().setUp()
        self.assertFalse(self.root.is_relative_to(ROOT))
        git_in(self.root, "init", "-q", "-b", "main")
        self.assertEqual(Path(git_in(self.root, "rev-parse", "--show-toplevel").strip()).resolve(), self.root)

    def strength(self, before, after, by_command=False):
        """The check of a task that changes these files, {path: text}, from ``before`` to ``after``."""
        for path, text in before.items():
            self.write(path, text)
        git_in(self.root, "add", "-A")
        git_in(self.root, "commit", "-qm", "base", "--allow-empty")
        self.command("index")
        packet = self.command("begin", goal="Tidy", files=[f"file:root:{p}" for p in {**before, **after}])
        for path, text in after.items():
            if text is None:
                (self.root / path).unlink()
            else:
                self.write(path, text)
        receipt = self.command("finish", key=packet["execution"])
        if receipt["result"] != "passed":
            self.person("cancel", key=packet["task_id"])
        for path, text in after.items():
            if text is not None:
                (self.root / path).unlink()
        (check,) = [c for c in receipt["quality"] if c["name"] == "test strength"]
        return check

    def test_what_verifies_less_is_said_in_every_language(self):
        for name, (path, text, line, constant, weaker, skip, _, _) in LANGUAGES.items():
            mark = COMMENT.get(name, "// ")
            for how, changed, says in (
                ("an assertion less", without(text, line), "fewer assertions"),
                ("one commented", text.replace(line, mark + line) if name == "go" else "".join(
                    f"{mark}{row}" if line in row else row for row in text.splitlines(True)), "fewer assertions"),
                ("a constant", text.replace(*constant), "fewer assertions"),
                ("a weaker one", text.replace(*weaker), "weaker assertions"),
                ("a skip", text.replace(*skip), "skipped"),
            ):
                with self.subTest(name, how=how):
                    self.assertNotEqual(changed, text)
                    check = self.strength({path: text}, {path: changed})
                    self.assertEqual((check["status"], check["required"]), ("BLOCKED", True), check)
                    self.assertIn(says, check["detail"])
                    self.assertIn(path, check["detail"])

    def test_to_rename_or_move_a_test_is_nothing(self):
        for name, (path, text, *_, renamed, (start, end)) in LANGUAGES.items():
            moved = MARK.get(name, "") + test_of(text, start, end)
            self.assertIn(moved, text)
            rest = text.replace(moved, "")
            head, brace = (rest.rstrip().rpartition("\n")[0] + "\n", rest.rstrip().rpartition("\n")[2] + "\n") if name != "go" else (rest, "")
            folder, _, file = path.rpartition("/")
            other = f"{folder}/other_{file}".lstrip("/")
            helper = "".join(row for row in text.splitlines(True)[:1])
            for how, after in (
                ("renamed", {path: text.replace(*renamed)}),
                ("in another order", {path: rest.replace(FIRST[name], moved + "\n" + FIRST[name], 1)}),
                ("another indentation", {path: text.replace("    ", "  ").replace("\t", "  ")}),
                ("one more", {path: head + moved + "\n" + moved.replace("2", "7") + brace}),
                ("in another file", {path: rest, other: helper + ("#[cfg(test)]\nmod tests {\n" if name == "rust" else "") + moved}),
                ("the file has another name", {path: None, other: text}),
            ):
                with self.subTest(name, how=how):
                    self.assertNotEqual(after.get(path), text)
                    check = self.strength({path: text}, after)
                    self.assertEqual((check["status"], check["required"]), ("PASSED", False), check)

    def test_what_is_not_compared_never_says_that_it_passed(self):
        cases = {name: (path, text, text.replace("3", "4")) for name, (path, text, *_) in LANGUAGES.items()}
        cases["a table of cases"] = ("table_test.go", GO + "\nvar cases = []int{1, 2}\n", GO + "\nvar cases = []int{1}\n")
        cases["one that returns before"] = ("early_test.go", GO, GO.replace("	got := Add(1, 2)", "	return\n	got := Add(1, 2)"))
        cases["swift"] = ("Calc/CalcTests.swift", "XCTAssertEqual(add(1, 2), 3)\n", "XCTAssertTrue(true)\n")
        cases["c++"] = ("test/calc_test.cc", "EXPECT_EQ(add(1, 2), 3);\n", "\n")
        cases["a new one that cannot be read"] = ("tests/new.bats", None, "@test x { true; }\n")
        for name, (path, before, after) in cases.items():
            with self.subTest(name):
                check = self.strength({path: before} if before else {}, {path: after})
                self.assertEqual((check["status"], check["required"]), ("SKIPPED", False), check)
                self.assertIn(path, check["detail"])

    def test_a_file_left_out_is_named_next_to_the_compared_ones(self):
        small = "def test_small():\n    assert add(1, 2) == 3\n"
        huge = "DATA = '" + "x" * 1_000_100 + "'\n\n\ndef test_huge():\n    assert DATA == 3\n"
        cases = {
            "over 1 MB": (huge, huge.replace("== 3", "== 4")),
            "over 1 MB and new": (None, huge),
        }
        for name, (before, after) in cases.items():
            with self.subTest(name):
                check = self.strength({"tests/test_small.py": small, **({"tests/test_huge.py": before} if before else {})},
                                      {"tests/test_small.py": small + "\n", "tests/test_huge.py": after})
                self.assertEqual((check["status"], check["required"]), ("SKIPPED", False), check)
                self.assertIn("tests/test_huge.py", check["detail"])
                self.assertNotIn("test_small", check["detail"])
        # What it held is not known, and that it is gone is.
        deleted = self.strength({"tests/test_small.py": small, "tests/test_huge.py": huge}, {"tests/test_small.py": small + "\n", "tests/test_huge.py": None})
        self.assertEqual((deleted["status"], deleted["required"]), ("BLOCKED", True), deleted)
        self.assertEqual(deleted["detail"], "Possible weakening: file:root:tests/test_huge.py: test file deleted")
        weaker = self.strength({"tests/test_small.py": small, "tests/test_huge.py": huge},
                               {"tests/test_small.py": "def test_small():\n    pass\n", "tests/test_huge.py": huge.replace("== 3", "== 4")})
        self.assertEqual(weaker["status"], "BLOCKED", weaker)
        self.assertIn("tests/test_huge.py", weaker["detail"])

    def test_code_without_tests_is_no_test(self):
        """In Rust they are in the file of the code."""
        code = RUST.split("#[cfg(test)]")[0]
        for before, after in ((code, code.replace("1000", "10")), (code, without(code, "assert!"))):
            check = self.strength({"src/lib.rs": before}, {"src/lib.rs": after})
            self.assertEqual((check["status"], check["detail"]), ("SKIPPED", "Compared 0 changed test or verification files"))
        self.assertIn("fewer", self.strength({"src/lib.rs": RUST}, {"src/lib.rs": code})["detail"])

    def test_nor_when_a_command_changes_what_was_never_committed(self):
        code = RUST.split("#[cfg(test)]")[0]
        self.prompt("Tidy it", "claude-1")
        for path, before, after, asked in (("src/lib.rs", code, without(code, "assert!"), False), ("src/calc.rs", RUST, without(RUST, "add(2, 2)"), True)):
            with self.subTest(path):
                self.write(path, before)
                self.command("index")
                self.assertIsNone(self.shell("./tidy", run=lambda where=path, text=after: self.write(where, text))[0])
                (task,) = [t for t in self.tasks() if t["status"] not in ("completed", "cancelled")]
                receipt = self.command("finish", key=task["id"])
                self.assertEqual("its earlier version is unknown" in str(receipt["failures"]), asked, receipt["failures"])
                self.person("cancel", key=task["id"])

    def test_the_short_answer_says_that_it_was_not_compared(self):
        self.prompt("Change a number", "claude-1")
        self.write("calc_test.go", GO)
        self.command("index")
        self.edit_file("calc_test.go", GO.replace("3", "4"))
        said = VIEWS["receipt"](self.command("finish", key=self.tasks()[0]["id"]))
        self.assertRegex(said, "Not verified .*test strength SKIPPED")

    def test_python_and_javascript_stay_as_they_were(self):
        python = "def test_a():\n    assert f() == 1\n    assert g() == 2\n"
        script = "test('a', () => { expect(f()).toBe(1); expect(g()).toBe(2); });\n"
        for path, text, less in (("tests/test_a.py", python, without(python, "g()")), ("a.test.ts", script, script.replace(" expect(g()).toBe(2);", ""))):
            with self.subTest(path):
                self.assertIn("a fewer assertions", self.strength({path: text}, {path: less})["detail"])
                self.assertEqual(self.strength({path: text}, {path: text + "\n"})["status"], "PASSED")

    def test_the_files_that_say_what_is_verified_are_seen(self):
        for path, before, after in ((".gitlab-ci.yml", "test:\n  script: make test\n", "test:\n  script: make test || true\n"),
                                    (".coveragerc", "[run]\nbranch = True\n", "[run]\nomit = app.py\n"),
                                    (".mocharc.json", "{}\n", '{"passWithNoTests": true}\n')):
            with self.subTest(path):
                self.assertIn("relaxes verification", self.strength({path: before}, {path: after})["detail"])


if __name__ == "__main__":
    unittest.main()
