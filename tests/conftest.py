import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_model(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for var in ("LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def pack(tmp_path):
    def create(n: int = 2, name: str = "测试选手") -> Path:
        path = tmp_path / "input"
        path.mkdir(exist_ok=True)
        ids = [f"T{i:03d}" for i in range(n)]
        questions = [{"题号": qid, "自然语言输入": "请确认图书分类。"} for qid in ids]
        template = {
            "选手名称": name,
            "参赛包编号": "training",
            "答案": [{"题号": qid, "查询语句": ""} for qid in reversed(ids)],
        }
        for label, data in [("题目", questions), ("答案模板", template)]:
            (path / f"{label}.json").write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8-sig"
            )
        (path / "参赛包.txt").write_text("training\n2026-01-01", encoding="utf-8")
        return path

    return create
