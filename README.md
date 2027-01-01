# 南开数院资料库

由南开大学数学科学学院学生自发维护的非考试类学习资料汇总。

[在线浏览](https://mthgp26.github.io/NKU-sms-nonexam/) ·
[网页上传](https://mthgp26.github.io/NKU-sms-nonexam/upload.html) ·
[GitHub](https://github.com/mthgp26/NKU-sms-nonexam) ·
[Fork](https://github.com/mthgp26/NKU-sms-nonexam/fork) ·
[投稿说明](CONTRIBUTING.md) ·
[贡献者名单](CONTRIBUTORS.md)

本站按课程分区。每个课程目录里的文件会直接显示在页面中，原始文件名保持不变。支持 PDF、图片、Word、PPT、Excel、Markdown、压缩包等常见格式。

只收录非考试类、允许公开分享的资料；考试真题、考试回忆题和考试答案不在范围内。本站不是南开大学或数学科学学院的官方平台，资料版权归原作者。

## 投稿方式

- **网页上传**：打开[上传页面](https://mthgp26.github.io/NKU-sms-nonexam/upload.html)，用 GitHub 账号登录后选择 PDF，填写“是否为教材”，可选填 50 字以内的内容备注、开课老师/班级，并选择已有课程或新建课程。首次上传且账号还没有可识别贡献时，会显示一次贡献者署名栏；填写后会自动加入贡献者名单。提交后会自动创建 Pull Request，等待维护者审批合并。
- **邮件投稿**：请发送至 [pangticle2006@163.com](mailto:pangticle2006@163.com)，在邮件中注明课程名、文件说明、是否希望署名，以及是否希望出现在贡献者名单中；如果希望标记教材、填写开课班级/老师或补充说明，也请一并注明。由维护者手工整理进仓库。
- **PR 投稿**：不需要仓库写权限，也不需要被加为 collaborator。先 [Fork](https://github.com/mthgp26/NKU-sms-nonexam/fork) 仓库，在自己的副本里向 `materials/` 添加文件或新建课程目录，再提交 Pull Request。合并后 GitHub Actions 会自动重构页面并部署。
- **新建课程**：直接在 `materials/` 下新建以课程名命名的目录。可选的 `_course.json` 可以设置显示名称、简介、搜索别名和排序；不写也可以。
- **文件备注**：每份文件可以带一条不超过 50 字的备注，显示在文件名后的灰色引用中。通过 PR 投稿时写进该课程目录的 `_notes.json`，通过邮件投稿时在邮件里说明即可；备注也会被首页索引搜索到。
- **教材与开课信息**：在 `_notes.json` 中给教材写 `"tag": "教材"`；如果课程分大类/省身/数智班或老师不同，可以再写 `class`、`teacher` 和 `remark`。这些信息会显示在文件下方，也会被首页索引搜索到。
- **贡献者名单**：站点底部的名单来自根目录的 [CONTRIBUTORS.md](CONTRIBUTORS.md)。想添加自己的名字时，可以直接编辑该文件提交 PR（没有写权限时 GitHub 会提示先 Fork），或在邮件里备注。

文件应该放在课程目录内，不要直接放在 `materials/` 根目录。详细步骤和元数据示例见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [materials/README.md](materials/README.md)。

网页上传需要一次性配置 GitHub OAuth App 和一个很小的 Cloudflare Worker，步骤见 [UPLOAD_SETUP.md](UPLOAD_SETUP.md)。

## 索引

首页顶部有一个“课程名 + 关键词”的索引：

- 输入完整课程名，会跳到对应的课程分区；
- 输入“课程名 关键词”，会跳到该课程分区并高亮文件名中包含关键词的资料；
- 只输入关键词，会列出所有匹配的课程和资料；
- 搜索范围为课程名、课程别名、文件名、文件备注、标签、班级、老师和补充说明，不检索 PDF 正文。

## 目录结构

```text
materials/              课程分区和实际资料
CONTRIBUTORS.md         贡献者名单（站点底部自动显示）
config/site.json        站点名称、仓库地址、投稿邮箱、网页上传配置
scripts/build_site.py   扫描课程目录并生成 _site/
index.html              页面模板
upload.html             网页上传表单模板
UPLOAD_SETUP.md         网页上传的 OAuth/Worker 配置说明
oauth-worker/           OAuth token 交换用的 Cloudflare Worker
assets/                 样式、索引脚本和上传脚本
tests/                  构建测试
.github/workflows/      构建部署与 PR 校验
_site/                  生成的静态站点（不提交）
```

## 本地预览

无需安装依赖：

```bash
python3 scripts/build_site.py
python3 -m http.server --directory _site 8000
```

打开 <http://localhost:8000>。

运行测试：

```bash
python3 -m unittest discover -s tests -v
```

如果本地有 Node，还可以运行网页上传的 Worker 测试：

```bash
node tests/test_oauth_worker.mjs
```

## 部署

1. 将仓库推送到 GitHub。
2. 在 **Settings → Pages** 中把 **Build and deployment → Source** 设为 **GitHub Actions**。
3. 之后每次向 `main` 推送都会自动构建并部署；新增的课程目录和文件也会自动出现。

也可以在 Actions 页面手动运行 `Build and deploy`。

## 许可

- 站点代码采用 [MIT License](LICENSE)。
- 如无特别注明，由分享者编写、演绎的部分采用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)，其余部分版权归原作者。

如认为资料侵犯了你的权益，请通过站点上显示的联系方式联系维护者处理。
