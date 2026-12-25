## 这个 PR 做了什么

<!-- 用 1–3 条说明动机、改动与影响范围。 -->

- 

## 关联 Issue

Closes #【待填：Issue 编号】

## 变更类型

- [ ] feat（新功能）
- [ ] fix（缺陷修复）
- [ ] test（测试/夹具）
- [ ] docs（文档/ADR）
- [ ] ci（CI/构建）
- [ ] refactor / chore

## 契约与红线检查

- [ ] 未修改 `docs/contracts.md` 的可观察行为；若修改，已新增 ADR 并更新契约、算子文档与测试
- [ ] 未修改 `fixtures/**/expected.yaml` 或删除夹具；若确需修正，单独说明原因并追加 `docs/verification-log.md`
- [ ] 未引入 LLM、网络请求或云服务，未复制既有项目代码
- [ ] 新增/修改的成员、Issue 编号、录屏链接等未定信息仍保留 `【待填：…】` 或已填写真实信息

## 验证

```text
python -m pip install -e ".[dev]"
python scripts/build_fixtures.py --check
python -m ruff check .
python -m pytest -q
```

实际结果：

- 

## 评审

- [ ] 已由至少 1 名非作者评审者批准
- [ ] CI 为绿（ubuntu-latest × Python 3.11/3.12）
- [ ] 涉及契约/算子/`mutant_evidence`/退出码的变更已邀请组长与对应 CODEOWNERS 评审
