"""Command line: linkup-agent run QUERY [--effort low|medium] [--schema FILE] [--data FILE] [--out FILE]"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import pathlib
import sys

from .config import EFFORTS
from .loop import run


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="linkup-agent", description="Research agent whose only web tools are Linkup /search and /fetch.")
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="research one task")
    r.add_argument("query")
    r.add_argument("--effort", default="medium", help=f"one of: {', '.join(EFFORTS)}")
    r.add_argument("--schema", type=pathlib.Path, help="JSON Schema file for the answer")
    r.add_argument("--data", type=pathlib.Path, help="JSON file with a list of rows to enrich")
    r.add_argument("--out", type=pathlib.Path, help="write the result JSON here as well as to stdout")
    r.add_argument("--trace-dir", default="runs")
    r.add_argument("--today", type=dt.date.fromisoformat, help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None, *, linkup=None, model=None) -> int:
    args = _parser().parse_args(argv)
    if args.effort not in EFFORTS:
        print(f"error: effort must be one of {', '.join(EFFORTS)}", file=sys.stderr)
        return 2
    schema = json.loads(args.schema.read_text()) if args.schema else None
    rows = json.loads(args.data.read_text()) if args.data else None
    result = asyncio.run(
        run(args.query, effort=args.effort, output_schema=schema, input={"data": rows} if rows else None,
            linkup=linkup, model=model, trace_dir=args.trace_dir, today=args.today)
    )
    text = json.dumps(result.to_dict(), indent=1, ensure_ascii=False)
    if args.out:
        args.out.write_text(text)
    print(text)
    return {"completed": 0, "partial": 3}.get(result.status, 1)


if __name__ == "__main__":
    raise SystemExit(main())
