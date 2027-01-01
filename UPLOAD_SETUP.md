# 网页上传一次性配置

网页上传本身是静态页面，但登录 GitHub 需要一个很小的 OAuth 代理来换取访问令牌。GitHub 不允许浏览器直接完成 token 交换，而且 Client Secret 不能写进公开的静态页面。因此这里使用一个 Cloudflare Worker，只负责 OAuth 换 token，不保存 PDF。

> **注意**：`config/site.json` 的 `upload_worker_url` 只接受 Worker 的 `https://...workers.dev` 地址。不要把 Client Secret、Client ID 或 Cloudflare API Token 填进这个字段。Client Secret 只放在 Cloudflare Worker 的 `GITHUB_CLIENT_SECRET` Secret 中。

完成下面的配置后，上传流程是：

1. 同学在 `upload.html` 登录 GitHub；
2. 填写教材/班级/老师/备注/课程并上传 PDF；首次上传且账号没有贡献记录时，还可以填写一次贡献者署名；
3. 网页自动在同学自己的 Fork（或维护者分支）上创建提交和 Pull Request；
4. 维护者检查后合并 PR，GitHub Actions 自动构建设站并部署；
5. 新课程合并后会自动出现在之后的课程选项中。

## 1. 创建 GitHub OAuth App

打开：<https://github.com/settings/applications/new>

填写：

- **Application name**：南开数院资料库上传
- **Homepage URL**：`https://mthgp26.github.io/NKU-sms-nonexam/`
- **Authorization callback URL**：`https://mthgp26.github.io/NKU-sms-nonexam/upload.html`

创建后：

- 复制 **Client ID**，这个值可以公开；
- 点击 **Generate a new client secret**，复制 **Client secret**，这个值只能放在 Worker 的 Secret 里，不能提交到仓库。

不需要开启 Device Flow，本页使用的是标准 OAuth 网页授权。

## 2. 部署 Cloudflare Worker

### 方式 A：Cloudflare 网页后台

1. 登录 Cloudflare，进入 **Workers & Pages**；
2. 新建一个 Worker，例如命名为 `nku-sms-oauth`；
3. 打开该 Worker 的 **Edit code**，用 [oauth-worker/src/index.mjs](oauth-worker/src/index.mjs) 的全部内容替换默认代码；
4. 在 Worker 的 **Settings → Variables and Secrets** 中添加：

| 名称 | 类型 | 值 |
| --- | --- | --- |
| `GITHUB_CLIENT_ID` | Text | 第 1 步的 Client ID |
| `GITHUB_CLIENT_SECRET` | Secret | 第 1 步的 Client secret |
| `ALLOWED_ORIGINS` | Text | `https://mthgp26.github.io` |
| `REDIRECT_URI` | Text | `https://mthgp26.github.io/NKU-sms-nonexam/upload.html` |

5. 点击 **Deploy**，复制 Worker 的 `https://...workers.dev` 地址。

如果要在本地预览测试，可以在 `ALLOWED_ORIGINS` 中加上 `http://localhost:8000`，用逗号分隔；同时需要把 OAuth App 的回调地址临时改成 `http://localhost:8000/upload.html`（建议单独建一个测试用 OAuth App）。

### 方式 B：Wrangler

```bash
cd oauth-worker
# 编辑 wrangler.toml，填写 GITHUB_CLIENT_ID
npx wrangler login
npx wrangler deploy
npx wrangler secret put GITHUB_CLIENT_SECRET
```

`wrangler.toml` 已预填了本项目的站点和回调地址，按实际情况替换 `GITHUB_CLIENT_ID` 即可。

## 3. 配置站点

编辑 [config/site.json](config/site.json)：

```json
{
  "upload_oauth_client_id": "你的 OAuth App Client ID",
  "upload_worker_url": "https://你的-worker.workers.dev"
}
```

`upload_worker_url` 不要带末尾斜杠。然后：

```bash
python3 scripts/build_site.py
git add config/site.json
git commit -m "chore: configure web upload"
git push
```

两个字段都填写后，主页投稿方式中会出现“网页上传”链接，`upload.html` 才能正常登录。

## 4. 测试

1. 打开主页，点击“网页上传”；
2. 用 GitHub 登录；
3. 上传一个测试 PDF，填写必填的“是否为教材”；
4. 页面应跳转到新建的 Pull Request；
5. 你在 GitHub 上检查并合并；
6. 合并后等待 `Build and deploy` 完成，文件会出现在对应课程中。

首次收到外部贡献者的 PR 时，GitHub 可能提示需要批准工作流运行（**Approve workflows to run**），点一次批准即可。

## 安全与限制

- Client Secret 只放在 Cloudflare Worker 的 Secret 中，不进入仓库；
- 上传者的 GitHub 账号不需要仓库写权限，网页通过 Fork + PR 提交；
- 维护者合并 PR 之前，文件不会进入主分支；
- 目前表单只接受 PDF，单个文件上限为 100 MB（GitHub Git blob API 的上限）；
- 网页上传会调用 GitHub 的 Git Data API，不需要安装浏览器的额外插件；
- 如果以后要改站点域名，需要同步修改 OAuth App 的回调地址、Worker 的 `ALLOWED_ORIGINS` / `REDIRECT_URI` 以及 `config/site.json` 的 `site_url`。
