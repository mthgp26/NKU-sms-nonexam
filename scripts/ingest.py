#!/usr/bin/env python3
"""Validate and publish submissions from GitHub Issues.

Two subcommands are exposed for the GitHub Actions workflow:

* ``prepare``: parse an Issue form, validate it, update review labels and post a
  comment with either a candidate filename or a list of problems.
* ``publish``: run after a maintainer adds ``status:approved``; upload the PDF
  to a GitHub Release (or record a project), write the metadata record, regenerate
  the catalog/README, commit, and close the Issue.

The GitHub CLI (``gh``) is used for writes so that the repository's normal
checkout credentials and permissions are retained.  All user-controlled values
are treated as data; no form field is evaluated as code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    RECORDS_DIR,
    REQUIRED_PDF_CONFIRMATIONS,
    REQUIRED_PROJECT_CONFIRMATIONS,
    ROOT,
    ArchiveError,
    attachment_urls,
    build_filename,
    contains_prohibited_exam_terms,
    inline_code,
    label_map,
    load_site_config,
    load_taxonomy,
    markdown_escape,
    normalize_issue_text,
    normalize_term,
    normalize_title,
    normalize_version,
    release_download_url,
    repo_slug_from_url,
)

LABEL_SUBMISSION_PDF = "submission:pdf"
LABEL_SUBMISSION_PROJECT = "submission:project"
LABEL_REVIEW = "status:review"
LABEL_APPROVED = "status:approved"
LABEL_PUBLISHED = "status:published"
LABEL_INVALID = "status:invalid"

PDF_LABELS = {
    "subject": ("科目",),
    "material_type": ("资料类型",),
    "material_title": ("资料标题",),
    "term": ("学年学期",),
    "version": ("版本",),
    "instructor": ("授课教师",),
    "credit": ("作者 / 整理者",),
    "notes": ("补充说明",),
    "license": ("公开许可",),
    "confirm": ("确认声明",),
    "file": ("PDF 文件",),
}
PROJECT_LABELS = {
    "subject": ("科目", "相关科目"),
    "project_title": ("项目名称",),
    "repo_url": ("GitHub 项目链接",),
    "project_type": ("项目类型",),
    "description": ("项目简介",),
    "confirm": ("确认声明",),
}

HEADING_RE = re.compile(r"^### (.+?)\s*$")
CHECKBOX_RE = re.compile(r"^\s*-\s*\[([ xX])\]\s+(.+?)\s*$")
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")


class FetchError(ArchiveError):
    """A network/HTTP problem while reading a GitHub resource."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class ParsedIssue:
    kind: str
    number: int
    author: str
    labels: set[str]
    raw: dict[str, str]

    @property
    def submission_label(self) -> str:
        return LABEL_SUBMISSION_PDF if self.kind == "pdf" else LABEL_SUBMISSION_PROJECT


@dataclass
class ValidationOutcome:
    valid: bool
    errors: list[str] = field(default_factory=list)
    candidate: dict[str, Any] | None = None
    attachment: bytes | None = None
    repo_metadata: dict[str, Any] | None = None


def split_form_sections(body: str) -> dict[str, str]:
    """Split a GitHub Issue Form body into label -> answer sections.

    First occurrence wins.  This keeps fields stable even if an optional free
    text answer happens to contain its own Markdown heading.
    """
    sections: dict[str, str] = {}
    current_label: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        if current_label is None:
            return
        if current_label not in sections:
            sections[current_label] = "\n".join(current_lines).strip()

    for line in (body or "").splitlines():
        match = HEADING_RE.match(line)
        if match:
            flush()
            current_label = match.group(1).strip()
            current_lines = []
        elif current_label is not None:
            current_lines.append(line)
    flush()
    return sections


def parse_checkboxes(text: str) -> dict[str, bool]:
    boxes: dict[str, bool] = {}
    for line in (text or "").splitlines():
        match = CHECKBOX_RE.match(line)
        if not match:
            continue
        boxes[normalize_issue_text(match.group(2))] = match.group(1).lower() == "x"
    return boxes


