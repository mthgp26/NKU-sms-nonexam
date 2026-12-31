# 参与贡献

谢谢你想为南开数院资料库添一份资料。

## 投稿资料或项目

**不要直接通过 Pull Request 提交资料。** 请使用 Issue 表单，机器人会自动完成检查和发布前准备：

- [上传 PDF 资料](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=material.yml)
- [登记 GitHub 项目](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=project.yml)
- [联系维护者 / 纠错下架](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=contact.yml)

提交前请确认：

1. 不是考试真题、考试回忆题或考试答案；
2. 你本人整理，或已获得作者许可公开；
3. PDF 不超过 25 MB，每个 Issue 只放一份；
4. 项目链接是公开仓库首页；
5. 选择你能确认的公开许可，并忠实地署名。

完整判断标准见[收录规则](docs/POLICY.md)。提交后由维护者人工审核，审核期间保持 Issue 打开即可。

## 修改站点代码或配置

代码、样式、脚本和分类配置的改动欢迎通过 Issue 或 PR 讨论。PR 请尽量做到：

- 只改与目标有关的内容，不顺手重排无关文件；
- 不提交真实投稿的 PDF、个人信息或未授权材料；
- 运行以下检查并通过：

  ```bash
  python3 -m unittest discover -s tests -v
  python3 scripts/sync_templates.py --check
  python3 scripts/build_catalog.py --check
  ```

- 如果改了分类，记得运行 `python3 scripts/sync_templates.py` 和 `python3 scripts/build_catalog.py`。

## 需要修改已收录内容

- 资料更新：重新提交一个 Issue，提高版本号（`v2`、`v3`…）。
- 资料下架、版权问题或条目纠错：请使用[联系维护者 / 纠错下架](https://github.com/mthgp26/NKU-sms-nonexam/issues/new?template=contact.yml)表单，说明条目名称和原因；公开 Issue 中请不要写敏感个人信息。

## 沟通原则

这是一个学生维护的非官方空间。讨论时请尊重他人、尊重作者版权，不把意见分歧变成人身攻击。维护者可能因授权、隐私或合规原因拒绝或下架条目。
