"""Offline workspace microbenchmarks. Each scenario runs in a fresh Python process."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from atipspec.harness.context import Budget, context
from atipspec.harness.memory import remember
from atipspec.harness.dashboard import query
from atipspec.harness.graph import search, walk
from atipspec.harness.index import refresh
from atipspec.harness.monitor import Screen, read_view
from atipspec.harness.store import connect, emit, monitor, transaction
from atipspec.harness.workspace import MANIFEST, Workspace, local, save
from atipspec.trust import canonical, digest
from tests.enterprise_workspace import ROOT, scratch, workspace_temp

COUNTS = (1, 5, 20, 100)


def timed(func, *args, **kwargs):
    start = time.perf_counter_ns()
    result = func(*args, **kwargs)
    return (time.perf_counter_ns() - start) / 1e6, result


def stats(values):
    samples = sorted(values)
    return {f"p{q}": round(samples[math.ceil(q * len(samples) / 100) - 1], 4) for q in (50, 95)}


def peak_mib():
    try:
        import resource
    except ImportError:
        return None
    scale = 1024**2 if sys.platform == "darwin" else 1024
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale, 2)


def fingerprint(db, snapshot):
    rows = [snapshot]
    for sql in (
        "SELECT id,sha FROM files ORDER BY id",
        "SELECT * FROM nodes ORDER BY id",
        "SELECT * FROM edges ORDER BY owner,source,target,type",
    ):
        rows.extend(tuple(row) for row in db.execute(sql))
    return digest(canonical({"graph": rows}))


def populate(root, count, size):
    ws = Workspace.initialize(root)
    names = ["root", *(f"svc{n:03}" for n in range(1, count))]
    for n, name in enumerate(names):
        base = root if n == 0 else root / name
        if n:
            base.mkdir()
            ws.repos[name] = {"path": name, "depends": [names[n - 1]]}
        for i in range(size):
            text = f"def invoice{n:03}x{i}(subtotal):\n    return subtotal + {i}\n"
            (base / f"service{i}.py").write_bytes(text.encode())
    save(local(root, MANIFEST), ws.config)
    ws = Workspace.load(root)
    for n, name in enumerate(names):
        # One requirement per repository, linked to its first module, so context has knowledge to select.
        remember(ws, {"id": f"invoices-{name}", "kind": "requirement", "scope": "workspace", "state": "current",
                      "text": f"Invoices of {name} round subtotals to cents before tax.",
                      "links": [{"type": "implemented-by", "to": f"file:{name}:service0.py"}]})
    return names


def full_load_tokens(root):
    """What reading every indexed file would cost, with the same byte-based estimate as context."""
    total = 0
    for path in root.rglob("*"):
        if path.is_file() and ".atipspec" not in path.parts[len(root.parts):-1] and path.suffix in (".py", ".json"):
            total += path.stat().st_size
    return (total + 2) // 3


def measure(root, count, size):
    names = populate(root, count, size)

    def boot():
        workspace = Workspace.load(root)
        with connect(workspace) as db:
            db.execute("SELECT COUNT(*) FROM files").fetchone()
        return workspace

    startup, ws = timed(boot)
    with connect(ws) as db:
        cold, full = timed(refresh, db, ws)
        path = ws.repository(names[-1]) / "service0.py"
        path.write_bytes(path.read_bytes().replace(b"+ 0", b"+ 9"))
        delta, inc = timed(refresh, db, ws)
        if inc["modified"] != [f"file:{names[-1]}:service0.py"]:
            raise ValueError("Unexpected change set")
        expected = fingerprint(db, inc["snapshot"])
        rebuild, rebuilt = timed(refresh, db, ws, rebuild=True)
        if expected != fingerprint(db, rebuilt["snapshot"]):
            raise ValueError("Incremental and full graphs differ")
        known = {("repo:" + names[i], "repo:" + names[i - 1]) for i in range(1, count)}
        found = {
            (e["source"], e["target"])
            for name in names
            for e in walk(db, "repo:" + name, relation="depends")["edges"]
        }
        warm_queries, first_queries, hits = [], [], 0
        uncached, cached, packets = [], [], []
        for n in range(20):
            repo = n % count
            term = f"invoice{repo:03}x{n % size}"
            key = f"file:{names[repo]}:service{n % size}.py#{term}"
            with transaction(db, write=True):
                # Cold refers to the application expansion cache, never to the OS page cache.
                db.execute("DELETE FROM cache")
                latency, result = timed(search, db, term, limit=1)
                first_queries.append(latency)
                hits += int(bool(result and result[0]["id"] == key))
                warm_queries.append(timed(search, db, term, limit=1)[0])
                for bucket, hit in [(uncached, False), (cached, True)]:
                    elapsed, packet = timed(context, db, ws, term)
                    if packet["cache_hit"] != hit:
                        raise ValueError("Unexpected context cache state")
                    bucket.append(elapsed)
                packets.append(packet["estimated_tokens"])
        status_ms = []
        for _ in range(20):
            def status():
                refresh(db, ws)
                return monitor(db)

            status_ms.append(timed(status)[0])
        full_tokens = full_load_tokens(root)
        delivered = sum(packets) / len(packets)

        def batch():
            with transaction(db, write=True):
                for i in range(500):
                    emit(db, "benchmark.tick", sample=i)

        batch_ms, _ = timed(batch)
        view = read_view(db)
        assert view is not None
        screen = Screen()
        terminal, web = [], []
        for _ in range(20):
            cursor = view["sequence"]
            emit(db, "benchmark.tick")
            start = time.perf_counter_ns()
            view = read_view(db, cursor)
            assert view is not None
            screen.render(view, (120, 36))
            terminal.append((time.perf_counter_ns() - start) / 1e6)

            def dashboard_frame(cursor=cursor):
                return json.dumps(query(root, "/events", {"after": [str(cursor)]}))

            web.append(timed(dashboard_frame)[0])
        wall, cpu = time.perf_counter(), time.process_time()
        for _ in range(4):
            time.sleep(0.25)
            if read_view(db, view["sequence"]) is not None:
                raise ValueError("Idle monitor emitted activity")
            screen.render(view, (120, 36))
        idle_cpu = 100 * (time.process_time() - cpu) / (time.perf_counter() - wall)
        logical_bytes = (
            db.execute("PRAGMA page_size").fetchone()[0] * db.execute("PRAGMA page_count").fetchone()[0]
        )
        wal = local(root, ".atipspec/index.db-wal")
        wal_bytes = wal.stat().st_size if wal.exists() else 0
    return {
        "repositories": count,
        "files": full["files"],
        "fts5": full["fts5"],
        "startup_ms": round(startup, 3),
        "index_ms": round(cold, 3),
        "rebuild_ms": round(rebuild, 3),
        "incremental_ms": round(delta, 3),
        "equivalent": True,
        "missed_dependencies": len(known - found),
        "known_dependencies": len(known),
        "precision_at_1": hits / 20,
        "search_first_ms": stats(first_queries),
        "search_repeat_ms": stats(warm_queries),
        "context_cold_ms": stats(uncached),
        "context_warm_ms": stats(cached),
        "status_ready_ms": stats(status_ms),
        "context_tokens_avg": round(delivered, 1),
        "full_load_tokens": full_tokens,
        "context_reduction_pct": round(100 * (1 - delivered / full_tokens), 2) if full_tokens else None,
        "batched_events_per_s": round(500000 / batch_ms),
        "terminal_render_ms": stats(terminal),
        "dashboard_payload_ms": stats(web),
        "idle_cpu_pct": round(idle_cpu, 3),
        "sqlite_bytes": logical_bytes,
        "state_bytes": local(root, ".atipspec/state.db").stat().st_size,
        "wal_bytes": wal_bytes,
        "peak_rss_mib": peak_mib(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=5, choices=range(1, 501), metavar="1..500")
    parser.add_argument("--counts", type=int, nargs="+", default=list(COUNTS))
    parser.add_argument("--single", type=int)
    args = parser.parse_args()
    if args.single:
        with workspace_temp() as folder:
            print(json.dumps(measure(Path(folder), args.single, args.files)))
        return
    results = []
    for count in args.counts:
        if shutil.disk_usage(scratch()).free < 128 * 1024**2:
            raise SystemExit("Insufficient free space")
        output = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "scripts.benchmark_workspace",
                "--files",
                str(args.files),
                "--single",
                str(count),
            ],
            cwd=ROOT,
            capture_output=True,
            timeout=1800,
            check=False,
        )
        if output.returncode:
            raise SystemExit(output.stderr.decode("utf-8", "replace"))
        row = json.loads(output.stdout)
        results.append(row)
        if (row["peak_rss_mib"] or 0) > 1024:
            raise SystemExit("Stopping before next scenario due to memory usage")
    print(
        json.dumps(
            {
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "logical_cpus": os.cpu_count(),
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "files_per_repository": args.files,
                "samples": 20,
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