def missing_confirmations(text: str, required: tuple[str, ...]) -> list[str]:
    boxes = parse_checkboxes(text)
    missing: list[str] = []
    for phrase in required:
        matching = [checked for label, checked in boxes.items() if phrase in label]
        if not matching or not any(matching):
            missing.append(phrase)
    return missing


def pick_section(sections: dict[str, str], labels: tuple[str, ...]) -> str:
    for label in labels:
        if label in sections:
            return sections[label]
    return ""


def parse_issue(issue: dict[str, Any]) -> ParsedIssue | None:
    """Return a recognised submission, or None for an unrelated Issue."""
    body = issue.get("body") or ""
    sections = split_form_sections(body)
    if "PDF 文件" in sections and "资料标题" in sections:
        kind = "pdf"
        mapping = PDF_LABELS
    elif "GitHub 项目链接" in sections and "项目名称" in sections:
        kind = "project"
        mapping = PROJECT_LABELS
    else:
        return None

    raw = {key: pick_section(sections, labels) for key, labels in mapping.items()}
    author = str((issue.get("user") or {}).get("login") or "").strip()
    if not GITHUB_LOGIN_RE.fullmatch(author):
        author = "unknown"
    labels = {
        label.get("name")
        for label in (issue.get("labels") or [])
        if isinstance(label, dict) and label.get("name")
    }
    number = issue.get("number")
    if not isinstance(number, int):
        raise ArchiveError("Issue 数据缺少 number")
    return ParsedIssue(
        kind=kind,
        number=number,
        author=author,
        labels={label for label in labels if label is not None},
        raw=raw,
    )


