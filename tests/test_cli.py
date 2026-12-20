import json

from linkup_agent import cli
from tests.fakes import FakeLinkup, FakeModel
from tests.test_loop import NAME_SCHEMA, stripe_setup


def test_cli_writes_result_json(tmp_path):
    schema_file = tmp_path / "schema.json"
    schema_file.write_text(json.dumps(NAME_SCHEMA))
    out_file = tmp_path / "result.json"
    linkup, model = stripe_setup()
    code = cli.main(
        ["run", "Who is the CTO of Stripe?", "--effort", "low", "--schema", str(schema_file), "--out", str(out_file), "--trace-dir", str(tmp_path / "runs"), "--today", "2026-12-20"],
        linkup=linkup,
        model=model,
    )
    assert code == 0
    result = json.loads(out_file.read_text())
    assert result["output"]["structured"] == {"name": None}


def test_cli_rejects_unknown_effort(tmp_path, capsys):
    code = cli.main(["run", "q", "--effort", "ultra"], linkup=FakeLinkup(), model=FakeModel({}))
    assert code == 2
    assert "effort" in capsys.readouterr().err
