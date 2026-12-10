# 第二轮测试记录

第二轮不提供数据包，所以每一条用例都是自己构造的。这份文档只记录**测试**：怎么构造、修复前红成什么样、修复后绿成什么样。根因分析与修复思路在 `DEBUG_LOG.md` 的「调试记录（第二轮）」。

## 结论

| 项 | 结果 |
|---|---|
| 第二轮新增用例 | 10 条（`starter/tests/test_regressions_round2.py`） |
| 修复前 | 9 红 1 绿 |
| 修复后 | 10 绿，全量 `36 passed` |
| 公开题库回归 | 22.00 / 22.00，无回归 |
| 端到端（真实重建 + 真实接口） | 三类情形全部符合预期 |

## 怎么跑

```bash
cd starter
.venv/bin/python -m pytest tests/test_regressions_round2.py -q   # 只跑第二轮
.venv/bin/python -m pytest tests -q                             # 全量 36 条
```

用例只用 `tmp_path` 里的临时 POS 库和临时知识库，不读也不写 `data/`、`knowledge_base/`、`eval/`。

## 逐提交实测

每个提交单独 `git worktree` 出干净副本后跑全量 `pytest`，下面是实测值：

| 步骤 | 提交 | 修复 | 全量结果 | 本步新转绿 |
|---|---|---|---|---|
| 0 | `efbd3a7` | 只补用例，不改实现 | 27 passed / 9 failed | — |
| 1 | `5fa41db` | 0 金额明细不算销售行 | 30 passed / 6 failed | 3 |
| 2 | `c2abc79` | doc_id 取文件名编号 | 33 passed / 3 failed | 3 |
| 3 | `2bf17d0` | 按问句时间判生效版本 | 36 passed / 0 failed | 3 |

修复前 9 条红的原始输出在 `reports/round2/red-tests.log`。

## 用例清单

### 情形 1：金额为 0 的明细（3 条）

构造：临时 POS 库 7 行明细，其中 3 行金额分别写成 `0.00`、`¥0.00`、`0`；`2026-06-02` 整天只有 0 金额明细。

| 用例 | 断言 | 修复前 |
|---|---|---|
| `test_zero_amount_rows_are_neither_sales_nor_refund` | `valid_sales_rows() == 3` | 红 `assert 6 == 3` |
| `test_zero_amount_rows_excluded_from_summary` | 汇总 `orders == 2`、`qty == 2`、`net_revenue == 20.0`、`refund_amount == 10.0`、`aov == 10.0` | 红 `assert 4 == 2` |
| `test_zero_amount_only_day_has_no_orders` | 只有 0 金额的那天 `orders == 0`、`net_revenue == 0.0`、`aov is None` | 红 `assert 1 == 0` |

### 情形 2：doc_id 取文件名开头的编号（3 条）

构造：`KB-074_调价通知.md`，文件头写 `doc_id: KB-047`；另加一份没有 KB 前缀、文件头写 `doc_id: KB-999` 的 `目录说明.md`。

| 用例 | 断言 | 修复前 |
|---|---|---|
| `test_doc_id_comes_from_filename_not_front_matter` | 加载出的 doc_id 是 `["KB-074"]` | 红 `assert ['KB-047'] == ['KB-074']` |
| `test_doc_id_from_filename_reaches_the_index` | `docs_meta`、`chunk.doc_id`、`chunk_id` 前缀都是 `KB-074` | 红 `assert {'KB-047'} == {'KB-074'}` |
| `test_file_without_kb_prefix_is_not_a_document` | 只加载出 `["KB-001"]`，并对目录说明记一条告警 | 红 `assert ['KB-001', 'KB-999'] == ['KB-001']` |

### 情形 3：按问句时间返回当时生效的那一版（4 条）

构造：两族有版本的制度（退款 KB-012 v1 → KB-013 v2，可选 KB-014 v3；储值 KB-010 v1 → KB-011 v2），外加 4 篇含「外卖 / 订单 / 退款 / 充值」的干扰文档，保证 top-5 得靠真排序。测试走 `Service.retrieve`，也就是真实的 `/api/retrieve` 链路。

