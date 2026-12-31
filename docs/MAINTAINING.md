# 维护指南

本文给仓库维护者使用。普通投稿请看[收录规则](POLICY.md)和仓库首页的 Issue 表单。

## 1. 首次上线

推荐使用一个公开仓库；Issue 表单的 PDF 上传栏要求仓库公开。

1. 在 GitHub 创建仓库（默认配置里是 `mthgp26/NKU-sms-nonexam`）。
2. 推送 `main` 分支。
3. 打开 **Settings → Pages**：
   - Source 选 **Deploy from a branch**；
   - Branch 选 `main`，目录选 `/ (root)`。
   - 保存后等待 Actions/Pages 构建，站点地址形如 `https://<owner>.github.io/<repo>/`。
4. 打开 **Settings → Actions → General → Workflow permissions**，确认工作流能写入内容（选择 **Read and write permissions**）。
5. 推送 `main` 后，`同步投稿标签` 工作流会运行 `scripts/ensure_labels.sh`，自动创建并更新所需标签；投稿工作流也会在每次运行时再确认一次。也可以手动执行：

   ```bash
   GH_TOKEN=... bash scripts/ensure_labels.sh <owner>/<repo>
   ```

   需要的标签：

   | 标签 | 用途 |
   | --- | --- |
   | `submission:pdf` | PDF 投稿 |
   | `submission:project` | 项目登记 |
   | `status:review` | 机器人检查通过，等待审核 |
   | `status:approved` | 维护者已批准，等待发布 |
   | `status:invalid` | 需要修改 |
   | `status:published` | 已发布 |
   | `support:contact` | 联系维护者、纠错或下架 |

6. 如果仓库使用了不同的 owner 或名称，请同时修改以下位置：

   - `config/site.json` 的 `repository` 和 `site_url`；
   - `index.html` 中的 canonical、Open Graph、JSON 数据属性及静态链接；
   - `.github/ISSUE_TEMPLATE/*.yml` 中的规则链接；
   - `README.md` 顶部的站点与 Issue 链接。

   Issue 表单里的静态链接不会在运行时自动替换，这一点请特别注意。仓库改名后也建议同步更新 `config/site.json`。

如果仓库启用了分支保护，需要允许 `github-actions[bot]` 直接向 `main` 提交；本工作流会直接推送记录与目录，而不是创建 PR。

## 2. 日常审核流程

1. 新 Issue 进入后，机器人会运行 `prepare`：
   - 正常：添加 `status:review`，留言给出候选文件名和摘要；
   - 需要修改：添加 `status:invalid`，留言列出错误。
2. 维护者检查：
   - 不是考试真题、回忆题或考试答案；
   - 来源和授权清楚；
   - PDF 或项目链接确实可以公开；
   - 科目、类型、学期、版本、标题是否合适；
   - 教师或整理者署名是否妥当。
3. 认可后，在 Issue 右侧 **Labels** 中添加 `status:approved`。
4. 机器人会自动：
   - 复核字段与文件；
   - 创建 `material-<Issue编号>` Release 并上传标准命名的 PDF；
   - 写入 `data/records/<id>.json`；
   - 重新生成 `data/catalog.json` 和 README 目录；
   - 提交并推送 `chore: publish submission #N`；
   - 评论、添加 `status:published`、关闭 Issue。

如果复核失败，机器人会改回 `status:invalid` 并留言，不会再公开该条目。

### 什么时候不要批准

- 标题或描述里出现“真题”“试卷”“考题”等字样，但无法确认只是误用；
- 教师讲义没有公开授权，或者上传者说不清来源；
- 是某本教材、习题集的扫描件；
- 项目仓库是私有的，或链接指向文件/分支而不是仓库首页；
- 文件损坏、过大、与标题不符；
- 需要补充信息才能判断。

### 修改已提交的 Issue

编辑 Issue 会触发重新检查；机器人会移除旧的 `status:approved`，回到 `status:review`。维护者需要重新批准。已经发布的 Issue 不再自动处理修改，建议提交新版本 Issue。

### 联系与下架表单

