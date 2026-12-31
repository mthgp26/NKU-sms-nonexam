# 南开数院资料库

> 由南开大学数学科学学院学生自发维护的**非官方**学习资料与项目索引。  
> 只收录愿意公开的讲义、笔记、习题解答和项目，**不收录任何考试真题、回忆题或考试答案**。

[在线浏览](https://mthgp26.github.io/NKU-sms-nonexam/) ·
[上传 PDF](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=material.yml) ·
[登记 GitHub 项目](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=project.yml) ·
[纠错/下架](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=contact.yml) ·
[完整规则](docs/POLICY.md)

![南开数院资料库](assets/img/og-card.png)

## 这是什么

这是一个完全运行在 GitHub 上的静态资料库：

- **学生投稿**：通过 GitHub Issue 表单提交 PDF 或公开仓库链接，不需要自己改仓库。
- **统一命名**：投稿时选择科目、资料类型、学年学期和版本，机器人生成固定格式的 PDF 文件名。
- **按科目归类**：站点支持按科目、类型、关键词筛选和搜索。
- **人工审核**：机器人先做格式检查，维护者添加 `status:approved` 后才会正式发布。
- **不占用仓库体积**：PDF 作为 GitHub Release 资产保存；仓库里只保留索引与元数据。

> 本项目不是南开大学或数学科学学院的官方平台。资料版权归原作者，公开许可按每条资料标注为准。

## 我们收录什么

| 可以收录 | 不收录 |
| --- | --- |
| 教师或助教允许公开的讲义、习题课材料 | 考试真题、考试回忆题、考试答案 |
| 学生整理的课堂笔记、复习提纲 | 未获授权公开的课程资料 |
| 习题课讲义、习题解答 | 任何违法、侵权或含个人隐私的内容 |
| 公开的 GitHub 课程项目、工具、可视化、资料仓库 | 非 GitHub 的链接、私有仓库链接 |

完整判断标准、版权要求和下架方式见 [收录规则](docs/POLICY.md)。

## 如何投稿

### 1. 上传 PDF 资料

1. 打开[上传资料表单](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=material.yml)。
2. 选择科目、资料类型、学年学期和版本，填写标题、许可并勾选确认声明。
3. 在文件上传栏拖入一份不超过 25 MB 的 PDF，提交 Issue。
4. 维护者检查后添加 `status:approved`，机器人会自动创建 Release、更新目录并关闭 Issue。

### 2. 登记 GitHub 项目

1. 打开[登记项目表单](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=project.yml)。
2. 填写公开仓库的首页链接、相关科目、项目类型与简介。
3. 维护者审核通过后，项目会出现在站点和下方目录中。

提交前可以先在[在线站点](https://mthgp26.github.io/NKU-sms-nonexam/)搜索已有资料，避免重复；更新旧资料时请提高版本号（`v2`、`v3`…）。

## 命名规则

PDF 的标准文件名为：

```text
<科目代码>__<类型代码>__<学年学期>__<标题>__v<版本>.pdf
```

例如：

```text
MATH-ANALYSIS__LEC__2025-2026-1__幂级数与一致收敛__v1.pdf
```

- 科目、类型、许可来自 `config/taxonomy.json`，Issue 表单会同步这些选项。
- 学年学期格式为 `YYYY-YYYY-S`：`1` 秋季、`2` 春季、`3` 夏季、`0` 全学年；不确定时可以填 `unknown`。
- 标题只保留资料自身的名称，文件名中的标题会清理不兼容文件系统的字符。
- 原始上传文件名不会被保留，机器人会在发布时统一重命名 Release 资产。
- 站点“投稿”区域有交互式命名预览，可先试再提交。

## 审核与发布

- 投稿后机器人会检查表单字段、PDF 文件头与大小、仓库是否公开、是否有重复条目，并留言给出候选文件名或错误原因。
- 检查通过后 Issue 获得 `status:review` 标签，等待维护者审核。
- 维护者确认内容与授权无误后，在 Issue 右侧 Labels 中添加 `status:approved`；机器人会发布条目、更新本 README 与站点目录，并关闭 Issue。
- 如果修改已提交的 Issue，机器人会重新检查并移除之前的批准状态，需要重新审核。
- 已发布条目如要更正，建议提交带新版本号的新 Issue；维护者也可以手动修改 `data/records/` 后重新运行构建。

维护步骤、标签说明和本地开发见 [维护指南](docs/MAINTAINING.md)；改动代码或配置前请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 项目结构

```text
.github/ISSUE_TEMPLATE/   投稿表单（选项由 taxonomy 自动同步）
.github/workflows/       投稿检查、发布与仓库校验
assets/                  站点样式、脚本和图标
config/taxonomy.json      科目、类型、许可的唯一来源
config/site.json          仓库、站点地址和大小限制
data/records/             每个已收录条目一份 JSON 记录
data/catalog.json         站点构建产物
docs/                     收录规则与维护指南
scripts/                  命名、解析、投稿、构建和校验脚本
index.html                静态首页
```

## 首次部署

这是一个不需要构建的 GitHub Pages 站点：

1. 创建公开仓库（默认配置为 `mthgp26/NKU-sms-nonexam`），把 `main` 分支推送上去。
2. 在 **Settings → Pages** 选择 **Deploy from a branch**，分支选 `main`、目录选 `/ (root)`。
3. 在 **Settings → Actions → General → Workflow permissions** 允许工作流读写仓库内容。
4. 打开 Pages 地址等待首次构建完成；推送到 `main` 后，标签同步工作流会创建并维护所需标签。
5. 如果仓库名、所有者或自定义域名不同，请同步修改 `config/site.json` 和 `index.html` 中的站点链接，步骤见[维护指南](docs/MAINTAINING.md)。

更细的审核、撤回、分类维护和排错步骤同样在[维护指南](docs/MAINTAINING.md)中。

## 本地预览

```bash
python3 -m http.server 8000
# 打开 http://localhost:8000
```

不需要安装依赖、构建工具或数据库。

运行测试与一致性检查：

```bash
python3 -m unittest discover -s tests -v
python3 scripts/sync_templates.py --check
python3 scripts/build_catalog.py --check
```

## 许可

- 站点代码与索引数据采用 [MIT License](LICENSE)。
- 每个 PDF 的版权归原作者，公开方式以条目中的许可字段为准。
- GitHub 项目的许可以其所在仓库为准。

<!-- CATALOG:START -->
## 资料目录

还没有收录任何条目。欢迎成为第一个投稿的人：

- [上传 PDF 资料](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=material.yml)
- [登记 GitHub 项目](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=project.yml)

完整的搜索、筛选和命名预览请访问[在线站点](https://mthgp26.github.io/NKU-sms-nonexam/)。

<!-- CATALOG:END -->
