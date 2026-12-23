import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPEN = re.compile(r"<elementaryPath\b")
CLOSE = re.compile(r"</elementaryPath\s*>")
PATH_ID = re.compile(r'\bid\s*=\s*"([^"]*)"')
END = re.compile(r'^(\s*)<(start|stop)([A-Z][A-Za-z]*Ref)\b[^>]*\bref\s*=\s*"([^"]*)"')
HAS = re.compile(r"<predefined(?:Start|Stop)Area\b")
TAGS = ("stablingRef", "platformRef", "boundaryRef")
MOVE = """        <predefinedTrainMovement id="{pid}">
          <runningTimes>
            <runningTime id="0" time="100">
              <trainFormationCharacteristicRefs>
                <trainFormationCharacteristicRef ref="1" />
              </trainFormationCharacteristicRefs>
            </runningTime>
            <runningTime id="1" time="100">
              <trainFormationCharacteristicRefs>
                <trainFormationCharacteristicRef ref="1" />
              </trainFormationCharacteristicRefs>
            </runningTime>
            <runningTime id="2" time="100">
              <trainFormationCharacteristicRefs>
                <trainFormationCharacteristicRef ref="1" />
              </trainFormationCharacteristicRefs>
            </runningTime>
            <runningTime id="3" time="100">
              <trainFormationCharacteristicRefs>
                <trainFormationCharacteristicRef ref="1" />
              </trainFormationCharacteristicRefs>
            </runningTime>
            <runningTime id="4" time="100">
              <trainFormationCharacteristicRefs>
                <trainFormationCharacteristicRef ref="1" />
              </trainFormationCharacteristicRefs>
            </runningTime>
          </runningTimes>
          <predefinedStartArea ref="{start}" />
          <predefinedStopArea ref="{stop}" />
        </predefinedTrainMovement>"""


def local(tag):
    return tag.rsplit("}", 1)[-1]


def norm_ref(ref):
    return str(int(ref)) if ref.isdigit() else ref


def choose_point(area_id, points):
    if not points:
        return None, "no stoppingPointRef"
    if len(points) == 1:
        return points[0], None
    for point in points:
        if norm_ref(point) == norm_ref(area_id or ""):
            return point, None
    return None, f"stoppingPointRefs ({', '.join(points)}) differ from id={area_id}"


def load_areas(path):
    index = {}
    for area in ET.parse(path).iter():
        if local(area.tag) != "stoppingArea":
            continue
        area_id, points, refs = area.get("id"), [], []
        for child in list(area.iter())[1:]:
            name, ref = local(child.tag), child.get("ref")
            if not ref:
                continue
            if name == "stoppingPointRef" and ref not in points:
                points.append(ref)
            elif name in TAGS:
                refs.append((name, ref))
        point, problem = choose_point(area_id, points)
        for name, ref in refs:
            bucket = index.setdefault((name, norm_ref(ref)), [])
            if not any(item[0] == area_id for item in bucket):
                bucket.append((area_id, point, problem))
    return index


def lookup(index, tag, ref, path_id, side, warnings):
    hits = index.get((tag, norm_ref(ref)))
    if not hits:
        warnings.append(f"id={path_id} {side} {tag} ref={ref} not found in stoppingAreas")
    elif len(hits) > 1:
        warnings.append(
            f"id={path_id} {side} {tag} ref={ref} matches several stoppingAreas: "
            + ", ".join(item[0] for item in hits)
        )
    elif hits[0][1] is None:
        warnings.append(
            f"id={path_id} {side} {tag} ref={ref} in stoppingArea id={hits[0][0]} {hits[0][2]}"
        )
    else:
        return hits[0][1]
    return None


def ends(buf):
    start = stop = stop_at = None
    for i, line in enumerate(buf):
        m = END.match(line)
        if not m:
            continue
        kind, tag = m.group(2), m.group(3)[0].lower() + m.group(3)[1:]
        if kind == "start" and start is None:
            start = (tag, m.group(4))
        elif kind == "stop" and stop is None:
            stop, stop_at = (tag, m.group(4)), i
    return start, stop, stop_at