| 用例 | 问句 | 断言 | 修复前 |
|---|---|---|---|
| `test_retrieve_returns_version_effective_that_month` | 2026年5月的时候外卖订单的退款期限是多久 | 含 `KB-012`，不含 `KB-013` | 红 `assert 'KB-012' in ['KB-020', 'KB-050', 'KB-013', 'KB-030', 'KB-040']` |
| `test_retrieve_returns_version_effective_that_month_for_topup` | 2026年6月的时候充500送多少 | 含 `KB-010`，不含 `KB-011` | 红 `assert 'KB-010' in ['KB-020', 'KB-050', 'KB-011', 'KB-011', 'KB-013']` |
| `test_retrieve_returns_superseded_version_when_asked_about_its_period` | 今年7月的时候外卖订单多久内可以退款（知识库已出 v3、KB-013 已废止） | 含 `KB-013`，不含 `KB-014` | 红 `assert 'KB-013' in ['KB-050', 'KB-014', 'KB-030', 'KB-040', 'KB-020']` |
| `test_retrieve_without_time_still_returns_current_version` | 外卖订单多久内可以申请退款（不带时间） | 含现行版 `KB-013`，不含 `KB-012` | 修复前后都绿，刻意留的防回归守卫 |

## 写这两组测试时踩到的坑

- `tests/conftest.py` 的 `client` 夹具会把 `Retriever.search` 整个换成固定返回。情形 3 的用例在模块导入期先存下真方法，再由 `real_search` 夹具装回去，否则测到的是桩而不是代码。
- 情形 1 的修复落在清洗层而不是指标 SQL：`payment_mix`、`top_products`、`unit_price_check` 同样按 `is_refund = 0` 数销售行，只改指标会漏。

## 端到端验证

单测之外还跑了一遍真实重建 + 真实 HTTP 接口，确认换数据、换知识库后依然成立。全过程在 `/tmp/moneki-round2` 的副本上做，没有动仓库里的 `data/`、`knowledge_base/`、`eval/`。步骤与实测输出见 `reports/round2/e2e-repro.md`，要点：

| 检查 | 结果 |
|---|---|
| 重建台账 | `7_zero_amount: 3`、`kept_rows: 18168`，37 篇文档 189 个片段 |
| doc_id 冲突 | 重建时告警：`KB-074…：文件头写的 doc_id 是 KB-047，按契约以文件名开头的 KB-074 为准` |
| `GET /api/health` | `valid_sales_rows = 18168`（修复前 18171） |
| 只有 0 金额明细的那天 | `net_revenue 0.0 / orders 0 / aov null`（修复前 `orders 1 / aov 0.0`） |
| 「冷萃乌龙茶什么时候调价」 | 首条 `KB-074`（修复前 `KB-047`） |
| 三条带时间的问句 | 分别拿到 `KB-012`、`KB-010`、`KB-013`；不带时间的问句仍拿到现行版 |

## 公开题库回归

同一份 `eval/public_questions.jsonl`，干净环境 `make rebuild` 后起服务再跑：

```
总分 22.00 / 22.00（100.0%）  ->  reports/round2/after-fixes/report.md
kb_docs 35 / kb_chunks 186 / valid_sales_rows 18168
```

公开数据里本身没有 0 金额行（`7_zero_amount: 0`）、没有 doc_id 冲突、也没有带时间的检索题，所以这三处修复对公开题分数没有影响；它们保的是换一份数据和知识库之后仍然成立。

## 没有覆盖到的

- 0 金额行只验证了三种写法（`0.00`、`¥0.00`、`0`），没有覆盖带千分位或空格的写法。
- 情形 3 只验证到「月」这一级的时间表达，`parse_time` 能解析的其它粒度（季度、具体日期）没有单独用例。
- 端到端那遍用的是公开数据的副本加自造改动，不是评测方第三份数据的原样。

## 产物

| 文件 | 内容 |
|---|---|
| `starter/tests/test_regressions_round2.py` | 10 条自构造用例 |
| `reports/round2/red-tests.log` | 修复前 9 红 1 绿的原始输出 |
| `reports/round2/e2e-repro.md` | 端到端复现步骤与实测输出 |
| `reports/round2/after-fixes/` | 修复后公开题库评测报告 |
