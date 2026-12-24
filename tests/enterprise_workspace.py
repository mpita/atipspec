"""Reproducible, offline checkout. No provider, Git writes, or personal settings."""

from pathlib import Path
from tempfile import TemporaryDirectory

from atipspec.harness.memory import remember
from atipspec.harness.service import execute
from atipspec.harness.workspace import Workspace, local, save

ROOT = Path(__file__).resolve().parents[1]
REPOS = {
    "project-context": ("architecture", []),
    "frontend": ("web", ["identity-service", "customer-service"]),
    "identity-service": ("security", []),
    "customer-service": ("backend", ["identity-service"]),
    "billing-service": ("finance", ["customer-service"]),
    "notification-service": ("messaging", ["billing-service"]),
}


def scratch():
    folder = local(ROOT, "build/local")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def workspace_temp():
    return TemporaryDirectory(dir=scratch(), prefix="lab-")


def permissions(ws, *names):
    return remember(
        ws,
        {
            "id": "user-access",
            "kind": "requirement",
            "scope": "workspace",
            "state": "current",
            "text": "User permissions include " + ", ".join(names) + ".",
            "links": [{"type": "decided-by", "to": "mem:identity"}],
        },
    )


def enterprise(root, *, incomplete=False):
    """Populate only a new directory, retaining any previous lab unrelated to this run."""
    root.mkdir()
    ws = Workspace.initialize(root)
    for name, (team, depends) in REPOS.items():
        absent = incomplete and name == "notification-service"
        partial = incomplete and name == "billing-service"
        repo = root / name
        if not absent:
            repo.mkdir()
        ws = ws.register(name, name, [team], depends, partial, name == "project-context")
        if absent or name == "project-context":
            continue
        if name == "frontend":
            save(repo / "package.json", {"name": "example-web", "private": True})
            (repo / "view.ts").write_bytes(b"export function display(name: string) { return name; }\n")
        else:
            (repo / "pyproject.toml").write_bytes(b"[project]\nname = 'example'\nversion = '0.1.0'\n")
            if name != "identity-service":
                (repo / "service.py").write_bytes(b"def ready():\n    return True\n")
    identity = root / "identity-service"
    signature = {"roles": "user_id -> list[str]"}
    save(identity / "contract.json", signature)
    (identity / "access.py").write_bytes(b"def roles(user_id):\n    return ['read', 'write'] if user_id else []\n")
    (identity / "test_access.py").write_bytes(
        b"import unittest\nfrom access import roles\n\nclass Access(unittest.TestCase):\n"
        b"    def test_allowed(self):\n        self.assertIn('read', roles('sample'))\n"
        b"    def test_granted(self):\n        self.assertEqual(roles('sample'), ['read', 'write'])\n"
        b"    def test_guest(self):\n        self.assertEqual(roles(None), [])\n"
    )

    def entity(key, kind, text, **rest):
        remember(ws, {"id": key, "scope": "workspace", "kind": kind, "state": "current", "text": text, **rest})

    entity("privacy", "constraint", "Keep personal data out of diagnostics.", scope="organization")
    entity("accounts", "domain", "Customer accounts", links=[{"type": "requires", "to": "mem:user-access"}])
    permissions(ws, "read", "write")
    entity(
        "identity",
        "decision",
        "Use Keycloak for authentication and login. External identity providers such as Microsoft Entra ID "
        "federate through Keycloak; replacing Keycloak needs a new decision.",
        claim="identity-provider",
        reason="Centralize identity for all services.",
        links=[{"type": "uses", "to": "mem:roles"}],
    )
    entity(
        "roles",
        "contract",
        "A user can query granted roles.",
        provider="identity-service",
        exports=signature,
        source="contract.json",
        requires={repo: signature for repo in ["frontend", "customer-service"]},
        links=[
            {"type": "implemented-by", "to": "file:identity-service:access.py#roles"},
            {"type": "tested-by", "to": "file:identity-service:test_access.py"},
        ],
    )
    entity("billing", "decision", "Invoices round to cents.", scope="repo:billing-service")
    return ws


if __name__ == "__main__":
    target = local(scratch(), "enterprise-workspace")
    if target.exists():
        raise SystemExit(f"Preserving existing lab at {target}. Use it directly.")
    workspace = enterprise(target)
    result = execute(workspace, "index")
    assert isinstance(result, dict)
    print(target)
    print(result["files"], "files", result["issues"], result["limits"])
