"""EP-05: OpenAPI contracts (JSON and YAML), the relation vocabulary, ownership and JS/TS calls."""

from __future__ import annotations

import builtins
import importlib.util
import json
import unittest
from unittest.mock import patch

from tests.test_workspace import Fixture

OPENAPI = {
    "openapi": "3.1.0",
    "info": {"title": "Identity", "version": "1"},
    "paths": {
        "/users/{id}/roles": {
            "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
            "get": {
                "operationId": "getRoles",
                "responses": {"200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Roles"}}}}},
            },
        }
    },
    "components": {"schemas": {"Roles": {"type": "array", "items": {"type": "string"}}}},
}
YAML = """openapi: 3.0.3
info: {title: Identity, version: '1'}
paths:
  /users/{id}/roles:
    get:
      operationId: getRoles
      parameters:
        - {name: id, in: path, required: true, schema: {type: string}}
      responses:
        '200':
          content:
            application/json:
              schema: {type: array, items: {type: string}}
"""


class OpenAPITests(Fixture):
    def contract(self, source, requires):
        self.register("identity")
        self.register("web", depends=["identity"])
        self.entity("roles", "contract", text="User roles", provider="identity", exports={}, source=source,
                    requires={"web": requires})

    def signature(self, source):
        frame = self.command("search", query="getRoles")
        return next(n for n in frame if n["id"].endswith("#op:getRoles"))

    def test_json_contract_is_read_and_its_drift_reaches_consumers(self):
        from atipspec.harness.openapi import read

        self.write("identity/openapi.json", json.dumps(OPENAPI))
        operations = read("openapi.json", json.dumps(OPENAPI).encode())["operations"]
        self.assertEqual(list(operations), ["getRoles"])
        self.contract("openapi.json", {"getRoles": operations["getRoles"]})
        index = self.command("index")
        self.assertEqual([i for i in index["issues"] if "roles" in i], [])
        # The operation is a graph node the provider file provides, searchable and in the context.
        self.assertTrue(any(n["id"] == "file:identity:openapi.json#op:getRoles" for n in self.command("search", query="getRoles")))
        # The provider returns a set instead of a list: every consumer is told.
        changed = json.loads(json.dumps(OPENAPI))
        changed["components"]["schemas"]["Roles"]["uniqueItems"] = True
        self.write("identity/openapi.json", json.dumps(changed))
        issues = self.command("index")["issues"]
        self.assertIn("roles: incompatible getRoles for web", issues)
        impact = self.command("graph", start="mem:roles", direction="in", depth=2)
        self.assertIn("repo:web", {n["id"] for n in impact["nodes"]})

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "the optional PyYAML is not installed")
    def test_yaml_contract_is_read_with_the_optional_dependency(self):
        from atipspec.harness.openapi import read

        self.write("identity/openapi.yaml", YAML)
        parsed = read("openapi.yaml", YAML.encode())
        self.assertEqual(parsed["gaps"], [])
        self.contract("openapi.yaml", {"getRoles": parsed["operations"]["getRoles"]})
        self.assertEqual([i for i in self.command("index")["issues"] if "roles" in i], [])

    def test_yaml_contract_without_the_optional_dependency_is_declared_not_verified(self):
        real_import = builtins.__import__

        def without_yaml(name, *args, **kwargs):
            if name == "yaml":
                raise ImportError("no PyYAML")
            return real_import(name, *args, **kwargs)

        self.write("identity/openapi.yaml", YAML)
        self.contract("openapi.yaml", {"getRoles": "GET /users/{id}/roles"})
        with patch("builtins.__import__", without_yaml):
            index = self.command("index", rebuild=True)
            limits = " ".join(index["limits"])
            self.assertIn("PyYAML", limits)
            self.assertIn("Not verified", limits)  # the contract is not assumed compatible
            self.assertNotEqual(self.command("verify")["result"], "passed")

    def test_unsupported_parts_are_declared_never_ignored(self):
        from atipspec.harness.openapi import read

        external = json.loads(json.dumps(OPENAPI))
        external["paths"]["/users/{id}/roles"]["get"]["responses"]["200"]["content"]["application/json"]["schema"] = {
            "$ref": "common.yaml#/Roles"}
        gaps = read("openapi.json", json.dumps(external).encode())["gaps"]
        self.assertTrue(any("external $ref common.yaml#/Roles" in g for g in gaps))
        swagger = read("swagger.json", b'{"swagger": "2.0", "paths": {}}')
        self.assertIsNone(swagger["operations"])
        self.assertIn("Swagger 2.0 is not supported", swagger["gaps"])
        self.write("identity/openapi.json", json.dumps(external))
        self.register("identity")
        limits = " ".join(self.command("index")["limits"])
        self.assertIn("OpenAPI coverage incomplete", limits)

    def test_openapi_key_after_the_first_2048_bytes_is_still_read(self):
        from atipspec.harness.openapi import looks_like, read

        # Generators that sort keys write "openapi" after "components" and "info".
        late = json.loads(json.dumps(OPENAPI))
        late["components"]["schemas"].update(
            {f"Filler{i:03d}": {"type": "object", "description": "x" * 60} for i in range(40)})
        text = json.dumps(late, sort_keys=True)
        self.assertGreater(text.index('"openapi"'), 2048)
        self.assertTrue(looks_like("openapi.json", text.encode()))
        operations = read("openapi.json", text.encode())["operations"]
        self.write("identity/openapi.json", text)
        self.contract("openapi.json", {"getRoles": operations["getRoles"]})
        index = self.command("index")
        self.assertEqual([i for i in index["issues"] if "roles" in i], [])
        self.assertTrue(any(n["id"] == "file:identity:openapi.json#op:getRoles"
                            for n in self.command("search", query="getRoles")))
        late["components"]["schemas"]["Roles"]["uniqueItems"] = True
        self.write("identity/openapi.json", json.dumps(late, sort_keys=True))
        self.assertIn("roles: incompatible getRoles for web", self.command("index")["issues"])
        # YAML: a top-level key further down counts, a nested one never does.
        filler = "".join(f"# {'x' * 60}\n" for _ in range(40))
        self.assertTrue(looks_like("openapi.yaml", (filler + YAML).encode()))
        self.assertFalse(looks_like("compose.yaml", (filler + "services:\n  openapi:\n    image: x\n").encode()))
        self.assertFalse(looks_like("values.yaml", (filler + "swagger:\n  enabled: true\n").encode()))
        # JSON: only a top-level key with a version, not one nested further down or a section.
        nested = json.dumps({"name": "web", "notes": "x" * 3000, "tools": {"openapi": "7.0"}})
        self.assertFalse(looks_like("package.json", nested.encode()))
        section = json.dumps({"notes": "x" * 3000, "swagger": {"enabled": True}})
        self.assertFalse(looks_like("settings.json", section.encode()))

    def test_schemas_deeper_than_the_signature_are_declared_incomplete(self):
        from atipspec.harness.openapi import MAX_DEPTH, read

        def nested(leaf):
            schema = {"type": leaf}
            for level in range(MAX_DEPTH + 2):
                schema = {"type": "object", "properties": {f"l{level}": schema}}
            document = json.loads(json.dumps(OPENAPI))
            document["paths"]["/users/{id}/roles"]["get"]["responses"]["200"]["content"]["application/json"][
                "schema"] = schema
            return json.dumps(document)

        self.assertEqual(read("openapi.json", json.dumps(OPENAPI).encode())["gaps"], [])
        before = read("openapi.json", nested("string").encode())
        after = read("openapi.json", nested("integer").encode())
        # The change is past the depth the signature describes: the signatures agree, so say so.
        self.assertEqual(before["operations"], after["operations"])
        expected = f"GET /users/{{id}}/roles: schemas nested deeper than {MAX_DEPTH} levels are not compared"
        self.assertEqual(after["gaps"], [expected])
        self.register("identity")
        self.write("identity/openapi.json", nested("integer"))
        limits = " ".join(self.command("index")["limits"])
        self.assertIn("OpenAPI coverage incomplete", limits)
        self.assertIn("nested deeper than", limits)
        self.assertNotEqual(self.command("verify")["result"], "passed")

    def test_response_links_are_declared_never_ignored(self):
        from atipspec.harness.openapi import read

        inline = json.loads(json.dumps(OPENAPI))
        inline["paths"]["/users/{id}/roles"]["get"]["responses"]["200"]["links"] = {
            "user": {"operationId": "getUser", "parameters": {"id": "$request.path.id"}}}
        shared = json.loads(json.dumps(OPENAPI))
        shared["components"]["links"] = {"Self": {"operationId": "getRoles"}}
        shared["components"]["responses"] = {
            "Created": {"description": "created", "links": {"self": {"$ref": "#/components/links/Self"}}}}
        shared["paths"]["/users/{id}/roles"]["get"]["responses"]["201"] = {"$ref": "#/components/responses/Created"}
        for document in (inline, shared):
            gaps = read("openapi.json", json.dumps(document).encode())["gaps"]
            self.assertEqual(gaps, ["GET /users/{id}/roles: response links are not read"])
        self.register("identity")
        self.write("identity/openapi.json", json.dumps(inline))
        limits = " ".join(self.command("index")["limits"])
        self.assertIn("OpenAPI coverage incomplete", limits)
        self.assertIn("response links are not read", limits)

    def test_other_json_and_yaml_files_stay_plain_files(self):
        self.write("package.json", '{"name": "web", "dependencies": {}}')
        self.write("settings.yaml", "name: web\n")
        self.write("broken.json", "\xff not utf-8")
        index = self.command("index")
        self.assertEqual(index["issues"], [])


