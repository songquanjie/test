import json
from pathlib import Path

from examkit import agent
from examkit.cli import main

RESULTS = Path(__file__).resolve().parents[1] / "results" / "statistics.json"


def test_demo_reproduces_published_values_without_model(monkeypatch, capsys):
    def unexpected(*args):
        raise AssertionError("offline demo accessed provider credentials")

    monkeypatch.setattr(agent, "read_config", unexpected)
    assert main(["demo", "--json"]) == 0
    demo = json.loads(capsys.readouterr().out)
    assert demo == json.loads(RESULTS.read_text(encoding="utf-8"))["demo"]
    assert demo["imported"] == demo["round_trip_matches"] == 100
    assert demo["unconfirmed_edit_blocked"] and demo["previous_export_preserved"]


def test_demo_isolated_from_existing_work(tmp_path, capsys):
    private = tmp_path / "private"
    private.mkdir()
    store = private / "review.sqlite3"
    store.write_bytes(b"keep this unchanged")
    assert main(["--work", str(private), "demo"]) == 0
    text = capsys.readouterr().out
    assert "虚构" in text and "100/100" in text
    assert store.read_bytes() == b"keep this unchanged"
    assert list(tmp_path.iterdir()) == [private]


def test_inspection_discloses_counts_only(pack, capsys, tmp_path):
    folder = pack(name="private-name")
    assert main(["inspect", "--input", str(folder), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "source": "input_template",
        "questions": 2,
        "matched_ids": 2,
        "unique_ids": 2,
        "filled_in_template": 0,
    }
    assert not (tmp_path / ".examkit").exists()


def test_count_only_nonempty_template_values(pack, capsys):
    folder = pack()
    path = folder / "答案模板.json"
    template = json.loads(path.read_bytes())
    template["答案"][0]["查询语句"] = "private answer"
    template["答案"][1]["查询语句"] = "   "
    path.write_text(json.dumps(template), encoding="utf-8")
    assert main(["inspect", "--input", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "模板已填 1 项" in out
    assert "private answer" not in out


def test_invalid_pack_no_identifiers_in_report(pack, capsys):
    folder = pack()
    path = folder / "题目.json"
    rows = json.loads(path.read_bytes())
    rows[0]["题号"] = "private-identifier"
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert main(["inspect", "--input", str(folder), "--json"]) == 1
    out, err = capsys.readouterr()
    assert not out and "private-identifier" not in err
    assert "核对未通过" in err