def one(index, end, path_id, side, warnings):
    return lookup(index, end[0], end[1], path_id, side, warnings) if end else None


def process(lines, areas):
    out, warnings, movements = [], [], []
    count = {"filled": 0, "blank": 0}
    skipped, no_stop = [], []
    buf = path_id = None
    for line in lines:
        if buf is None:
            if OPEN.search(line):
                found = PATH_ID.search(line)
                path_id, buf = (found.group(1) if found else "?"), [line]
            else:
                out.append(line)
            continue
        buf.append(line)
        if not CLOSE.search(line):
            continue
        start, stop, stop_at = ends(buf)
        start_point, stop_point = (
            one(areas, start, path_id, "start", warnings),
            one(areas, stop, path_id, "stop", warnings),
        )
        movements.append((path_id, start_point, stop_point))
        if any(HAS.search(item) for item in buf):
            status, block = "skipped", buf
        elif stop_at is None:
            status, block = "no_stop", buf
        else:
            if start is None:
                warnings.append(f"id={path_id} has no start ref")
            indent = re.match(r"\s*", buf[stop_at]).group(0)
            eol = "\r\n" if buf[stop_at].endswith("\r\n") else "\n"
            added = [
                f'{indent}<predefinedStartArea ref="{start_point or ""}" />{eol}',
                f'{indent}<predefinedStopArea ref="{stop_point or ""}" />{eol}',
            ]
            block = buf[: stop_at + 1] + added + buf[stop_at + 1 :]
            status = "filled" if start_point and stop_point else "blank"
        out.extend(block)
        if status in count:
            count[status] += 1
        elif status == "skipped":
            skipped.append(path_id)
        else:
            no_stop.append(path_id)
        buf = path_id = None
    if buf is not None:
        out.extend(buf)
        warnings.append(f"elementaryPath id={path_id} has no closing tag, skipped")
    return out, count["filled"], count["blank"], skipped, no_stop, warnings, movements


def movement_xml(movements):
    body = "\n".join(
        MOVE.format(pid=pid, start=start or "", stop=stop or "")
        for pid, start, stop in movements
    )
    gap = "\n" if body else ""
    return (
        "<U500SystemDatabase>\n  <services>\n    <movementElements>\n"
        "      <passengerExchangeConfigurations />\n      <predefinedTrainMovements>\n"
        f"{body}{gap}      </predefinedTrainMovements>\n    </movementElements>\n"
        "  </services>\n</U500SystemDatabase>\n"
    )


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "WHL1GZ_Services.xml"
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_name(src.stem + "_new.xml")
    areas_path = src.resolve().parent / "stoppingAreas.xml"
    if not areas_path.exists():
        sys.exit(f"missing file: {areas_path}")
    areas = load_areas(areas_path)
    movements_path = areas_path.with_name("movementElements.whl1.xml")
    with open(src, encoding="utf-8-sig", newline="") as f:
        lines = f.read().splitlines(keepends=True)
    out, filled, blank, skipped, no_stop, warnings, movements = process(lines, areas)
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.writelines(out)
    with open(movements_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(movement_xml(movements))
    print(f"input: {src}")
    print(f"services: {dst}")
    print(f"movements: {movements_path}")
    print(f"movement count: {len(movements)}")
    print(f"paths filled: {filled}")
    print(f"paths left blank: {blank}")
    if skipped:
        print(f"already had the two lines, skipped: {len(skipped)} -> id {', '.join(skipped)}")
    if no_stop:
        print(f"no stop ref, not inserted: {len(no_stop)} -> id {', '.join(no_stop)}")
    if warnings:
        print("check:")
        for item in warnings:
            print(f"  - {item}")


if __name__ == "__main__":
    main()
