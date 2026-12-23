import argparse
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

OPEN = re.compile(r"<predefinedTrainMovement\b")
CLOSE = re.compile(r"</predefinedTrainMovement\s*>")
ATTR = re.compile(r'''\b(id|time)\s*=\s*(["'])(.*?)\2''')
MOVE_ID = re.compile(r'''\bid\s*=\s*(["'])(.*?)\1''')
RUN_TAG = re.compile(r"<runningTime\b[^>]*>")
TAG_RE = re.compile(
    r"<!--.*?-->|<\?.*?\?>|<!\[CDATA\[.*?\]\]>|<(/?)([A-Za-z_][\w:.\-]*)([^<>]*?)(/?)>",
    re.S,
)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def norm_ref(ref):
    if ref is None:
        return ""
    return str(int(ref)) if str(ref).isdigit() else str(ref)


def id_sort_key(key):
    return (0, int(key)) if str(key).isdigit() else (1, str(key))


def running_times(elem):
    found = []
    for node in elem.iter():
        if local(node.tag) != "runningTime":
            continue
        refs = []
        for child in node.iter():
            if local(child.tag) == "trainFormationCharacteristicRef":
                refs.append(child.get("ref") or "")
        found.append((node.get("id") or "", node.get("time") or "", tuple(refs)))
    return tuple(found)


def runs_by_id(elem):
    grouped = {}
    duplicate = []
    for run_id, run_time, refs in running_times(elem):
        key = norm_ref(run_id)
        if key in grouped:
            duplicate.append(key)
        grouped.setdefault(key, []).append((run_id, run_time, refs))
    return grouped, duplicate


def area_ref(elem, tag):
    for node in elem.iter():
        if local(node.tag) == tag:
            return node.get("ref") or ""
    return ""


def same_time(left, right):
    if left == right:
        return True
    try:
        return float(left) == float(right)
    except ValueError:
        return False


def repair_xml(text):
    out = []
    stack = []
    pos = 0
    for match in TAG_RE.finditer(text):
        name = match.group(2)
        if name is None or match.group(4):
            continue
        name = local(name)
        if not match.group(1):
            if name == "runningTime" and stack and stack[-1] == "runningTime":
                out.append(text[pos:match.start()])
                out.append("</runningTime>")
                pos = match.start()
                stack.pop()
            stack.append(name)
            continue
        if name not in stack:
            out.append(text[pos:match.start()])
            pos = match.end()
            continue
        missing = []
        while stack[-1] != name:
            missing.append(stack.pop())
        stack.pop()
        if missing:
            out.append(text[pos:match.start()])
            out.append("".join(f"</{item}>" for item in missing))
            pos = match.start()
    out.append(text[pos:])
    while stack and stack[-1] == "runningTime":
        out.append("</runningTime>")
        stack.pop()
    return "".join(out)


def read_xml(path):
    try:
        raw = path.read_bytes()
    except OSError as error:
        sys.exit(f"cannot read file: {path}\n{error}")
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
    try:
        return raw, raw.decode(encoding)
    except UnicodeDecodeError as error:
        sys.exit(f"cannot decode file as {encoding}: {path}\n{error}")


def load_file(path):
    groups = {}
    _, text = read_xml(path)
    text = repair_xml(text)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        rows = text.splitlines()
        line_no = error.position[0] if error.position else 1
        first = max(1, line_no - 2)
        last = min(len(rows), line_no + 2)
        context = "\n".join(f"{number:>6}: {rows[number - 1]}" for number in range(first, last + 1))
        sys.exit(f"cannot read XML: {path}\n{error}\n{context}")
    for elem in root.iter():
        if local(elem.tag) != "predefinedTrainMovement":
            continue
        groups.setdefault(norm_ref(elem.get("id")), []).append(elem)
    return {key: elems[-1] for key, elems in groups.items()}


def stamp(mtime):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime))


def join_ids(keys):
    return "、".join(keys) if keys else "无"


def describe(elem):
    lines = [
        f"    起点={area_ref(elem, 'predefinedStartArea')}",
        f"    终点={area_ref(elem, 'predefinedStopArea')}",
    ]
    rows = running_times(elem)
    if not rows:
        lines.append("    runningTime: 无")
    for run_id, run_time, refs in rows:
        formation = "、".join(refs) if refs else "无"
        lines.append(f"    runningTime id={run_id} time={run_time} 编组={formation}")
    return lines


def area_notes(old, new):
    notes = []
    old_start = area_ref(old, "predefinedStartArea")
    new_start = area_ref(new, "predefinedStartArea")
    old_stop = area_ref(old, "predefinedStopArea")
    new_stop = area_ref(new, "predefinedStopArea")
    if norm_ref(old_start) != norm_ref(new_start):
        notes.append(f"起点不同（老文件 {old_start}，新文件 {new_start}）")
    if norm_ref(old_stop) != norm_ref(new_stop):
        notes.append(f"终点不同（老文件 {old_stop}，新文件 {new_stop}）")
    return notes, old_start, old_stop, new_start, new_stop


