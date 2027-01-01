"""The knowledge explorer of the dashboard: what it draws of an entity, what it leaves out and how it says it.

The server answers from a real index, and the page script draws that answer under Node, against the document of test_board."""

from __future__ import annotations

import asyncio
import io
import json
import subprocess
import unittest
from collections import Counter
from unittest.mock import patch

from atipspec.harness import dashboard, extract, graph, index, reading
from tests import test_board
from tests.test_workspace import Fixture

# The page of test_board, which starts on an entity and gets from the server what the test gives it.
PAGE = test_board.PAGE.replace("global.fetch = async url => {", """global.fetch = async url => {
  if (url.startsWith("/graph")) return { ok: true, json: async () => input.graph };""").replace(
    "ready.forEach(f => f());", "Object.assign(app.state.explorer, { focus: input.focus, results: [] }); ready.forEach(f => f());")
SPEC = "---\ntitle: Notes\n---\n\n# Notes\n\n## Requirements\n\n"
APP, NOTES = "file:root:app.py", "legacy:root:specs:notes"


def functions(many, body="return 1"):
    return "".join(f"def f{n:03}():\n    {body}\n\n\n" for n in range(many))


def requirement(number, *links):
    return (f"### REQ-{number:03}: Rule {number}\n\n- AC-{number:03}: it holds\n"
            + "".join(f"  - {name}\n" for name in links) + "\n")