class RelationTests(Fixture):
    def test_vocabulary_evidence_and_ownership(self):
        self.write("app.py", "from lib import helper\n\ndef run():\n    return helper()\n")
        self.write("lib.py", "def helper():\n    return 1\n")
        self.register("billing", depends=["root"])
        self.ws = self.ws  # registered with no team: add one through the manifest
        manifest = json.loads((self.root / ".atipspec/workspace.json").read_text(encoding="utf-8"))
        manifest["repositories"]["billing"]["teams"] = ["finance"]
        (self.root / ".atipspec/workspace.json").write_text(json.dumps(manifest), encoding="utf-8")
        from atipspec.harness.workspace import Workspace

        self.ws = Workspace.load(self.root)
        self.command("index")
        # A vocabulary term selects the stored types it covers.
        depends = self.command("graph", start="file:root:app.py", relation="depends_on", depth=1)
        kinds = {e["type"] for e in depends["edges"]}
        self.assertTrue({"imports"} <= kinds)
        for edge in depends["edges"]:
            self.assertEqual(edge["relation"], "depends_on")
            self.assertIn(edge["evidence"], ("confirmed", "inferred", "unknown"))
        imports = next(e for e in depends["edges"] if e["type"] == "imports")
        self.assertEqual(imports["evidence"], "confirmed")  # a resolved static import
        calls = [e for e in self.command("graph", start="file:root:app.py#run", relation="depends_on")["edges"]
                 if e["type"] == "calls"]
        self.assertTrue(calls and all(e["evidence"] == "inferred" for e in calls))
        owned = self.command("graph", start="repo:billing", relation="owned_by")["edges"]
        self.assertEqual([(e["target"], e["evidence"]) for e in owned], [("team:finance", "confirmed")])
        manifest_dep = self.command("graph", start="repo:billing", relation="depends_on")["edges"]
        self.assertEqual([e["target"] for e in manifest_dep], ["repo:root"])

    def test_javascript_calls_follow_imports_and_never_plain_text(self):
        self.write("web/price.ts", "export function total(xs) { return xs.length }\n")
        self.write("web/cart.ts", "import { total as sum } from './price'\nimport * as fmt from './format'\n"
                                  "export const view = () => sum([1]) + fmt.money(2)\n")
        self.write("web/format.ts", "export function money(x) { return x }\n")
        self.write("web/other.ts", "// total(1) is mentioned in a comment only\nexport const x = 1\n")
        self.command("index")
        calls = {(e["source"], e["target"]): e for e in
                 self.command("graph", start="file:root:web/cart.ts", relation="depends_on")["edges"]
                 if e["type"] == "calls"}
        self.assertIn(("file:root:web/cart.ts", "file:root:web/price.ts#total"), calls)
        self.assertIn(("file:root:web/cart.ts", "file:root:web/format.ts#money"), calls)
        self.assertTrue(all(e["evidence"] == "inferred" for e in calls.values()))
        other = self.command("graph", start="file:root:web/other.ts", direction="out")["edges"]
        self.assertFalse([e for e in other if e["type"] == "calls"])
