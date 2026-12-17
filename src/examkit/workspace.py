"""One private SQLite workspace per package. Drafts never silently become final."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from .formats import (
    Entry,
    InputError,
    Sheet,
    compare_ids,
    encode_sheet,
    read_pack,
    validate_answer,
)

DATABASE = "review.sqlite3"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Item:
    id: str
    text: str
    answer: str
    signature: str
    revision: int

    @property
    def confirmed(self) -> bool:
        return bool(self.answer.strip()) and self.signature == digest(self.answer)

    @property
    def stage(self) -> str:
        if self.confirmed:
            return "已确认"
        return "待复核" if self.answer.strip() else "未作答"


def initialize(folder: Path, work: Path, name: str | None = None) -> int:
    questions, template = read_pack(folder)
    texts = {q.id: q.text for q in questions}
    ids = [entry.id for entry in template.answers]
    work.mkdir(parents=True, exist_ok=True)
    db = work / DATABASE
    try:
        db.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        raise InputError("工作目录已有答卷。请直接继续复核，或用 --work 切换目录。") from None
    try:
        with closing(sqlite3.connect(db)) as con, con:
            con.execute("CREATE TABLE info (name TEXT, package TEXT, ids TEXT)")
            con.execute(
                "INSERT INTO info VALUES (?, ?, ?)",
                (
                    (name if name is not None else template.name).strip(),
                    template.package,
                    json.dumps(ids),
                ),
            )
            con.execute(
                """CREATE TABLE items (
                    id TEXT PRIMARY KEY, text TEXT NOT NULL, answer TEXT NOT NULL,
                    signature TEXT DEFAULT '', revision INTEGER DEFAULT 0
                )"""
            )
            con.executemany(
                "INSERT INTO items (id, text, answer) VALUES (?, ?, ?)",
                [(e.id, texts[e.id], e.answer) for e in template.answers],
            )
    except Exception:
        db.unlink(missing_ok=True)
        raise
    return len(ids)


@contextmanager
def workspace(work: Path):
    db = work / DATABASE
    if not db.is_file():
        raise InputError("请先执行 init，或检查 --work 指定的工作目录。")
    with closing(sqlite3.connect(db)) as con:
        yield Workspace(con)


class Workspace:
    def __init__(self, con: sqlite3.Connection):
        self.con = con

    def all_items(self) -> list[Item]:
        return [Item(*row) for row in self.con.execute("SELECT * FROM items ORDER BY rowid")]

    def get(self, key: str) -> Item:
        row = self.con.execute("SELECT * FROM items WHERE id=?", (key,)).fetchone()
        if row is None:
            raise InputError("找不到该题号。")
        return Item(*row)

    def rename(self, name: str) -> None:
        if not name.strip():
            raise InputError("选手名称不能为空。")
        with self.con:
            self.con.execute("UPDATE info SET name=?", (name.strip(),))

    def record(self, item: Item, value: str, *, confirm: bool = False) -> None:
        if confirm:
            validate_answer(value)
        with self.con:
            cursor = self.con.execute(
                """UPDATE items SET answer=?, signature=?, revision=revision+1
                   WHERE id=? AND revision=?""",
                (value, digest(value) if confirm else "", item.id, item.revision),
            )
            if cursor.rowcount != 1:
                raise InputError("此题已被其他窗口修改，请重新打开，避免覆盖。")

    def build(self) -> tuple[Sheet, bytes]:
        """Check a consistent snapshot and project only the fields allowed for export."""
        with self.con:
            self.con.execute("BEGIN")
            name, package, raw_ids = self.con.execute("SELECT * FROM info").fetchone()
            items = self.all_items()
        ids = json.loads(raw_ids)
        errors = compare_ids(ids, [x.id for x in items])
        if not name.strip():
            errors.append("缺少选手名称，使用 name 命令设置。")
        pending = [x.id for x in items if not x.confirmed]
        if pending:
            errors.append(f"尚有 {len(pending)} 题未确认：" + "、".join(pending))
        for item in items:
            if item.answer.strip():
                try:
                    validate_answer(item.answer)
                except InputError as exc:
                    errors.append(f"{item.id} {exc}")
        if errors:
            raise InputError("\n".join(errors))
        answers = {x.id: x.answer for x in items}
        sheet = Sheet(
            选手名称=name,
            参赛包编号=package,
            答案=[Entry(题号=k, 查询语句=answers[k]) for k in ids],
        )
        return sheet, encode_sheet(sheet)

    def export(self, target: Path, *, replace: bool = False) -> int:
        if target.suffix.lower() != ".json" or target.is_symlink():
            raise InputError("请提供普通的 .json 输出路径。")
        if target.exists() and not replace:
            raise InputError("文件已存在，请更换路径或指定 --replace。")
        sheet, data = self.build()
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        temp = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            if Sheet.model_validate_json(temp.read_bytes()) != sheet:
                raise InputError("写入后校验未通过。")
            if replace:
                os.replace(temp, target)
            else:
                # Hard link creation is exclusive even if a second process just exported.
                os.link(temp, target)
        finally:
            temp.unlink(missing_ok=True)
        return len(data)