def formation_notes(old, new):
    notes = []
    old_runs, _ = runs_by_id(old)
    new_runs, _ = runs_by_id(new)
    for key in sorted(set(old_runs) & set(new_runs), key=id_sort_key):
        old_refs = tuple(norm_ref(ref) for ref in old_runs[key][0][2])
        new_refs = tuple(norm_ref(ref) for ref in new_runs[key][0][2])
        if old_refs != new_refs:
            notes.append(f"runningTime id {key} 的编组引用不同")
    return notes


def apply_times(block, updates):
    def repl(match):
        tag = match.group(0)
        values = {item.group(1): item for item in ATTR.finditer(tag)}
        if "id" not in values or "time" not in values:
            return tag
        key = norm_ref(values["id"].group(3))
        if key not in updates:
            return tag
        time_attr = values["time"]
        return tag[: time_attr.start(3)] + updates[key] + tag[time_attr.end(3) :]

    return RUN_TAG.sub(repl, block)


def update_old_text(lines, old_map, new_map, expect):
    out = []
    buf = None
    sections = []
    only_old = []
    area_alerts = []
    updated_count = 0
    reminded = 0
    for line in lines:
        if buf is None:
            if OPEN.search(line):
                buf = [line]
            else:
                out.append(line)
            continue
        buf.append(line)
        if not CLOSE.search(line):
            continue
        head = []
        for piece in buf:
            head.append(piece)
            if ">" in piece:
                break
        found = MOVE_ID.search("".join(head))
        key = norm_ref(found.group(2) if found else "")
        old = old_map.get(key)
        new = new_map.get(key)
        if old is None or new is None:
            only_old.append(key)
            out.extend(buf)
            buf = None
            continue
        areas, old_start, old_stop, new_start, new_stop = area_notes(old, new)
        text = "".join(buf)
        if areas:
            area_alerts.append((key, old_start, old_stop, new_start, new_stop))
            out.append(text)
            lines_out = [
                f"走行 id {key}",
                "  结论: 走行 id 一致，但 predefinedStartArea 或 predefinedStopArea 不一致。未修改 time，请人工处理。",
                "  重点: " + "；".join(areas) + "。",
            ]
            lines_out.append("  老文件:")
            lines_out.extend(describe(old))
            lines_out.append("  新文件:")
            lines_out.extend(describe(new))
            sections.append("\n".join(lines_out))
            buf = None
            continue
        old_runs, _ = runs_by_id(old)
        new_runs, new_dup = runs_by_id(new)
        updates = {}
        changed = []
        kept = []
        for run_key in sorted(old_runs, key=id_sort_key):
            if run_key not in new_runs:
                kept.append(run_key)
                continue
            new_time = new_runs[run_key][-1][1]
            old_time = old_runs[run_key][0][1]
            updates[run_key] = new_time
            if not same_time(old_time, new_time):
                changed.append((run_key, old_time, new_time))
        if updates:
            text = apply_times(text, updates)
        if changed:
            updated_count += 1
        out.append(text)
        expect_missing = [str(number) for number in range(expect) if str(number) not in new_runs]
        extra_new = [run_key for run_key in new_runs if run_key not in old_runs]
        lines_out = [f"走行 id {key}", "  结论: 走行 id、起点、终点一致，已按新文件更新对得上的 time。老文件中没有被新文件覆盖的 runningTime 保持原值。"]
        formations = formation_notes(old, new)
        if formations:
            lines_out.append("  差异: " + "；".join(formations) + "。仍更新对得上的 time。")
        if new_dup:
            lines_out.append("  新文件中 runningTime id 重复: " + join_ids(new_dup) + "。采用该 id 的最后一条 time。")
        lines_out.append("  老文件:")
        lines_out.extend(describe(old))
        lines_out.append("  新文件:")
        lines_out.extend(describe(new))
        if changed:
            lines_out.append("  已更新 time:")
            for run_key, old_time, new_time in changed:
                lines_out.append(f"    id {run_key}: {old_time} -> {new_time}")
        else:
            lines_out.append("  已核对的 time 与老文件相同，结果中的数值不变。")
        if kept:
            lines_out.append("  新文件没有这些 runningTime id，老文件原 time 保留: " + join_ids(kept))
        if expect_missing:
            lines_out.append(
                f"  提醒: 新文件缺少 runningTime id {join_ids(expect_missing)}"
                f"（参考值为 {expect}）。对得上的 time 已更新。"
            )
            reminded += 1
        if extra_new:
            lines_out.append("  提醒: 新文件有而老文件没有的 runningTime id: " + join_ids(extra_new) + "。未写入老文件。")
        sections.append("\n".join(lines_out))
        buf = None
    if buf is not None:
        out.extend(buf)
    return "".join(out), sections, only_old, area_alerts, updated_count, reminded