class Explorer(Fixture):
    def http(self, path, *, port=8765, headers=(), token=None):
        """One request to the dashboard that listens on this port."""
        async def receive():
            stream, reader = io.BytesIO(), asyncio.StreamReader()
            reader.feed_data("\r\n".join([f"GET {path} HTTP/1.1", f"Host: 127.0.0.1:{port}", *headers, "", ""]).encode())

            class Writer:
                write = stream.write

                def get_extra_info(self, name):
                    return ("127.0.0.1", port)

                async def drain(self):
                    reader.feed_eof()

                def close(self):
                    pass

            await dashboard.handle(self.root, reader, Writer(), token)
            return stream.getvalue().decode()

        return asyncio.run(receive())

    def around(self, key, depth=1, direction="both"):
        return dashboard.query(self.root, "/graph", {"id": [key], "depth": [str(depth)], "direction": [direction]})

    def drawing(self, key, depth=1):
        """What the page draws of an entity: ({id: class of the node}, {(end, end): class of the line}, everything it says)."""
        if not test_board.NODE:
            self.skipTest("Node runs the page script")
        given = {"script": str(test_board.RESOURCES / "app.js"), "hash": "#explorer", "focus": key, "graph": self.around(key, depth),
                 "data": dashboard.query(self.root, "/events", {})}
        done = subprocess.run([test_board.NODE, "-e", PAGE], input=json.dumps(given), capture_output=True, text=True,
                              encoding="utf-8", check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        content = json.loads(done.stdout)["#content"]
        nodes, at, lines = {}, {}, {}
        for one in test_board.walk(content):
            if "gnode" in one["attrs"].get("class", "").split():
                circle, _, title = one["children"]
                key = title["own"].split(" · ")[1]
                nodes[key], at[circle["attrs"]["cx"], circle["attrs"]["cy"]] = one["attrs"]["class"], key
        for one in test_board.walk(content):
            if one["tag"] == "line" and (one["attrs"]["x1"], one["attrs"]["y1"]) in at:
                ends = [at[one["attrs"]["x" + n], one["attrs"]["y" + n]] for n in "12"]
                lines[tuple(ends)] = one["attrs"]["class"]
        return nodes, lines, test_board.text(content)


class WhatIsDrawn(Explorer):
    """A file with more functions than fit, and what was agreed of it: IDs of files come first in the alphabet."""

    def setUp(self):
        super().setUp()
        self.write("app.py", functions(50))
        self.write(".atipspec/specs/notes.md", SPEC + requirement(1, "Code: app.py"))
        self.entity("a-rule", "business_rule", links=[{"type": "requires", "to": APP}])
        self.entity("z-choice", "decision", links=[{"type": "affects", "to": APP}])
        self.command("index")
        self.known = {NOTES + "#REQ-001", "mem:a-rule", "mem:z-choice"}

    def test_knowledge_is_the_last_that_is_left_out(self):
        nodes, lines, said = self.drawing(APP)
        self.assertLessEqual(self.known, set(nodes))
        self.assertEqual(len(nodes), 40)
        self.assertLessEqual({(key, APP) for key in self.known}, set(lines))
        self.assertIn("40 of 54 within 1 hop", said)

    def test_the_entity_that_was_asked_for_is_always_drawn(self):
        nodes, lines, said = self.drawing(NOTES, depth=3)
        self.assertIn("focus", nodes[NOTES])
        self.assertIn((NOTES, NOTES + "#REQ-001"), lines)
        self.assertIn("40 of 55 within 3 hops", said)

    def test_nothing_is_drawn_loose(self):
        for key, depth in ((APP, 1), (APP, 2), (NOTES, 3), ("mem:z-choice", 2)):
            with self.subTest(key, depth=depth):
                found = self.around(key, depth)
                near = {key}
                for _ in range(depth):
                    near |= {end for e in found["edges"] for end in (e["source"], e["target"]) if near & {e["source"], e["target"]}}
                self.assertEqual({n["id"] for n in found["nodes"]}, near)

    def test_the_order_is_that_of_the_server(self):
        found = [n["id"] for n in self.around(APP)["nodes"]]
        self.assertEqual(found[0], APP)
        self.assertEqual(set(found[1:4]), self.known)
        self.assertEqual(list(self.drawing(APP)[0]), found)

    def test_all_is_drawn_when_it_fits(self):
        nodes, _, said = self.drawing("mem:a-rule")
        self.assertEqual(set(nodes), {"mem:a-rule", APP})
        self.assertIn("2 of 2 within 1 hop", said)

    def test_a_folder_shows_what_it_holds(self):
        self.write("web/a.ts", "export const a = 1\n")
        self.write("web/deep/b.ts", "export const b = 1\n")
        self.command("index")
        nodes, lines, _ = self.drawing("dir:root:web")
        self.assertLessEqual({"dir:root:web", "file:root:web/a.ts", "dir:root:web/deep"}, set(nodes))
        self.assertIn(("dir:root:web", "file:root:web/a.ts"), lines)
        self.assertNotIn("dir:root:web", self.drawing("file:root:web/a.ts")[0])  # elsewhere it is noise


class WhatIsRead(Explorer):
    def test_a_rule_is_found_behind_any_number_of_links(self):
        self.write("app.py", functions(120, "return f000() + f001() + f002()"))
        self.write(".atipspec/specs/notes.md", SPEC + requirement(1, "Code: app.py#f119") + requirement(2, "Code: app.py"))
        self.command("index")
        near, far = NOTES + "#REQ-002", NOTES + "#REQ-001"
        self.assertIn(near, self.drawing(APP)[0])  # after 120 functions
        nodes, lines, said = self.drawing(APP, depth=2)
        self.assertLessEqual({near, far, APP + "#f119"}, set(nodes))  # after what each of the 120 calls
        self.assertIn((far, APP + "#f119"), lines)
        self.assertIn("40 of 124 within 2 hops", said)

    def test_when_it_stops_reading_it_says_that_there_can_be_more(self):
        self.write("app.py", functions(60, "return f000() + f001() + f002()"))
        self.command("index")
        self.assertFalse(self.around(APP, 2)["truncated"])
        with patch.object(graph, "LINKS", 70, create=True):
            self.assertTrue(self.around(APP, 2)["truncated"])
            self.assertIn("40 of at least 61 within 2 hops", self.drawing(APP, depth=2)[2])


class WhatIsNear(Explorer):
    def test_what_somebody_said_that_it_holds_is_drawn(self):
        """Only the folders of the disk bring every file next to one: a domain that contains its components is knowledge."""
        self.write("shop/pay.py", "def pay():\n    return 1\n")
        self.entity("payments", "component", "It charges.")
        self.entity("shop", "domain", "The shop.", links=[{"type": "contains", "to": "mem:payments"}, {"type": "contains", "to": "dir:root:shop"}])
        self.command("index")
        shop, payments = self.around("mem:shop"), self.around("mem:payments")
        self.assertEqual({n["id"] for n in shop["nodes"]}, {"mem:shop", "mem:payments", "dir:root:shop"})
        self.assertEqual({e["evidence"] for e in shop["edges"]}, {"confirmed"})
        self.assertIn("mem:shop", {n["id"] for n in payments["nodes"]})

    def test_a_library_that_two_modules_use_does_not_bring_them_together(self):
        for name in ("one", "two"):
            self.write(f"{name}.py", f"import json\n\n\ndef {name}():\n    return json\n")
            self.write(f".atipspec/specs/{name}.md", SPEC + requirement(1, f"Code: {name}.py"))
        self.command("index")
        drawn = {n["id"] for n in self.around("file:root:one.py", 3)["nodes"]}
        self.assertIn("legacy:root:specs:one#REQ-001", drawn)
        self.assertFalse({key for key in drawn if "two" in key}, drawn)

    def test_the_search_in_a_domain_sees_all_that_is_near_it(self):
        self.write("app.py", functions(320))
        self.write(".atipspec/specs/notes.md", SPEC + requirement(1, "Code: app.py"))
        self.entity("orders", "domain", "The orders.", links=[{"type": "affects", "to": APP}])
        self.command("index")
        for params in ({"q": ["holds"]}, {"q": ["holds"], "kind": ["requirement"]}, {"kind": ["requirement"]}):
            found = dashboard.query(self.root, "/search", {"domain": ["mem:orders"], **params})
            self.assertIn(NOTES + "#REQ-001", {hit["id"] for hit in found}, params)

    def test_a_few_circles_are_said_and_the_rest_counted(self):
        self.write("app.py", "".join(f"def f{n}():\n    f{(n + 1) % 9}()\n    f{(n + 2) % 9}()\n    f{(n + 4) % 9}()\n\n\n" for n in range(9)))
        self.command("index")
        graph_of = self.around(APP + "#f0", 3)
        self.assertEqual(len(graph_of["cycles"]), 3)
        self.assertGreater(graph_of["cycles_total"], 3)
        self.assertIn(f"and {graph_of['cycles_total'] - 3} more", self.drawing(APP + "#f0", 3)[2])

    def test_an_answer_of_a_server_that_was_not_updated_says_nothing_false(self):
        self.write("app.py", functions(2))
        self.command("index")
        answer = self.around(APP)
        for key in ("total", "followed", "cycles_total"):
            answer.pop(key)
        with patch.object(self, "around", return_value=answer):
            said = self.drawing(APP)[2]
        self.assertNotIn("Drawn", said)
        self.assertNotIn("not followed", said)


class HowSureALinkIs(Explorer):
    def setUp(self):
        super().setUp()
        self.write("app.py", "import json\n\n\ndef used():\n    return 1\n\n\ndef uses():\n    return used()\n")
        self.write(".atipspec/specs/notes.md", SPEC + requirement(1, "Code: app.py", "Test: tests/test_gone.py::Gone::test_it"))
        self.entity("choice", "decision", links=[{"type": "affects", "to": APP}])
        self.command("index")

    def test_solid_dashed_and_dotted_say_what_the_server_says(self):
        required, gone = NOTES + "#REQ-001", "file:root:tests/test_gone.py#Gone.test_it"
        nodes, lines, said = self.drawing(required, depth=2)
        self.assertEqual(lines[required, APP], "edge confirmed")
        self.assertEqual(lines[NOTES, required], "edge confirmed")
        self.assertEqual(lines["mem:choice", APP], "edge confirmed")
        self.assertEqual(lines[required, gone], "edge unknown")
        self.assertIn("missing", nodes[gone].split())
        self.assertEqual(self.drawing(APP + "#uses")[1][APP + "#uses", APP + "#used"], "edge inferred")
        for word in ("Solid: confirmed", "Dashed: inferred", "Dotted: unknown"):
            self.assertIn(word, said)
        style = (test_board.RESOURCES / "style.css").read_text(encoding="utf-8")
        for kind, dashes in (("inferred", "4 3"), ("unknown", "1 5")):
            self.assertIn(f"svg .edge.{kind} {{ stroke-dasharray: {dashes};", style)
        self.assertNotIn("svg .edge.confirmed", style)  # a line as any other

    def test_code_implements_the_requirement_and_not_the_other_way_round(self):
        required = NOTES + "#REQ-001"
        self.assertEqual(graph.vocabulary("implemented-by"), ("implements", True))
        for start, direction in ((required, "out"), (APP, "in")):
            found = self.command("graph", start=start, direction=direction, relation="implements")["edges"]
            self.assertEqual([(e["source"], e["target"], e["relation"], e["inverse"]) for e in found], [(required, APP, "implements", True)])

    def test_the_vocabulary_makes_no_project_be_read_again(self):
        def mark():
            return reading.mark(index._enter, index._content, graph.Graph)

        now = mark()
        with patch.dict(graph.EQUIVALENT, {"implemented-by": ("related_to", False)}):
            self.assertEqual(mark(), now)
        with patch.object(extract, "_closes", None):  # and what does change it is seen
            self.assertNotEqual(mark(), now)

    def test_what_is_not_agreed_is_not_called_missing(self):
        self.entity("guess", "business_rule", state="inferred", links=[{"type": "affects", "to": APP}])
        self.entity("offer", "decision", state="proposed", links=[{"type": "affects", "to": APP}])
        self.command("index")
        for key, state in (("mem:guess", "inferred"), ("mem:offer", "proposed")):
            with self.subTest(state):
                nodes, lines, said = self.drawing(key)
                self.assertEqual((list(nodes), lines), ([key], {}))
                self.assertNotIn("Not in the index", said)
                self.assertNotIn("Unresolved", said)
                self.assertIn("Its links are not followed", said)
                self.assertEqual(self.command("graph", start=key)["unresolved"], [])
        self.assertNotIn("Its links are not followed", self.drawing("mem:choice")[2])
        self.assertNotIn("mem:guess", self.drawing(APP)[0])  # it still ties nothing

    def test_what_the_index_does_not_have_is_said(self):
        nodes, _, said = self.drawing("mem:nowhere")
        self.assertIn("Unknown entity", said)
        self.assertEqual(list(nodes), ["mem:nowhere"])
        self.assertIn("Not in the index: mem:nowhere", said)
        self.assertEqual(self.command("graph", start="mem:nowhere")["unresolved"], ["mem:nowhere"])


class WhatIsFound(Explorer):
    def test_a_filter_is_applied_to_all_that_matches(self):
        self.write("notes.py", "".join(f"def notes_{n:03}():\n    return 1\n\n\n" for n in range(130)))
        self.write(".atipspec/specs/library.md", SPEC.replace("title: Notes", "title: Library") + "The notes of people, and much more text. " * 30)
        self.register("other")
        self.write("other/notes_of_other.py", "def last_of_the_notes():\n    return 1\n")
        self.entity("area", "domain", text="Area", links=[{"type": "affects", "to": "file:other:notes_of_other.py"}])
        self.command("index")
        page = "legacy:root:specs:library"
        for filters, one in (({"kind": "specification"}, page), ({"repo": "other"}, "file:other:notes_of_other.py"),
                             ({"domain": "mem:area"}, "file:other:notes_of_other.py")):
            for fts in (True, False):
                with self.subTest(filters, fts=fts), patch.object(graph, "get", lambda db, key, fts=fts: fts):
                    found = dashboard.query(self.root, "/search", {"q": ["notes"], **{k: [v] for k, v in filters.items()}})
                    self.assertIn(one, [n["id"] for n in found])
        kinds = Counter(n["kind"] for n in dashboard.query(self.root, "/search", {"q": ["notes"], "kind": ["function"]}))
        self.assertEqual(kinds, {"function": 40})


class TwoDashboards(Explorer):
    def test_each_one_has_its_own_cookie(self):
        """A browser sends the cookies of 127.0.0.1 to every port of it."""
        jar = {}
        for port in (8765, 8790):
            answer = self.http(f"/?token=secret-{port}", port=port, token=f"secret-{port}")
            name, _, value = answer.split("Set-Cookie: ")[1].split(";")[0].partition("=")
            self.assertIn("; HttpOnly; SameSite=Strict; Path=/\r\n", answer)
            jar[name] = value
        both = ["Cookie: " + "; ".join(f"{name}={value}" for name, value in jar.items())]
        for port in (8765, 8790):
            self.assertTrue(self.http("/graph", port=port, headers=both, token=f"secret-{port}").startswith("HTTP/1.1 200"), port)

    def test_the_cookie_of_another_one_opens_nothing(self):
        for cookie in ("atipspec-8790=secret", "atipspec=secret", "atipspec-8765=other", "atipspec-8765="):
            self.assertTrue(self.http("/graph", headers=["Cookie: " + cookie], token="secret").startswith("HTTP/1.1 403"), cookie)
        self.assertTrue(self.http("/graph", headers=["Cookie: atipspec-8765=secret"], token="secret").startswith("HTTP/1.1 200"))


if __name__ == "__main__":
    unittest.main()
