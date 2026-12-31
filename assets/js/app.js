/* Minimal index search: "course name + keyword" -> jump to a course section. */
(() => {
  "use strict";

  const dataNode = document.getElementById("search-data");
  const form = document.getElementById("search-form");
  const input = document.getElementById("search-input");
  const status = document.getElementById("search-status");
  const results = document.getElementById("search-results");
  if (!dataNode || !form || !input || !status || !results) return;

  let courses = [];
  try {
    const parsed = JSON.parse(dataNode.textContent || "{}");
    courses = Array.isArray(parsed.courses) ? parsed.courses : [];
  } catch (error) {
    console.warn("Could not parse search data", error);
  }

  function normalize(value) {
    return String(value || "")
      .normalize("NFKC")
      .toLowerCase()
      .replace(/\s+/g, " ")
      .trim();
  }

  function tokenize(value) {
    return normalize(value).split(" ").filter(Boolean);
  }

  function fileSearchText(file) {
    return normalize(
      [file.title, file.note, file.tag, file["class"], file.teacher, file.remark]
        .filter(Boolean)
        .join(" "),
    );
  }

  function cleanKeyword(value) {
    return value
      .replace(/^[\s,，、;；:：/|]+/, "")
      .replace(/[\s,，、;；:：/|]+$/, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function clearHighlights() {
    document.querySelectorAll(".file.is-match").forEach((node) => {
      node.classList.remove("is-match");
    });
  }

  function scrollToAnchor(id) {
    const target = document.getElementById(id);
    if (!target) return;
    target.scrollIntoView({ block: "start" });
  }

  function setUrl(query, anchorId) {
    const url = new URL(window.location.href);
    if (query) url.searchParams.set("q", query);
    else url.searchParams.delete("q");
    url.hash = anchorId ? anchorId : "";
    try {
      window.history.replaceState(null, "", url);
    } catch (_error) {
      /* file:// previews may reject history changes */
    }
  }

  function setStatus(text) {
    status.textContent = text;
  }

  function resultGroup(title, entries) {
    const group = document.createElement("div");
    group.className = "result-group";
    const heading = document.createElement("p");
    heading.className = "result-group-title";
    heading.textContent = title;
    group.append(heading);

    const list = document.createElement("ul");
    list.className = "result-list";
    entries.forEach((entry) => list.append(entry));
    group.append(list);
    return group;
  }

  function resultCourse(course) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = `#${course.id}`;
    link.textContent = course.title;
    item.append(link);
    if (course.files.length) {
      const count = document.createElement("span");
      count.className = "result-course";
      count.textContent = ` · ${course.files.length} 份`;
      item.append(count);
    }
    return item;
  }

  function resultFile(course, file) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = `#${file.id}`;
    const kind = document.createElement("span");
    kind.className = "file-kind";
    kind.textContent = `[${file.ext}]`;
    link.append(kind, document.createTextNode(` ${file.title}`));
    item.append(link);

    const where = document.createElement("span");
    where.className = "result-course";
    where.textContent = ` · ${course.title}`;
    item.append(where);
    return item;
  }

  function showResults(courseMatches, fileMatches) {
    results.replaceChildren();
    if (!courseMatches.length && !fileMatches.length) {
      results.hidden = true;
      return;
    }
    if (courseMatches.length) {
      results.append(
        resultGroup(
          "课程",
          courseMatches.map((course) => resultCourse(course)),
        ),
      );
    }
    if (fileMatches.length) {
      results.append(
        resultGroup(
          "资料",
          fileMatches
            .slice(0, 100)
            .map(({ course, file }) => resultFile(course, file)),
        ),
      );
    }
    results.hidden = false;
  }

  const names = [];
  const seenNames = new Set();
  courses.forEach((course) => {
    const namesForCourse = [course.title, ...(course.aliases || [])];
    namesForCourse.forEach((name) => {
      const normalized = normalize(name);
      if (!normalized || seenNames.has(`${normalized}\u0000${course.id}`)) return;
      seenNames.add(`${normalized}\u0000${course.id}`);
      names.push({ name: normalized, course });
    });
  });
  names.sort((a, b) => b.name.length - a.name.length);

  function isWordCharacter(char) {
    return Boolean(char) && /[A-Za-z0-9]/.test(char);
  }

  function findCourseInQuery(query) {
    for (const entry of names) {
      const wholeCourseNameIsAscii = /^[\x00-\x7F]+$/.test(entry.name);
      let index = query.indexOf(entry.name);
      while (index !== -1) {
        const before = query[index - 1] || "";
        const after = query[index + entry.name.length] || "";
        if (
          !wholeCourseNameIsAscii ||
          (!isWordCharacter(before) && !isWordCharacter(after))
        ) {
          return entry;
        }
        index = query.indexOf(entry.name, index + 1);
      }
    }
    return null;
  }

  function matchFiles(course, keyword) {
    const tokens = tokenize(keyword);
    if (!tokens.length) return [];
    return course.files.filter((file) => {
      const text = fileSearchText(file);
      return tokens.every((token) => text.includes(token));
    });
  }

  function search(rawQuery, { updateUrl = true, scroll = true } = {}) {
    const original = rawQuery.trim();
    const query = normalize(original);
    clearHighlights();
    setStatus("");

    if (!query) {
      showResults([], []);
      if (updateUrl) setUrl("", "");
      return;
    }

    const courseEntry = findCourseInQuery(query);
    if (courseEntry) {
      const course = courseEntry.course;
      const keyword = cleanKeyword(query.replace(courseEntry.name, " "));

      if (!keyword) {
        setStatus(`已跳转到课程：${course.title}`);
        showResults([], []);
        if (updateUrl) setUrl(original, course.id);
        if (scroll) scrollToAnchor(course.id);
        return;
      }

      const matches = matchFiles(course, keyword);
      matches.forEach((file) => {
        const node = document.getElementById(file.id);
        if (node) node.classList.add("is-match");
      });

      if (matches.length) {
        setStatus(`已定位到课程「${course.title}」，标出 ${matches.length} 份包含“${keyword}”的资料。`);
      } else {
        setStatus(`已定位到课程「${course.title}」，但没有找到包含“${keyword}”的文件。`);
      }
      showResults([], []);
      if (updateUrl) setUrl(original, course.id);
      if (scroll) scrollToAnchor(course.id);
      return;
    }

    const tokens = tokenize(query);
    const courseMatches = courses.filter((course) => {
      const text = normalize(
        [course.title, ...(course.aliases || []), course.description].join(" "),
      );
      return tokens.every((token) => text.includes(token));
    });
    const fileMatches = [];
    courses.forEach((course) => {
      course.files.forEach((file) => {
        const text = fileSearchText(file);
        if (tokens.every((token) => text.includes(token))) {
          fileMatches.push({ course, file });
        }
      });
    });

    if (!courseMatches.length && !fileMatches.length) {
      setStatus(`没有找到与“${original}”相关的课程或资料。`);
      showResults([], []);
      if (updateUrl) setUrl(original, "");
      return;
    }

    const filePreview = fileMatches.slice(0, 100);
    const statusParts = [];
    if (courseMatches.length) statusParts.push(`${courseMatches.length} 门课程`);
    if (fileMatches.length) statusParts.push(`${fileMatches.length} 份资料`);
    setStatus(
      `找到 ${statusParts.join("、")}。` +
        (fileMatches.length > filePreview.length ? `资料结果只显示前 ${filePreview.length} 条。` : ""),
    );
    showResults(courseMatches, filePreview);
    if (updateUrl) setUrl(original, "");
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    search(input.value);
  });

  const initialQuery = new URLSearchParams(window.location.search).get("q");
  if (initialQuery) {
    input.value = initialQuery;
    search(initialQuery, { updateUrl: false, scroll: !window.location.hash });
  }
})();
