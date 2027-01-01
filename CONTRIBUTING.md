# 参与贡献

谢谢你想为南开数院资料库添一份资料。投稿不需要改名或运行脚本；可以直接使用网页上传、邮件或者 PR。

## 投稿方式

### 网页上传（推荐）

打开[上传页面](https://mthgp26.github.io/NKU-sms-nonexam/upload.html)，用 GitHub 账号登录即可。上传者不需要仓库写权限，文件通过 Pull Request 提交，维护者合并前不会进入主分支。

需要填写：

- PDF 文件（仅支持 PDF，单个文件不超过 100 MB）；
- 是否为教材（必选）；
- 课程分区：选择已有课程，或填写新课程名称；
- 开课班级（可选：空、大类、省身、数智）；
- 开课老师（可选）；
- 内容备注（可选，不超过 50 字，显示在文件名下方的灰色引用中）；
- 贡献者署名（首次上传且账号还没有贡献记录时显示，可选；填写后会自动加入 `CONTRIBUTORS.md`）。

提交后网页会自动创建 Pull Request。你在 GitHub 上合并 PR 即完成审批，随后 GitHub Actions 会自动构建并部署。新建的课程在 PR 合并后也会成为之后的课程选项。

网页上传的管理员一次性配置见 [UPLOAD_SETUP.md](UPLOAD_SETUP.md)。

### 邮件

把文件发送至 [pangticle2006@163.com](mailto:pangticle2006@163.com)，并在邮件中写明：

- 课程名；
- 文件内容说明；
- 是否为文件附带一条不超过 50 字的备注；
- 是否标记为教材，或是否需要填写开课班级、老师及补充说明；
- 是否希望署名，以及署名名称；
- 是否希望出现在贡献者名单中（可以留名字、昵称或匿名）；
- 文件来源或授权情况（如为教师讲义，请先确认可以公开）。

维护者会把资料手工放入对应课程目录。

### Pull Request

不需要仓库写权限，也不需要维护者把你加为 collaborator。只要有一个 GitHub 账号，先 [Fork 仓库](https://github.com/mthgp26/NKU-sms-nonexam/fork)，在你自己的副本里修改，再向原仓库提交 PR 即可。

如果原仓库上看不到或点不了 **Add file**，这是正常现象：那个按钮只对仓库协作者显示。外部贡献者请使用 Fork，或者直接使用上面的网页上传/邮件投稿。

Fork 后，在你自己副本的 `materials/` 中操作：

1. 已有课程：进入对应课程目录，把文件放进去。
2. 新课程：新建一个以课程名命名的目录，例如 `materials/实变函数/`，再把文件放进去。
3. 如果需要为文件添加备注、教材标签或开课信息，在该课程目录下编辑 `_notes.json`，见下文。
4. 如果希望出现在站点底部的贡献者名单中，编辑根目录的 `CONTRIBUTORS.md`，按格式加上自己的名字。
5. 不需要改名，也不需要手动修改首页；合并后页面会自动生成。
6. 不要提交 `_site/` 目录，它是生成产物。

在 GitHub 网页上操作时，进入你 **Fork 出来的仓库** 的 `materials/`，使用 **Add file → Upload files** 上传到现有课程目录；新课程可以先用 **Add file → Create new file** 在 `materials/` 下创建 `课程名/文件名`，再向该目录上传文件。上传完成后，在 GitHub 上用 **Compare & pull request**，或在原仓库的 **Pull requests → New pull request** 中选择你的 fork 作为来源，提交 PR。

使用 git 也可以（先 Fork，再克隆自己的副本）：

```bash
git clone https://github.com/<你的用户名>/NKU-sms-nonexam.git
cd NKU-sms-nonexam
git checkout -b add-materials
mkdir -p "materials/实变函数"
cp ~/your-file.pdf "materials/实变函数/"
git add materials
git commit -m "add 实变函数 materials"
git push origin add-materials
```

然后在 GitHub 上打开 PR。

## 添加文件备注、标签与开课信息

在该文件所在的课程目录里放一个 `_notes.json`，用“课程目录内的相对路径 → 文件信息”关联。只写备注时，可以直接用字符串简写：

```json
{
  "2025-2026期中.pdf": "覆盖极限、连续与一致收敛的课堂笔记。",
  "笔记/一致收敛.jpg": "一致收敛反例的手写整理。"
}
```

需要标记教材或补充开课班级/老师信息时，把值改成对象：

```json
{
  "信息论教材（大类）.pdf": {
    "tag": "教材",
    "class": "大类",
    "teacher": "张老师",
    "remark": "大类班使用；省身班使用另一本教材。",
    "note": "大类班教材。"
  },
  "信息论笔记.pdf": {
    "tag": "课程衍生",
    "class": "省身",
    "teacher": "李老师"
  }
}
```

字段说明：

- `note`：内容备注，不超过 **50 字**，显示为文件名后的灰色引用；网页上只显示一行，鼠标移上去可查看完整内容。
- `tag`：文件标签，教材建议写 `"教材"`；不写时默认按“课程衍生”理解，页面不会额外显示标签。也可以显式写 `"课程衍生"`。
- `class`：开课班级，例如 `大类`、`省身`、`数智`。
- `teacher`：开课老师。
- `remark`：给班级/老师差异的补充说明，不超过 **100 字**。
- `tag` 不超过 20 字，`class` 和 `teacher` 各不超过 40 字。
- 所有字段都是可选的；`tag` 显示在文件名旁，`class`、`teacher`、`remark` 显示在文件下方，并全部进入首页搜索索引。
- 文件路径相对于课程目录；如果键名对应的文件不存在，构建会失败。
- 只想给部分文件加信息时，只写需要的那几项即可。

## 添加贡献者名字

站点底部的“贡献者名单”来自根目录的 [CONTRIBUTORS.md](CONTRIBUTORS.md)，由构建脚本实时读取。想自己加名字时，用 GitHub 编辑该文件即可：

```markdown
- 张三
- [李四](https://example.com)
- [GitHub 用户名](https://github.com/username)
```

- 每行一个人，保留前面的 `-`；
- 只想显示名字、不想带链接也可以；
- 排名不分先后，请只添加自己的名字，或已经征得同意的署名；
- 通过 PR 修改后，合并时页面会自动更新；邮件投稿时在邮件中备注，维护者会代为加入。

也可以在 GitHub 上直接点 [编辑 CONTRIBUTORS.md](https://github.com/mthgp26/NKU-sms-nonexam/edit/main/CONTRIBUTORS.md)。

## 课程目录约定

- 一个直接子目录就是一个课程分区，目录名默认作为课程显示名称。
- 课程目录内可以继续建子目录，页面会显示相对路径。
- 文件名保持原样，不需要任何命名规范。
- 课程目录内可以放一个可选的 `_course.json`：

```json
{
  "title": "实变函数",
  "description": "实变函数课程的相关资料。",
  "aliases": ["实变", "实分析"],
  "order": 10
}
```

  - `title`：页面显示名称，默认使用目录名；
  - `description`：课程简介，可不填；
  - `aliases`：索引搜索可以使用的别名，可不填；
  - `order`：数字越小越靠前，可不填。

- 不要在 `materials/` 根目录直接放资料文件（根目录的 `README.md` 除外）。
- 建议单个文件不要超过 100 MB；GitHub 对单文件有大小限制。

## 可以收什么

- 讲义、课堂笔记、习题课材料、习题解答、复习提纲、阅读材料、图片等非考试类资料；
- 教师或助教允许公开的材料，或已获得作者许可的材料；
- 自己整理、愿意公开的内容。

不收录：

- 考试真题、考试回忆题、考试答案；
- 未获授权公开的教师讲义、教材、付费资料；
- 含敏感个人信息的内容；
- 恶意文件；
- 与课程学习无关的广告或内容。

页面会自动识别新课程，但不会替代版权审核。维护者在合并 PR 前会人工检查。

## PR 合并后

- 合并到 `main` 后，GitHub Actions 会运行构建测试并部署 GitHub Pages；
- 新课程、新文件会自动出现在首页和“课程索引”中；
- 如果构建失败，Actions 会指出是哪一门课程或哪个文件有问题。

## 本地检查

如果本地有 Python，可以在提交前运行：

```bash
python3 scripts/build_site.py
python3 -m unittest discover -s tests -v
```

如果本地有 Node，也可以运行网页上传相关的语法和 Worker 测试：

```bash
node --check assets/js/upload.js
node tests/test_oauth_worker.mjs
```

生成的 `_site/` 是预览目录，不需要提交。

## 下架与纠错

如发现版权、隐私、错链或内容错误，请通过站点上列出的联系方式联系维护者；邮件中请只提供处理所需的必要信息。
