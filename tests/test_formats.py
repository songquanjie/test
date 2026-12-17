import json

import pytest
from docx import Document

from examkit import formats
from examkit.formats import (
    UNSUPPORTED,
    InputError,
    compare_ids,
    parse,
    read_pack,
    validate_answer,
)


def test_word_and_json_are_equivalent(pack):
    folder = pack()
    expected = read_pack(folder)
    for file in folder.iterdir():
        if file.suffix == ".docx":
            continue
        doc = Document()
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            doc.add_paragraph(line)
        doc.save(file.with_suffix(".docx"))
        file.unlink()
    assert read_pack(folder) == expected


def test_same_count_is_not_enough(pack):
    folder = pack()
    path = folder / "答案模板.json"
    sheet = json.loads(path.read_bytes())
    sheet["答案"][1] = sheet["答案"][0]
    path.write_text(json.dumps(sheet), encoding="utf-8")
    with pytest.raises(InputError) as err:
        read_pack(folder)
    assert "重复题号" in str(err.value) and "缺少题号" in str(err.value)
    assert "未知题号" in str(compare_ids(["A"], ["B"]))


def test_missing_or_conflicting_pack(pack):
    folder = pack()
    (folder / "参赛包.txt").write_text("different", encoding="utf-8")
    with pytest.raises(InputError, match="编号"):
        read_pack(folder)
    (folder / "参赛包.txt").unlink()
    with pytest.raises(InputError, match="参赛包"):
        read_pack(folder)


@pytest.mark.parametrize("text", ['{"a":0,"a":1}', "[]\n[]", "{"])
def test_malformed_json(text):
    with pytest.raises(InputError):
        parse(text, "test")


@pytest.mark.parametrize("value", ["", " ", "~~~", "解释：备注", UNSUPPORTED + "。", "a\x00b"])
def test_reject_invalid_answers(value):
    with pytest.raises(InputError):
        validate_answer(value)
    validate_answer(UNSUPPORTED)


def test_size_counts_bytes_not_characters(pack, monkeypatch):
    _, template = read_pack(pack())
    template.answers[0].answer = "中文"
    data = formats.encode_sheet(template)
    monkeypatch.setattr(formats, "MAX_BYTES", len(data))
    assert formats.encode_sheet(template) == data
    template.answers[0].answer += "a"
    with pytest.raises(InputError, match="上限"):
        formats.encode_sheet(template)


def test_malformed_entries(pack):
    folder = pack()
    (folder / "题目.json").write_text('[{"题号":3}]', encoding="utf-8")
    with pytest.raises(InputError, match="字段"):
        read_pack(folder)
