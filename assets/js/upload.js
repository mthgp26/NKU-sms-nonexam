(function () {
  "use strict";

  const MAX_UPLOAD_BYTES = 100 * 1024 * 1024;
  const TOKEN_KEY = "nku_upload_github_token";
  const STATE_KEY = "nku_upload_oauth_state";

  const configElement = document.getElementById("upload-config");
  let config = { repository: "", clientId: "", workerUrl: "" };
  try {
    config = JSON.parse(configElement ? configElement.textContent : "{}") || config;
  } catch (error) {
    console.warn("Could not parse upload config", error);
  }

  const [upstreamOwner, upstreamRepo] = String(config.repository || "").split("/");
  const workerUrl = String(config.workerUrl || "").replace(/\/+$/, "");
  const clientId = String(config.clientId || "");
  const configured = Boolean(upstreamOwner && upstreamRepo && workerUrl && clientId);

  const dom = {
    configWarning: document.getElementById("upload-config-warning"),
    error: document.getElementById("upload-error"),
    loginState: document.getElementById("upload-login-state"),
    login: document.getElementById("upload-login"),
    logout: document.getElementById("upload-logout"),
    form: document.getElementById("upload-form"),
    file: document.getElementById("upload-file"),
    course: document.getElementById("upload-course"),
    newCourseWrap: document.getElementById("upload-new-course-wrap"),
    newCourse: document.getElementById("upload-new-course"),
    teacher: document.getElementById("upload-teacher"),
    classroom: document.getElementById("upload-class"),
    note: document.getElementById("upload-note"),
    contributorField: document.getElementById("upload-contributor-field"),
    contributorName: document.getElementById("upload-contributor-name"),
    submit: document.getElementById("upload-submit"),
    status: document.getElementById("upload-status"),
    result: document.getElementById("upload-result"),
  };

  let currentUser = null;
  let courses = [];
  let busy = false;

  class GitHubError extends Error {
    constructor(message, status = 0, payload = null) {
      super(message);
      this.name = "GitHubError";
      this.status = status;
      this.payload = payload;
    }
  }

  function sleep(milliseconds) {
    return new Promise((resolve) => setTimeout(resolve, milliseconds));
  }

  function setStatus(message) {
    dom.status.textContent = message || "";
  }

  function showError(message) {
    if (!dom.error) return;
    dom.error.textContent = message || "";
    dom.error.hidden = !message;
  }

  function clearResult() {
    if (!dom.result) return;
    dom.result.replaceChildren();
    dom.result.hidden = true;
  }

  function setBusy(value) {
    busy = value;
    dom.submit.disabled = value;
    dom.form.setAttribute("aria-busy", value ? "true" : "false");
  }

  function getToken() {
    return sessionStorage.getItem(TOKEN_KEY) || "";
  }

  function setToken(token) {
    sessionStorage.setItem(TOKEN_KEY, token);
  }

  function clearSession() {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(STATE_KEY);
    currentUser = null;
  }

  function randomState() {
    if (window.crypto && window.crypto.getRandomValues) {
      const values = new Uint8Array(24);
      window.crypto.getRandomValues(values);
      return Array.from(values, (value) => value.toString(16).padStart(2, "0")).join("");
    }
    return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  }

  function randomSuffix() {
    if (window.crypto && window.crypto.getRandomValues) {
      const values = new Uint8Array(4);
      window.crypto.getRandomValues(values);
      return Array.from(values, (value) => value.toString(16).padStart(2, "0")).join("");
    }
    return Math.random().toString(36).slice(2, 10);
  }

  function encodePath(path) {
    return path.split("/").map((part) => encodeURIComponent(part)).join("/");
  }

  function decodeBase64Text(value) {
    const binary = atob(value.replace(/\s+/g, ""));
    const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
    return new TextDecoder().decode(bytes);
  }

  function collapseWhitespace(value) {
    return String(value || "").replace(/\s+/g, " ").trim();
  }

  function describeApiError(payload, fallback) {
    if (typeof payload === "string" && payload.trim()) {
      return payload.trim();
    }
    if (payload && typeof payload === "object") {
      if (payload.message) {
        if (Array.isArray(payload.errors) && payload.errors.length) {
          const details = payload.errors
            .map((error) => error.message || error.code || JSON.stringify(error))
            .join("；");
          return `${payload.message}（${details}）`;
        }
        return payload.message;
      }
      if (payload.error) return payload.error;
    }
    return fallback;
  }

  async function githubRequest(path, options = {}) {
    const { method = "GET", data, body, token = getToken(), allowStatus = [] } = options;
    const headers = {
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
    };
    if (token) headers.Authorization = `Bearer ${token}`;
    let requestBody = body;
    if (requestBody === undefined && data !== undefined) {
      requestBody = JSON.stringify(data);
    }
    if (requestBody !== undefined) headers["Content-Type"] = "application/json";

    let response;
    try {
      response = await fetch(`https://api.github.com${path}`, {
        method,
        headers,
        body: requestBody,
      });
    } catch (networkError) {
      throw new GitHubError("无法连接 GitHub，请检查网络后重试。", 0, networkError);
    }

    const text = await response.text();
    let payload = null;
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (error) {
        payload = text;
      }
    }
    if (!response.ok && !allowStatus.includes(response.status)) {
      if (response.status === 401) {
        clearSession();
        renderLoggedOut();
      }
      throw new GitHubError(
        describeApiError(payload, `GitHub API 返回 ${response.status}`),
        response.status,
        payload,
      );
    }
    return { status: response.status, data: payload };
  }

  async function fetchCurrentUser() {
    const response = await githubRequest("/user");
    return response.data;
  }

  function renderLoggedOut(message) {
    currentUser = null;
    dom.login.hidden = false;
    dom.logout.hidden = true;
    dom.form.hidden = true;
    dom.contributorField.hidden = true;
    dom.contributorName.value = "";
    dom.loginState.textContent = message || "使用 GitHub 账号登录后即可上传。";
  }

  function renderLoggedIn(user, showContributorPrompt) {
    currentUser = user;
    dom.login.hidden = true;
    dom.logout.hidden = false;
    dom.form.hidden = false;
    dom.contributorField.hidden = !showContributorPrompt;
    if (!showContributorPrompt) dom.contributorName.value = "";
    dom.contributorName.placeholder = user.name
      ? `例如：${user.name}`
      : "例如：张三或昵称";
    dom.loginState.textContent = `已登录：${user.login}`;
  }

  async function fetchUserAndRender() {
    if (!getToken()) {
      renderLoggedOut();
      return;
    }
    try {
      const user = await fetchCurrentUser();
      dom.loginState.textContent = "正在检查账号贡献记录…";
      const hasContribution = await accountHasContribution(user.login);
      renderLoggedIn(user, !hasContribution);
    } catch (error) {
      if (error instanceof GitHubError && error.status === 401) {
        clearSession();
        renderLoggedOut("登录已失效，请重新登录。");
      } else {
        renderLoggedOut("读取 GitHub 账号信息失败，请重试。");
        showError(describeError(error));
      }
    }
  }

  function describeError(error) {
    if (error instanceof GitHubError) {
      if (error.status === 401) return "GitHub 登录已失效，请重新登录后再试。";
      if (error.status === 403) {
        return `GitHub 拒绝了请求（403）：${error.message}`;
      }
      return error.message;
    }
    if (error && error.message) return error.message;
    return "发生未知错误，请稍后重试。";
  }

  async function exchangeCode(code, state) {
    const expectedState = sessionStorage.getItem(STATE_KEY);
    if (!expectedState || !state || state !== expectedState) {
      throw new Error("登录回调校验失败，请重新登录。");
    }
    sessionStorage.removeItem(STATE_KEY);

    let response;
    try {
      response = await fetch(`${workerUrl}/exchange`, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ code }),
      });
    } catch (networkError) {
      throw new Error("无法连接到上传登录服务，请检查网络后重试。");
    }

    let payload = null;
    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }
    if (!response.ok || !payload || !payload.access_token) {
      throw new Error(describeApiError(payload, "GitHub 登录失败，请重试。"));
    }
    setToken(payload.access_token);
  }

  function clearQueryString() {
    if (window.location.search) {
      window.history.replaceState(null, "", window.location.pathname + window.location.hash);
    }
  }

  function startLogin() {
    if (!configured) {
      showError("上传登录尚未配置，请联系维护者。");
      return;
    }
    const state = randomState();
    sessionStorage.setItem(STATE_KEY, state);
    const redirectUri = window.location.origin + window.location.pathname;
    const params = new URLSearchParams({
      client_id: clientId,
      redirect_uri: redirectUri,
      scope: "public_repo read:user",
      state,
      allow_signup: "true",
    });
    window.location.assign(`https://github.com/login/oauth/authorize?${params.toString()}`);
  }

  function renderCourseOptions() {
    dom.course.replaceChildren();
    dom.course.add(new Option("请选择课程", ""));
    const titles = new Map();
    courses.forEach((course) => {
      titles.set(course.title, (titles.get(course.title) || 0) + 1);
    });
    courses.forEach((course) => {
      const title = String(course.title || course.dir);
      const dir = String(course.dir || "");
      const label =
        titles.get(title) > 1 || title !== dir
          ? `${title}（${dir}）`
          : title;
      dom.course.add(new Option(label, dir));
    });
    dom.course.add(new Option("＋ 新建课程", "__new__"));
    dom.course.disabled = false;
  }

  async function loadCourses() {
    try {
      const response = await fetch("courses.json", { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (!Array.isArray(data)) throw new Error("课程列表格式不正确");
      courses = data;
      renderCourseOptions();
    } catch (error) {
      courses = [];
      dom.course.replaceChildren(
        new Option("课程列表加载失败，只能新建课程", "__new__"),
      );
      dom.course.disabled = false;
      dom.newCourseWrap.hidden = false;
      dom.newCourse.required = true;
      showError("课程列表加载失败，请刷新页面重试。");
    }
  }

  function updateNewCourseVisibility() {
    const isNew = dom.course.value === "__new__";
    dom.newCourseWrap.hidden = !isNew;
    dom.newCourse.required = isNew;
    if (!isNew) dom.newCourse.value = "";
  }

  function validateCourseName(value) {
    const name = collapseWhitespace(value);
    if (!name) throw new Error("请填写新课程名称。");
    if (name.length > 80) throw new Error("课程名称不能超过 80 个字符。");
    if (name.startsWith(".") || name.startsWith("_")) {
      throw new Error("课程名称不能以点或下划线开头。");
    }
    if (/[\\/]/.test(name)) throw new Error("课程名称不能包含斜杠。");
    if (/[\u0000-\u001f\u007f]/.test(name)) throw new Error("课程名称包含非法字符。");
    return name;
  }

  function validateFileName(name) {
    if (!name || name !== name.trim()) throw new Error("文件名不能为空，且首尾不能有空格。");
    if (name.length > 180) throw new Error("文件名太长，请缩短到 180 个字符以内。");
    if (!/\.pdf$/i.test(name)) throw new Error("只支持上传 PDF 文件。");
    if (name.startsWith(".")) throw new Error("不能上传隐藏文件。");
    if (/[\\/]/.test(name)) throw new Error("文件名不能包含斜杠。");
    if (/[\u0000-\u001f\u007f]/.test(name)) throw new Error("文件名包含非法字符。");
    return name;
  }

  function validateTeacher(value) {
    const teacher = collapseWhitespace(value);
    if (teacher.length > 40) throw new Error("开课老师不能超过 40 个字符。");
    return teacher;
  }

  function validateNote(value) {
    const note = collapseWhitespace(value);
    if (note.length > 50) throw new Error("内容备注不能超过 50 个字符。");
    return note;
  }

  function validateContributorName(value) {
    const name = collapseWhitespace(value);
    if (!name) return "";
    if (name.length > 80) throw new Error("贡献者署名不能超过 80 个字符。");
    if (/[\[\]\u0000-\u001f\u007f]/.test(name)) {
      throw new Error("贡献者署名不能包含方括号或控制字符。");
    }
    return name;
  }

  function validateClassroom(value) {
    if (!value) return "";
    if (!["大类", "省身", "数智"].includes(value)) {
      throw new Error("开课班级选项无效。");
    }
    return value;
  }

  async function validatePdf(file) {
    if (!file) throw new Error("请选择一个 PDF 文件。");
    validateFileName(file.name);
    if (file.size === 0) throw new Error("这个文件是空的。");
    if (file.size > MAX_UPLOAD_BYTES) {
      throw new Error("文件超过 100 MB 上限，请压缩或改用其他投稿方式。");
    }
    const header = new TextDecoder().decode(await file.slice(0, 5).arrayBuffer());
    if (header !== "%PDF-") throw new Error("文件内容不是有效的 PDF。");
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || "");
        const comma = result.indexOf(",");
        if (comma < 0) {
          reject(new Error("读取 PDF 失败。"));
          return;
        }
        resolve(result.slice(comma + 1));
      };
      reader.onerror = () => reject(new Error("读取 PDF 失败。"));
      reader.readAsDataURL(file);
    });
  }

  async function createBlob(owner, repo, content, encoding) {
    const response = await githubRequest(`/repos/${owner}/${repo}/git/blobs`, {
      method: "POST",
      token: getToken(),
      body: JSON.stringify({ content, encoding }),
    });
    return response.data.sha;
  }

  async function fileExistsInUpstream(path) {
    const response = await githubRequest(
      `/repos/${upstreamOwner}/${upstreamRepo}/contents/${encodePath(path)}?ref=main`,
      { allowStatus: [404] },
    );
    return response.status === 200;
  }

  async function loadExistingNotes(owner, repo, courseName) {
    const path = `materials/${courseName}/_notes.json`;
    const response = await githubRequest(
      `/repos/${owner}/${repo}/contents/${encodePath(path)}?ref=main`,
      { allowStatus: [404] },
    );
    if (response.status === 404) return {};
    if (!response.data || typeof response.data.content !== "string") {
      throw new Error("仓库中的 _notes.json 读取失败。");
    }
    let notes;
    try {
      notes = JSON.parse(decodeBase64Text(response.data.content));
    } catch (error) {
      throw new Error("仓库中的 _notes.json 不是有效的 JSON，请先修复该文件。");
    }
    if (!notes || typeof notes !== "object" || Array.isArray(notes)) {
      throw new Error("仓库中的 _notes.json 必须是一个 JSON 对象。");
    }
    return notes;
  }

  function contributorTextHasLogin(text, login) {
    const target = String(login || "").toLowerCase();
    const pattern =
      /https?:\/\/(?:www\.)?github\.com\/([A-Za-z0-9-]+)(?:[/?#][^\s)]*)?/gi;
    let match;
    while ((match = pattern.exec(text)) !== null) {
      if (match[1].toLowerCase() === target) return true;
    }
    return false;
  }

  async function fetchContributorText(owner, repo) {
    const response = await githubRequest(
      `/repos/${owner}/${repo}/contents/CONTRIBUTORS.md?ref=main`,
      { allowStatus: [404] },
    );
    if (response.status === 404) return null;
    if (!response.data || typeof response.data.content !== "string") {
      throw new Error("仓库中的 CONTRIBUTORS.md 读取失败。");
    }
    return decodeBase64Text(response.data.content);
  }

  async function accountHasContribution(login) {
    try {
      const contributorText = await fetchContributorText(upstreamOwner, upstreamRepo);
      if (contributorText && contributorTextHasLogin(contributorText, login)) {
        return true;
      }
    } catch (error) {
      console.warn("Could not check CONTRIBUTORS.md", error);
    }

    try {
      const response = await githubRequest(
        `/repos/${upstreamOwner}/${upstreamRepo}/commits?author=${encodeURIComponent(login)}&per_page=1`,
        { allowStatus: [409] },
      );
      return response.status === 200 && Array.isArray(response.data) && response.data.length > 0;
    } catch (error) {
      console.warn("Could not check commit history", error);
      return false;
    }
  }

  async function ensureFork(login) {
    let forkResponse = await githubRequest(`/repos/${login}/${upstreamRepo}`, {
      allowStatus: [404],
    });
    let fork = forkResponse.status === 200 ? forkResponse.data : null;
    if (
      fork &&
      !(
        fork.fork &&
        fork.parent &&
        fork.parent.full_name === `${upstreamOwner}/${upstreamRepo}`
      )
    ) {
      throw new GitHubError(
        `你的账号下已有同名仓库 ${login}/${upstreamRepo}，但它不是本项目的 Fork。请先重命名或删除它。`,
        409,
      );
    }

    if (!fork) {
      setStatus("正在创建你的 GitHub Fork…");
      const created = await githubRequest(
        `/repos/${upstreamOwner}/${upstreamRepo}/forks`,
        {
          method: "POST",
          data: { default_branch_only: true },
        },
      );
      const targetFullName =
        created.data && created.data.full_name
          ? created.data.full_name
          : `${login}/${upstreamRepo}`;
      for (let attempt = 0; attempt < 20; attempt += 1) {
        await sleep(1500);
        const check = await githubRequest(`/repos/${targetFullName}`, {
          allowStatus: [404],
        });
        if (check.status === 200) {
          fork = check.data;
          break;
        }
      }
      if (!fork) {
        throw new GitHubError("创建 Fork 超时，请稍后重试。", 504);
      }
    }

    if (!fork.owner || !fork.name) {
      throw new GitHubError("无法读取你的 Fork 信息。", 500);
    }
    return fork;
  }

  async function syncFork(owner, repo) {
    await githubRequest(`/repos/${owner}/${repo}/merge-upstream`, {
      method: "POST",
      data: { branch: "main" },
      allowStatus: [409, 422],
    });
    const upstreamRef = await githubRequest(
      `/repos/${upstreamOwner}/${upstreamRepo}/git/ref/heads/main`,
    );
    const forkRef = await githubRequest(`/repos/${owner}/${repo}/git/ref/heads/main`);
    if (forkRef.data.object.sha !== upstreamRef.data.object.sha) {
      throw new GitHubError(
        "你的 GitHub Fork 还没有同步到最新，请先在 GitHub 上点击 Sync fork，再回来重试。",
        409,
      );
    }
  }

  function showSuccess(pullRequest) {
    const url = pullRequest && pullRequest.html_url;
    dom.result.replaceChildren();
    const paragraph = document.createElement("p");
    paragraph.textContent = "已提交 Pull Request，等待维护者审批合并。";
    dom.result.append(paragraph);
    if (url) {
      const linkParagraph = document.createElement("p");
      const link = document.createElement("a");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "打开这个 Pull Request";
      linkParagraph.append(link);
      dom.result.append(linkParagraph);
    }
    dom.result.hidden = false;
  }

  async function submitUpload(event) {
    event.preventDefault();
    if (busy) return;
    clearResult();
    showError("");

    if (!configured) {
      showError("上传登录尚未配置，请联系维护者。");
      return;
    }
    if (!getToken()) {
      renderLoggedOut("请先登录 GitHub。");
      return;
    }

    try {
      setBusy(true);

      const file = dom.file.files && dom.file.files[0];
      setStatus("正在校验文件…");
      await validatePdf(file);

      const textbook =
        dom.form.querySelector('input[name="is-textbook"]:checked');
      if (!textbook) throw new Error("请选择“是否为教材”。");
      const isTextbook = textbook.value === "yes";

      const selectedCourse = dom.course.value;
      if (!selectedCourse) throw new Error("请选择课程分区。");
      const courseName =
        selectedCourse === "__new__"
          ? validateCourseName(dom.newCourse.value)
          : selectedCourse;
      const fileName = validateFileName(file.name);
      const teacher = validateTeacher(dom.teacher.value);
      const classroom = validateClassroom(dom.classroom.value);
      const note = validateNote(dom.note.value);
      const contributorFieldShown = !dom.contributorField.hidden;
      const contributorName = contributorFieldShown
        ? validateContributorName(dom.contributorName.value)
        : "";

      const user = currentUser || (await fetchCurrentUser());
      if (!user || !user.login) throw new Error("无法确认 GitHub 账号。");

      setStatus("正在检查仓库权限…");
      const upstreamRepoResponse = await githubRequest(
        `/repos/${upstreamOwner}/${upstreamRepo}`,
      );
      const canPush = Boolean(
        upstreamRepoResponse.data &&
          upstreamRepoResponse.data.permissions &&
          upstreamRepoResponse.data.permissions.push,
      );

      let targetOwner = upstreamOwner;
      let targetRepo = upstreamRepo;
      if (!canPush) {
        const fork = await ensureFork(user.login);
        targetOwner = fork.owner.login;
        targetRepo = fork.name;
        setStatus("正在同步你的 GitHub Fork…");
        await syncFork(targetOwner, targetRepo);
      }

      const fromFork =
        targetOwner !== upstreamOwner || targetRepo !== upstreamRepo;

      const baseRef = await githubRequest(
        `/repos/${targetOwner}/${targetRepo}/git/ref/heads/main`,
      );
      const baseSha = baseRef.data.object.sha;
      const baseCommit = await githubRequest(
        `/repos/${targetOwner}/${targetRepo}/git/commits/${baseSha}`,
      );
      const baseTreeSha = baseCommit.data.tree.sha;

      const filePath = `materials/${courseName}/${fileName}`;
      const notesPath = `materials/${courseName}/_notes.json`;
      if (await fileExistsInUpstream(filePath)) {
        throw new GitHubError(
          "课程目录里已经有同名文件了，请修改文件名后再上传。",
          409,
        );
      }

      setStatus("正在读取现有文件信息…");
      const notes = await loadExistingNotes(targetOwner, targetRepo, courseName);
      const noteEntry = { tag: isTextbook ? "教材" : "课程衍生" };
      if (note) noteEntry.note = note;
      if (teacher) noteEntry.teacher = teacher;
      if (classroom) noteEntry.class = classroom;
      notes[fileName] = noteEntry;
      const notesText = `${JSON.stringify(notes, null, 2)}\n`;

      let contributorText = null;
      let addedContributorName = "";
      if (contributorName) {
        setStatus("正在读取贡献者名单…");
        const existingContributors = await fetchContributorText(targetOwner, targetRepo);
        if (existingContributors === null) {
          throw new Error("仓库中找不到 CONTRIBUTORS.md，请联系维护者。");
        }
        if (!contributorTextHasLogin(existingContributors, user.login)) {
          const lineEnding = existingContributors.endsWith("\n") ? "" : "\n";
          contributorText =
            `${existingContributors}${lineEnding}` +
            `- [${contributorName}](https://github.com/${user.login})\n`;
          addedContributorName = contributorName;
        }
      }

      setStatus("正在读取 PDF（大文件可能需要一点时间）…");
      const pdfBase64 = await fileToBase64(file);

      setStatus("正在上传 PDF 到 GitHub…");
      const pdfBlobSha = await createBlob(
        targetOwner,
        targetRepo,
        pdfBase64,
        "base64",
      );
      setStatus("正在更新文件信息…");
      const notesBlobSha = await createBlob(
        targetOwner,
        targetRepo,
        notesText,
        "utf-8",
      );
      let contributorBlobSha = "";
      if (contributorText) {
        setStatus("正在更新贡献者名单…");
        contributorBlobSha = await createBlob(
          targetOwner,
          targetRepo,
          contributorText,
          "utf-8",
        );
      }

      setStatus("正在创建提交…");
      const treeEntries = [
        {
          path: filePath,
          mode: "100644",
          type: "blob",
          sha: pdfBlobSha,
        },
        {
          path: notesPath,
          mode: "100644",
          type: "blob",
          sha: notesBlobSha,
        },
      ];
      if (contributorBlobSha) {
        treeEntries.push({
          path: "CONTRIBUTORS.md",
          mode: "100644",
          type: "blob",
          sha: contributorBlobSha,
        });
      }
      const treeResponse = await githubRequest(
        `/repos/${targetOwner}/${targetRepo}/git/trees`,
        {
          method: "POST",
          data: {
            base_tree: baseTreeSha,
            tree: treeEntries,
          },
        },
      );
      const commitResponse = await githubRequest(
        `/repos/${targetOwner}/${targetRepo}/git/commits`,
        {
          method: "POST",
          data: {
            message: `Add ${courseName}/${fileName} via web upload`,
            tree: treeResponse.data.sha,
            parents: [baseSha],
          },
        },
      );

      const branch = `upload/${Date.now().toString(36)}-${randomSuffix()}`;
      setStatus("正在创建分支…");
      await githubRequest(`/repos/${targetOwner}/${targetRepo}/git/refs`, {
        method: "POST",
        data: {
          ref: `refs/heads/${branch}`,
          sha: commitResponse.data.sha,
        },
      });

      const teacherLabel = teacher || "未填写";
      const classLabel = classroom || "未区分";
      const contributorLabel = contributorFieldShown
        ? addedContributorName || "未填写"
        : "已有贡献，未重复询问";
      const body = [
        "这个 PR 通过网页上传表单生成，等待维护者审批合并。",
        "",
        `- 课程分区：${courseName}`,
        `- 文件：${fileName}`,
        `- 是否为教材：${isTextbook ? "是" : "否"}`,
        `- 教材标签：${noteEntry.tag}`,
        `- 内容备注：${note || "未填写"}`,
        `- 开课老师：${teacherLabel}`,
        `- 开课班级：${classLabel}`,
        `- 贡献者署名：${contributorLabel}`,
        `- 上传者：@${user.login}`,
        "",
        "合并后 GitHub Actions 会自动构建并部署站点。",
      ].join("\n");

      setStatus("正在创建 Pull Request…");
      const pullResponse = await githubRequest(
        `/repos/${upstreamOwner}/${upstreamRepo}/pulls`,
        {
          method: "POST",
          data: {
            title: `网页上传待审批：${courseName} / ${fileName}`,
            head: fromFork ? `${targetOwner}:${branch}` : branch,
            base: "main",
            body,
          },
        },
      );

      setStatus("");
      showSuccess(pullResponse.data);
      if (contributorFieldShown) {
        dom.contributorField.hidden = true;
        dom.contributorName.value = "";
      }
      dom.form.reset();
      updateNewCourseVisibility();
    } catch (error) {
      if (!(error instanceof GitHubError && error.status === 401)) {
        setStatus("");
      }
      showError(describeError(error));
    } finally {
      setBusy(false);
    }
  }

  async function init() {
    if (!configured) {
      dom.configWarning.hidden = false;
      dom.login.hidden = true;
      dom.logout.hidden = true;
      dom.form.hidden = true;
      dom.loginState.textContent = "上传登录尚未配置。";
      return;
    }

    dom.configWarning.hidden = true;
    await loadCourses();

    const params = new URLSearchParams(window.location.search);
    const oauthError = params.get("error");
    if (oauthError) {
      clearQueryString();
      showError("GitHub 登录被取消或失败，请重试。");
      renderLoggedOut();
      return;
    }

    const code = params.get("code");
    if (code) {
      try {
        setStatus("正在完成 GitHub 登录…");
        await exchangeCode(code, params.get("state"));
        clearQueryString();
        setStatus("");
      } catch (error) {
        clearQueryString();
        setStatus("");
        showError(describeError(error));
        renderLoggedOut();
        return;
      }
    }

    await fetchUserAndRender();
  }

  dom.login.addEventListener("click", startLogin);
  dom.logout.addEventListener("click", () => {
    clearSession();
    renderLoggedOut();
    showError("");
    setStatus("");
    clearResult();
  });
  dom.course.addEventListener("change", updateNewCourseVisibility);
  dom.form.addEventListener("submit", submitUpload);

  updateNewCourseVisibility();
  init();
})();
