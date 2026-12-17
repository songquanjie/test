import json
import os

import pytest

from examkit.formats import UNSUPPORTED, InputError
from examkit.workspace import initialize, workspace


def test_round_trip_100(pack, tmp_path):
    original = pack(100)
    work = tmp_path / "work"
    assert initialize(original, work) == 100
    value = '中文 "原文"\n第二行 \\ 末尾'
    with workspace(work) as db:
        for item in db.all_items():
            db.record(item, value + item.id, confirm=True)
    with workspace(work) as db:
        out = tmp_path / "答案.json"
        assert db.export(out) == out.stat().st_size
        data = json.loads(out.read_bytes())
        assert set(data) == {"选手名称", "参赛包编号", "答案"}
        assert data["参赛包编号"] == "training"
        assert len(data["答案"]) == 100
        for i, row in enumerate(data["答案"]):
            qid = f"T{99 - i:03d}"
            assert row == {"题号": qid, "查询语句": value + qid}
        with pytest.raises(InputError, match="已存在"):
            db.export(out)


def test_no_overwrite_and_resume(pack, tmp_path):
    original = pack(1)
    initialize(original, tmp_path)
    with workspace(tmp_path) as db:
        previous = db.get("T000")
        db.record(previous, "图书", confirm=True)
        assert db.get("T000").confirmed
        with pytest.raises(InputError, match="其他窗口"):
            db.record(previous, "覆盖")
    with pytest.raises(InputError, match="已有答卷"):
        initialize(original, tmp_path)
    with workspace(tmp_path) as db:
        current = db.get("T000")
        assert current.answer == "图书"
        db.record(current, "另一本")
        assert db.get("T000").stage == "待复核"
        with pytest.raises(InputError, match="未确认"):
            db.build()


def test_failed_write_preserves_previous(pack, tmp_path, monkeypatch):
    initialize(pack(1), tmp_path)
    previous = tmp_path / "previous.json"
    previous.write_bytes(b"prior")

    def fail(*_):
        raise OSError("simulated")

    with workspace(tmp_path) as db:
        db.record(db.get("T000"), UNSUPPORTED, confirm=True)
        monkeypatch.setattr(os, "replace", fail)
        with pytest.raises(OSError, match="simulated"):
            db.export(previous, replace=True)
        assert previous.read_bytes() == b"prior"
        assert not list(tmp_path.glob("*.tmp"))


def test_no_name_incomplete_and_deleted_entries(pack, tmp_path):
    initialize(pack(name=""), tmp_path)
    with workspace(tmp_path) as db:
        with pytest.raises(InputError, match="选手名称"):
            db.build()
        db.rename("学生")
        with pytest.raises(InputError, match="未确认"):
            db.export(tmp_path / "no.json")
        assert not (tmp_path / "no.json").exists()
        with db.con:
            db.con.execute("DELETE FROM items")
        with pytest.raises(InputError, match="缺少题号"):
            db.build()


def test_modified_answer_cannot_keep_confirmation(pack, tmp_path):
    initialize(pack(1), tmp_path)
    with workspace(tmp_path) as db:
        db.record(db.get("T000"), "A", confirm=True)
        with db.con:
            db.con.execute("UPDATE items SET answer='B'")
        assert not db.get("T000").confirmed
        with pytest.raises(InputError):
            db.build()
