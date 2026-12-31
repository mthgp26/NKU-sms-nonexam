#!/usr/bin/env python3
"""Build the site catalog and the auto-generated README section.

Source of truth for each accepted item is ``data/records/*.json``.  The script
is deterministic: running it twice without changing records produces byte-
identical output.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# Allow direct execution: python3 scripts/build_catalog.py
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    CATALOG_END,
    CATALOG_PATH,
    CATALOG_START,
    README_PATH,
    RECORDS_DIR,
    ROOT,
    ArchiveError,
    id_map,
    load_site_config,
    load_taxonomy,
    markdown_escape,
    term_label,
)

README_MAX_ROWS = 40


def load_records() -> list[dict[str, Any]]:
    if not RECORDS_DIR.exists():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(RECORDS_DIR.glob("*.json")):
        try:
            with path.open(encoding="utf-8") as handle:
                record = json.load(handle)
        except (OSError, json.JSONDecodeError) as error:
            raise ArchiveError(f"无法读取 {path.relative_to(ROOT)}: {error}") from error
        record["_path"] = str(path.relative_to(ROOT))
        records.append(record)
    return records


def validate_record(record: dict[str, Any], taxonomy: dict[str, Any]) -> None:
    kind = record.get("kind")
    if kind not in {"pdf", "project"}:
        raise ArchiveError(f"{record.get('_path')}: kind 必须是 pdf 或 project")
    subject_ids = id_map(taxonomy["subjects"])
    subject = record.get("subject")
    if subject not in subject_ids:
        raise ArchiveError(f"{record.get('_path')}: 未知科目 {subject!r}")
    if not isinstance(record.get("title"), str) or not record["title"].strip():
        raise ArchiveError(f"{record.get('_path')}: 缺少 title")
    if not isinstance(record.get("issue"), int) or record["issue"] <= 0:
        raise ArchiveError(f"{record.get('_path')}: issue 必须是正整数")
    if record.get("id") != f"{kind}-{record['issue']}":
        raise ArchiveError(f"{record.get('_path')}: id 应为 {kind}-{record['issue']}")
    if not isinstance(record.get("publishedAt"), str) or not record["publishedAt"]:
        raise ArchiveError(f"{record.get('_path')}: 缺少 publishedAt")
    if not isinstance(record.get("contributor"), str) or not record["contributor"]:
        raise ArchiveError(f"{record.get('_path')}: 缺少 contributor")

    if kind == "pdf":
        if record.get("type") not in id_map(taxonomy["material_types"]):
            raise ArchiveError(f"{record.get('_path')}: 未知资料类型 {record.get('type')!r}")
        if record.get("license") not in id_map(taxonomy["licenses"]):
            raise ArchiveError(f"{record.get('_path')}: 未知许可 {record.get('license')!r}")
        if not re.fullmatch(r"unknown|\d{4}-\d{4}-[0-3]", str(record.get("term", ""))):
            raise ArchiveError(f"{record.get('_path')}: term 格式不正确")
        if not re.fullmatch(r"v(?:[1-9]|[1-9]\d)", str(record.get("version", ""))):
            raise ArchiveError(f"{record.get('_path')}: version 格式不正确")
        filename = record.get("filename")
        if not isinstance(filename, str) or not filename.endswith(".pdf"):
            raise ArchiveError(f"{record.get('_path')}: filename 必须以 .pdf 结尾")
        if "/" in filename or "\\" in filename:
            raise ArchiveError(f"{record.get('_path')}: filename 不能包含路径")
        for field in ("url", "releaseTag"):
            if not isinstance(record.get(field), str) or not record[field]:
                raise ArchiveError(f"{record.get('_path')}: 缺少 {field}")
        if not isinstance(record.get("bytes"), int) or record["bytes"] <= 0:
            raise ArchiveError(f"{record.get('_path')}: bytes 必须为正整数")
        if not re.fullmatch(r"[0-9a-f]{64}", str(record.get("sha256", ""))):
            raise ArchiveError(f"{record.get('_path')}: sha256 格式不正确")
    else:
        if record.get("projectType") not in id_map(taxonomy["project_types"]):
            raise ArchiveError(f"{record.get('_path')}: 未知项目类型 {record.get('projectType')!r}")
        if not isinstance(record.get("url"), str) or not record["url"].startswith(
            "https://github.com/"
        ):
            raise ArchiveError(f"{record.get('_path')}: project url 不正确")
        if not isinstance(record.get("description"), str) or not record["description"].strip():
            raise ArchiveError(f"{record.get('_path')}: 缺少 description")


def build_catalog(
    taxonomy: dict[str, Any], site: dict[str, Any] | None = None
) -> dict[str, Any]:
    records = load_records()
    for record in records:
        validate_record(record, taxonomy)

    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise ArchiveError("data/records 中存在重复的 id")
    issue_ids = [record["issue"] for record in records]
    if len(issue_ids) != len(set(issue_ids)):
        raise ArchiveError("同一个 Issue 生成了多条记录")

    subject_map = id_map(taxonomy["subjects"])
    material_type_map = id_map(taxonomy["material_types"])
    project_type_map = id_map(taxonomy["project_types"])
    license_map = id_map(taxonomy["licenses"])

    seen_filenames: set[str] = set()
    seen_project_urls: set[str] = set()
    for record in records:
        if record["kind"] == "pdf":
            if record["filename"] in seen_filenames:
                raise ArchiveError(f"PDF 标准文件名重复：{record['filename']}")
            seen_filenames.add(record["filename"])
        else:
            if record["url"] in seen_project_urls:
                raise ArchiveError(f"项目仓库重复：{record['url']}")
            seen_project_urls.add(record["url"])

    clean_records: list[dict[str, Any]] = []
    for record in records:
        clean = {key: value for key, value in record.items() if not key.startswith("_")}
        subject = subject_map[clean["subject"]]
        if clean["kind"] == "pdf":
            type_entry = material_type_map[clean["type"]]
            clean["kindLabel"] = "PDF 资料"
            clean["typeLabel"] = type_entry["label"]
            clean["typeCode"] = type_entry["code"]
            clean["subjectLabel"] = subject["label"]
            clean["subjectCode"] = subject["code"]
            clean["termLabel"] = term_label(clean["term"])
            clean["licenseLabel"] = license_map[clean["license"]]["label"]
        else:
            type_entry = project_type_map[clean["projectType"]]
            clean["kindLabel"] = "GitHub 项目"
            clean["typeLabel"] = type_entry["label"]
            clean["typeCode"] = type_entry["code"]
            clean["subjectLabel"] = subject["label"]
            clean["subjectCode"] = subject["code"]
            clean["termLabel"] = "—"
            license_value = clean.get("license")
            clean["licenseLabel"] = license_map.get(license_value, {}).get(
                "label", license_value or "以仓库为准"
            )
        clean_records.append(clean)

    clean_records.sort(key=lambda item: (item["publishedAt"], item["id"]), reverse=True)

    subject_counts: dict[str, int] = {entry["id"]: 0 for entry in taxonomy["subjects"]}
    subject_material_counts: dict[str, int] = {entry["id"]: 0 for entry in taxonomy["subjects"]}
    subject_project_counts: dict[str, int] = {entry["id"]: 0 for entry in taxonomy["subjects"]}
    material_type_counts = {entry["id"]: 0 for entry in taxonomy["material_types"]}
    project_type_counts = {entry["id"]: 0 for entry in taxonomy["project_types"]}
    for item in clean_records:
        subject_counts[item["subject"]] += 1
        if item["kind"] == "pdf":
            subject_material_counts[item["subject"]] += 1
            material_type_counts[item["type"]] += 1
        else:
            subject_project_counts[item["subject"]] += 1
            project_type_counts[item["projectType"]] += 1

    updated_at = clean_records[0]["publishedAt"] if clean_records else None
    material_count = sum(1 for item in clean_records if item["kind"] == "pdf")
    project_count = sum(1 for item in clean_records if item["kind"] == "project")
    used_subjects = sum(1 for count in subject_counts.values() if count)

    catalog = {
        "meta": {
            "schemaVersion": 1,
            "generatedBy": "scripts/build_catalog.py",
            "updatedAt": updated_at,
            "itemCount": len(clean_records),
            "materialCount": material_count,
            "projectCount": project_count,
            "subjectCount": used_subjects,
        },
        "subjects": [
            {
                **entry,
                "count": subject_counts[entry["id"]],
                "materialCount": subject_material_counts[entry["id"]],
                "projectCount": subject_project_counts[entry["id"]],
            }
            for entry in taxonomy["subjects"]
        ],
        "materialTypes": [
            {**entry, "count": material_type_counts[entry["id"]]}
            for entry in taxonomy["material_types"]
        ],
        "projectTypes": [
            {**entry, "count": project_type_counts[entry["id"]]}
            for entry in taxonomy["project_types"]
        ],
        "licenses": taxonomy["licenses"],
        "items": clean_records,
    }
    return catalog


def _markdown_link(title: str, url: str) -> str:
    return f"[{markdown_escape(title)}]({url})"


def render_readme_section(catalog: dict[str, Any], site: dict[str, Any]) -> str:
    repo = site["repository"]
    site_url = site["site_url"]
    issue_base = f"https://github.com/{repo}/issues/new"
    meta = catalog["meta"]
    items = catalog["items"]

    lines: list[str] = ["## 资料目录", ""]
    if not items:
        lines.extend(
            [
                "还没有收录任何条目。欢迎成为第一个投稿的人：",
                "",
                f"- [上传 PDF 资料]({issue_base}?template=material.yml)",
                f"- [登记 GitHub 项目]({issue_base}?template=project.yml)",
                "",
                "完整的搜索、筛选和命名预览请访问[在线站点]("
                + site_url
                + ")。",
                "",
            ]
        )
        return "\n".join(lines)

    lines.append(
        f"共 **{meta['itemCount']}** 条（{meta['materialCount']} 份 PDF 资料、"
        f"{meta['projectCount']} 个 GitHub 项目），覆盖 **{meta['subjectCount']}** 个科目。"
        f"最近更新：`{meta['updatedAt']}`。完整的筛选、搜索和命名预览请访问"
        f"[在线站点]({site_url})。"
    )
    lines.extend(
        [
            "",
            "| 科目 | 类型 | 标题 | 学年学期 / 版本 | 贡献者 |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for item in items[:README_MAX_ROWS]:
        subject = markdown_escape(item["subjectLabel"])
        kind_type = f"{item['kindLabel']} · {item['typeLabel']}"
        type_text = markdown_escape(kind_type)
        title = _markdown_link(item["title"], item["url"])
        if item["kind"] == "pdf":
            edition = markdown_escape(f"{item['termLabel']} · {item['version']}")
        else:
            edition = "—"
        contributor = f"[@{item['contributor']}](https://github.com/{item['contributor']})"
        lines.append(f"| {subject} | {type_text} | {title} | {edition} | {contributor} |")

    lines.append("")
    if len(items) > README_MAX_ROWS:
        lines.append(
            f"> 这里只展示最近 {README_MAX_ROWS} 条，"
            f"[在线站点]({site_url})可查看全部 {len(items)} 条。"
        )
        lines.append("")

    lines.extend(
        [
            "### 投稿入口",
            "",
            f"- [上传 PDF 资料]({issue_base}?template=material.yml)",
            f"- [登记 GitHub 项目]({issue_base}?template=project.yml)",
            "",
        ]
    )
    return "\n".join(lines)


def render_catalog_text(catalog: dict[str, Any]) -> str:
    return json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"


def render_readme_text(current: str, section: str) -> str:
    if CATALOG_START not in current or CATALOG_END not in current:
        raise ArchiveError(
            "README.md 缺少 CATALOG:START / CATALOG:END 标记，无法写入自动目录"
        )
    start = current.index(CATALOG_START)
    end = current.index(CATALOG_END)
    if end < start:
        raise ArchiveError("README.md 的 CATALOG 标记顺序不正确")
    replacement = f"{CATALOG_START}\n{section}\n{CATALOG_END}"
    return current[:start] + replacement + current[end + len(CATALOG_END) :]


def generate(
    taxonomy: dict[str, Any], site: dict[str, Any]
) -> tuple[dict[str, Any], str, str]:
    catalog = build_catalog(taxonomy, site)
    section = render_readme_section(catalog, site)
    if not README_PATH.exists():
        raise ArchiveError("README.md 不存在，无法生成目录。请先在 README 中放置 CATALOG 标记。")
    current_readme = README_PATH.read_text(encoding="utf-8")
    readme_text = render_readme_text(current_readme, section)
    return catalog, render_catalog_text(catalog), readme_text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只检查生成结果是否为最新")
    args = parser.parse_args()

    taxonomy = load_taxonomy()
    site = load_site_config()
    try:
        catalog, catalog_text, readme_text = generate(taxonomy, site)
    except ArchiveError as error:
        print(f"构建失败：{error}", file=sys.stderr)
        return 1

    current_catalog = CATALOG_PATH.read_text(encoding="utf-8") if CATALOG_PATH.exists() else ""
    current_readme = README_PATH.read_text(encoding="utf-8")

    if args.check:
        problems: list[str] = []
        if catalog_text != current_catalog:
            problems.append("data/catalog.json 不是最新生成结果")
        if readme_text != current_readme:
            problems.append("README.md 中的目录不是最新生成结果")
        if problems:
            for problem in problems:
                print(f"- {problem}", file=sys.stderr)
            print("请运行 python3 scripts/build_catalog.py 并提交更新。", file=sys.stderr)
            return 1
        print(
            f"目录已是最新：{catalog['meta']['itemCount']} 条，"
            f"{catalog['meta']['subjectCount']} 个科目。"
        )
        return 0

    CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CATALOG_PATH.write_text(catalog_text, encoding="utf-8")
    README_PATH.write_text(readme_text, encoding="utf-8")
    print(
        f"已生成目录：{catalog['meta']['itemCount']} 条，"
        f"{catalog['meta']['subjectCount']} 个科目。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