def missing_old_section(new_map, old_map):
    lines = ["重点提醒: 以下走行在新文件中有，老文件中没有。未写入老文件。"]
    keys = [key for key in sorted(new_map, key=id_sort_key) if key not in old_map]
    if not keys:
        lines.append("  无")
        return "\n".join(lines), 0
    for key in keys:
        elem = new_map[key]
        lines.append(f"  走行 id {key}（新文件中的 id={elem.get('id')}）")
        lines.extend(describe(elem))
    return "\n".join(lines), len(keys)


def area_section(alerts):
    lines = ["重点提醒: 以下走行的 id 一致，但 predefinedStartArea 或 predefinedStopArea 与老文件不一致。未修改 time，请人工处理。"]
    if not alerts:
        lines.append("  无")
        return "\n".join(lines), 0
    for key, old_start, old_stop, new_start, new_stop in alerts:
        lines.append(f"  走行 id {key}")
        lines.append(f"    老文件 起点={old_start} 终点={old_stop}")
        lines.append(f"    新文件 起点={new_start} 终点={new_stop}")
    return "\n".join(lines), len(alerts)


def log_text(old_path, new_path, old_mtime, new_mtime, expect, sections, only_old, area_text, missing_old, updated_count, reminded, missing_count, area_count):
    lines = [
        "规则: 第一个文件是老文件（完整底稿），第二个文件是新文件（部分数据）。",
        "走行 id、predefinedStartArea、predefinedStopArea 都一致时，才把对得上的 runningTime time 写入老文件。起止区域不一致时不改 time，写入日志由人工处理。新文件不修改。",
        f"参考条数: {expect}（新文件应有 runningTime id "
        + join_ids([str(number) for number in range(expect)])
        + "；缺少时仍更新已有 time）",
        f"老文件: {old_path}    修改时间 {stamp(old_mtime)}",
        f"新文件: {new_path}    修改时间 {stamp(new_mtime)}",
        "",
        area_text,
        "",
        missing_old,
        "",
        "两边都有的走行:",
        "",
        "\n\n".join(sections) if sections else "  无",
        "",
        "只有老文件有的走行（新文件未包含，原样保留）: " + join_ids(only_old),
        "",
        f"合计: 对照并处理 {updated_count} 条，起止区域不一致 {area_count} 条，"
        f"老文件缺少的走行 {missing_count} 条，"
        f"新文件缺号提醒 {reminded} 条，只有老文件有的走行 {len(only_old)} 条",
        "",
    ]
    return "\n".join(lines)


def write_old(path, text, raw):
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
    payload = text.encode(encoding)
    if encoding == "utf-8" and raw.startswith(b"\xef\xbb\xbf"):
        payload = b"\xef\xbb\xbf" + payload
    path.write_bytes(payload)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("old")
    parser.add_argument("new")
    parser.add_argument("--expect", type=int, default=5)
    parser.add_argument("--log")
    args = parser.parse_args()
    if args.expect < 0:
        sys.exit("expect must be 0 or greater")
    old_path = Path(args.old)
    new_path = Path(args.new)
    for path in (old_path, new_path):
        if not path.is_file():
            sys.exit(f"missing file: {path}")
    if old_path.resolve() == new_path.resolve():
        sys.exit("old and new files must be different")
    log_path = Path(args.log) if args.log else old_path.resolve().parent / "movementElements.merge.log"
    if log_path.resolve() in {old_path.resolve(), new_path.resolve()}:
        sys.exit(f"refusing to overwrite an input file: {log_path}")
    old_mtime = old_path.stat().st_mtime
    new_mtime = new_path.stat().st_mtime
    old_map = load_file(old_path)
    new_map = load_file(new_path)
    raw, text = read_xml(old_path)
    lines = text.splitlines(keepends=True)
    updated, sections, only_old, area_alerts, updated_count, reminded = update_old_text(
        lines, old_map, new_map, args.expect
    )
    area_text, area_count = area_section(area_alerts)
    missing_old, missing_count = missing_old_section(new_map, old_map)
    write_old(old_path, updated, raw)
    log_path.write_text(
        log_text(
            old_path, new_path, old_mtime, new_mtime, args.expect, sections, only_old, area_text,
            missing_old, updated_count, reminded, missing_count, area_count,
        ),
        encoding="utf-8",
        newline="\n",
    )
    print(f"old: {old_path}")
    print(f"new: {new_path}")
    print(f"updated: {old_path}")
    print(f"movements updated: {updated_count}")
    print(f"area mismatches: {area_count}")
    print(f"movements missing from old: {missing_count}")
    print(f"runningTime shortfalls noted: {reminded}")
    print(f"log: {log_path}")


if __name__ == "__main__":
    main()
