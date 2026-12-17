import json

from examkit.cli import main
from examkit.formats import UNSUPPORTED


def test_complete_cli(pack, tmp_path, monkeypatch, capsys):
    assert main(["status"]) == 1
    assert main(["init", "--input", str(pack(name=""))]) == 0
    assert main(["name", "测试姓名"]) == 0
    assert main(["status", "--pending"]) == 0
    assert main(["check"]) == 1
    assert main(["assess", "T000", "--online"]) == 0
    assert main(["assess", "no-such-id"]) == 1
    assert main(["record", "T000", "--unsupported"]) == 0
    values = iter(["e", "草稿", "q"])
    monkeypatch.setattr("builtins.input", lambda _: next(values))
    assert main(["review"]) == 0
    assert main(["check"]) == 1
    values = iter(["c", "c"])
    assert main(["review"]) == 0
    assert main(["check"]) == 0
    assert main(["export", "--out", "results.json"]) == 0
    result = json.loads((tmp_path / "results.json").read_bytes())
    assert result["答案"][1]["查询语句"] == UNSUPPORTED
    assert result["答案"][0]["查询语句"] == "草稿"
    text = tmp_path / "draft.txt"
    text.write_bytes("修改后的草稿\n".encode("utf-8"))
    assert main(["record", "T000", "--file", str(text)]) == 0
    assert main(["check"]) == 1
    values = iter(["c"])
    assert main(["review", "T000"]) == 0
    assert main(["export", "--out", "results.json", "--replace"]) == 0
    assert "修改后的草稿" in (tmp_path / "results.json").read_text(encoding="utf-8")
    assert "配置未填完整" in capsys.readouterr().out
