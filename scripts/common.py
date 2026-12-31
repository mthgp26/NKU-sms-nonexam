#!/usr/bin/env python3
"""Shared helpers for the NKU-SMS archive.

The scripts deliberately depend only on the Python standard library so that they
can run on a stock GitHub Actions runner and on any contributor's machine.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
TAXONOMY_PATH = CONFIG_DIR / "taxonomy.json"
SITE_CONFIG_PATH = CONFIG_DIR / "site.json"
RECORDS_DIR = ROOT / "data" / "records"
CATALOG_PATH = ROOT / "data" / "catalog.json"
README_PATH = ROOT / "README.md"

CATALOG_START = "<!-- CATALOG:START -->"
CATALOG_END = "<!-- CATALOG:END -->"

REQUIRED_PDF_CONFIRMATIONS = (
    "我确认这不是考试真题、考试回忆题或考试答案",
    "我确认有权公开这份资料",
)
REQUIRED_PROJECT_CONFIRMATIONS = (
    "我确认这是公开仓库",
    "我确认有权公开或链接该项目",
)

# Terms that unmistakably describe an exam paper.  These are rejected
# automatically; the human review step handles everything else.
PROHIBITED_EXAM_TERMS = ("真题", "试卷", "考题", "考试答案", "回忆题", "回忆版")
PROHIBITED_EXAM_PHRASES = (
    "past exam",
    "exam paper",
    "exam papers",
    "midterm paper",
    "final exam paper",
)

GITHUB_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
GITHUB_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
ATTACHMENT_RE = re.compile(
    r"https://github\.com/user-attachments/"
    r"(?:files/\d+/[^\s)\]<>\"']+|assets/[A-Za-z0-9-]+)"
)

TERM_RE = re.compile(r"^(\d{4})-(\d{4})-([0-3])$")
VERSION_RE = re.compile(r"^[vV]?0*(\d{1,2})$")

DEFAULT_MAX_TITLE_CHARS = 60
DEFAULT_MAX_DESCRIPTION_CHARS = 600
MAX_FILENAME_BYTES = 240


class ArchiveError(ValueError):
    """An input error that can be shown directly to a contributor."""


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_taxonomy() -> dict[str, Any]:
    data = load_json(TAXONOMY_PATH)
    required = ("subjects", "material_types", "project_types", "licenses")
    for key in required:
        if not isinstance(data.get(key), list) or not data[key]:
            raise ArchiveError(f"config/taxonomy.json 缺少 {key}")
    for key in required:
        seen_ids: set[str] = set()
        seen_labels: set[str] = set()
        for entry in data[key]:
            for field in ("id", "label"):
                if not isinstance(entry.get(field), str) or not entry[field].strip():
                    raise ArchiveError(f"config/taxonomy.json 的 {key} 条目缺少 {field}")
            if entry["id"] in seen_ids or entry["label"] in seen_labels:
                raise ArchiveError(f"config/taxonomy.json 的 {key} 存在重复项")
            seen_ids.add(entry["id"])
            seen_labels.add(entry["label"])
    return data


def load_site_config() -> dict[str, Any]:
    return load_json(SITE_CONFIG_PATH)


def id_map(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {entry["id"]: entry for entry in entries}


def label_map(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {entry["label"]: entry for entry in entries}


def normalize_issue_text(raw: Any) -> str:
    """Turn a form answer into a single displayable string.

    GitHub forms can leave a literal ``_No response_`` behind for empty optional
    fields.  Treat it as empty and strip control and zero-width characters.
    """
    if raw is None:
        return ""
    text = str(raw)
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u200b", "").replace("\u200c", "").replace("\u200d", "")
    text = text.replace("\ufeff", "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    stripped = text.strip()
    if stripped.lower() in {"_no response_", "no response"}:
        return ""
    return stripped


def normalize_title(raw: str, *, max_chars: int = DEFAULT_MAX_TITLE_CHARS) -> str:
    title = normalize_issue_text(raw).replace("\n", " ")
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        raise ArchiveError("资料标题不能为空")
    if len(title) > max_chars:
        raise ArchiveError(f"资料标题请控制在 {max_chars} 个字符以内")
    return title


def title_to_slug(title: str) -> str:
    """Create the filename-safe title component.

    Chinese characters are intentionally kept: names stay readable in a
    browser or file manager.  Only characters that cause trouble on common
    filesystems or in URLs are removed.
    """
    slug = unicodedata.normalize("NFC", title)
    slug = slug.replace("_", "-")
    slug = re.sub(r'[\\/:*?"<>|#%\x00-\x1f\x7f]', "", slug)
    slug = re.sub(r"\s+", "-", slug)
    slug = re.sub(r"-{2,}", "-", slug)
    slug = slug.strip(" .-")
    return slug


def normalize_term(raw: str) -> str:
    """Normalise an academic term to ``YYYY-YYYY-S``.

    S is 0 for the whole year, 1 for autumn, 2 for spring and 3 for summer.
    A small set of unambiguous aliases is accepted for friendliness.
    """
    text = unicodedata.normalize("NFKC", raw or "").strip().lower()
    text = text.replace("－", "-").replace("–", "-").replace("—", "-").replace("−", "-")
    text = re.sub(r"\s+", "", text)
    if text in {"unknown", "未知", "不确定", "未注明", "不详", "n/a", "na", "none"}:
        return "unknown"
    match = TERM_RE.fullmatch(text)
    if not match:
        raise ArchiveError(
            "学年学期格式不对，请填写 2025-2026-1 这样的格式，或填 unknown"
        )
    first, second, semester = int(match.group(1)), int(match.group(2)), match.group(3)
    if second != first + 1:
        raise ArchiveError("学年学期中的两个年份应当相邻，例如 2025-2026-1")
    return f"{first:04d}-{second:04d}-{semester}"


def normalize_version(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw or "v1").strip()
    match = VERSION_RE.fullmatch(text)
    if not match:
        raise ArchiveError("版本号请填写 v1、v2 这样的形式")
    number = int(match.group(1))
    if number < 1 or number > 99:
        raise ArchiveError("版本号应在 v1 到 v99 之间")
    return f"v{number}"


def build_filename(
    subject: dict[str, Any],
    material_type: dict[str, Any],
    term: str,
    title: str,
    version: str,
) -> str:
    """Return the canonical PDF asset name.

    Example: ``MATH-ANALYSIS__LEC__2025-2026-1__幂级数与一致收敛__v1.pdf``.
    """
    slug = title_to_slug(title)
    if not slug:
        raise ArchiveError("资料标题在清理非法字符后为空，请换一个标题")

    suffix = f"__{slug}__{version}.pdf"
    prefix = f"{subject['code']}__{material_type['code']}__{term}"
    filename = prefix + suffix

    # The title limit already keeps this small, but short filesystems and
    # release assets require a hard byte cap.  Shorten only the title part.
    if len(filename.encode("utf-8")) > MAX_FILENAME_BYTES:
        max_bytes = MAX_FILENAME_BYTES - len((prefix + f"__{version}.pdf").encode("utf-8")) - 4
        while slug and len(slug.encode("utf-8")) > max_bytes:
            slug = slug[:-1]
        slug = slug.rstrip(" .-")
        if not slug:
            raise ArchiveError("资料标题过长，无法生成文件名")
        filename = f"{prefix}__{slug}__{version}.pdf"
    return filename


def repo_slug_from_url(raw: str) -> tuple[str, str]:
    """Validate a public GitHub repository URL and return (owner, repo)."""
    text = (raw or "").strip()
    if not text:
        raise ArchiveError("GitHub 项目链接不能为空")
    if "://" not in text:
        text = "https://" + text
    parts = urlsplit(text)
    if parts.scheme not in {"http", "https"}:
        raise ArchiveError("GitHub 项目链接必须以 https://github.com/ 开头")
    if parts.netloc.lower() not in {"github.com", "www.github.com"}:
        raise ArchiveError("这里只接受 github.com 的仓库链接")
    if parts.query or parts.fragment:
        raise ArchiveError("请填写仓库首页链接，不要带查询参数或锚点")
    path = unquote(parts.path).strip("/")
    segments = path.split("/") if path else []
    if len(segments) != 2:
        raise ArchiveError("请填写仓库首页链接，例如 https://github.com/owner/repo")
    owner, repo = segments
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not GITHUB_OWNER_RE.fullmatch(owner) or not GITHUB_REPO_RE.fullmatch(repo):
        raise ArchiveError("GitHub 仓库链接格式不正确")
    if repo in {".", ".."}:
        raise ArchiveError("GitHub 仓库链接格式不正确")
    return owner, repo


def github_repo_url(owner: str, repo: str) -> str:
    return f"https://github.com/{owner}/{repo}"


def term_label(term: str) -> str:
    if term == "unknown":
        return "学期未注明"
    match = TERM_RE.fullmatch(term)
    if not match:
        return term
    labels = {"0": "全学年", "1": "秋季", "2": "春季", "3": "夏季"}
    return f"{match.group(1)}–{match.group(2)} 学年 · {labels[match.group(3)]}"


def contains_prohibited_exam_terms(text: str) -> list[str]:
    lowered = text.casefold()
    found = [term for term in PROHIBITED_EXAM_TERMS if term in text]
    found.extend(phrase for phrase in PROHIBITED_EXAM_PHRASES if phrase in lowered)
    # De-duplicate while preserving a stable order.
    result: list[str] = []
    for term in found:
        if term not in result:
            result.append(term)
    return result


def attachment_urls(text: str) -> list[str]:
    """Extract GitHub user-attachment URLs from one form section."""
    return list(dict.fromkeys(ATTACHMENT_RE.findall(text or "")))


def human_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def release_download_url(repository: str, tag: str, filename: str) -> str:
    return (
        f"https://github.com/{repository}/releases/download/"
        f"{quote(tag, safe='')}/{quote(filename, safe='')}"
    )


def markdown_escape(value: Any) -> str:
    """Escape a value for use inside a Markdown table cell or inline text."""
    text = str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    text = text.replace("\\", "\\\\")
    for char in ("|", "*", "_", "[", "]", "`", "<", ">"):
        text = text.replace(char, "\\" + char)
    return text


def inline_code(value: Any) -> str:
    """Render arbitrary short text as a Markdown code span."""
    text = str(value).replace("\r", " ").replace("\n", " ")
    text = text.replace("`", "'")
    return f"`{text}`"
