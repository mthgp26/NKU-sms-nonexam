"""Offline tests for course discovery and site generation."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_site  # noqa: E402


class TempMaterials:
    def __init__(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        self.materials = self.root / "materials"
        self.materials.mkdir()

    def file(self, relative: str, content: bytes = b"x") -> Path:
        path = self.materials / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def close(self) -> None:
        self._temp.cleanup()


class ScanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TempMaterials()
        self.addCleanup(self.temp.close)

    def test_discovers_courses_and_preserves_original_filenames(self) -> None:
        self.temp.file("README.md", b"root readme")
        self.temp.file("数学分析/期中 2025.pdf")
        self.temp.file("数学分析/图片.JPG")
        self.temp.file("数学分析/笔记/10.pdf")
        self.temp.file("数学分析/笔记/2.pdf")
        self.temp.file("数学分析/_course.json", '{"title":"数学分析"}'.encode())
        self.temp.file("数学分析/.hidden.pdf")
        self.temp.file("高等代数/作业.docx")
        self.temp.file("空课程/README.md")
        self.temp.file("_模板/示例.pdf")

        courses = build_site.scan_courses(self.temp.materials)

        self.assertEqual([course["title"] for course in courses], ["数学分析", "空课程", "高等代数"])
        math = courses[0]
        self.assertEqual(math["file_count"], 4)
        self.assertEqual(
            [file["title"] for file in math["files"]],
            ["图片.JPG", "期中 2025.pdf", "笔记/2.pdf", "笔记/10.pdf"],
        )
        self.assertEqual(math["files"][1]["ext"], "PDF")
        self.assertEqual(math["files"][0]["ext"], "JPG")
        self.assertEqual(
            math["files"][1]["url"],
            "materials/%E6%95%B0%E5%AD%A6%E5%88%86%E6%9E%90/%E6%9C%9F%E4%B8%AD%202025.pdf",
        )
        self.assertTrue(math["files"][0]["id"].startswith("file-"))
        self.assertTrue(math["id"].startswith("course-"))
        self.assertNotIn("_course.json", [file["title"] for file in math["files"]])
        self.assertNotIn(".hidden.pdf", [file["title"] for file in math["files"]])
        self.assertNotIn("_模板", [course["title"] for course in courses])

    def test_metadata_and_order(self) -> None:
        self.temp.file("math/mid.pdf")
        self.temp.file(
            "math/_course.json",
            json.dumps(
                {
                    "title": "数学分析",
                    "description": "课程简介",
                    "aliases": ["数分", "数分"],
                    "order": 10,
                },
                ensure_ascii=False,
            ).encode(),
        )
        self.temp.file("algebra/notes.pdf")
        courses = build_site.scan_courses(self.temp.materials)

        self.assertEqual(courses[0]["title"], "数学分析")
        self.assertEqual(courses[0]["description"], "课程简介")
        self.assertEqual(courses[0]["aliases"], ["数分"])
        self.assertEqual(courses[0]["order"], 10)
        self.assertEqual(courses[1]["title"], "algebra")

    def test_empty_and_hidden_course_dirs_are_skipped(self) -> None:
        self.temp.file(".hidden/a.pdf")
        self.temp.file("_template/a.pdf")
        self.assertEqual(build_site.scan_courses(self.temp.materials), [])

    def test_loose_file_at_materials_root_is_an_error(self) -> None:
        self.temp.file("loose.pdf")
        with self.assertRaises(build_site.BuildError):
            build_site.scan_courses(self.temp.materials)

    def test_invalid_course_metadata_is_an_error(self) -> None:
        self.temp.file("course/a.pdf")
        self.temp.file("course/_course.json", b'{"aliases": "not-a-list"}')
        with self.assertRaises(build_site.BuildError):
            build_site.scan_courses(self.temp.materials)

    def test_duplicate_course_titles_get_stable_unique_anchors(self) -> None:
        self.temp.file("course-a/a.pdf")
        self.temp.file("course-a/_course.json", '{"title":"重复课程"}'.encode())
        self.temp.file("course-b/a.pdf")
        self.temp.file("course-b/_course.json", '{"title":"重复课程"}'.encode())
        courses = build_site.scan_courses(self.temp.materials)
        self.assertEqual(len({course["id"] for course in courses}), 2)

    def test_file_notes_are_attached_and_notes_file_is_hidden(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file("课程/notes/b.jpg")
        self.temp.file(
            "课程/_notes.json",
            json.dumps(
                {"a.pdf": "期中复习笔记", "notes/b.jpg": "反例整理"},
                ensure_ascii=False,
            ).encode(),
        )
        courses = build_site.scan_courses(self.temp.materials)
        self.assertEqual([file["note"] for file in courses[0]["files"]], ["期中复习笔记", "反例整理"])
        self.assertNotIn("_notes.json", [file["title"] for file in courses[0]["files"]])

    def test_file_metadata_supports_tag_and_class_context(self) -> None:
        self.temp.file("课程/信息论教材.pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps(
                {
                    "信息论教材.pdf": {
                        "tag": "教材",
                        "class": "大类",
                        "teacher": "张老师",
                        "remark": "省身班使用另一本。",
                        "note": "大类班教材。",
                    }
                },
                ensure_ascii=False,
            ).encode(),
        )
        courses = build_site.scan_courses(self.temp.materials)
        file = courses[0]["files"][0]
        self.assertEqual(file["tag"], "教材")
        self.assertEqual(file["class"], "大类")
        self.assertEqual(file["teacher"], "张老师")
        self.assertEqual(file["remark"], "省身班使用另一本。")
        self.assertEqual(file["note"], "大类班教材。")

    def test_file_metadata_keys_preserve_fullwidth_punctuation(self) -> None:
        self.temp.file("课程/泛函分析（第三版） (刘炳初).pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps(
                {"泛函分析（第三版） (刘炳初).pdf": {"tag": "教材"}},
                ensure_ascii=False,
            ).encode(),
        )
        courses = build_site.scan_courses(self.temp.materials)
        self.assertEqual(courses[0]["files"][0]["tag"], "教材")

    def test_unknown_file_metadata_field_is_an_error(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps({"a.pdf": {"note": "备注", "unknown": "值"}}, ensure_ascii=False).encode(),
        )
        with self.assertRaises(build_site.BuildError):
            build_site.scan_courses(self.temp.materials)

    def test_note_over_fifty_characters_is_an_error(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps({"a.pdf": "字" * 51}, ensure_ascii=False).encode(),
        )
        with self.assertRaises(build_site.BuildError):
            build_site.scan_courses(self.temp.materials)

    def test_remark_over_hundred_characters_is_an_error(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps({"a.pdf": {"remark": "字" * 101}}, ensure_ascii=False).encode(),
        )
        with self.assertRaises(build_site.BuildError):
            build_site.scan_courses(self.temp.materials)

    def test_note_for_missing_file_is_an_error(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps({"missing.pdf": "备注"}, ensure_ascii=False).encode(),
        )
        with self.assertRaises(build_site.BuildError):
            build_site.scan_courses(self.temp.materials)


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.template = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.config = build_site.load_config(ROOT / "config" / "site.json")

    def setUp(self) -> None:
        self.temp = TempMaterials()
        self.addCleanup(self.temp.close)

    def _make_courses(self) -> list[dict]:
        self.temp.file("数学分析/期中.pdf", b"abc")
        self.temp.file("数学分析/notes/极限.jpg", b"abcd")
        self.temp.file(
            "数学分析/_course.json",
            b'{"title":"\\u6570\\u5b66\\u5206\\u6790", "aliases":["\\u6570\\u5206"]}',
        )
        return build_site.scan_courses(self.temp.materials)

    def test_site_renders_course_sections_links_and_search_data(self) -> None:
        courses = self._make_courses()
        page = build_site.render_site(self.template, self.config, courses)

        self.assertIn("数学分析", page)
        self.assertIn('href="assets/css/style.css"', page)
        self.assertIn('src="assets/js/app.js"', page)
        self.assertIn('id="course-数学分析"', page)
        self.assertIn("期中.pdf", page)
        self.assertIn("notes/极限.jpg", page)
        self.assertIn('id="search-data"', page)
        self.assertNotRegex(page, r"\{\{[A-Z0-9_]+\}\}")
        self.assertIn('href="materials/%E6%95%B0%E5%AD%A6%E5%88%86%E6%9E%90/%E6%9C%9F%E4%B8%AD.pdf"', page)
        self.assertIn("课程索引（1 门课程，2 份资料）", page)

        data_text = page.split('<script id="search-data" type="application/json">', 1)[1].split("</script>", 1)[0]
        data = json.loads(data_text)
        self.assertEqual(data["courses"][0]["title"], "数学分析")
        self.assertEqual(data["courses"][0]["aliases"], ["数分"])
        self.assertEqual(len(data["courses"][0]["files"]), 2)

    def test_empty_materials_renders_empty_state(self) -> None:
        page = build_site.render_site(self.template, self.config, [])
        self.assertIn("还没有课程资料", page)
        self.assertIn("课程索引（0 门课程，0 份资料）", page)
        self.assertIn('{"courses":[]}', page)

    def test_multiple_formats_are_listed(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file("课程/b.png")
        self.temp.file("课程/c.docx")
        self.temp.file("课程/d.pptx")
        self.temp.file("课程/e.pptx")
        self.temp.file("课程/f.zip")
        courses = build_site.scan_courses(self.temp.materials)
        page = build_site.render_site(self.template, self.config, courses)
        for ext in ("PDF", "PNG", "DOCX", "PPTX", "ZIP"):
            self.assertIn(f"[{ext}]", page)

    def test_file_tag_and_class_context_are_rendered_and_searchable(self) -> None:
        self.temp.file("课程/信息论教材.pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps(
                {
                    "信息论教材.pdf": {
                        "tag": "教材",
                        "class": "大类",
                        "teacher": "张老师",
                        "remark": "省身班使用另一本<教材>。",
                    }
                },
                ensure_ascii=False,
            ).encode(),
        )
        courses = build_site.scan_courses(self.temp.materials)
        page = build_site.render_site(self.template, self.config, courses)

        self.assertIn('<span class="file-tag">教材</span>', page)
        self.assertIn('class="file-context"', page)
        self.assertIn("班级：大类 · 老师：张老师 · 说明：省身班使用另一本&lt;教材&gt;。", page)
        self.assertNotIn("省身班使用另一本<教材>。", page)
        data_text = page.split('<script id="search-data" type="application/json">', 1)[1].split("</script>", 1)[0]
        data_file = json.loads(data_text)["courses"][0]["files"][0]
        self.assertEqual(data_file["tag"], "教材")
        self.assertEqual(data_file["class"], "大类")
        self.assertEqual(data_file["teacher"], "张老师")
        self.assertEqual(data_file["remark"], "省身班使用另一本<教材>。")

    def test_file_note_renders_with_tooltip_and_is_searchable(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file(
            "课程/_notes.json",
            json.dumps({"a.pdf": "重点<内容>"}, ensure_ascii=False).encode(),
        )
        courses = build_site.scan_courses(self.temp.materials)
        page = build_site.render_site(self.template, self.config, courses)

        self.assertIn('class="file-note"', page)
        self.assertIn('title="重点&lt;内容&gt;"', page)
        self.assertIn("注：重点&lt;内容&gt;", page)
        data_text = page.split('<script id="search-data" type="application/json">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(data_text)["courses"][0]["files"][0]["note"], "重点<内容>")

    def test_course_description_and_html_are_escaped(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file("课程/_course.json", json.dumps({
            "title": "<script>alert(1)</script>",
            "description": "<b>description</b>",
        }).encode())
        courses = build_site.scan_courses(self.temp.materials)
        page = build_site.render_site(self.template, self.config, courses)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("&lt;b&gt;description&lt;/b&gt;", page)

    def test_email_configuration_switches_contact_method(self) -> None:
        config = dict(self.config)
        config["contact_email"] = "owner@example.com"
        email_bullet, contact_link = build_site.render_contact_parts(config)
        self.assertIn("mailto:owner@example.com", email_bullet)
        self.assertIn("owner@example.com", contact_link)

        config["contact_email"] = ""
        email_bullet, contact_link = build_site.render_contact_parts(config)
        self.assertNotIn("mailto:", email_bullet)
        self.assertIn("GitHub", contact_link)

    def test_build_site_copies_assets_and_materials(self) -> None:
        self.temp.file("课程/a.pdf")
        self.temp.file("课程/_course.json", b'{"title": "\xe8\xaf\xbe\xe7\xa8\x8b"}')
        self.temp.file("课程/.hidden.pdf")
        contributors_path = self.temp.root / "CONTRIBUTORS.md"
        contributors_path.write_text("- 测试贡献者\n", encoding="utf-8")
        output = self.temp.root / "out"
        courses = build_site.build_site(
            materials_dir=self.temp.materials,
            output_dir=output,
            template_path=ROOT / "index.html",
            assets_dir=ROOT / "assets",
            config_path=ROOT / "config" / "site.json",
            contributors_path=contributors_path,
        )
        self.assertEqual(len(courses), 1)
        self.assertTrue((output / "index.html").is_file())
        self.assertIn("测试贡献者", (output / "index.html").read_text(encoding="utf-8"))
        self.assertTrue((output / "upload.html").is_file())
        self.assertTrue((output / "courses.json").is_file())
        self.assertEqual(
            json.loads((output / "courses.json").read_text(encoding="utf-8")),
            [{"dir": "课程", "title": "课程", "file_count": 1}],
        )
        self.assertTrue((output / "assets" / "css" / "style.css").is_file())
        self.assertTrue((output / "assets" / "js" / "upload.js").is_file())
        self.assertTrue((output / "materials" / "课程" / "a.pdf").is_file())
        self.assertFalse((output / "materials" / "课程" / "_course.json").exists())
        self.assertFalse((output / "materials" / "课程" / ".hidden.pdf").exists())


class UploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = build_site.load_config(ROOT / "config" / "site.json")
        cls.index_template = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.upload_template = (ROOT / "upload.html").read_text(encoding="utf-8")

    def test_upload_bullet_is_hidden_without_oauth_config(self) -> None:
        config = dict(self.config)
        config["upload_oauth_client_id"] = ""
        config["upload_worker_url"] = ""
        page = build_site.render_site(self.index_template, config, [])
        self.assertNotIn("upload.html", page)
        self.assertNotIn('class="upload-cta"', page)

        config["upload_oauth_client_id"] = "Iv1.example"
        config["upload_worker_url"] = "https://worker.example.workers.dev"
        page = build_site.render_site(self.index_template, config, [])
        self.assertIn('href="upload.html"', page)
        self.assertIn('class="upload-cta"', page)
        self.assertIn(">上传资料</a>", page)
        self.assertIn("使用 GitHub 账号登录", page)

    def test_upload_page_contains_form_and_config(self) -> None:
        config = dict(self.config)
        config["upload_oauth_client_id"] = "Iv1.example"
        config["upload_worker_url"] = "https://worker.example.workers.dev"
        page = build_site.render_upload_page(self.upload_template, config)
        self.assertNotIn("{{", page)
        self.assertIn('id="upload-form"', page)
        self.assertIn('name="is-textbook"', page)
        self.assertIn('id="upload-note"', page)
        self.assertIn('maxlength="50"', page)
        self.assertIn('id="upload-contributor-field"', page)
        self.assertIn('id="upload-contributor-name"', page)
        self.assertIn('value="大类"', page)
        self.assertIn('"clientId":"Iv1.example"', page)
        self.assertIn('"workerUrl":"https://worker.example.workers.dev"', page)

    def test_upload_config_requires_both_values(self) -> None:
        base = dict(self.config)
        for key in ("upload_oauth_client_id", "upload_worker_url"):
            base[key] = ""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "site.json"
            path.write_text(
                json.dumps({**base, "upload_oauth_client_id": "Iv1.example"}),
                encoding="utf-8",
            )
            with self.assertRaises(build_site.BuildError):
                build_site.load_config(path)

            path.write_text(
                json.dumps(
                    {
                        **base,
                        "upload_oauth_client_id": "Iv1.example",
                        "upload_worker_url": "http://worker.example.workers.dev",
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(build_site.BuildError):
                build_site.load_config(path)


class ContributorTests(unittest.TestCase):
    def test_parse_contributors_and_ignore_comments(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CONTRIBUTORS.md"
            path.write_text(
                "# 贡献者名单\n\n"
                "<!--\n- 不应出现的人\n-->\n\n"
                "- 张三\n"
                "- [李四](https://example.com)\n"
                "- [重复](https://example.com)\n"
                "- [重复](https://example.com)\n"
                "---\n"
                "* 王五\n",
                encoding="utf-8",
            )
            people = build_site.load_contributors(path)
        self.assertEqual(
            people,
            [
                {"name": "张三", "url": ""},
                {"name": "李四", "url": "https://example.com"},
                {"name": "重复", "url": "https://example.com"},
                {"name": "王五", "url": ""},
            ],
        )

    def test_missing_contributors_file_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.md"
            self.assertEqual(build_site.load_contributors(path), [])

    def test_contributor_links_must_be_http(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CONTRIBUTORS.md"
            path.write_text("- [某人](ftp://example.com)\n", encoding="utf-8")
            with self.assertRaises(build_site.BuildError):
                build_site.load_contributors(path)

    def test_contributor_names_are_escaped(self) -> None:
        contributors = [{"name": "<b>张三</b>", "url": ""}]
        rendered = build_site.render_contributors(contributors)
        self.assertNotIn("<b>", rendered)
        self.assertIn("&lt;b&gt;张三&lt;/b&gt;", rendered)

    def test_page_includes_contributor_list_and_edit_link(self) -> None:
        template = (ROOT / "index.html").read_text(encoding="utf-8")
        config = build_site.load_config(ROOT / "config" / "site.json")
        page = build_site.render_site(
            template,
            config,
            [],
            [
                {"name": "张三", "url": ""},
                {"name": "李四", "url": "https://example.com"},
            ],
        )
        self.assertIn("贡献者名单", page)
        self.assertIn("张三", page)
        self.assertIn('href="https://example.com"', page)
        self.assertIn("/edit/main/CONTRIBUTORS.md", page)
        self.assertNotIn("还没有登记贡献者", page)


class HelperTests(unittest.TestCase):
    def test_natural_sort_key(self) -> None:
        values = ["10.pdf", "2.pdf", "1.pdf"]
        self.assertEqual(sorted(values, key=build_site.natural_sort_key), ["1.pdf", "2.pdf", "10.pdf"])

    def test_slugify_keeps_chinese(self) -> None:
        self.assertEqual(build_site.slugify("数学分析 I"), "数学分析-i")

    def test_human_size(self) -> None:
        self.assertEqual(build_site.human_size(512), "512 B")
        self.assertEqual(build_site.human_size(2048), "2 KB")
        self.assertEqual(build_site.human_size(5 * 1024 * 1024), "5.0 MB")


if __name__ == "__main__":
    unittest.main()
