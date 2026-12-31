"""What no test proves, once somebody looked at it: it is kept with what shows it, for any session and any client, it says when it is
earlier than the last change, and how a work ends says what is left. Nothing here is a proof that what they saw was right."""

import json
import os
import time
import unittest

from atipspec.errors import AtipSpecError
from atipspec.harness import dashboard, looked
from atipspec.harness.store import connect
from tests.test_chat_decisions import ASK, PNG, PROPOSAL, SPANISH, Chat
from tests.test_daily_flow import REPORT
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, NEW

SAW = "Chrome at 360 px: each row fits, also with a long name"
LOOKED = ("--checked", SAW, "--evidence", ".atipspec/tmp/phone.png")


class Looks(Chat):
    def picture(self, name="phone.png", data=PNG):
        path = self.root / ".atipspec/tmp" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (time.time() + 1, time.time() + 1))

    def done(self, *how):
        self.proposed()
        self.says("sí")
        self.built()
        self.picture()
        return self.agent("finish", "--report", REPORT, *how)

    def keeps(self):
        folder = self.root / looked.PLACE
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


class WhoLooks(Looks):
    def test_it_is_kept_before_they_read_the_page(self):
        self.says(SPANISH)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.assertIn("nobody kept who looks at what no test proves (AC-003)", self.after)
        self.assertNotIn("Word for word", self.after)
        _, text = self.agent("looks", "assistant", "--with", "Chrome")
        self.assertIn("Word for word", text)
        self.assertIn("lo miraré yo, con Chrome", text)
        self.assertEqual(self.ends(PROPOSAL), "")
        self.says("sí")
        self.built()
        self.picture()
        self.assertEqual(self.agent("finish", "--report", REPORT, *LOOKED)[0], 0)  # and nobody is asked
        self.no_window()

    def test_kept_too_late_it_says_so(self):
        self.says(SPANISH)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.ends(PROPOSAL.replace("Lo que ninguna prueba demuestra lo miraré yo, con Chrome, y no te lo volveré a preguntar.", ""))
        self.says("sí")
        self.assertIn("ya aceptaron no lo decía", self.agent("looks", "assistant", "--with", "Chrome")[1])

    def test_the_end_says_all_they_have_to_read(self):
        path = self.root / ".atipspec/workspace.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "rules": [{"path": "file:root:queue_app.py", "level": "HIGH"}]}), encoding="utf-8")
        self.ws = type(self.ws).load(self.root)
        self.command("index")
        code, text = self.done(*LOOKED)
        self.assertNotEqual(code, 0)
        shown = [line.removeprefix("  - ") for line in text.split("Show them")[1].split("\n")[1:] if line.startswith("  - ")]
        self.assertIn("Riesgo: ALTO", shown)
        self.assertNotIn("each row fits", " ".join(shown))  # what they left to the assistant is not theirs to accept
        self.assertEqual(self.ends("\n".join([*shown, "", ASK["accept"]])), "")  # the first time


class Kept(Looks):
    def test_a_copy_that_the_next_picture_does_not_replace(self):
        self.assertEqual(self.done(*LOOKED)[0], 0)
        kept = self.keeps()
        self.assertEqual(len(kept), 1)
        self.picture(data=PNG + b"another")
        self.assertEqual((self.root / looked.PLACE / kept[0]).read_bytes(), PNG)
        self.assertEqual(self.git("status", "--porcelain", "--", ".atipspec/state").strip(), "")
        self.assertIn("REVIEWED", json.dumps(self.command("show", key=self.key())))

    def test_only_what_is_named_and_nothing_secret_or_huge(self):
        self.proposed()
        self.says("sí")
        self.built()
        self.picture("other.png")
        for name, data in (("saw.txt", b"I opened it and the api_key: abcdefgh12345 was there, all fits"), ("huge.png", PNG + b"0" * looked.LARGEST)):
            with self.subTest(name):
                self.picture(name, data)
                self.assertNotEqual(self.agent("finish", "--report", REPORT, "--checked", SAW, "--evidence", f".atipspec/tmp/{name}")[0], 0)
        self.assertEqual(self.keeps(), [])

    def test_they_go_when_the_project_says_and_not_before_the_work_ends(self):
        path = self.root / ".atipspec/workspace.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "evidence_days": 10}), encoding="utf-8")
        self.ws = type(self.ws).load(self.root)
        self.command("index")
        self.assertEqual(self.done(*LOOKED)[0], 0)
        old = self.root / looked.PLACE / self.keeps()[0]
        os.utime(old, (time.time() - 11 * 86400,) * 2)
        self.says("Cambia el color")
        self.edit("web/index.html", "<p>x\n", *CLAUDE)
        self.agent("finish")
        self.assertEqual(self.keeps(), [])
        self.assertIn("AC-003", json.dumps(self.command("show", key=self.command("tasks")[-1]["id"])))  # what was said of it stays
        for bad in (0, "x", True):
            path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "evidence_days": bad}), encoding="utf-8")
            with self.assertRaises(AtipSpecError):
                type(self.ws).load(self.root)


