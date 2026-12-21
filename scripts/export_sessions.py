"""Copy this project's Claude Code sessions into sessions/, unedited except that API key values are replaced.

    uv run python -m scripts.export_sessions

Run it last, because the session it copies is still growing while you work. Read the result before you publish it: the
transcripts hold everything typed in the session, including the account email that Claude Code adds as context.
"""

from __future__ import annotations

import pathlib
import re


def export(source: pathlib.Path, target: pathlib.Path, secrets: dict[str, str]) -> dict:
    files = replaced = 0
    # Long tool outputs are kept in tool-results/*.txt, outside the transcript that refers to them.
    for f in sorted([*source.rglob("*.jsonl"), *source.glob("*/tool-results/*.txt")]):
        text = f.read_text(errors="surrogateescape")
        for name, value in secrets.items():
            replaced += text.count(value)
            text = text.replace(value, f"[{name} removed]")
        if any(v in text for v in secrets.values()):
            raise RuntimeError(f"a key is still in {f}")
        out = target / f.relative_to(source)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, errors="surrogateescape")
        files += 1
    return {"files": files, "replaced": replaced}


def main() -> None:
    root = pathlib.Path(__file__).resolve().parents[1]
    secrets = {}
    for line in (root / ".env").read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            name, value = line.split("=", 1)
            value = value.strip().strip("\"'")
            if len(value) >= 12:
                secrets[name.strip()] = value
    source = pathlib.Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root))
    print(export(source, root / "sessions", secrets), "->", root / "sessions")


if __name__ == "__main__":
    main()
