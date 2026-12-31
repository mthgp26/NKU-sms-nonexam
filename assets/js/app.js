/* NKU-SMS Archive — progressive catalog + naming preview. No dependencies. */
(() => {
  "use strict";

  const PAGE_SIZE = 24;
  const ALLOWED_KINDS = new Set(["all", "pdf", "project"]);
  const ALLOWED_SORTS = new Set(["newest", "oldest", "title"]);
  const KIND_LABEL = { pdf: "PDF 资料", project: "GitHub 项目" };
  const TEMPLATE = { material: "material.yml", project: "project.yml" };

  const state = {
    site: {
      repository: document.body.dataset.repository || "",
      site_url: document.body.dataset.siteUrl || "",
      limits: {},
    },
    repoUrl: "",
    issueBase: "",
    taxonomy: {
      subjects: [],
      materialTypes: [],
      projectTypes: [],
      licenses: [],
    },
    meta: {},
    items: [],
    filters: { kind: "all", subject: "", type: "", q: "", sort: "newest" },
    visible: PAGE_SIZE,
    naming: {
      currentFilename: "",
      currentTitle: "",
      currentTerm: "",
      currentVersion: "",
      isValid: false,
    },
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const dom = {};
  let searchTimer = null;
  let copyResetTimer = null;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function normalizeSearch(value) {
    return String(value || "")
      .normalize("NFKC")
      .toLowerCase()
      .replace(/\s+/g, " ")
      .trim();
  }

  function normalizeTitle(raw) {
    let text = String(raw || "")
      .normalize("NFC")
      .replace(/[\u200b\u200c\u200d\ufeff]/g, "")
      .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    return text;
  }

  function titleToSlug(title) {
    return title
      .normalize("NFC")
      .replace(/_/g, "-")
      .replace(/[\\/:*?"<>|#%\x00-\x1f\x7f]/g, "")
      .replace(/\s+/g, "-")
      .replace(/-{2,}/g, "-")
      .replace(/^[ .-]+|[ .-]+$/g, "");
  }

  function normalizeTerm(raw) {
    const text = String(raw || "")
      .normalize("NFKC")
      .trim()
      .toLowerCase()
      .replace(/[－–—−]/g, "-")
      .replace(/\s+/g, "");
    if (new Set(["unknown", "未知", "不确定", "未注明", "不详", "n/a", "na", "none"]).has(text)) {
      return { value: "unknown" };
    }
    const match = /^(\d{4})-(\d{4})-([0-3])$/.exec(text);
    if (!match || Number(match[2]) !== Number(match[1]) + 1) {
      return { error: "请填写 2025-2026-1 这样的学年学期，或填 unknown" };
    }
    return { value: `${match[1]}-${match[2]}-${match[3]}` };
  }

  function normalizeVersion(raw) {
    const text = String(raw || "v1")
      .normalize("NFKC")
      .trim();
    const match = /^[vV]?0*(\d{1,2})$/.exec(text);
    if (!match) return { error: "版本号请填写 v1、v2 这样的形式" };
    const number = Number(match[1]);
    if (number < 1 || number > 99) return { error: "版本号应在 v1 到 v99 之间" };
    return { value: `v${number}` };
  }

  function suggestTerm(date = new Date()) {
    const year = date.getFullYear();
    const month = date.getMonth() + 1;
    if (month >= 8) return `${year}-${year + 1}-1`;
    return `${year - 1}-${year}-2`;
  }

  function byteLength(text) {
    return new TextEncoder().encode(text).length;
  }

  function buildFilename(subject, materialType, term, title, version) {
    const prefix = `${subject.code}__${materialType.code}__${term}`;
    let slug = titleToSlug(title);
    let filename = `${prefix}__${slug}__${version}.pdf`;
    if (byteLength(filename) > 240) {
      const maxSlugBytes = 240 - byteLength(`${prefix}__${version}.pdf`) - 4;
      const chars = Array.from(slug);
      while (chars.length && byteLength(chars.join("")) > maxSlugBytes) chars.pop();
      slug = chars.join("").replace(/[ .-]+$/g, "");
      filename = `${prefix}__${slug}__${version}.pdf`;
    }
    return filename;
  }

  function safeGithubUrl(value) {
    try {
      const url = new URL(value, window.location.href);
      if (url.protocol !== "https:") return null;
      if (url.hostname !== "github.com") return null;
      return url.href;
    } catch (_error) {
      return null;
    }
  }

  function inferRepositoryFromLocation() {
    if (!window.location.hostname.endsWith(".github.io")) return "";
    const owner = window.location.hostname.split(".")[0];
    const pathParts = window.location.pathname.split("/").filter(Boolean);
    if (pathParts.length) {
      return `${owner}/${decodeURIComponent(pathParts[0])}`;
    }
    return `${owner}/${owner}.github.io`;
  }

  function isValidRepository(value) {
    return /^[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,38})\/[A-Za-z0-9_.-]{1,100}$/.test(value);
  }

  async function fetchJson(url) {
    const response = await fetch(url, { cache: "no-cache" });
    if (!response.ok) throw new Error(`${response.status} ${url}`);
    return response.json();
  }

  function setYear() {
    const year = $("#year");
    if (year) year.textContent = String(new Date().getFullYear());
  }

  function configureLinks() {
    const configured = typeof state.site.repository === "string" ? state.site.repository.trim() : "";
    let repository = isValidRepository(configured) ? configured : "";
    if (!repository) repository = inferRepositoryFromLocation();
    if (repository) {
      state.site.repository = repository;
      state.repoUrl = `https://github.com/${repository}`;
      state.issueBase = `${state.repoUrl}/issues/new`;
    }

    if (state.repoUrl) {
      $$("[data-repo-link]").forEach((link) => {
        link.href = state.repoUrl;
      });
      $$("[data-issue-form]").forEach((link) => {
        const template = TEMPLATE[link.dataset.issueForm];
        if (template) link.href = `${state.issueBase}?template=${template}`;
      });
      $$("[data-contact-form]").forEach((link) => {
        link.href = `${state.issueBase}?template=contact.yml`;
      });
      $$("[data-issues-link]").forEach((link) => {
        link.href = `${state.repoUrl}/issues`;
      });
      $$("[data-doc-link]").forEach((link) => {
        const path = link.dataset.docLink.replace(/^\/+/, "");
        link.href = `${state.repoUrl}/blob/main/${path}`;
      });
      $$("[data-file-link]").forEach((link) => {
        const path = link.dataset.fileLink.replace(/^\/+/, "");
        link.href = `${state.repoUrl}/blob/main/${path}`;
      });
    }
  }

  function formatUpdatedAt(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    try {
      return new Intl.DateTimeFormat("zh-CN", {
        year: "numeric",
        month: "long",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "Asia/Shanghai",
      }).format(date);
    } catch (_error) {
      return "";
    }
  }

  function populateCatalog() {
    const catalog = state.catalog || {};
    state.taxonomy = {
      subjects: Array.isArray(catalog.subjects) ? catalog.subjects : [],
      materialTypes: Array.isArray(catalog.materialTypes) ? catalog.materialTypes : [],
      projectTypes: Array.isArray(catalog.projectTypes) ? catalog.projectTypes : [],
      licenses: Array.isArray(catalog.licenses) ? catalog.licenses : [],
    };
    state.meta = catalog.meta || {};
    state.items = (Array.isArray(catalog.items) ? catalog.items : []).map((item) => {
      const searchText = [
        item.title,
        item.description,
        item.subjectLabel,
        item.typeLabel,
        item.instructor,
        item.credit,
        item.contributor,
        item.termLabel,
        item.filename,
        item.language,
        item.licenseLabel,
        item.repo,
      ]
        .filter(Boolean)
        .join(" ");
      return { ...item, _search: normalizeSearch(searchText) };
    });
  }

  function updateStats() {
    const materials = state.items.filter((item) => item.kind === "pdf").length;
    const projects = state.items.filter((item) => item.kind === "project").length;
    const stats = {
      materials,
      projects,
      subjects: new Set(state.items.map((item) => item.subject).filter(Boolean)).size,
    };
    Object.entries(stats).forEach(([key, value]) => {
      $$(`[data-stat="${key}"]`).forEach((node) => {
        node.textContent = String(value);
      });
    });
  }

  function updateUpdatedAt() {
    const updated = formatUpdatedAt(state.meta.updatedAt);
    const updatedAt = $("#updated-at");
    if (updatedAt) {
      updatedAt.textContent = updated ? `最后收录于 ${updated}` : "";
    }
    const footer = $("#footer-updated");
    if (footer) {
      footer.textContent = updated ? `目录更新于 ${updated}` : "等待第一份资料";
    }
  }

  function buildIssueUrl(template) {
    if (!state.issueBase) return "";
    return `${state.issueBase}?template=${template}`;
  }

  function showEmpty({ glyph = "∑", title, text, actions = [] }) {
    if (!dom.emptyState) return;
    dom.emptyState.replaceChildren();
    dom.emptyState.hidden = false;
    dom.emptyState.append(el("div", "empty-glyph", glyph));
    dom.emptyState.append(el("h3", "", title));
    dom.emptyState.append(el("p", "", text));
    if (actions.length) {
      const actionWrap = el("div", "empty-actions");
      actions.forEach((action) => {
        const node = action.href ? el("a", "btn btn--primary") : el("button", "btn btn--primary");
        node.textContent = action.label;
        if (action.href) {
          node.href = action.href;
          node.target = "_blank";
          node.rel = "noopener noreferrer";
        } else {
          node.type = "button";
          node.addEventListener("click", action.onClick);
        }
        if (action.variant === "secondary") node.classList.add("btn--quiet");
        actionWrap.append(node);
      });
      dom.emptyState.append(actionWrap);
    }
  }

  function showCatalogLoadError() {
    if (dom.skeleton) dom.skeleton.hidden = true;
    if (dom.grid) dom.grid.replaceChildren();
    if (dom.controls) dom.controls.hidden = true;
    if (dom.controlsSecond) dom.controlsSecond.hidden = true;
    if (dom.resultCount) dom.resultCount.textContent = "目录加载失败";
    if (dom.loadMore) dom.loadMore.hidden = true;
    showEmpty({
      glyph: "!",
      title: "目录暂时没有加载出来",
      text: "请刷新页面重试，或者直接前往 GitHub 仓库查看资料目录。",
      actions: [
        {
          label: "刷新页面",
          onClick: () => window.location.reload(),
        },
        ...(state.repoUrl
          ? [{ label: "打开 GitHub 仓库", href: state.repoUrl, variant: "secondary" }]
          : []),
      ],
    });
  }

  function setControlsVisibility(visible) {
    if (dom.controls) dom.controls.hidden = !visible;
    if (dom.controlsSecond) dom.controlsSecond.hidden = !visible;
    if (dom.loadMore) dom.loadMore.hidden = true;
  }

  function subjectOptions() {
    const subjects = state.taxonomy.subjects
      .filter((subject) => Number(subject.count || 0) > 0)
      .map((subject) => ({ id: subject.id, label: subject.label, count: Number(subject.count || 0) }));
    return subjects;
  }

  function typeOptions(kind) {
    const groups = [];
    if (kind === "all" || kind === "pdf") {
      const options = state.taxonomy.materialTypes
        .filter((entry) => Number(entry.count || 0) > 0)
        .map((entry) => ({
          value: `pdf:${entry.id}`,
          label: `${entry.label}（${Number(entry.count || 0)}）`,
          count: Number(entry.count || 0),
        }));
      if (options.length) groups.push({ label: "PDF 资料类型", options });
    }
    if (kind === "all" || kind === "project") {
      const options = state.taxonomy.projectTypes
        .filter((entry) => Number(entry.count || 0) > 0)
        .map((entry) => ({
          value: `project:${entry.id}`,
          label: `${entry.label}（${Number(entry.count || 0)}）`,
          count: Number(entry.count || 0),
        }));
      if (options.length) groups.push({ label: "项目类型", options });
    }
    return groups;
  }

  function selectedTypeIsAvailable(value) {
    if (!value) return true;
    const separator = value.indexOf(":");
    if (separator < 0) return false;
    const typeKind = value.slice(0, separator);
    const typeId = value.slice(separator + 1);
    const entries = typeKind === "pdf" ? state.taxonomy.materialTypes : typeKind === "project" ? state.taxonomy.projectTypes : [];
    return entries.some((entry) => entry.id === typeId && Number(entry.count || 0) > 0);
  }

  function populateFilterOptions() {
    if (!dom.subjectFilter) return;
    const currentSubject = state.filters.subject;
    dom.subjectFilter.replaceChildren(el("option", "", "全部科目"));
    dom.subjectFilter.firstElementChild.value = "";
    subjectOptions().forEach((subject) => {
      const option = el("option", "", `${subject.label}（${subject.count}）`);
      option.value = subject.id;
      dom.subjectFilter.append(option);
    });
    if (currentSubject && !subjectOptions().some((subject) => subject.id === currentSubject)) {
      state.filters.subject = "";
    }
    dom.subjectFilter.value = state.filters.subject;

    if (!dom.typeFilter) return;
    const currentType = state.filters.type;
    dom.typeFilter.replaceChildren(el("option", "", "全部类型"));
    dom.typeFilter.firstElementChild.value = "";
    typeOptions(state.filters.kind).forEach((group) => {
      const optgroup = document.createElement("optgroup");
      optgroup.label = group.label;
      group.options.forEach((entry) => {
        const option = el("option", "", entry.label);
        option.value = entry.value;
        optgroup.append(option);
      });
      dom.typeFilter.append(optgroup);
    });
    const available =
      selectedTypeIsAvailable(currentType) &&
      (state.filters.kind === "all" || currentType.startsWith(`${state.filters.kind}:`));
    if (!available) state.filters.type = "";
    dom.typeFilter.value = state.filters.type;
  }

  function filteredItems() {
    const query = normalizeSearch(state.filters.q);
    const typeSeparator = state.filters.type.indexOf(":");
    const typeKind = typeSeparator >= 0 ? state.filters.type.slice(0, typeSeparator) : "";
    const typeId = typeSeparator >= 0 ? state.filters.type.slice(typeSeparator + 1) : "";
    const items = state.items.filter((item) => {
      if (state.filters.kind !== "all" && item.kind !== state.filters.kind) return false;
      if (state.filters.subject && item.subject !== state.filters.subject) return false;
      if (typeKind && (item.kind !== typeKind || (item.kind === "pdf" ? item.type : item.projectType) !== typeId)) {
        return false;
      }
      if (query && !item._search.includes(query)) return false;
      return true;
    });

    const compare = (a, b) => {
      if (state.filters.sort === "title") {
        return String(a.title || "").localeCompare(String(b.title || ""), "zh-Hans-CN", {
          numeric: true,
        });
      }
      const aTime = Date.parse(a.publishedAt || "") || 0;
      const bTime = Date.parse(b.publishedAt || "") || 0;
      if (aTime === bTime) return String(a.id).localeCompare(String(b.id));
      return state.filters.sort === "oldest" ? aTime - bTime : bTime - aTime;
    };
    return items.sort(compare);
  }

  function renderCard(item) {
    const card = el("article", `card card--${item.kind}`);
    card.dataset.id = item.id || "";

    const top = el("div", "card-top");
    const badges = el("div", "badge-row");
    badges.append(el("span", `badge badge--${item.kind}`, KIND_LABEL[item.kind] || "条目"));
    if (item.typeLabel) badges.append(el("span", "badge badge--type", item.typeLabel));
    if (item.subjectLabel) badges.append(el("span", "badge badge--subject", item.subjectLabel));
    if (item.archived) badges.append(el("span", "badge badge--archived", "已归档"));
    top.append(badges);
    if (item.kind === "pdf" && item.version) {
      top.append(el("span", "version-chip", item.version));
    }
    card.append(top);

    const title = el("h3");
    const titleLink = el("a", "", item.title || "未命名条目");
    const safeUrl = safeGithubUrl(item.url);
    if (safeUrl) {
      titleLink.href = safeUrl;
      titleLink.target = "_blank";
      titleLink.rel = "noopener noreferrer";
    }
    title.append(titleLink);
    card.append(title);

    if (item.description) {
      const description = el("p", "card-description", item.description);
      description.title = item.description;
      card.append(description);
    }

    if (item.kind === "pdf" && item.filename) {
      const filename = el("code", "card-filename");
      filename.append(el("span", "", "标准文件名"));
      filename.append(document.createTextNode(item.filename));
      card.append(filename);
    }

    const meta = el("div", "card-meta");
    const metaItems =
      item.kind === "pdf"
        ? [
            item.termLabel,
            item.instructor ? `授课 · ${item.instructor}` : "",
            item.credit ? `整理 · ${item.credit}` : "",
            item.licenseLabel ? `许可 · ${item.licenseLabel}` : "",
          ]
        : [
            item.language,
            item.licenseLabel ? `许可 · ${item.licenseLabel}` : "",
            item.repo,
          ];
    metaItems.filter(Boolean).forEach((text) => {
      const span = el("span", "", text);
      meta.append(span);
    });
    if (meta.childElementCount) card.append(meta);

    const footer = el("div", "card-footer");
    const contributor = el("span", "contributor");
    const contributorName = item.contributor || "unknown";
    contributor.append(document.createTextNode("由 "));
    if (contributorName !== "unknown") {
      const link = el("a", "", `@${contributorName}`);
      link.href = `https://github.com/${encodeURIComponent(contributorName)}`;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      contributor.append(link);
    } else {
      contributor.append(document.createTextNode(contributorName));
    }
    contributor.append(document.createTextNode(item.kind === "pdf" ? " 投稿" : " 推荐"));
    footer.append(contributor);

    if (safeUrl) {
      const link = el("a", "card-link");
      link.href = safeUrl;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.append(document.createTextNode(item.kind === "pdf" ? "下载 PDF" : "查看仓库"));
      const arrow = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      arrow.setAttribute("viewBox", "0 0 20 20");
      arrow.setAttribute("width", "16");
      arrow.setAttribute("height", "16");
      arrow.setAttribute("aria-hidden", "true");
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("fill", "currentColor");
      path.setAttribute(
        "d",
        "M3 10a.75.75 0 0 1 .75-.75h10.638L10.23 5.29a.75.75 0 1 1 1.04-1.08l5.5 5.25a.75.75 0 0 1 0 1.08l-5.5 5.25a.75.75 0 1 1-1.04-1.08l4.158-3.96H3.75A.75.75 0 0 1 3 10Z",
      );
      arrow.append(path);
      link.append(arrow);
      footer.append(link);
    }
    card.append(footer);
    return card;
  }

  function updateUrl() {
    const params = new URLSearchParams();
    if (state.filters.kind !== "all") params.set("kind", state.filters.kind);
    if (state.filters.subject) params.set("subject", state.filters.subject);
    if (state.filters.type) params.set("type", state.filters.type);
    if (state.filters.q) params.set("q", state.filters.q);
    if (state.filters.sort !== "newest") params.set("sort", state.filters.sort);
    const query = params.toString();
    const next = `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`;
    try {
      window.history.replaceState(null, "", next);
    } catch (_error) {
      /* file:// preview */
    }
  }

  function syncControls() {
    if (dom.searchInput) dom.searchInput.value = state.filters.q;
    if (dom.subjectFilter) dom.subjectFilter.value = state.filters.subject;
    if (dom.typeFilter) dom.typeFilter.value = state.filters.type;
    if (dom.sortFilter) dom.sortFilter.value = state.filters.sort;
    $$(".segmented-btn").forEach((button) => {
      const active = button.dataset.kind === state.filters.kind;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
  }

  function renderCatalog() {
    if (!dom.grid) return;

    if (!state.items.length) {
      if (dom.skeleton) dom.skeleton.hidden = true;
      dom.grid.replaceChildren();
      dom.grid.hidden = true;
      if (dom.emptyState) dom.emptyState.hidden = false;
      setControlsVisibility(false);
      if (dom.resultCount) dom.resultCount.textContent = "目录还是空的，等待第一份资料。";
      if (dom.updatedAt) dom.updatedAt.textContent = "";
      if (dom.footerUpdated) dom.footerUpdated.textContent = "等待第一份资料";
      showEmpty({
        glyph: "∑",
        title: "目录还是空的",
        text: "第一批资料正在路上。如果你有一份愿意公开的讲义或笔记，可以从第一份开始。",
        actions: [
          { label: "上传第一份资料", href: buildIssueUrl("material.yml") },
          { label: "登记 GitHub 项目", href: buildIssueUrl("project.yml"), variant: "secondary" },
        ],
      });
      updateUrl();
      return;
    }

    if (dom.grid.hidden) dom.grid.hidden = false;
    if (dom.skeleton) dom.skeleton.hidden = true;
    const filtered = filteredItems();
    const shown = filtered.slice(0, state.visible);

    if (!filtered.length) {
      dom.grid.replaceChildren();
      setControlsVisibility(true);
      if (dom.loadMore) dom.loadMore.hidden = true;
      showEmpty({
        glyph: "∅",
        title: "没有匹配的条目",
        text: "换一个关键词，或者放宽科目和类型筛选试试。",
        actions: [
          {
            label: "重置筛选",
            onClick: () => resetFilters(),
          },
        ],
      });
    } else {
      if (dom.emptyState) dom.emptyState.hidden = true;
      setControlsVisibility(true);
      const fragment = document.createDocumentFragment();
      shown.forEach((item) => fragment.append(renderCard(item)));
      dom.grid.replaceChildren(fragment);
      if (dom.loadMore) {
        const remaining = filtered.length - shown.length;
        dom.loadMore.hidden = remaining <= 0;
        dom.loadMore.textContent = remaining > 0 ? `加载更多（还剩 ${remaining} 条）` : "";
      }
    }

    if (dom.resultCount) {
      const scope = state.filters.kind === "all" ? "全部条目" : KIND_LABEL[state.filters.kind];
      dom.resultCount.textContent =
        filtered.length === state.items.length
          ? `${scope} · 共 ${state.items.length} 条`
          : `${scope} · 找到 ${filtered.length} 条 / 共 ${state.items.length} 条`;
    }
    if (dom.updatedAt) {
      dom.updatedAt.textContent = state.meta.updatedAt
        ? `最后收录于 ${formatUpdatedAt(state.meta.updatedAt)}`
        : "";
    }
    updateUrl();
  }

  function resetFilters() {
    state.filters = { kind: "all", subject: "", type: "", q: "", sort: "newest" };
    state.visible = PAGE_SIZE;
    populateFilterOptions();
    syncControls();
    renderCatalog();
  }

  function setKind(kind) {
    if (!ALLOWED_KINDS.has(kind) || state.filters.kind === kind) return;
    state.filters.kind = kind;
    state.visible = PAGE_SIZE;
    if (state.filters.type && kind !== "all" && !state.filters.type.startsWith(`${kind}:`)) {
      state.filters.type = "";
    }
    populateFilterOptions();
    syncControls();
    renderCatalog();
  }

  function bindCatalogEvents() {
    if (dom.tabButtons) {
      dom.tabButtons.forEach((button) => {
        button.addEventListener("click", () => setKind(button.dataset.kind));
      });
    }
    if (dom.searchInput) {
      dom.searchInput.addEventListener("input", () => {
        window.clearTimeout(searchTimer);
        searchTimer = window.setTimeout(() => {
          state.filters.q = dom.searchInput.value;
          state.visible = PAGE_SIZE;
          renderCatalog();
        }, 130);
      });
    }
    if (dom.subjectFilter) {
      dom.subjectFilter.addEventListener("change", () => {
        state.filters.subject = dom.subjectFilter.value;
        state.visible = PAGE_SIZE;
        renderCatalog();
      });
    }
    if (dom.typeFilter) {
      dom.typeFilter.addEventListener("change", () => {
        state.filters.type = dom.typeFilter.value;
        state.visible = PAGE_SIZE;
        renderCatalog();
      });
    }
    if (dom.sortFilter) {
      dom.sortFilter.addEventListener("change", () => {
        state.filters.sort = ALLOWED_SORTS.has(dom.sortFilter.value) ? dom.sortFilter.value : "newest";
        state.visible = PAGE_SIZE;
        renderCatalog();
      });
    }
    if (dom.resetFilters) {
      dom.resetFilters.addEventListener("click", resetFilters);
    }
    if (dom.loadMore) {
      dom.loadMore.addEventListener("click", () => {
        state.visible += PAGE_SIZE;
        renderCatalog();
      });
    }
    document.addEventListener("keydown", (event) => {
      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target;
      const tag = target && target.tagName ? target.tagName.toLowerCase() : "";
      if (tag === "input" || tag === "textarea" || tag === "select" || (target && target.isContentEditable)) {
        return;
      }
      if (!dom.searchInput) return;
      event.preventDefault();
      dom.searchInput.focus();
    });
  }

  function readInitialFilters() {
    const params = new URLSearchParams(window.location.search);
    const kind = params.get("kind");
    const sort = params.get("sort");
    state.filters.kind = ALLOWED_KINDS.has(kind || "") ? kind : "all";
    state.filters.sort = ALLOWED_SORTS.has(sort || "") ? sort : "newest";
    state.filters.q = params.get("q") || "";
    state.filters.subject = params.get("subject") || "";
    state.filters.type = params.get("type") || "";
    state.filters.subject = state.taxonomy.subjects.some(
      (subject) => subject.id === state.filters.subject && Number(subject.count || 0) > 0,
    )
      ? state.filters.subject
      : "";
    state.visible = PAGE_SIZE;
  }

  function initCatalog() {
    if (!state.items.length) {
      bindCatalogEvents();
      renderCatalog();
      updateUpdatedAt();
      return;
    }
    readInitialFilters();
    if (dom.searchInput) dom.searchInput.value = state.filters.q;
    if (dom.sortFilter) dom.sortFilter.value = state.filters.sort;
    populateFilterOptions();
    if (dom.typeFilter) dom.typeFilter.value = state.filters.type;
    bindCatalogEvents();
    syncControls();
    renderCatalog();
    updateUpdatedAt();
  }

  function setNamingButtonDisabled(link, disabled) {
    if (!link) return;
    link.classList.toggle("is-disabled", disabled);
    link.setAttribute("aria-disabled", String(disabled));
  }

  function namingSubmitUrl(title, subject, materialType, term, version) {
    if (!state.issueBase) return "";
    const params = new URLSearchParams();
    params.set("template", "material.yml");
    if (subject) params.set("subject", subject.label);
    if (materialType) params.set("material_type", materialType.label);
    if (term) params.set("term", term);
    if (version) params.set("version", version);
    if (title) {
      params.set("material_title", title);
      params.set("title", `[资料] ${title}`);
    }
    return `${state.issueBase}?${params.toString()}`;
  }

  function updateNameHint(text) {
    if (!dom.copyStatus) return;
    dom.copyStatus.textContent = text;
  }

  function updateNamingPreview() {
    if (!dom.nameSubject || !dom.nameType || !dom.nameTitle) return;
    const subject = state.taxonomy.subjects.find((entry) => entry.id === dom.nameSubject.value);
    const materialType = state.taxonomy.materialTypes.find((entry) => entry.id === dom.nameType.value);
    const title = normalizeTitle(dom.nameTitle.value);
    const titleLength = Array.from(title).length;
    const maxTitle = Number(state.site.limits.max_title_chars || 60);
    const termResult = normalizeTerm(dom.nameTerm ? dom.nameTerm.value : "");
    const versionResult = normalizeVersion(dom.nameVersion ? dom.nameVersion.value : "v1");
    const errors = [];

    if (!subject) errors.push("请选择科目");
    if (!materialType) errors.push("请选择资料类型");
    if (titleLength > maxTitle) errors.push(`资料标题请控制在 ${maxTitle} 个字符以内`);
    if (title && titleToSlug(title).length === 0) {
      errors.push("资料标题在清理非法字符后为空，请换一个标题");
    }
    if (termResult.error) errors.push(termResult.error);
    if (versionResult.error) errors.push(versionResult.error);

    const placeholderTitle = title || "标题";
    const previewTerm = termResult.value || "学年学期";
    const previewVersion = versionResult.value || "v1";
    let filename = "";
    if (subject && materialType) {
      filename = buildFilename(subject, materialType, previewTerm, placeholderTitle, previewVersion);
    } else {
      filename = `科目代码__类型代码__${previewTerm}__${titleToSlug(placeholderTitle) || "标题"}__${previewVersion}.pdf`;
    }

    if (dom.namingPreview) dom.namingPreview.textContent = filename;
    if (dom.namingError) dom.namingError.textContent = errors.join("；");

    const valid = errors.length === 0 && Boolean(subject) && Boolean(materialType);
    state.naming = {
      currentFilename: filename,
      currentTitle: title,
      currentTerm: termResult.value || "",
      currentVersion: versionResult.value || "",
      isValid: valid,
    };

    if (dom.namingSubmit) {
      if (valid) {
        dom.namingSubmit.href = namingSubmitUrl(
          title,
          subject,
          materialType,
          termResult.value,
          versionResult.value,
        );
      } else if (state.issueBase) {
        dom.namingSubmit.href = `${state.issueBase}?template=material.yml`;
      }
      setNamingButtonDisabled(dom.namingSubmit, !valid);
    }

    const copyDisabled = !valid || !title;
    if (dom.copyFilename) {
      dom.copyFilename.disabled = copyDisabled;
      dom.copyFilename.setAttribute("aria-disabled", String(copyDisabled));
    }

    if (!title) {
      updateNameHint("填写标题后即可复制标准文件名；去投稿时选项仍会带入。");
    } else if (!valid) {
      updateNameHint("请先修正上面的字段，再复制或打开表单。");
    } else if (!copyResetTimer) {
      updateNameHint("点击复制，或直接去投稿；确认声明和 PDF 需要在表单里完成。");
    }
  }

  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.append(textarea);
    textarea.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch (_error) {
      copied = false;
    }
    textarea.remove();
    return copied;
  }

  function initNamingLab() {
    if (!dom.nameSubject || !dom.nameType) return;

    dom.nameSubject.replaceChildren();
    state.taxonomy.subjects.forEach((subject) => {
      const option = el("option", "", subject.label);
      option.value = subject.id;
      dom.nameSubject.append(option);
    });
    dom.nameType.replaceChildren();
    state.taxonomy.materialTypes.forEach((materialType) => {
      const option = el("option", "", materialType.label);
      option.value = materialType.id;
      dom.nameType.append(option);
    });

    const preferredSubject = state.taxonomy.subjects.find((subject) => subject.id === "math-analysis");
    const preferredType = state.taxonomy.materialTypes.find((entry) => entry.id === "lecture");
    if (preferredSubject) dom.nameSubject.value = preferredSubject.id;
    if (preferredType) dom.nameType.value = preferredType.id;
    if (dom.nameTerm && !dom.nameTerm.value) dom.nameTerm.value = suggestTerm();
    if (dom.nameVersion && !dom.nameVersion.value) dom.nameVersion.value = "v1";

    if (dom.namingForm) {
      dom.namingForm.addEventListener("submit", (event) => event.preventDefault());
      dom.namingForm.addEventListener("input", updateNamingPreview);
      dom.namingForm.addEventListener("change", updateNamingPreview);
    }
    if (dom.copyFilename) {
      dom.copyFilename.addEventListener("click", async () => {
        if (dom.copyFilename.disabled) return;
        const copied = await copyText(state.naming.currentFilename);
        dom.copyFilename.textContent = copied ? "已复制" : "复制失败";
        updateNameHint(
          copied ? "标准文件名已复制到剪贴板。" : "浏览器不允许自动复制，请手动选中文件名复制。",
        );
        window.clearTimeout(copyResetTimer);
        copyResetTimer = window.setTimeout(() => {
          dom.copyFilename.textContent = "复制文件名";
          copyResetTimer = null;
          updateNamingPreview();
        }, 2200);
      });
    }
    if (dom.namingSubmit) {
      dom.namingSubmit.addEventListener("click", (event) => {
        if (dom.namingSubmit.getAttribute("aria-disabled") === "true") {
          event.preventDefault();
        }
      });
    }
    updateNamingPreview();
  }

  function bindStaticElements() {
    dom.searchInput = $("#search-input");
    dom.subjectFilter = $("#subject-filter");
    dom.typeFilter = $("#type-filter");
    dom.sortFilter = $("#sort-filter");
    dom.resetFilters = $("#reset-filters");
    dom.loadMore = $("#load-more");
    dom.grid = $("#catalog-grid");
    dom.skeleton = $("#catalog-skeleton");
    dom.emptyState = $("#empty-state");
    dom.resultCount = $("#result-count");
    dom.updatedAt = $("#updated-at");
    dom.controls = $("#catalog-controls");
    dom.controlsSecond = $("#catalog-controls-second");
    dom.tabButtons = $$(".segmented-btn");
    dom.footerUpdated = $("#footer-updated");

    dom.namingForm = $("#naming-form");
    dom.nameSubject = $("#name-subject");
    dom.nameType = $("#name-type");
    dom.nameTitle = $("#name-title");
    dom.nameTerm = $("#name-term");
    dom.nameVersion = $("#name-version");
    dom.namingPreview = $("#naming-preview");
    dom.namingError = $("#naming-error");
    dom.namingSubmit = $("#naming-submit");
    dom.copyFilename = $("#copy-filename");
    dom.copyStatus = $("#copy-status");

    $$("[data-tab-count]").forEach((node) => {
      const count = { all: 0, pdf: 0, project: 0 }[node.dataset.tabCount] || 0;
      node.textContent = String(count);
    });
  }

  async function init() {
    bindStaticElements();
    setYear();
    configureLinks();

    const siteRequest = fetchJson("config/site.json").catch(() => null);
    const catalogRequest = fetchJson("data/catalog.json");

    const site = await siteRequest;
    if (site && typeof site === "object") {
      state.site = { ...state.site, ...site };
      configureLinks();
    }

    let catalog;
    try {
      catalog = await catalogRequest;
    } catch (_error) {
      showCatalogLoadError();
      try {
        const taxonomy = await fetchJson("config/taxonomy.json");
        state.taxonomy = {
          subjects: taxonomy.subjects || [],
          materialTypes: taxonomy.material_types || [],
          projectTypes: taxonomy.project_types || [],
          licenses: taxonomy.licenses || [],
        };
        initNamingLab();
      } catch (_taxonomyError) {
        /* Keep the page's static fallback links usable. */
      }
      return;
    }

    state.catalog = catalog || {};
    populateCatalog();
    updateStats();
    updateUpdatedAt();
    initCatalog();
    initNamingLab();

    $$("[data-tab-count]").forEach((node) => {
      const kind = node.dataset.tabCount;
      let count = 0;
      if (kind === "all") count = state.items.length;
      if (kind === "pdf") count = state.items.filter((item) => item.kind === "pdf").length;
      if (kind === "project") count = state.items.filter((item) => item.kind === "project").length;
      node.textContent = String(count);
    });

    if (dom.skeleton) dom.skeleton.hidden = true;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
