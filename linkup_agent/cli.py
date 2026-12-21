"""Command line: linkup-agent run QUERY [--effort low|medium] [--schema FILE] [--data FILE] [--out FILE]"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import pathlib
import sys

import jsonschema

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


class _BadInput(ValueError):
    pass


def _read_json(path: pathlib.Path | None, what: str):
    if path is None:
        return None
    try:
        return json.loads(path.read_text())
    except OSError as exc:
        raise _BadInput(f"cannot read the {what} file {path}: {exc.strerror}") from exc
    except ValueError as exc:
        raise _BadInput(f"the {what} file {path} is not valid JSON: {exc}") from exc


def _inputs(args) -> tuple[dict | None, list | None]:
    schema, rows = _read_json(args.schema, "schema"), _read_json(args.data, "data")
    if schema is not None:
        try:
            if not isinstance(schema, dict):
                raise _BadInput(f"the schema file {args.schema} must hold a JSON object")
            jsonschema.validators.validator_for(schema).check_schema(schema)
        except jsonschema.SchemaError as exc:
            raise _BadInput(f"the schema file {args.schema} is not a valid JSON Schema: {exc.message}") from exc
    if rows is not None and not (isinstance(rows, list) and all(isinstance(r, dict) for r in rows)):
        raise _BadInput(f"the data file {args.data} must hold a list of rows, each a JSON object")
    return schema, rows


def main(argv: list[str] | None = None, *, linkup=None, model=None) -> int:
    args = _parser().parse_args(argv)
    if args.effort not in EFFORTS:
        print(f"error: effort must be one of {', '.join(EFFORTS)}", file=sys.stderr)
        return 2
    try:
        schema, rows = _inputs(args)
    except _BadInput as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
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
