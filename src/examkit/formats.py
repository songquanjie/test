"""Read only the provided files, preserve original text, and enforce the local contract."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

MAX_BYTES = 8_000_000
UNSUPPORTED = "该需求不能直接转换为FOFA搜索语句"


class InputError(ValueError):
    """Safe to show on the terminal. Never include raw file contents or secrets."""


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Question(StrictModel):
    id: str = Field(alias="题号", pattern=r"^[A-Za-z0-9_-]{1,80}$")
    text: str = Field(alias="自然语言输入", min_length=1)

    @field_validator("text")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("blank question")
        return value


class Entry(StrictModel):
    id: str = Field(alias="题号", pattern=r"^[A-Za-z0-9_-]{1,80}$")
    answer: str = Field(alias="查询语句")


class Sheet(StrictModel):
    name: str = Field(alias="选手名称")
    package: str = Field(alias="参赛包编号", min_length=1)
    answers: list[Entry] = Field(alias="答案", min_length=1)


def unique_keys(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for k, v in pairs:
        if k in result:
            raise InputError("JSON 中存在重复字段，请检查原文件。")
        result[k] = v
    return result


def parse(text: str, label: str) -> Any:
    try:
        return json.loads(text.lstrip("\ufeff"), object_pairs_hook=unique_keys)
    except json.JSONDecodeError as exc:
        raise InputError(f"{label} 的 JSON 有误，第 {exc.lineno} 行第 {exc.colno} 列。") from None


def read_text(path: Path) -> str:
    if path.suffix.lower() != ".docx":
        return path.read_text(encoding="utf-8-sig")
    try:
        document = Document(str(path))
        if document.tables:
            raise InputError("仅支持正文为 JSON 或纯文本的 Word 文件，请检查表格。")
        return "\n".join(p.text for p in document.paragraphs).lstrip("\ufeff")
    except (KeyError, BadZipFile, XMLSyntaxError, PackageNotFoundError, ValueError) as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError(f"无法解析 Word 文件 {path.name}。") from None


def pick(folder: Path, stem: str, ext: str) -> Path:
    found = [p for suffix in (ext, "docx") if (p := folder / f"{stem}.{suffix}").is_file()]
    if len(found) != 1:
        raise InputError(f"请在输入目录只放一份 {stem}.{ext} 或 {stem}.docx。")
    return found[0]


def compare_ids(expected: list[str], actual: list[str]) -> list[str]:
    errors = []
    for label, ids in (("题目", expected), ("答案", actual)):
        duplicates = sorted(k for k, count in Counter(ids).items() if count > 1)
        if duplicates:
            errors.append(f"{label}重复题号 " + ", ".join(duplicates))
    for label, diff in (
        ("缺少题号", set(expected) - set(actual)),
        ("未知题号", set(actual) - set(expected)),
    ):
        if diff:
            errors.append(label + " " + ", ".join(sorted(diff)))
    return errors


def read_pack(folder: Path) -> tuple[list[Question], Sheet]:
    q = pick(folder, "题目", "json")
    a = pick(folder, "答案模板", "json")
    meta = pick(folder, "参赛包", "txt")
    raw = parse(read_text(q), q.name)
    if not isinstance(raw, list) or not raw:
        raise InputError("题目必须是非空的 JSON 数组。")
    try:
        questions = [Question.model_validate(item) for item in raw]
        sheet = Sheet.model_validate(parse(read_text(a), a.name))
    except ValidationError as exc:
        loc = exc.errors(include_input=False)[0]["loc"]
        raise InputError("题目或模板字段不符合约定，请检查 " + ".".join(map(str, loc))) from None
    package = read_text(meta).strip().splitlines()
    if not package or not package[0].strip() or package[0].strip() != sheet.package:
        raise InputError("模板与参赛包编号不一致。")
    errors = compare_ids([x.id for x in questions], [x.id for x in sheet.answers])
    if errors:
        raise InputError("\n".join(errors))
    return questions, sheet


def validate_answer(value: str) -> None:
    if not value.strip():
        raise InputError("答案为空。")
    if "\x60\x60\x60" in value or re.search(r"(?m)^\s*~~~", value):
        raise InputError("请去掉 Markdown 代码围栏。")
    if value.strip().rstrip("。.!！") == UNSUPPORTED and value != UNSUPPORTED:
        raise InputError("固定答案应与规定原文完全一致，不能附加标点或空格。")
    if re.search(r"(?m)^\s*(?:解释|解析|备选|候选|说明|答案)\s*[:：]", value):
        raise InputError("请只保留一条最终答案，去除附加说明。")
    if any(ord(ch) < 32 and ch not in "\n\r\t" for ch in value):
        raise InputError("答案含非法控制字符。")


def encode_sheet(sheet: Sheet) -> bytes:
    text = sheet.model_dump_json(by_alias=True, indent=2) + "\n"
    data = text.encode("utf-8")
    if len(data) > MAX_BYTES:
        raise InputError(f"文件超过 {MAX_BYTES:,} 字节上限。")
    if Sheet.model_validate_json(data) != sheet:
        raise InputError("导出数据与工作副本不一致。")
    return data
