#!/usr/bin/env python3
"""Build the static site from ``materials/``.

Each direct subdirectory of ``materials/`` is a course section.  Files can be
placed anywhere inside a course directory; original filenames are preserved.
An optional ``_course.json`` in a course directory can set the display title,
description, search aliases and sort order.  An optional ``_notes.json`` can
attach a short note, a material tag and class/teacher context to individual
files.  The contributor list is read from the hand-editable
``CONTRIBUTORS.md``.

The site is generated into ``_site/``.  GitHub Actions uploads that directory
to GitHub Pages.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "site.json"
TEMPLATE_PATH = ROOT / "index.html"
UPLOAD_TEMPLATE_PATH = ROOT / "upload.html"
MATERIALS_DIR = ROOT / "materials"
CONTRIBUTORS_PATH = ROOT / "CONTRIBUTORS.md"
ASSETS_DIR = ROOT / "assets"
SITE_DIR = ROOT / "_site"

DEFAULT_ORDER = 10000
COURSE_META_NAME = "_course.json"
FILE_NOTES_NAME = "_notes.json"
FILE_META_FIELDS = {"note", "tag", "class", "teacher", "remark"}
MAX_FILE_NOTE_CHARS = 50
MAX_FILE_TAG_CHARS = 20
MAX_FILE_CONTEXT_CHARS = 40
MAX_FILE_REMARK_CHARS = 100
MAX_CONTRIBUTOR_NAME = 80
CONTRIBUTOR_LINK_RE = re.compile(r"^\[([^\]]+)\]\((https?://[^\s)]+)\)$")


class BuildError(RuntimeError):
    """A content or configuration problem that should be shown to the user."""


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value or "").strip()


def slugify(value: str) -> str:
    """Create a readable anchor fragment while keeping Chinese characters."""
    text = unicodedata.normalize("NFKC", value).casefold().replace("_", "-")
    text = re.sub(r"[^\w-]+", "-", text, flags=re.UNICODE)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text[:80] or "course"


def natural_sort_key(value: str) -> list[Any]:
    """Sort 2.pdf before 10.pdf instead of putting 10 first."""
    parts = re.split(r"(\d+)", value.casefold())
    key: list[Any] = []
    for part in parts:
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part))
    return key


def human_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} KB"
    if size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    return f"{size / (1024 * 1024 * 1024):.2f} GB"


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            config = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        raise BuildError(f"无法读取 {display_path(path)}: {error}") from error
    if not isinstance(config, dict):
        raise BuildError("config/site.json 必须是一个 JSON 对象")
    for key in ("title", "description", "repository", "site_url"):
        if not isinstance(config.get(key), str) or not config[key].strip():
            raise BuildError(f"config/site.json 缺少 {key}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", config["repository"]):
        raise BuildError("config/site.json 的 repository 必须是 owner/repo")
    if config.get("contact_email"):
        email = config["contact_email"].strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise BuildError("config/site.json 的 contact_email 不是有效邮箱")
    profile = config.get("github_profile")
    if profile and not isinstance(profile, str):
        raise BuildError("config/site.json 的 github_profile 必须是字符串")
    upload_client_id = config.get("upload_oauth_client_id", "")
    upload_worker_url = config.get("upload_worker_url", "")
    if not isinstance(upload_client_id, str) or not isinstance(upload_worker_url, str):
        raise BuildError("config/site.json 的 upload_oauth_client_id 和 upload_worker_url 必须是字符串")
    upload_client_id = upload_client_id.strip()
    upload_worker_url = upload_worker_url.strip().rstrip("/")
    if bool(upload_client_id) != bool(upload_worker_url):
        raise BuildError("config/site.json 的 upload_oauth_client_id 和 upload_worker_url 必须同时填写")
    if upload_worker_url:
        parsed = urlsplit(upload_worker_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
            raise BuildError(
                "config/site.json 的 upload_worker_url 必须是 https 地址，例如 "
                "https://xxx.workers.dev；不要填 Client Secret 或 API Token"
            )
    config["upload_oauth_client_id"] = upload_client_id
    config["upload_worker_url"] = upload_worker_url
    return config


def load_contributors(path: Path = CONTRIBUTORS_PATH) -> list[dict[str, str]]:
    """Read the hand-editable Markdown contributor list.

    Accepted lines are ``- 名字`` or ``- [名字](https://example.com)``.  HTML
    comments, headings and horizontal rules are ignored.  URLs are restricted
    to http(s) and names are rendered as text so contributors can edit the
    file without being able to inject markup into the page.
    """
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise BuildError(f"无法读取 {display_path(path)}: {error}") from error

    text = re.sub(r"<!--.*?(?:-->|$)", "", text, flags=re.DOTALL)
    contributors: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#") or line in {"---", "***", "___"}:
            continue
        if line.startswith(("- ", "* ", "+ ")):
            line = line[2:].strip()
        if not line:
            continue

        match = CONTRIBUTOR_LINK_RE.fullmatch(line)
        if match:
            name = normalize(match.group(1))
            url = match.group(2)
            parsed = urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise BuildError(
                    f"{display_path(path)} 第 {line_number} 行：贡献者链接只支持 http(s)"
                )
        else:
            if "](" in line:
                raise BuildError(
                    f"{display_path(path)} 第 {line_number} 行：链接格式应为 "
                    "[名字](https://example.com)"
                )
            name = normalize(line)
            url = ""

        if not name:
            continue
        if len(name) > MAX_CONTRIBUTOR_NAME:
            raise BuildError(
                f"{display_path(path)} 第 {line_number} 行：名字请控制在 "
                f"{MAX_CONTRIBUTOR_NAME} 个字符以内"
            )
        key = (name.casefold(), url)
        if key in seen:
            continue
        seen.add(key)
        contributors.append({"name": name, "url": url})
    return contributors


def load_course_metadata(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        raise BuildError(f"{display_path(path)} 不是有效的 JSON: {error}") from error
    if not isinstance(data, dict):
        raise BuildError(f"{display_path(path)} 必须是一个 JSON 对象")
    title = data.get("title")
    if title is not None and (not isinstance(title, str) or not title.strip()):
        raise BuildError(f"{display_path(path)} 的 title 必须是非空字符串")
    description = data.get("description", "")
    if not isinstance(description, str):
        raise BuildError(f"{display_path(path)} 的 description 必须是字符串")
    aliases = data.get("aliases", [])
    if not isinstance(aliases, list) or any(not isinstance(item, str) for item in aliases):
        raise BuildError(f"{display_path(path)} 的 aliases 必须是字符串数组")
    order = data.get("order", DEFAULT_ORDER)
    if isinstance(order, bool) or not isinstance(order, (int, float)):
        raise BuildError(f"{display_path(path)} 的 order 必须是数字")
    cleaned_aliases: list[str] = []
    for alias in aliases:
        alias = normalize(alias)
        if alias and alias not in cleaned_aliases:
            cleaned_aliases.append(alias)
    return {
        "title": normalize(title) if title else "",
        "description": description.strip(),
        "aliases": cleaned_aliases,
        "order": order,
    }


def load_file_metadata(path: Path) -> dict[str, dict[str, str]]:
    """Read a course's optional ``_notes.json`` file.

    Each key is a file path relative to the course directory.  A value may be
    a legacy note string, or an object with any of the fields ``note``,
    ``tag``, ``class``, ``teacher`` and ``remark``.  All values are trimmed to
    one line and length-checked so a PR cannot accidentally publish an invalid
    annotation.
    """
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        raise BuildError(f"{display_path(path)} 不是有效的 JSON: {error}") from error
    if not isinstance(data, dict):
        raise BuildError(f"{display_path(path)} 必须是一个 JSON 对象")

    labels = {
        "note": "备注",
        "tag": "标签",
        "class": "班级",
        "teacher": "老师",
        "remark": "补充说明",
    }
    limits = {
        "note": MAX_FILE_NOTE_CHARS,
        "tag": MAX_FILE_TAG_CHARS,
        "class": MAX_FILE_CONTEXT_CHARS,
        "teacher": MAX_FILE_CONTEXT_CHARS,
        "remark": MAX_FILE_REMARK_CHARS,
    }
    metadata: dict[str, dict[str, str]] = {}
    for raw_name, raw_value in data.items():
        if not isinstance(raw_name, str) or not raw_name.strip():
            raise BuildError(f"{display_path(path)} 的文件名必须是非空字符串")
        # Keep the filename byte-for-byte (only normalising separators); NFKC
        # would turn full-width punctuation such as （） into ASCII and stop
        # the key from matching the actual file name.
        name = raw_name.strip().replace("\\", "/").lstrip("/")
        if isinstance(raw_value, str):
            values = {"note": raw_value}
        elif isinstance(raw_value, dict):
            unknown = sorted(set(raw_value) - FILE_META_FIELDS)
            if unknown:
                raise BuildError(
                    f"{display_path(path)} 中 {name!r} 有未知字段：{', '.join(unknown)}"
                )
            values = raw_value
        else:
            raise BuildError(
                f"{display_path(path)} 中 {name!r} 的值必须是字符串或对象"
            )

        entry: dict[str, str] = {}
        for field, limit in limits.items():
            raw = values.get(field, "")
            if not isinstance(raw, str):
                raise BuildError(f"{display_path(path)} 中 {name!r} 的 {field} 必须是字符串")
            cleaned = re.sub(r"\s+", " ", normalize(raw)).strip()
            if len(cleaned) > limit:
                raise BuildError(
                    f"{display_path(path)} 中 {name!r} 的{labels[field]}有 {len(cleaned)} 个字符，"
                    f"超过 {limit} 字限制"
                )
            entry[field] = cleaned
        if any(entry.values()):
            metadata[name] = entry
    return metadata


def _iter_course_files(course_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in course_dir.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(course_dir)
        if any(part.startswith(".") for part in relative.parts):
            continue
        if relative.as_posix() in {COURSE_META_NAME, FILE_NOTES_NAME}:
            continue
        files.append(path)
    files.sort(key=lambda item: natural_sort_key(item.relative_to(course_dir).as_posix()))
    return files


def scan_courses(materials_dir: Path = MATERIALS_DIR) -> list[dict[str, Any]]:
    """Discover all course directories and their files."""
    if not materials_dir.is_dir():
        raise BuildError("materials/ 目录不存在")

    for entry in materials_dir.iterdir():
        if entry.is_file() and not entry.name.startswith(".") and entry.name != "README.md":
            raise BuildError(
                f"materials/{entry.name} 直接放在根目录了；请把它放进某个课程目录，"
                "或放到 materials/README.md 中说明。"
            )

    pending: list[dict[str, Any]] = []
    for course_dir in sorted(materials_dir.iterdir(), key=lambda item: item.name.casefold()):
        if not course_dir.is_dir():
            continue
        if course_dir.name.startswith((".", "_")):
            continue
        metadata = load_course_metadata(course_dir / COURSE_META_NAME)
        file_metadata = load_file_metadata(course_dir / FILE_NOTES_NAME)
        title = metadata.get("title") or normalize(course_dir.name)
        files: list[dict[str, Any]] = []
        for path in _iter_course_files(course_dir):
            relative = path.relative_to(course_dir)
            extension = path.suffix.lower().lstrip(".")
            relative_name = relative.as_posix()
            file_info = file_metadata.get(relative_name, {})
            file_id = f"file-{hashlib.sha1(f'{course_dir.name}/{relative_name}'.encode()).hexdigest()[:10]}"
            files.append(
                {
                    "id": file_id,
                    "title": relative_name,
                    "url": quote(f"materials/{course_dir.name}/{relative_name}", safe="/"),
                    "ext": extension.upper() if extension else "FILE",
                    "size": human_size(path.stat().st_size),
                    "size_bytes": path.stat().st_size,
                    "note": file_info.get("note", ""),
                    "tag": file_info.get("tag", ""),
                    "class": file_info.get("class", ""),
                    "teacher": file_info.get("teacher", ""),
                    "remark": file_info.get("remark", ""),
                }
            )

        known_files = {file["title"] for file in files}
        unknown_files = sorted(set(file_metadata) - known_files)
        if unknown_files:
            raise BuildError(
                f"{display_path(course_dir / FILE_NOTES_NAME)} 引用了不存在的文件："
                + "、".join(unknown_files)
            )
        if not files:
            continue
        pending.append(
            {
                "dir_name": course_dir.name,
                "title": title,
                "description": metadata.get("description", ""),
                "aliases": metadata.get("aliases", []),
                "order": metadata.get("order", DEFAULT_ORDER),
                "files": files,
            }
        )

    pending.sort(key=lambda course: (course["order"], course["title"].casefold(), course["dir_name"]))

    used_ids: set[str] = set()
    courses: list[dict[str, Any]] = []
    for course in pending:
        base = f"course-{slugify(course['title'])}"
        anchor = base
        if anchor in used_ids:
            anchor = f"{base}-{hashlib.sha1(course['dir_name'].encode()).hexdigest()[:6]}"
            suffix = 2
            while anchor in used_ids:
                anchor = f"{base}-{hashlib.sha1(course['dir_name'].encode()).hexdigest()[:6]}-{suffix}"
                suffix += 1
        used_ids.add(anchor)
        course["id"] = anchor
        course["file_count"] = len(course["files"])
        courses.append(course)
    return courses


def render_course_index(courses: list[dict[str, Any]]) -> str:
    if not courses:
        return '<span class="muted">暂无课程资料。</span>'
    items = []
    for course in courses:
        items.append(
            '<span class="index-item">'
            f'<a href="#{html.escape(course["id"], quote=True)}">{html.escape(course["title"])}</a>'
            f'<span class="index-count">（{course["file_count"]}）</span>'
            "</span>"
        )
    return " ".join(items)


def render_file_tag(tag: str) -> str:
    if not tag:
        return ""
    return f'<span class="file-tag">{html.escape(tag)}</span>'


def render_file_context(file: dict[str, Any]) -> str:
    parts: list[str] = []
    if file.get("class"):
        parts.append(f"班级：{file['class']}")
    if file.get("teacher"):
        parts.append(f"老师：{file['teacher']}")
    if file.get("remark"):
        parts.append(f"说明：{file['remark']}")
    if not parts:
        return ""
    text = " · ".join(parts)
    return (
        f'<span class="file-context" title="{html.escape(text, quote=True)}">'
        f"{html.escape(text)}</span>"
    )


def render_file_note(note: str) -> str:
    if not note:
        return ""
    return (
        f'<span class="file-note" title="{html.escape(note, quote=True)}">'
        f"注：{html.escape(note)}</span>"
    )


def render_course_sections(courses: list[dict[str, Any]]) -> str:
    if not courses:
        return (
            '<div class="empty-state">'
            "<p>还没有课程资料。</p>"
            "<p>可以通过页面顶部列出的方式投稿，或者在 GitHub 的 <code>materials/</code> 下新建课程目录并提交 PR。</p>"
            "</div>"
        )

    parts: list[str] = []
    for course in courses:
        parts.append(f'<section class="course" id="{html.escape(course["id"], quote=True)}">')
        parts.append(
            "<h2>"
            f'<a class="course-title" href="#{html.escape(course["id"], quote=True)}">{html.escape(course["title"])}</a>'
            f'<span class="course-count">（{course["file_count"]} 份）</span>'
            "</h2>"
        )
        if course["description"]:
            parts.append(f'<p class="course-description">{html.escape(course["description"])}</p>')
        parts.append('<ul class="file-list">')
        for file in course["files"]:
            parts.append(
                f'<li class="file" id="{html.escape(file["id"], quote=True)}">'
                f'<a href="{html.escape(file["url"], quote=True)}">'
                f'<span class="file-kind">[{html.escape(file["ext"])}]</span> '
                f'<span class="file-name">{html.escape(file["title"])}</span>'
                "</a>"
                f'{render_file_tag(file.get("tag", ""))}'
                f'<span class="file-size">{html.escape(file["size"])}</span>'
                f'{render_file_context(file)}'
                f'{render_file_note(file.get("note", ""))}'
                "</li>"
            )
        parts.append("</ul>")
        parts.append("</section>")
    return "\n".join(parts)


def build_search_data(courses: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "courses": [
            {
                "id": course["id"],
                "title": course["title"],
                "description": course["description"],
                "aliases": course["aliases"],
                "order": course["order"],
                "files": [
                    {
                        "id": file["id"],
                        "title": file["title"],
                        "url": file["url"],
                        "ext": file["ext"],
                        "note": file.get("note", ""),
                        "tag": file.get("tag", ""),
                        "class": file.get("class", ""),
                        "teacher": file.get("teacher", ""),
                        "remark": file.get("remark", ""),
                    }
                    for file in course["files"]
                ],
            }
            for course in courses
        ]
    }


def _html_link(url: str, text: str) -> str:
    target = "" if url.startswith("mailto:") else ' target="_blank" rel="noopener noreferrer"'
    return f'<a href="{html.escape(url, quote=True)}"{target}>{html.escape(text)}</a>'


def render_contact_parts(config: dict[str, Any]) -> tuple[str, str]:
    email = config.get("contact_email", "").strip()
    github_profile = config.get("github_profile") or f"https://github.com/{config['repository'].split('/')[0]}"
    if email:
        contact_link = _html_link(f"mailto:{email}", email)
        email_bullet = (
            "<li>邮件投稿：请发送至 "
            f"{_html_link(f'mailto:{email}', email)}"
            "，并注明课程、文件说明和是否希望署名。</li>"
        )
        return email_bullet, contact_link
    contact_link = _html_link(github_profile, "维护者 GitHub 主页")
    email_bullet = (
        "<li>投稿联系：请通过 "
        f"{_html_link(github_profile, '维护者 GitHub 主页')}"
        " 联系，或直接提交 PR。</li>"
    )
    return email_bullet, contact_link


def render_contributors(contributors: list[dict[str, str]]) -> str:
    if not contributors:
        return '<p class="contributor-empty">还没有登记贡献者。</p>'
    items: list[str] = []
    for person in contributors:
        name = html.escape(person["name"])
        if person.get("url"):
            items.append(
                f'<a href="{html.escape(person["url"], quote=True)}" '
                f'target="_blank" rel="noopener noreferrer">{name}</a>'
            )
        else:
            items.append(name)
    return (
        '<p class="contributor-list">'
        + '<span class="contributor-sep">、</span>'.join(items)
        + "</p>"
    )


def render_upload_bullet(config: dict[str, Any]) -> str:
    if not (config.get("upload_oauth_client_id") and config.get("upload_worker_url")):
        return ""
    return (
        "<li>网页上传："
        '<a href="upload.html">打开上传表单</a>'
        "（使用 GitHub 账号登录；仅支持 PDF，提交后生成 Pull Request，等待维护者审批合并）。</li>"
    )


def render_upload_cta(config: dict[str, Any]) -> str:
    if not (config.get("upload_oauth_client_id") and config.get("upload_worker_url")):
        return ""
    return (
        '<p class="upload-cta">'
        '<a class="upload-button" href="upload.html">上传资料</a>'
        "</p>"
    )


def render_upload_page(template: str, config: dict[str, Any]) -> str:
    github_url = f"https://github.com/{config['repository']}"
    upload_config = {
        "repository": config["repository"],
        "clientId": config.get("upload_oauth_client_id", ""),
        "workerUrl": config.get("upload_worker_url", ""),
    }
    upload_json = json.dumps(upload_config, ensure_ascii=False, separators=(",", ":"))
    upload_json = upload_json.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    replacements = {
        "{{SITE_TITLE}}": html.escape(config["title"]),
        "{{GITHUB_URL}}": html.escape(github_url, quote=True),
        "{{UPLOAD_CONFIG_JSON}}": upload_json,
    }
    result = template
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)
    leftover = re.findall(r"\{\{[A-Z0-9_]+\}\}", result)
    if leftover:
        raise BuildError(f"upload.html 中有未替换的占位符：{', '.join(sorted(set(leftover)))}")
    return result


def render_site(
    template: str,
    config: dict[str, Any],
    courses: list[dict[str, Any]],
    contributors: list[dict[str, str]] | None = None,
) -> str:
    email_bullet, contact_link = render_contact_parts(config)
    contributors = contributors or []
    github_url = f"https://github.com/{config['repository']}"
    total_files = sum(course["file_count"] for course in courses)
    search_data = json.dumps(build_search_data(courses), ensure_ascii=False, separators=(",", ":"))
    search_data = search_data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    replacements = {
        "{{SITE_TITLE}}": html.escape(config["title"]),
        "{{SITE_DESCRIPTION}}": html.escape(config["description"]),
        "{{SITE_URL}}": html.escape(config["site_url"], quote=True),
        "{{GITHUB_URL}}": html.escape(github_url, quote=True),
        "{{EMAIL_BULLET}}": email_bullet,
        "{{UPLOAD_BULLET}}": render_upload_bullet(config),
        "{{UPLOAD_CTA}}": render_upload_cta(config),
        "{{CONTACT_LINK}}": contact_link,
        "{{COURSE_COUNT}}": str(len(courses)),
        "{{FILE_COUNT}}": str(total_files),
        "{{COURSE_INDEX}}": render_course_index(courses),
        "{{COURSES}}": render_course_sections(courses),
        "{{CONTRIBUTORS}}": render_contributors(contributors),
        "{{SEARCH_DATA}}": search_data,
    }
    result = template
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)
    leftover = re.findall(r"\{\{[A-Z0-9_]+\}\}", result)
    if leftover:
        raise BuildError(f"index.html 中有未替换的占位符：{', '.join(sorted(set(leftover)))}")
    return result


def build_site(
    *,
    materials_dir: Path = MATERIALS_DIR,
    output_dir: Path = SITE_DIR,
    template_path: Path = TEMPLATE_PATH,
    upload_template_path: Path = UPLOAD_TEMPLATE_PATH,
    assets_dir: Path = ASSETS_DIR,
    config_path: Path = CONFIG_PATH,
    contributors_path: Path = CONTRIBUTORS_PATH,
) -> list[dict[str, Any]]:
    config = load_config(config_path)
    try:
        template = template_path.read_text(encoding="utf-8")
        upload_template = upload_template_path.read_text(encoding="utf-8")
    except OSError as error:
        raise BuildError(f"无法读取页面模板: {error}") from error
    courses = scan_courses(materials_dir)
    contributors = load_contributors(contributors_path)
    rendered = render_site(template, config, courses, contributors)
    rendered_upload = render_upload_page(upload_template, config)

    output_dir = output_dir.resolve()
    root = ROOT.resolve()
    if output_dir in {root, root.parent} or output_dir == Path("/"):
        raise BuildError("拒绝清空不安全的输出目录")
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)

    ignore = shutil.ignore_patterns(".DS_Store", "__pycache__", "*.pyc")
    shutil.copytree(assets_dir, output_dir / "assets", ignore=ignore)
    for course in courses:
        for file in course["files"]:
            source = materials_dir / course["dir_name"] / file["title"]
            destination = output_dir / "materials" / course["dir_name"] / file["title"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
    if (ROOT / ".nojekyll").exists():
        shutil.copy2(ROOT / ".nojekyll", output_dir / ".nojekyll")
    (output_dir / "index.html").write_text(rendered, encoding="utf-8")
    (output_dir / "upload.html").write_text(rendered_upload, encoding="utf-8")
    course_options = [
        {
            "dir": course["dir_name"],
            "title": course["title"],
            "file_count": course["file_count"],
        }
        for course in courses
    ]
    (output_dir / "courses.json").write_text(
        json.dumps(course_options, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return courses


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SITE_DIR)
    args = parser.parse_args()
    try:
        courses = build_site(output_dir=args.output)
    except BuildError as error:
        print(f"构建失败：{error}", file=sys.stderr)
        return 1
    file_count = sum(course["file_count"] for course in courses)
    print(f"已生成 _site：{len(courses)} 门课程，{file_count} 份资料。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