`联系维护者 / 纠错下架` 表单不经过机器人自动检查，工作流会直接跳过。维护者应人工查看，并在相关问题处理后关闭。请提醒提交者不要在公开 Issue 中填写敏感个人信息；如确有隐私问题，应优先私下联系并尽快限制公开。

## 3. 发布与撤回

### 撤回或删除条目

1. 在 GitHub **Releases** 中找到 `material-<Issue编号>`，删除 Release 及标签（如果存在）。
2. 删除 `data/records/<id>.json`。
3. 运行：

   ```bash
   python3 scripts/build_catalog.py
   ```

4. 提交并推送。站点和 README 会移除该条目。
5. 如 Issue 仍打开，可关闭并说明原因。

### 修正已发布条目

- 元数据修正：直接编辑 `data/records/<id>.json`，运行 `build_catalog.py`，然后提交。不要修改已发布 Release 的资产名，除非同步修改记录中的 `url` 与 `filename`。
- PDF 内容更新：推荐用新版本 Issue（`v2`、`v3`…），这样旧版本和公开许可都有明确记录。
- 如果必须更换同版本文件：删除旧 Release 和旧条目，用新 Issue 重新审核，不建议静默替换。

### 重新触发工作流

- 对尚未发布的 Issue，编辑并保存一次即可重新检查。
- 如果 `status:approved` 已经存在但工作流失败，可以先移除该标签，确认 Issue 仍为 `status:review`，再重新添加。
- Release 已经创建但记录没有提交时，重试会自动删除旧 Release 并重新上传。

## 4. 更新分类与表单

科目、资料类型、项目类型和许可都在 `config/taxonomy.json` 中。编辑后：

```bash
python3 scripts/sync_templates.py
python3 scripts/build_catalog.py
python3 -m unittest discover -s tests -v
```

然后提交。`sync_templates.py` 只更新 Issue 表单中带自动标记的选项区，不改动手写文案。

注意：

- 已收录记录使用 `id`（如 `math-analysis`、`lecture`）关联分类。**不要随意修改已有条目的 `id`**，否则对应记录会无法构建。
- 修改 `label` 会更新站点显示并被新表单使用，旧的 Issue 标题/正文仍然保留原文本。
- `code` 会进入新 PDF 的文件名；修改 `code` 不会重命名历史文件。
- 新增分类时，建议把 `id` 和 `code` 设计得长期稳定。

## 5. 本地开发与检查

无需安装依赖：

```bash
python3 -m http.server 8000
python3 -m unittest discover -s tests -v
python3 scripts/sync_templates.py --check
python3 scripts/build_catalog.py --check
```

`python3 scripts/ingest.py` 是给 Actions 使用的投稿处理入口；它需要 `gh` CLI 和 Issue 上下文的 JSON，不建议在本地直接对真实 Issue 运行发布命令。需要手工补录时，可以直接写 `data/records/` 后运行构建。

## 6. 安全边界

- 仅从 GitHub 的 `user-attachments` 地址下载投稿附件；拒绝其他域名。
- 下载和登记项目时同时校验 HTTPS、仓库公开状态和字段长度。
- PDF 会检查文件头、文件尾、大小和重名；这不是完整的杀毒或版面检查。
- 表单字段不会作为代码执行，评论和 README 中的用户文本会作为数据/转义后的 Markdown 处理。
- 自动发布只由 `status:approved` 标签触发；普通参与者不能通过表单或评论自行添加该标签。
- 不要把 `GH_PAT`、Release token 或其他密钥写进仓库；工作流使用内置 `GITHUB_TOKEN`。

## 7. 运行环境要求

- GitHub 仓库为公开仓库；
- Issue form 的 `upload` 字段（GitHub 当前公开预览能力）可用；
- Actions 有 `contents: write`、`issues: write` 权限；
- 仓库允许 Actions 推送提交；
- PDF 单文件不超过 25 MB（GitHub Issue form 的上传限制，也是本项目配置中的限制）。

如果未来 GitHub 调整了表单上传限制，需要同步修改 `.github/ISSUE_TEMPLATE/material.yml`、`config/site.json` 和 `docs/POLICY.md` 中的 25 MB 说明。