class Earlier(Looks):
    def later(self, *how):
        """Another work changes a file that was there when it was looked at."""
        self.agent("title", "First")
        self.says("Cambia el color de la cola")
        self.assertIsNone(self.edit("queue_app.py", self.read("queue_app.py") + "\n# another\n", *CLAUDE))
        self.run_tests()
        self.picture()
        return self.agent("finish", "--report", REPORT, *how)

    def test_a_later_change_makes_it_earlier(self):
        self.assertEqual(self.done(*LOOKED)[0], 0)
        first = self.key()
        self.assertIn("Looked at by hand: AC-003", self.agent("impact", "queue_app.py")[1])
        code, text = self.later()
        self.assertEqual(code, 0, text)
        self.assertIn("Looked at before this change  AC-003", text)
        self.assertEqual(dashboard.query(self.root, "/events", {})["board"]["next"][first][0]["text"], dashboard.BEFORE)
        code, text = self.agent("finish", first, *LOOKED)
        self.assertEqual((code, text.split("\n")[0].split(" ")[0]), (0, "looked"), text)
        self.assertEqual(dashboard.query(self.root, "/events", {})["board"]["next"][first], [])

    def test_who_looks_again_says_it_when_it_ends(self):
        self.assertEqual(self.done(*LOOKED)[0], 0)
        code, text = self.later(*LOOKED)
        self.assertEqual(code, 0, text)
        self.assertNotIn("Looked at before", text)

    def test_the_other_client_sees_it_and_adds_what_was_not_looked_at(self):
        self.done("--checked", SAW)
        self.agent("finish", "--unchecked", "--report", REPORT)
        first = self.key()
        self.assertEqual(dashboard.query(self.root, "/events", {})["board"]["next"][first][0]["text"], dashboard.UNCHECKED)
        self.says("haz la revisión tú", CODEX)
        self.assertNotEqual(self.agent("finish", first, "--checked", SAW, session=CODEX[0], name="codex")[0], 0)  # nothing shows it
        self.picture()
        code, text = self.agent("finish", first, *LOOKED, session=CODEX[0], name="codex")
        self.assertEqual(code, 0, text)
        self.assertIn("AC-003", text)
        self.assertIn("How that work was accepted stays as it was", text)
        self.assertEqual(self.command("show", key=first)["status"], "completed")

    def test_only_the_ones_that_it_names(self):
        self.done("--checked", SAW)
        self.agent("finish", "--unchecked", "--report", REPORT)
        self.picture()
        self.assertNotEqual(self.agent("finish", self.key(), "--checked", "AC-009: it fits well", "--evidence", ".atipspec/tmp/phone.png")[0], 0)
        self.assertEqual(self.agent("finish", self.key(), "--checked", "AC-003: it fits well", "--evidence", ".atipspec/tmp/phone.png")[0], 0)

    @unittest.skipIf(os.name == "nt", "it needs links")
    def test_nothing_out_of_the_project_is_removed(self):
        away = self.scratch / "mine"
        away.mkdir()
        (away / "old.png").write_bytes(PNG)
        os.utime(away / "old.png", (1, 1))
        (self.root / looked.PLACE).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(away, self.root / looked.PLACE)
        with connect(self.ws) as db:
            looked.forget(db, self.ws)
        self.assertTrue((away / "old.png").exists())

    def test_what_is_of_earlier_work_is_not_told_as_left(self):
        self.done(*LOOKED)
        self.agent("title", "First")
        self.says(SPANISH)
        page = (BEFORE + NEW).replace("### REQ-002", "- AC-009 [manual]: the name reads well\n\n### REQ-002")
        self.write(".atipspec/specs/queue.md", page)
        self.git("add", "-A")
        self.git("commit", "-qm", "by hand")
        self.command("index")
        self.assertIsNone(self.draft(page.replace("in order.", "in order of arrival.").replace("serving calls", "to serve calls")))
        text = self.agent("task", "show")[1]
        self.assertNotRegex(text, r"For a person to check +AC-009")


for inherited in [name for name in dir(Chat) if name.startswith("test_")]:
    setattr(Looks, inherited, None)


if __name__ == "__main__":
    unittest.main()
