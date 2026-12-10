"""Command line: ``PYTHONPATH=src python -m umsf_eval {evaluate,benchmark,gate}``."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="umsf_eval", description=f"UMSF Incident Lab evaluation tools {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("evaluate", help="configuration comparison and sensitivity analysis (paper Table 5)")
    e.add_argument("--out", default="results/evaluation")
    e.add_argument("--seeds", type=int, default=5)
    b = sub.add_parser("benchmark", help="ingestion and as-of query timing, full scan versus indexed query")
    b.add_argument("--sizes", default="2024,20000,50000,100000,200000")
    b.add_argument("--repeats", type=int, default=3)
    b.add_argument("--out", default="results/benchmark")
    b.add_argument("--workdir", default=None)
    g = sub.add_parser("gate", help="evaluate the three-valued group gate for given counts")
    g.add_argument("--N", type=int, required=True)
    g.add_argument("--n", type=int, required=True)
    g.add_argument("--m", type=int, required=True)
    g.add_argument("--n-min", type=int, default=6)
    g.add_argument("--c-min", type=float, default=0.70)
    g.add_argument("--m-min", type=int, default=3)
    g.add_argument("--theta", type=float, default=0.30)
    a = ap.parse_args(argv)
    if a.cmd == "evaluate":
        from .evidence_eval import run
        res = run(a.out, n_seeds=a.seeds)
        print(f"wrote {a.out}/configuration_comparison.csv, gate_sensitivity.csv, runs.csv, REPORT.md "
              f"({len(res['summary'])} summary rows)")
        return 0
    if a.cmd == "benchmark":
        from .benchmark import run as bench
        res = bench([int(x) for x in a.sizes.split(",")], a.repeats, a.out, a.workdir)
        ok = all(r["states_identical"] for r in res["rows"])
        print(json.dumps(res["rows"], indent=1))
        return 0 if ok else 1
    if a.cmd == "gate":
        from .gate import GateParams, group_outcome
        p = GateParams(a.n_min, a.c_min, a.m_min, a.theta)
        print(group_outcome(a.n, a.m, a.N, p))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
