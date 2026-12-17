"""Read-only template counts and an isolated public demo on fictional library records."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .formats import InputError, read_pack
from .workspace import initialize, workspace


def inspect_pack(folder: Path) -> dict:
    """Report the supplied template, never infer current progress or a score from it."""
    try:
        questions, sheet = read_pack(folder)
    except InputError:
        raise InputError("题包核对未通过。请在本地检查文件、包编号及题号。") from None
    return {
        "source": "input_template",
        "questions": len(questions),
        "unique_ids": len({q.id for q in questions}),
        "matched_ids": len(sheet.answers),
        "filled_in_template": sum(bool(x.answer.strip()) for x in sheet.answers),
    }


def demo_report() -> dict:
    """Exercise real I/O using only this fixed fixture. Never open a personal workspace."""
    from .agent import assess

    with TemporaryDirectory(prefix="examkit-example-") as tmp:
        root = Path(tmp)
        work = root / "workspace"
        ids = [f"BOOK-{n:03d}" for n in range(1, 101)]
        questions = [{"题号": key, "自然语言输入": f"核对馆藏 {key} 的书名。"} for key in ids]
        questions[0]["自然语言输入"] = "请推荐最好的图书。"
        # Pre-written strings test escaping and order, not answer generation.
        entries = [
            {"题号": key, "查询语句": f'书目 "{key}"\n馆藏\\借阅'} for key in reversed(ids)
        ]
        template = {"选手名称": "离线演示", "参赛包编号": "library-demo", "答案": entries}
        for label, data in (("题目", questions), ("答案模板", template)):
            (root / f"{label}.json").write_text(json.dumps(data), encoding="utf-8")
        (root / "参赛包.txt").write_text("library-demo", encoding="utf-8")
        count = initialize(root, work)
        with workspace(work) as db:
            hints = assess(db.get(ids[0]))
            if not any("评价标准" in line for line in hints):
                raise InputError("演示未识别预期的模糊表述。")
            for item in db.all_items():
                db.record(item, item.answer, confirm=True)
        target = root / "sample.json"
        with workspace(work) as db:
            size = db.export(target)
            snapshot = target.read_bytes()
            data = json.loads(snapshot)
            if data != template:
                raise InputError("演示导出后，字段、内容或顺序发生变化。")
            db.record(db.get(ids[0]), "修改后的草稿")
            try:
                db.export(target, replace=True)
            except InputError as exc:
                if "未确认" not in str(exc):
                    raise
            else:
                raise InputError("演示中未确认的修改意外通过了检查。")
            if target.read_bytes() != snapshot:
                raise InputError("演示中旧文件被改写。")
        return {
            "source": "synthetic_library",
            "imported": count,
            "round_trip_matches": len(data["答案"]),
            "export_bytes": size,
            "local_ambiguity_flag": True,
            "unconfirmed_edit_blocked": True,
            "previous_export_preserved": True,
        }


def render(result: dict) -> str:
    if result["source"] == "input_template":
        return "\n".join(
            [
                "输入模板核对 · 仅读取原件",
                f"题目 {result['questions']} 道，唯一题号 {result['unique_ids']} 个，"
                f"模板匹配 {result['matched_ids']} 个。",
                f"模板已填 {result['filled_in_template']} 项。此项不代表网站提交进度。",
            ]
        )
    return "\n".join(
        [
            "离线演示 · 虚构图书数据",
            f"导入    {result['imported']} 条预填样本，题目和模板顺序相反",
            "复核    识别出“最好的图书”缺少评价标准",
            f"回读    {result['round_trip_matches']}/{result['imported']} 条内容及顺序一致"
            f"（{result['export_bytes']:,} 字节）",
            "拦截    修改一条已确认记录后，拒绝导出未确认的新版本",
            "保护    上一次导出的文件逐字节保持不变",
            "以上仅验证软件流程，不计算笔试成绩。",
        ]
    )
