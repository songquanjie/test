"""Chinese CLI. The only network-capable command is assess ID --online."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from .formats import UNSUPPORTED, InputError
from .workspace import Item, Workspace, initialize, workspace


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="examkit", description="本地答卷管理与复核")
    root.add_argument(
        "--work", type=Path, default=Path(".examkit"), help="工作目录，默认 .examkit"
    )
    commands = root.add_subparsers(required=True, dest="cmd")
    demo = commands.add_parser("demo", help="用内置的虚构样本离线验证导出流程")
    demo.add_argument("--json", action="store_true", help="仅输出可比对的统计数据")
    inspect = commands.add_parser("inspect", help="只读核对输入题包，输出汇总数量")
    inspect.add_argument("--input", type=Path, required=True)
    inspect.add_argument("--json", action="store_true", help="仅输出汇总数据")
    start = commands.add_parser("init", help="导入一份新参赛包")
    start.add_argument(
        "--input", type=Path, required=True, help="包含题目、答案模板、参赛包的目录"
    )
    start.add_argument("--name", help="选手名称，也可稍后设置")
    commands.add_parser("name", help="设置选手名称").add_argument("name")
    status = commands.add_parser("status", help="查看进度")
    status.add_argument("--pending", action="store_true", help="列出所有未确认题号")
    review = commands.add_parser("review", help="交互复核，默认依次打开未确认题")
    review.add_argument("id", nargs="?", help="可指定单题，包括已经确认的题目")
    assess = commands.add_parser("assess", help="分析单题的表述，不更改答案")
    assess.add_argument("id")
    assess.add_argument(
        "--online",
        action="store_true",
        help="明确同意将本题题干发给 .env 中指定的服务商进行分类",
    )
    save = commands.add_parser("record", help="从文本文件录入一题草稿，或手工选择固定答案")
    save.add_argument("id")
    source = save.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="UTF-8 纯文本文件，末尾单个换行符视作文件结尾")
    source.add_argument("--unsupported", action="store_true", help="明确选择无法转换的固定答案")
    commands.add_parser("check", help="检查完整性与导出格式，不生成文件")
    export = commands.add_parser("export", help="检查并导出 JSON")
    export.add_argument("--out", type=Path, required=True)
    export.add_argument("--replace", action="store_true", help="允许替换已有的输出文件")
    return root


def printable(text: str) -> str:
    # Do not allow terminal escape sequences from imported documents.
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "�", text)


def show_status(store: Workspace, pending: bool = False) -> None:
    items = store.all_items()
    counts = Counter(x.stage for x in items)
    print(
        f"共 {len(items)} 题　已确认 {counts['已确认']}　待复核 {counts['待复核']}　未作答 {counts['未作答']}"
    )
    if pending:
        for item in items:
            if not item.confirmed:
                print(item.id, item.stage)


def display(item: Item, online: bool = False) -> None:
    from .agent import assess

    print(f"\n[{item.id}] {item.stage}\n{printable(item.text)}")
    print("\n".join(assess(item, online=online)))
    if item.answer:
        print("本地答案　" + printable(item.answer))


def review(store: Workspace, key: str | None) -> None:
    ids = [key] if key else [x.id for x in store.all_items() if not x.confirmed]
    if not ids:
        print("全部题目已确认。可以运行 check。")
        return
    for i, qid in enumerate(ids, 1):
        item = store.get(qid)
        if item.confirmed and not key:
            continue
        print(f"\n本轮 {i}/{len(ids)}", end="")
        display(item)
        while True:
            op = input("[e]录入 [u]无法转换 [c]确认当前答案 [s]跳过 [q]退出 > ").lower().strip()
            if op == "q":
                return
            if op == "s":
                break
            if op in {"e", "u"}:
                value = UNSUPPORTED if op == "u" else input("请输入一行答案（留空取消）> ")
                if not value.strip():
                    continue
                store.record(item, value)
                item = store.get(qid)
                print("草稿已保存　" + printable(item.answer))
            elif op == "c":
                try:
                    store.record(item, item.answer, confirm=True)
                except InputError as exc:
                    print(exc)
                    if store.get(qid).revision != item.revision:
                        raise
                else:
                    print("已确认。")
                    break
            else:
                print("请使用菜单中的字母。")


def run(args: argparse.Namespace) -> None:
    if args.cmd in {"demo", "inspect"}:
        from .reports import demo_report, inspect_pack, render

        result = demo_report() if args.cmd == "demo" else inspect_pack(args.input)
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))
        return
    if args.cmd == "init":
        n = initialize(args.input, args.work, args.name)
        print(f"导入成功，共 {n} 题。已有答案按草稿处理。")
        return
    with workspace(args.work) as store:
        if args.cmd == "name":
            store.rename(args.name)
            print("选手名称已更新。")
        elif args.cmd == "status":
            show_status(store, args.pending)
        elif args.cmd == "review":
            review(store, args.id)
            show_status(store)
        elif args.cmd == "assess":
            display(store.get(args.id), args.online)
        elif args.cmd == "record":
            item = store.get(args.id)
            value = UNSUPPORTED
            if not args.unsupported:
                value = (
                    args.file.read_bytes()
                    .decode("utf-8-sig")
                    .removesuffix("\n")
                    .removesuffix("\r")
                )
                if not value.strip():
                    raise InputError("输入文件为空，原有内容未修改。")
            store.record(item, value)
            print(f"草稿已保存，请运行 review {item.id} 核对并确认。")
        elif args.cmd == "check":
            sheet, data = store.build()
            print(f"结构检查通过，共 {len(sheet.answers)} 题，{len(data)} 字节。未验证答案语义。")
        elif args.cmd == "export":
            size = store.export(args.out, replace=args.replace)
            print(f"已导出到 {args.out}，共 {size} 字节。未上传至任何网站。")


def main(argv: list[str] | None = None) -> int:
    try:
        run(parser().parse_args(argv))
    except InputError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\n已退出，保存过的进度会保留。", file=sys.stderr)
        return 130
    except (OSError, sqlite3.Error, UnicodeError, ValueError) as exc:
        print(
            f"无法读写或解析数据（{type(exc).__name__}），请检查文件、编码、目录和权限。",
            file=sys.stderr,
        )
        return 2
    return 0
