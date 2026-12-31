#!/usr/bin/env python3
"""Keep the dropdown options in issue forms in sync with taxonomy.json.

The YAML files contain marker comments around generated option lists.  This
script only rewrites lines between those markers; prose and form structure stay
hand-editable.  Run it after adding a subject, material type, project type or
licence:

    python3 scripts/sync_templates.py
    python3 scripts/sync_templates.py --check
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / ".github" / "ISSUE_TEMPLATE"

START_RE = re.compile(r"^(\s*)# BEGIN AUTO:([a-z_]+)\s*$")
END_RE = re.compile(r"^(\s*)# END AUTO:([a-z_]+)\s*$")

SOURCE_KEYS = {
    "subjects": ("subjects", "label"),
    "material_types": ("material_types", "label"),
    "project_types": ("project_types", "label"),
    "licenses": ("licenses", "label"),
}


class MissingEndMarker(Exception):
    pass


def load_values() -> dict[str, list[str]]:
    taxonomy_path = ROOT / "config" / "taxonomy.json"
    with taxonomy_path.open(encoding="utf-8") as handle:
        taxonomy = json.load(handle)
    values: dict[str, list[str]] = {}
    for marker, (key, field) in SOURCE_KEYS.items():
        entries = taxonomy.get(key)
        if not isinstance(entries, list) or not entries:
            raise SystemExit(f"config/taxonomy.json 缺少 {key}")
        values[marker] = [entry[field] for entry in entries]
    return values


def render(text: str, values: dict[str, list[str]], filename: str) -> str:
    original_had_newline = text.endswith("\n")
    lines = text.splitlines()
    output: list[str] = []
    index = 0
    while index < len(lines):
        start_match = START_RE.match(lines[index])
        if not start_match:
            output.append(lines[index])
            index += 1
            continue

        indent, marker = start_match.groups()
        if marker not in values:
            raise SystemExit(f"{filename}: 未知的自动生成标记 {marker}")
        output.append(lines[index])
        end_index = index + 1
        while end_index < len(lines):
            end_match = END_RE.match(lines[end_index])
            if end_match:
                if end_match.group(2) != marker or end_match.group(1) != indent:
                    raise SystemExit(f"{filename}: 标记 {marker} 的结束行不匹配")
                break
            end_index += 1
        else:
            raise SystemExit(f"{filename}: 标记 {marker} 缺少结束行")

        for value in values[marker]:
            # JSON strings are valid YAML double-quoted scalars and avoid
            # ambiguities around Chinese punctuation and colons.
            output.append(f"{indent}- {json.dumps(value, ensure_ascii=False)}")
        output.append(lines[end_index])
        index = end_index + 1

    rendered = "\n".join(output)
    if original_had_newline:
        rendered += "\n"
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="仅检查，不写文件")
    args = parser.parse_args()

    values = load_values()
    templates = sorted(TEMPLATE_DIR.glob("*.yml")) + sorted(TEMPLATE_DIR.glob("*.yaml"))
    # Avoid duplicates when a file matches both globs (not normally possible).
    templates = list(dict.fromkeys(templates))
    if not templates:
        print("没有找到 .github/ISSUE_TEMPLATE/*.yml", file=sys.stderr)
        return 1

    changed: list[Path] = []
    for path in templates:
        relative = path.relative_to(ROOT)
        source = path.read_text(encoding="utf-8")
        rendered = render(source, values, str(relative))
        if rendered != source:
            changed.append(path)
            if not args.check:
                path.write_text(rendered, encoding="utf-8")

    if args.check:
        if changed:
            print("以下 Issue 表单的选项与 taxonomy.json 不一致：", file=sys.stderr)
            for path in changed:
                print(f"  - {path.relative_to(ROOT)}", file=sys.stderr)
            print("请运行 python3 scripts/sync_templates.py 并提交更新。", file=sys.stderr)
            return 1
        print("Issue 表单选项与 taxonomy.json 一致。")
        return 0

    if changed:
        for path in changed:
            print(f"已更新 {path.relative_to(ROOT)}")
    else:
        print("没有需要更新的表单。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
