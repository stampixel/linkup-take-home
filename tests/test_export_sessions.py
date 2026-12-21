"""The session export changes key values and nothing else, and refuses to finish if a key is left."""

import json

from scripts.export_sessions import export


def test_only_the_key_is_replaced(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    (src / "sub").mkdir(parents=True)
    key = "lk_" + "A1b2C3d4" * 4
    line = json.dumps({"role": "user", "text": f"{key} here is my key", "note": "Zoë ✓"}, ensure_ascii=False)
    (src / "main.jsonl").write_text(line + "\n")
    (src / "sub" / "agent.jsonl").write_text('{"text": "no secret"}\n')
    (src / "s1" / "tool-results").mkdir(parents=True)
    (src / "s1" / "tool-results" / "long.txt").write_text(f"output with {key}")
    (src / "memory.md").write_text("not a session")
    counts = export(src, out, {"LINKUP_API_KEY": key})
    assert (out / "s1" / "tool-results" / "long.txt").read_text() == "output with [LINKUP_API_KEY removed]"
    assert (out / "main.jsonl").read_text() == line.replace(key, "[LINKUP_API_KEY removed]") + "\n"
    assert (out / "sub" / "agent.jsonl").read_text() == '{"text": "no secret"}\n'
    assert counts == {"files": 3, "replaced": 2} and not (out / "memory.md").exists()
