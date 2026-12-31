"""Offline unit tests for the archive's validation and build logic."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_catalog  # noqa: E402
import common  # noqa: E402
import ingest  # noqa: E402


class CommonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.taxonomy = common.load_taxonomy()
        cls.site = common.load_site_config()
        cls.subjects = common.id_map(cls.taxonomy["subjects"])
        cls.material_types = common.id_map(cls.taxonomy["material_types"])
        cls.licenses = common.id_map(cls.taxonomy["licenses"])

    def test_term_normalization(self) -> None:
        self.assertEqual(common.normalize_term("2025-2026-1"), "2025-2026-1")
        self.assertEqual(common.normalize_term(" 2025–2026－2 "), "2025-2026-2")
        self.assertEqual(common.normalize_term("unknown"), "unknown")
        self.assertEqual(common.normalize_term("未注明"), "unknown")
        with self.assertRaises(common.ArchiveError):
            common.normalize_term("2025-2027-1")
        with self.assertRaises(common.ArchiveError):
            common.normalize_term("2025-2026-4")
        with self.assertRaises(common.ArchiveError):
            common.normalize_term("2025秋")

    def test_version_normalization(self) -> None:
        self.assertEqual(common.normalize_version("v1"), "v1")
        self.assertEqual(common.normalize_version("V02"), "v2")
        self.assertEqual(common.normalize_version("3"), "v3")
        self.assertEqual(common.normalize_version(""), "v1")
        with self.assertRaises(common.ArchiveError):
            common.normalize_version("v0")
        with self.assertRaises(common.ArchiveError):
            common.normalize_version("v100")
        with self.assertRaises(common.ArchiveError):
            common.normalize_version("latest")

    def test_canonical_filename(self) -> None:
        filename = common.build_filename(
            self.subjects["math-analysis"],
            self.material_types["lecture"],
            "2025-2026-1",
            "幂级数与 一致收敛",
            "v1",
        )
        self.assertEqual(
            filename,
            "MATH-ANALYSIS__LEC__2025-2026-1__幂级数与-一致收敛__v1.pdf",
        )
        self.assertNotIn("?", filename)
        self.assertNotIn("/", filename)

    def test_title_cleaning(self) -> None:
        self.assertEqual(
            common.normalize_title("  幂级数：一致收敛  "), "幂级数：一致收敛"
        )
        self.assertEqual(common.title_to_slug('a/b:c*? <d>'), "abc-d")
        with self.assertRaises(common.ArchiveError):
            common.normalize_title("   ")

    def test_repo_url(self) -> None:
        owner, repo = common.repo_slug_from_url(
            "https://github.com/mthgp26/NKU-sms-nonexam/"
        )
        self.assertEqual((owner, repo), ("mthgp26", "NKU-sms-nonexam"))
        owner, repo = common.repo_slug_from_url("github.com/owner/repo.git")
        self.assertEqual((owner, repo), ("owner", "repo"))
        for bad in (
            "https://gitlab.com/owner/repo",
            "https://github.com/owner/repo/tree/main",
            "https://github.com/owner",
            "javascript:alert(1)",
            "https://github.com/owner/repo?x=1",
        ):
            with self.assertRaises(common.ArchiveError, msg=bad):
                common.repo_slug_from_url(bad)

    def test_exam_terms(self) -> None:
        self.assertEqual(common.contains_prohibited_exam_terms("2025 数学分析真题"), ["真题"])
        self.assertTrue(common.contains_prohibited_exam_terms("Past Exam Paper"))
        self.assertEqual(common.contains_prohibited_exam_terms("习题解答与复习提纲"), [])
        self.assertEqual(common.contains_prohibited_exam_terms("2025 考试答案"), ["考试答案"])

    def test_filename_rejects_title_without_usable_characters(self) -> None:
        with self.assertRaises(common.ArchiveError):
            common.build_filename(
                self.subjects["math-analysis"],
                self.material_types["lecture"],
                "2025-2026-1",
                "///???",
                "v1",
            )

    def test_attachment_extraction(self) -> None:
        text = (
            "[a.pdf](https://github.com/user-attachments/files/12345/a.pdf) "
            "[b.pdf](https://github.com/user-attachments/files/12345/a.pdf)"
        )
        self.assertEqual(
            common.attachment_urls(text),
            ["https://github.com/user-attachments/files/12345/a.pdf"],
        )


def form_sections() -> dict[str, str]:
    tax = common.load_taxonomy()
    subject = next(s for s in tax["subjects"] if s["id"] == "math-analysis")
    material_type = next(t for t in tax["material_types"] if t["id"] == "lecture")
    license_label = tax["licenses"][1]["label"]
    return {
        "科目": subject["label"],
        "资料类型": material_type["label"],
        "资料标题": "幂级数与一致收敛",
        "学年学期": "2025-2026-1",
        "版本": "v1",
        "授课教师": "张老师",
        "作者 / 整理者": "李同学",
        "补充说明": "第三章",
        "公开许可": license_label,
        "确认声明": (
            "- [X] 我确认这不是考试真题、考试回忆题或考试答案，且资料中不包含上述内容。\n"
            "- [X] 我确认有权公开这份资料，并同意按上方所选许可发布。"
        ),
        "PDF 文件": (
            "[notes.pdf](https://github.com/user-attachments/files/12345/notes.pdf)"
        ),
    }


def project_sections() -> dict[str, str]:
    tax = common.load_taxonomy()
    subject = next(s for s in tax["subjects"] if s["id"] == "math-analysis")
    project_type = next(t for t in tax["project_types"] if t["id"] == "course-project")
    return {
        "项目名称": "数学分析演示项目",
        "GitHub 项目链接": "https://github.com/example/math-project",
        "相关科目": subject["label"],
        "项目类型": project_type["label"],
        "项目简介": "一个用于课堂教学演示的公开数学项目。",
        "确认声明": (
            "- [X] 我确认这是公开仓库，且项目本身不以传播考试真题、考试回忆题或考试答案为目的。\n"
            "- [X] 我确认有权公开或链接该项目，并了解项目许可以仓库为准。"
        ),
    }


def make_body(sections: dict[str, str], *, checkbox_uncheck: bool = False) -> str:
    parts: list[str] = []
    for label, value in sections.items():
        if checkbox_uncheck and label == "确认声明":
            value = value.replace("[X]", "[ ]")
        parts.append(f"### {label}\n\n{value}")
    return "\n\n".join(parts) + "\n"


def pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


class IssueParsingTests(unittest.TestCase):
    def test_parse_pdf_form(self) -> None:
        issue = {
            "number": 12,
            "body": make_body(form_sections()),
            "user": {"login": "octocat"},
            "labels": [{"name": "submission:pdf"}],
        }
        parsed = ingest.parse_issue(issue)
        self.assertIsNotNone(parsed)
        assert parsed
        self.assertEqual(parsed.kind, "pdf")
        self.assertEqual(parsed.author, "octocat")
        self.assertEqual(parsed.raw["material_title"], "幂级数与一致收敛")
        self.assertEqual(parsed.raw["term"], "2025-2026-1")

    def test_parse_project_form(self) -> None:
        issue = {
            "number": 13,
            "body": make_body(project_sections()),
            "user": {"login": "octocat"},
            "labels": [],
        }
        parsed = ingest.parse_issue(issue)
        self.assertIsNotNone(parsed)
        assert parsed
        self.assertEqual(parsed.kind, "project")
        self.assertEqual(parsed.raw["subject"], "数学分析")

    def test_unrelated_issue_is_ignored(self) -> None:
        self.assertIsNone(
            ingest.parse_issue(
                {"number": 1, "body": "普通讨论内容", "user": {"login": "a"}, "labels": []}
            )
        )

    def test_missing_checkbox_is_reported(self) -> None:
        issue = {
            "number": 14,
            "body": make_body(form_sections(), checkbox_uncheck=True),
            "user": {"login": "octocat"},
            "labels": [],
        }
        parsed = ingest.parse_issue(issue)
        assert parsed
        missing = ingest.missing_confirmations(
            parsed.raw["confirm"], common.REQUIRED_PDF_CONFIRMATIONS
        )
        self.assertEqual(len(missing), 2)


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.taxonomy = common.load_taxonomy()
        cls.site = common.load_site_config()

    def _parsed(self, kind: str = "pdf") -> ingest.ParsedIssue:
        sections = form_sections() if kind == "pdf" else project_sections()
        issue = {
            "number": 21,
            "body": make_body(sections),
            "user": {"login": "octocat"},
            "labels": [],
        }
        parsed = ingest.parse_issue(issue)
        assert parsed
        return parsed

    def _validate(
        self,
        parsed: ingest.ParsedIssue,
        *,
        records: list[dict] | None = None,
        download: bytes | Exception | None = None,
        repo: dict | Exception | None = None,
    ) -> ingest.ValidationOutcome:
        if download is None:
            download = pdf_bytes()

        def fake_download(_url: str) -> bytes:
            if isinstance(download, Exception):
                raise download
            return download

        if repo is None:
            repo = {
                "fullName": "example/math-project",
                "url": "https://github.com/example/math-project",
                "license": "MIT",
                "language": "Python",
                "archived": False,
            }

        def fake_repo(_slug: str) -> dict:
            if isinstance(repo, Exception):
                raise repo
            return repo

        return ingest.validate_parsed(
            parsed,
            self.taxonomy,
            self.site,
            records or [],
            download_pdf_bytes=fake_download,
            fetch_repo_metadata=fake_repo,
        )

    def test_valid_pdf(self) -> None:
        outcome = self._validate(self._parsed())
        self.assertTrue(outcome.valid, outcome.errors)
        assert outcome.candidate
        self.assertEqual(outcome.candidate["id"], "pdf-21")
        self.assertEqual(outcome.candidate["contributor"], "octocat")
        self.assertEqual(
            outcome.candidate["filename"],
            "MATH-ANALYSIS__LEC__2025-2026-1__幂级数与一致收敛__v1.pdf",
        )
        self.assertEqual(outcome.candidate["bytes"], len(pdf_bytes()))
        self.assertEqual(len(outcome.candidate["sha256"]), 64)

    def test_exam_keyword_is_rejected(self) -> None:
        parsed = self._parsed()
        parsed.raw["material_title"] = "2025 数学分析真题"
        outcome = self._validate(parsed)
        self.assertFalse(outcome.valid)
        self.assertTrue(any("真题" in error for error in outcome.errors))

    def test_bad_pdf_header_is_rejected(self) -> None:
        outcome = self._validate(self._parsed(), download=b"<html>not a pdf</html>")
        self.assertFalse(outcome.valid)
        self.assertTrue(any("PDF" in error for error in outcome.errors))

    def test_truncated_pdf_is_rejected(self) -> None:
        outcome = self._validate(self._parsed(), download=b"%PDF-1.4\n1 0 obj\n")
        self.assertFalse(outcome.valid)
        self.assertTrue(any("文件尾" in error for error in outcome.errors))

    def test_missing_file_is_rejected(self) -> None:
        parsed = self._parsed()
        parsed.raw["file"] = ""
        outcome = self._validate(parsed)
        self.assertFalse(outcome.valid)
        self.assertTrue(any("PDF" in error for error in outcome.errors))

    def test_duplicate_filename_is_rejected(self) -> None:
        records = [
            {
                "kind": "pdf",
                "issue": 11,
                "filename": "MATH-ANALYSIS__LEC__2025-2026-1__幂级数与一致收敛__v1.pdf",
            }
        ]
        outcome = self._validate(self._parsed(), records=records)
        self.assertFalse(outcome.valid)
        self.assertTrue(any("同名文件" in error for error in outcome.errors))

    def test_valid_project(self) -> None:
        outcome = self._validate(self._parsed("project"))
        self.assertTrue(outcome.valid, outcome.errors)
        assert outcome.candidate
        self.assertEqual(outcome.candidate["id"], "project-21")
        self.assertEqual(outcome.candidate["url"], "https://github.com/example/math-project")
        self.assertEqual(outcome.candidate["license"], "MIT")

    def test_private_or_missing_repo_is_rejected(self) -> None:
        outcome = self._validate(
            self._parsed("project"), repo=common.ArchiveError("仓库不存在或不是公开仓库")
        )
        self.assertFalse(outcome.valid)
        self.assertTrue(any("仓库" in error for error in outcome.errors))

    def test_duplicate_project_is_rejected(self) -> None:
        records = [
            {
                "kind": "project",
                "issue": 9,
                "url": "https://github.com/example/math-project",
            }
        ]
        outcome = self._validate(self._parsed("project"), records=records)
        self.assertFalse(outcome.valid)
        self.assertTrue(any("已经收录" in error for error in outcome.errors))


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.taxonomy = common.load_taxonomy()
        cls.site = common.load_site_config()

    def test_record_validation_and_readme_rendering(self) -> None:
        record = {
            "id": "pdf-42",
            "kind": "pdf",
            "subject": "math-analysis",
            "type": "lecture",
            "title": "幂级数 | 一致收敛",
            "term": "2025-2026-1",
            "version": "v1",
            "instructor": "",
            "credit": "",
            "contributor": "octocat",
            "description": "",
            "license": "CC-BY-4.0",
            "filename": "MATH-ANALYSIS__LEC__2025-2026-1__幂级数-一致收敛__v1.pdf",
            "url": "https://github.com/example/repo/releases/download/material-42/a.pdf",
            "releaseTag": "material-42",
            "bytes": 1234,
            "sha256": "a" * 64,
            "issue": 42,
            "issueUrl": "https://github.com/example/repo/issues/42",
            "publishedAt": "2026-12-31T00:00:00Z",
        }
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            (temp / "records").mkdir()
            (temp / "README.md").write_text(
                f"{common.CATALOG_START}\nold\n{common.CATALOG_END}\n", encoding="utf-8"
            )
            (temp / "records" / "pdf-42.json").write_text(
                json.dumps(record, ensure_ascii=False), encoding="utf-8"
            )
            with mock.patch.object(build_catalog, "ROOT", temp), mock.patch.object(
                build_catalog, "RECORDS_DIR", temp / "records"
            ), mock.patch.object(
                build_catalog, "README_PATH", temp / "README.md"
            ), mock.patch.object(build_catalog, "CATALOG_PATH", temp / "catalog.json"):
                build_catalog.validate_record(record, self.taxonomy)
                catalog = build_catalog.build_catalog(self.taxonomy, self.site)
                section = build_catalog.render_readme_section(catalog, self.site)
                self.assertEqual(catalog["meta"]["itemCount"], 1)
                self.assertEqual(catalog["meta"]["subjectCount"], 1)
                self.assertEqual(catalog["items"][0]["subjectLabel"], "数学分析")
                self.assertIn("幂级数 \\| 一致收敛", section)
                self.assertIn("PDF 资料 · 讲义", section)
                self.assertNotIn("||", section.replace("| ---", ""))


if __name__ == "__main__":
    unittest.main()
