# 参与贡献

谢谢你想为南开数院资料库添一份资料。投稿不需要改名、填表或运行脚本；文件按课程目录放好即可。

## 投稿方式

### 邮件

把文件发送至 [pangticle2006@163.com](mailto:pangticle2006@163.com)，并在邮件中写明：

- 课程名；
- 文件内容说明；
- 是否希望署名，以及署名名称；
- 是否希望出现在贡献者名单中（可以留名字、昵称或匿名）；
- 文件来源或授权情况（如为教师讲义，请先确认可以公开）。

维护者会把资料手工放入对应课程目录。

### Pull Request

熟悉 GitHub 的同学可以直接提交 PR。

1. 在 `materials/` 下找到已有课程目录，把文件放进去。
2. 如果是新课程，就在 `materials/` 下新建一个以课程名命名的目录，例如 `materials/实变函数/`，再把文件放进去。
3. 如果希望出现在站点底部的贡献者名单中，编辑根目录的 `CONTRIBUTORS.md`，按格式加上自己的名字。
4. 不需要改名，也不需要手动修改首页；合并后页面会自动生成。
5. 不要提交 `_site/` 目录，它是生成产物。

在 GitHub 网页上操作时，可以进入 `materials/`，使用 **Add file → Upload files** 上传到现有课程目录；新课程可以先用 **Add file → Create new file** 在 `materials/` 下创建 `课程名/文件名`，再向该目录上传文件。使用 git 也可以：

```bash
git checkout -b add-materials
mkdir -p "materials/实变函数"
cp ~/your-file.pdf "materials/实变函数/"
git add materials
git commit -m "add 实变函数 materials"
git push origin add-materials
```

然后在 GitHub 上打开 PR。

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

生成的 `_site/` 是预览目录，不需要提交。

## 下架与纠错

如发现版权、隐私、错链或内容错误，请通过站点上列出的联系方式联系维护者；邮件中请只提供处理所需的必要信息。