def _request_headers(token: str | None, *, api: bool = False) -> dict[str, str]:
    headers = {
        "User-Agent": "nku-sms-archive-bot",
        "Accept": "application/vnd.github+json" if api else "application/octet-stream",
        "Accept-Encoding": "identity",
    }
    if api:
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _read_limited(response: Any, max_bytes: int, description: str) -> bytes:
    content_length = response.headers.get("Content-Length")
    if content_length:
        try:
            expected = int(content_length)
        except ValueError:
            expected = None
        if expected is not None and expected > max_bytes:
            raise FetchError(f"{description}超过大小限制")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = response.read(min(1024 * 1024, max_bytes + 1 - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total > max_bytes:
            raise FetchError(f"{description}超过大小限制")
    return b"".join(chunks)


def _http_get(url: str, token: str | None, max_bytes: int, description: str) -> bytes:
    request = urllib.request.Request(url, headers=_request_headers(token))
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return _read_limited(response, max_bytes, description)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchError(f"{description}不存在或不可访问", error.code) from error
        if error.code in {401, 403}:
            raise FetchError(f"{description}没有访问权限", error.code) from error
        raise FetchError(f"{description}读取失败（HTTP {error.code}）", error.code) from error
    except urllib.error.URLError as error:
        raise FetchError(f"无法连接 GitHub 下载{description}：{error.reason}") from error
    except TimeoutError as error:
        raise FetchError(f"下载{description}超时") from error


def _looks_like_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def download_pdf(url: str, max_bytes: int, token: str | None) -> bytes:
    """Download one public GitHub user-attachment that must be a PDF.

    Anonymous access is tried first because submissions live in public Issues.
    An authenticated retry handles installations where the attachment host
    requires the Actions token.  The token is never sent to a non-GitHub URL in
    the initial request.
    """
    if not url.startswith("https://github.com/user-attachments/"):
        raise FetchError("附件链接不是 GitHub 用户上传文件，无法处理")
    attempts: list[str | None] = [None, token] if token else [None]
    last_error: FetchError | None = None
    for attempt_token in attempts:
        try:
            data = _http_get(url, attempt_token, max_bytes, "PDF 文件")
        except FetchError as error:
            last_error = error
            continue
        if _looks_like_pdf(data):
            return data
        last_error = FetchError("上传的文件不是有效的 PDF")
    raise last_error or FetchError("无法下载 PDF 文件")


def validate_pdf_bytes(data: bytes, max_bytes: int) -> None:
    if not data:
        raise ArchiveError("上传的 PDF 文件为空")
    if len(data) > max_bytes:
        raise ArchiveError("PDF 文件超过大小限制")
    if not _looks_like_pdf(data):
        raise ArchiveError("上传的文件不是有效的 PDF（缺少 PDF 文件头）")
    if b"%%EOF" not in data[-8192:]:
        raise ArchiveError("PDF 文件不完整（缺少文件尾标记），请重新导出后上传")


def fetch_github_repo(slug: str, token: str | None) -> dict[str, Any]:
    """Verify a public repository and return a small metadata subset."""
    url = f"https://api.github.com/repos/{slug}"
    request = urllib.request.Request(url, headers=_request_headers(token, api=True))
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = _read_limited(response, 2 * 1024 * 1024, "仓库信息")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchError("仓库不存在或不是公开仓库", error.code) from error
        if error.code in {401, 403}:
            raise FetchError("GitHub API 暂时无法验证该仓库", error.code) from error
        raise FetchError(f"GitHub API 返回 HTTP {error.code}", error.code) from error
    except urllib.error.URLError as error:
        raise FetchError(f"无法连接 GitHub API：{error.reason}") from error
    except TimeoutError as error:
        raise FetchError("GitHub API 请求超时") from error
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FetchError("GitHub API 返回了无法解析的数据") from error
    if not isinstance(data, dict):
        raise FetchError("GitHub API 返回了意外的数据")
    if data.get("private") is not False:
        raise FetchError("仓库不是公开仓库")
    if data.get("disabled"):
        raise FetchError("仓库已被禁用")
    full_name = data.get("full_name")
    html_url = data.get("html_url")
    if not isinstance(full_name, str) or "/" not in full_name:
        raise FetchError("GitHub API 缺少仓库名称")
    if not isinstance(html_url, str) or not html_url.startswith("https://github.com/"):
        raise FetchError("GitHub API 缺少仓库地址")
    license_data = data.get("license") or {}
    spdx = license_data.get("spdx_id") if isinstance(license_data, dict) else None
    if not isinstance(spdx, str) or spdx.upper() == "NOASSERTION":
        spdx = None
    return {
        "fullName": full_name,
        "url": html_url,
        "license": spdx,
        "language": data.get("language") if isinstance(data.get("language"), str) else None,
        "archived": bool(data.get("archived")),
    }


def load_existing_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if not RECORDS_DIR.exists():
        return records
    for path in sorted(RECORDS_DIR.glob("*.json")):
        try:
            with path.open(encoding="utf-8") as handle:
                records.append(json.load(handle))
        except (OSError, json.JSONDecodeError) as error:
            raise ArchiveError(f"无法读取已有记录 {path.name}: {error}") from error
    return records


def _record_by_issue(records: list[dict[str, Any]], issue_number: int) -> dict[str, Any] | None:
    for record in records:
        if record.get("issue") == issue_number:
            return record
    return None


def _attachment_source_name(url: str) -> str:
    path = urllib.parse.urlsplit(url).path
    name = path.rsplit("/", 1)[-1]
    return urllib.parse.unquote(name)


def _validate_confirmations(
    raw: dict[str, str], required: tuple[str, ...], errors: list[str]
) -> None:
    missing = missing_confirmations(raw.get("confirm", ""), required)
    for phrase in missing:
        errors.append(f"请在“确认声明”中勾选：{phrase}")


def _prohibited_text_error(texts: list[tuple[str, str]]) -> str | None:
    found: list[str] = []
    for label, text in texts:
        if not text:
            continue
        for term in contains_prohibited_exam_terms(text):
            if term not in found:
                found.append(term)
    if not found:
        return None
    joined = "、".join(found)
    return (
        f"在标题、说明或上传文件名中发现了考试类字样（{joined}）。"
        "本站只收录非考试类资料；如果属于误判，请修改相关字段后重新提交。"
    )


def validate_parsed(
    parsed: ParsedIssue,
    taxonomy: dict[str, Any],
    site: dict[str, Any],
    existing_records: list[dict[str, Any]],
    *,
    download_pdf_bytes: Callable[[str], bytes],
    fetch_repo_metadata: Callable[[str], dict[str, Any]],
) -> ValidationOutcome:
    """Validate one parsed submission and build its candidate record.

    Network access is injected so unit tests can exercise every branch offline.
    """
    errors: list[str] = []
    limits = site.get("limits") or {}
    max_title = int(limits.get("max_title_chars", 60))
    max_description = int(limits.get("max_description_chars", 600))
    max_pdf_mb = int(limits.get("max_pdf_mb", 25))
    max_pdf_bytes = max_pdf_mb * 1024 * 1024

    subject_map = label_map(taxonomy["subjects"])
    material_type_map = label_map(taxonomy["material_types"])
    project_type_map = label_map(taxonomy["project_types"])
    license_map = label_map(taxonomy["licenses"])

    candidate: dict[str, Any] | None = None
    attachment: bytes | None = None
    repo_metadata: dict[str, Any] | None = None

    if parsed.kind == "pdf":
        raw = parsed.raw
        subject = subject_map.get(raw.get("subject", ""))
        if not subject:
            errors.append("请选择有效的科目")
        material_type = material_type_map.get(raw.get("material_type", ""))
        if not material_type:
            errors.append("请选择有效的资料类型")
        license_entry = license_map.get(raw.get("license", ""))
        if not license_entry:
            errors.append("请选择公开许可")

        title: str | None = None
        if not raw.get("material_title"):
            errors.append("请填写资料标题")
        else:
            try:
                title = normalize_title(raw["material_title"], max_chars=max_title)
            except ArchiveError as error:
                errors.append(str(error))

        term: str | None = None
        if not raw.get("term"):
            errors.append("请填写学年学期")
        else:
            try:
                term = normalize_term(raw["term"])
            except ArchiveError as error:
                errors.append(str(error))

        version: str | None = None
        try:
            version = normalize_version(raw.get("version", "v1"))
        except ArchiveError as error:
            errors.append(str(error))

        instructor = normalize_issue_text(raw.get("instructor", ""))
        credit = normalize_issue_text(raw.get("credit", ""))
        for label, value in (("授课教师", instructor), ("作者 / 整理者", credit)):
            if len(value) > 80:
                errors.append(f"{label}请控制在 80 个字符以内")
        notes = normalize_issue_text(raw.get("notes", ""))
        if len(notes) > max_description:
            errors.append(f"补充说明请控制在 {max_description} 个字符以内")

        _validate_confirmations(raw, REQUIRED_PDF_CONFIRMATIONS, errors)

        urls = attachment_urls(raw.get("file", ""))
        attachment_url = ""
        source_name = ""
        if not urls:
            errors.append("请在上传栏中添加一份 PDF 文件")
        elif len(urls) > 1:
            errors.append("每个 Issue 只能提交一份 PDF，请拆分为多个 Issue")
        else:
            attachment_url = urls[0]
            try:
                attachment = download_pdf_bytes(attachment_url)
            except ArchiveError as error:
                errors.append(str(error))
            source_name = _attachment_source_name(attachment_url)
            if attachment is not None:
                try:
                    validate_pdf_bytes(attachment, max_pdf_bytes)
                except ArchiveError as error:
                    errors.append(str(error))

        exam_error = _prohibited_text_error(
            [("资料标题", title or ""), ("补充说明", notes), ("上传文件名", source_name)]
        )
        if exam_error:
            errors.append(exam_error)

        filename: str | None = None
        if subject and material_type and term and title and version:
            try:
                filename = build_filename(subject, material_type, term, title, version)
            except ArchiveError as error:
                errors.append(str(error))
            if filename:
                for record in existing_records:
                    if record.get("kind") == "pdf" and record.get("filename", "").casefold() == filename.casefold():
                        errors.append(
                            f"同名文件已存在（Issue #{record.get('issue')}）。"
                            "如果是修订版，请提高版本号；否则请修改标题。"
                        )
                        break

        if not errors and attachment is not None and filename and subject and material_type and term and title and version and license_entry:
            candidate = {
                "id": f"pdf-{parsed.number}",
                "kind": "pdf",
                "subject": subject["id"],
                "type": material_type["id"],
                "title": title,
                "term": term,
                "version": version,
                "instructor": instructor,
                "credit": credit,
                "contributor": parsed.author,
                "description": notes,
                "license": license_entry["id"],
                "filename": filename,
                "bytes": len(attachment),
                "sha256": hashlib.sha256(attachment).hexdigest(),
                "issue": parsed.number,
            }

    else:
        raw = parsed.raw
        subject = subject_map.get(raw.get("subject", ""))
        if not subject:
            errors.append("请选择有效的科目")
        project_type = project_type_map.get(raw.get("project_type", ""))
        if not project_type:
            errors.append("请选择有效的项目类型")

        title: str | None = None
        if not raw.get("project_title"):
            errors.append("请填写项目名称")
        else:
            try:
                title = normalize_title(raw["project_title"], max_chars=max_title)
            except ArchiveError as error:
                errors.append(str(error))

        description = normalize_issue_text(raw.get("description", ""))
        if len(description) < 15:
            errors.append("项目简介至少需要 15 个字符")
        if len(description) > max_description:
            errors.append(f"项目简介请控制在 {max_description} 个字符以内")

        _validate_confirmations(raw, REQUIRED_PROJECT_CONFIRMATIONS, errors)
        exam_error = _prohibited_text_error(
            [("项目名称", title or ""), ("项目简介", description)]
        )
        if exam_error:
            errors.append(exam_error)

        repo_slug: tuple[str, str] | None = None
        try:
            repo_slug = repo_slug_from_url(raw.get("repo_url", ""))
        except ArchiveError as error:
            errors.append(str(error))
        if repo_slug:
            try:
                repo_metadata = fetch_repo_metadata("/".join(repo_slug))
            except ArchiveError as error:
                errors.append(str(error))
            if repo_metadata:
                for record in existing_records:
                    if record.get("kind") == "project" and record.get("url") == repo_metadata["url"]:
                        errors.append(
                            f"这个仓库已经收录过（Issue #{record.get('issue')}）。"
                            "如果要更新简介，请联系维护者。"
                        )
                        break

        if not errors and title and subject and project_type and description and repo_metadata:
            candidate = {
                "id": f"project-{parsed.number}",
                "kind": "project",
                "subject": subject["id"],
                "projectType": project_type["id"],
                "title": title,
                "description": description,
                "url": repo_metadata["url"],
                "repo": repo_metadata["fullName"],
                "contributor": parsed.author,
                "license": repo_metadata.get("license"),
                "language": repo_metadata.get("language"),
                "archived": bool(repo_metadata.get("archived")),
                "issue": parsed.number,
            }

    return ValidationOutcome(
        valid=not errors and candidate is not None,
        errors=errors,
        candidate=candidate if not errors else None,
        attachment=attachment,
        repo_metadata=repo_metadata,
    )


def _gh(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["gh", *args],
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    if check and result.returncode != 0:
        raise ArchiveError(
            f"gh 命令失败：{' '.join(args[:3])}…\n{result.stderr.strip()}"
        )
    return result


def update_labels(
    repo: str,
    issue_number: int,
    current_labels: set[str],
    *,
    add: set[str],
    remove: set[str],
) -> None:
    add = {label for label in add if label not in current_labels}
    remove = {label for label in remove if label in current_labels}
    if not add and not remove:
        return
    args = ["issue", "edit", str(issue_number), "--repo", repo]
    if add:
        args += ["--add-label", ",".join(sorted(add))]
    if remove:
        args += ["--remove-label", ",".join(sorted(remove))]
    _gh(args)


def post_comment(repo: str, issue_number: int, body: str, *, update_last: bool = False) -> None:
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".md", delete=False
    ) as handle:
        handle.write(body)
        path = handle.name
    try:
        args = ["issue", "comment", str(issue_number), "--repo", repo, "--body-file", path]
        if update_last:
            args += ["--edit-last", "--create-if-none"]
        _gh(args)
    finally:
        Path(path).unlink(missing_ok=True)


def close_issue(repo: str, issue_number: int) -> None:
    _gh(["issue", "close", str(issue_number), "--repo", repo, "--reason", "completed"])


def prepare_comment(parsed: ParsedIssue, outcome: ValidationOutcome, taxonomy: dict[str, Any]) -> str:
    if not outcome.valid or outcome.candidate is None:
        lines = ["## 需要修改后再提交", ""]
        for error in outcome.errors:
            lines.append(f"- {error}")
        lines.extend(
            [
                "",
                "请直接编辑本 Issue 修正，机器人会重新检查。",
                "如果确认是误判，可以在评论里说明，维护者会人工查看。",
                "",
                "> 由自动检查生成。",
            ]
        )
        return "\n".join(lines)

    candidate = outcome.candidate
    subject = label_map(taxonomy["subjects"]).get(candidate["subject"], {})
    if parsed.kind == "pdf":
        type_label = label_map(taxonomy["material_types"]).get(candidate["type"], {}).get("label", "")
        lines = [
            "## 格式检查通过",
            "",
            "候选标准文件名（审核通过后生效）：",
            "",
            inline_code(candidate["filename"]),
            "",
            f"- 科目：{subject.get('label', '')}",
            f"- 类型：{type_label}",
            f"- 学年学期：{candidate['term']}",
            f"- 版本：{candidate['version']}",
            f"- 投稿者：@{parsed.author}",
            f"- 文件大小：{candidate['bytes'] / (1024 * 1024):.1f} MB",
            "",
            "等待维护者审核。维护者确认内容与授权无误后，在右侧 Labels 中添加 "
            f"`{LABEL_APPROVED}`，机器人会发布并关闭本 Issue。",
        ]
    else:
        type_label = label_map(taxonomy["project_types"]).get(candidate["projectType"], {}).get("label", "")
        lines = [
            "## 格式检查通过",
            "",
            f"- 项目：{markdown_escape(candidate['title'])}",
            f"- 仓库：{candidate['url']}",
            f"- 科目：{subject.get('label', '')}",
            f"- 类型：{type_label}",
            f"- 投稿者：@{parsed.author}",
            "",
            "等待维护者审核。维护者确认无误后，在右侧 Labels 中添加 "
            f"`{LABEL_APPROVED}`，机器人会发布并关闭本 Issue。",
        ]
    lines.append("")
    lines.append("> 由自动检查生成。")
    return "\n".join(lines)


def publish_comment(parsed: ParsedIssue, candidate: dict[str, Any], taxonomy: dict[str, Any]) -> str:
    if parsed.kind == "pdf":
        lines = [
            "## 已收录",
            "",
            f"- 标准文件名：{inline_code(candidate['filename'])}",
            f"- 下载：[点击下载 PDF]({candidate['url']})",
            "- 站点：资料目录会自动更新。",
        ]
    else:
        lines = [
            "## 已收录",
            "",
            f"- 项目：{markdown_escape(candidate['title'])}",
            f"- 仓库：[{candidate['repo']}]({candidate['url']})",
            "- 站点：项目目录会自动更新。",
        ]
    lines.extend(["", "> 由自动发布流程生成。"])
    return "\n".join(lines)


def apply_prepare_result(
    repo: str, parsed: ParsedIssue, outcome: ValidationOutcome
) -> None:
    update_labels(
        repo,
        parsed.number,
        parsed.labels,
        add={parsed.submission_label, LABEL_REVIEW if outcome.valid else LABEL_INVALID},
        remove={LABEL_REVIEW, LABEL_INVALID, LABEL_APPROVED},
    )
    taxonomy = load_taxonomy()
    post_comment(
        repo,
        parsed.number,
        prepare_comment(parsed, outcome, taxonomy),
        update_last=True,
    )
    print(
        f"#{parsed.number} 检查完成：{'通过' if outcome.valid else '未通过'}"
    )


def _delete_release_if_exists(repo: str, tag: str) -> None:
    result = _gh(["release", "view", tag, "--repo", repo], check=False)
    if result.returncode == 0:
        _gh(["release", "delete", tag, "--repo", repo, "--yes", "--cleanup-tag"])


def _release_notes(candidate: dict[str, Any], taxonomy: dict[str, Any], parsed: ParsedIssue) -> str:
    subject = label_map(taxonomy["subjects"]).get(candidate["subject"], {}).get("label", "")
    type_label = label_map(taxonomy["material_types"]).get(candidate["type"], {}).get("label", "")
    lines = [
        f"标准文件名：{candidate['filename']}",
        "",
        f"- 科目：{subject}",
        f"- 类型：{type_label}",
        f"- 学年学期：{candidate['term']}",
        f"- 版本：{candidate['version']}",
        f"- 投稿者：@{parsed.author}",
        f"- 来源：{candidate.get('issueUrl', '')}",
        "",
        "本条目仅用于收录非考试类学习资料。如发现版权或内容问题，请通过仓库 Issues 联系维护者。",
    ]
    return "\n".join(lines) + "\n"


def _run_git(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    if check and result.returncode != 0:
        raise ArchiveError(f"git 命令失败：{' '.join(args)}\n{result.stderr.strip()}")
    return result


def commit_and_push(record_id: str, issue_number: int, branch: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", branch or ""):
        raise ArchiveError("config/site.json 的 branch 不是合法的分支名")
    _run_git(["config", "user.name", "github-actions[bot]"])
    _run_git(
        [
            "config",
            "user.email",
            "41898282+github-actions[bot]@users.noreply.github.com",
        ]
    )
    _run_git(["add", f"data/records/{record_id}.json", "data/catalog.json", "README.md"])
    status = _run_git(["status", "--porcelain"], check=False)
    if not status.stdout.strip():
        return
    _run_git(["commit", "-m", f"chore: publish submission #{issue_number}"])
    push = _run_git(["push", "origin", f"HEAD:{branch}"], check=False)
    if push.returncode != 0:
        _run_git(["pull", "--rebase", "origin", branch])
        _run_git(["push", "origin", f"HEAD:{branch}"])


def write_catalog_and_commit(record: dict[str, Any], branch: str) -> None:
    record_path = ROOT / "data" / "records" / f"{record['id']}.json"
    record_path.parent.mkdir(parents=True, exist_ok=True)
    with record_path.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    build = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_catalog.py")],
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        check=False,
    )
    if build.returncode != 0:
        raise ArchiveError(f"更新目录失败：\n{build.stderr.strip()}")
    commit_and_push(record["id"], record["issue"], branch)


def cmd_prepare(args: argparse.Namespace) -> int:
    issue = json.loads(Path(args.issue_json).read_text(encoding="utf-8"))
    parsed = parse_issue(issue)
    if parsed is None:
        print("不是资料投稿 Issue，跳过。")
        return 0
    taxonomy = load_taxonomy()
    site = load_site_config()
    records = load_existing_records()
    existing = _record_by_issue(records, parsed.number)
    if existing is not None:
        print(f"#{parsed.number} 已收录为 {existing.get('id')}，跳过重复检查。")
        return 0

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    max_bytes = int((site.get("limits") or {}).get("max_pdf_mb", 25)) * 1024 * 1024

    outcome = validate_parsed(
        parsed,
        taxonomy,
        site,
        records,
        download_pdf_bytes=lambda url: download_pdf(url, max_bytes, token),
        fetch_repo_metadata=lambda slug: fetch_github_repo(slug, token),
    )
    apply_prepare_result(args.repo, parsed, outcome)
    return 0


def _finalize_existing(repo: str, parsed: ParsedIssue, record: dict[str, Any]) -> None:
    update_labels(
        repo,
        parsed.number,
        parsed.labels,
        add={parsed.submission_label, LABEL_PUBLISHED},
        remove={LABEL_REVIEW, LABEL_APPROVED, LABEL_INVALID},
    )
    post_comment(
        repo,
        parsed.number,
        f"这个 Issue 已经收录为 {inline_code(record['id'])}，无需重复发布。",
    )
    close_issue(repo, parsed.number)


def cmd_publish(args: argparse.Namespace) -> int:
    issue = json.loads(Path(args.issue_json).read_text(encoding="utf-8"))
    parsed = parse_issue(issue)
    if parsed is None:
        print("不是资料投稿 Issue，跳过。")
        return 0
    repo = args.repo
    taxonomy = load_taxonomy()
    site = load_site_config()
    records = load_existing_records()
    existing = _record_by_issue(records, parsed.number)
    if existing is not None:
        _finalize_existing(repo, parsed, existing)
        print(f"#{parsed.number} 已有记录 {existing.get('id')}，已补齐发布状态。")
        return 0
    if LABEL_APPROVED not in parsed.labels:
        raise ArchiveError(
            f"#{parsed.number} 尚未获得 {LABEL_APPROVED} 标签，不能发布"
        )

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    max_bytes = int((site.get("limits") or {}).get("max_pdf_mb", 25)) * 1024 * 1024
    outcome = validate_parsed(
        parsed,
        taxonomy,
        site,
        records,
        download_pdf_bytes=lambda url: download_pdf(url, max_bytes, token),
        fetch_repo_metadata=lambda slug: fetch_github_repo(slug, token),
    )
    if not outcome.valid or outcome.candidate is None:
        update_labels(
            repo,
            parsed.number,
            parsed.labels,
            add={parsed.submission_label, LABEL_INVALID},
            remove={LABEL_APPROVED, LABEL_REVIEW},
        )
        post_comment(repo, parsed.number, prepare_comment(parsed, outcome, taxonomy))
        print(f"#{parsed.number} 发布前复核未通过，已留言说明。")
        return 0

    candidate = dict(outcome.candidate)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    candidate["issueUrl"] = f"https://github.com/{repo}/issues/{parsed.number}"
    candidate["publishedAt"] = now

    if parsed.kind == "pdf":
        attachment = outcome.attachment
        if attachment is None:
            raise ArchiveError("发布时没有读到 PDF 附件")
        release_tag = f"material-{parsed.number}"
        asset_name = candidate["filename"]
        with tempfile.TemporaryDirectory(prefix="nku-sms-") as temporary_dir:
            asset_path = Path(temporary_dir) / asset_name
            asset_path.write_bytes(attachment)
            notes_path = Path(temporary_dir) / "notes.md"
            notes_path.write_text(
                _release_notes(candidate, taxonomy, parsed), encoding="utf-8"
            )
            _delete_release_if_exists(repo, release_tag)
            _gh(
                [
                    "release",
                    "create",
                    release_tag,
                    str(asset_path),
                    "--repo",
                    repo,
                    "--title",
                    f"{candidate['title']} · {candidate['version']}",
                    "--notes-file",
                    str(notes_path),
                    "--latest=false",
                ]
            )
        candidate["releaseTag"] = release_tag
        candidate["url"] = release_download_url(repo, release_tag, asset_name)

    write_catalog_and_commit(candidate, str(site.get("branch") or "main"))
    update_labels(
        repo,
        parsed.number,
        parsed.labels,
        add={parsed.submission_label, LABEL_PUBLISHED},
        remove={LABEL_REVIEW, LABEL_APPROVED, LABEL_INVALID},
    )
    post_comment(repo, parsed.number, publish_comment(parsed, candidate, taxonomy))
    close_issue(repo, parsed.number)
    print(f"#{parsed.number} 已发布为 {candidate['id']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "publish"])
    parser.add_argument("--issue-json", required=True, help="GitHub Issue API 返回的 JSON 文件")
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY", ""),
        help="owner/repo，默认读取 GITHUB_REPOSITORY",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.repo:
        raise ArchiveError("缺少 --repo 或 GITHUB_REPOSITORY")
    if args.command == "prepare":
        return cmd_prepare(args)
    return cmd_publish(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ArchiveError as error:
        print(f"错误：{error}", file=sys.stderr)
        raise SystemExit(1)
