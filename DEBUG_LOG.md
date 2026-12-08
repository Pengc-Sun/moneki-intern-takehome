# 调试记录（第一轮）

- 初始得分：**7.00 / 22.00**，见 `reports/baseline/report.md`（提交 `db0514a`）。
- 修复后得分：**22.00 / 22.00**，见 `reports/after-fixes/report.md`。
- 下面每个问题都单独一个提交、单独推送；「修复」一栏指向该提交。
- `reports/red-tests.log` 是回归测试在修复前全部为红的原始输出。

系统的“今天”按契约固定为 2026-09-01；数据口径一律以知识库 `KB-001`（v3，2026-05-01 生效）为准。

## 1. 清洗去重把合法多行订单当成重复行

| 项 | 内容 |
|---|---|
| 现象 | M01 订单数 4279（应 4286）、销量 6500（应 6572）、净营业额少 1635；M06 的 06-12 净营业额少 22、客单价低 0.82；`/api/health` 的 `valid_sales_rows` 是 17839，按 KB-001 应为 18168。 |
| 假设 | 先怀疑退款行被整行丢掉，解释不了净营业额差 1635（当月退款只有 711）。又怀疑日期方向解析错、空金额回填错。排除办法：按 KB-001 §2–3 写独立脚本逐条重算，看到「重复行」在基线里删了 429 行，而按七字段口径只应删 100 行，差额正好 329，与 18168−17839 完全对上。 |
| 验证 | 独立脚本按 KB-001 规范化 + 按「七个字段完全相同」去重，得到 `kept 18168 / sales 18086 / refunds 82`；M01–M04 的净营业额、退款、订单数、销量、客单价与题库期望逐项相等。基线清洗台账则是 `6_duplicate_row: 429, kept_rows: 17839`。 |
| 根因 | `starter/kbqa/cleaning.py:143-146`：`seen` 集合里只放 `order_id`，判断也只用 `if order_id in seen`。同一订单点两个商品时 `order_id` 相同，第二行被误删，违反 KB-001 §3.6「共用订单号的不同商品行必须保留」。 |
| 修复 | 本提交 `fix(cleaning): 按 KB-001 七字段去重，保留多行订单`。判断与写入都改用完整 `key`。 |
| 回归测试 | `tests/test_regressions.py::test_duplicates_and_multi_row_orders`。修复前红：`assert 2 == 1`（把两条不同商品行算成了重复），见 `reports/red-tests.log`。同提交的 `test_daily_metrics_refund_on_its_own_date` 修复前红：`assert 20.0 == 30.0`；M06 的偏差就是这一处连带出来的。 |

## 2. 汇总指标把退款行排除，订单数按明细行数算

| 项 | 内容 |
|---|---|
| 现象 | M01 的 `refund_amount` 恒为 0（应 711），净营业额 156082（应 157717）；M02 同样：退款 0（应 214）、净营业额少 455。修完 #1 之后，测试里净营业额仍是 40（应 30），订单数按销售明细行算而不是按订单号去重。 |
| 假设 | 一开始以为退款行在清洗阶段就被删了；查库发现退款行还在（82 行、金额为负），所以问题在指标 SQL，不在清洗。另一个错误假设是「客单价 = 营业额 ÷ 明细行数」，交接文档和 v2 口径都这么写，但 KB-001 §4 明确改成除以有效订单数。 |
| 验证 | 对数：M01 的退款期望 711 与退款行金额之和绝对值一致；用独立脚本按 KB-001 §4 计算 `net=157717 / refund=711 / orders=4286 / qty=6572 / aov=36.8`，与题库期望逐项相等。单测里修复前 `refund_amount` 是 `0.0`、净营业额是 `40.0`，修复后为 `10.0`、`30.0`。 |
| 根因 | `starter/kbqa/tools.py:90-103`：SQL 里写死 `WHERE ... AND is_refund = 0`，把退款行整行排除；第二列直接返回常量 `0`；订单数用 `COUNT(*)`（明细行数）；销量只加销售行。 |
| 修复 | 本提交 `fix(metrics): net revenue includes refunds, orders distinct by order_id`。SQL 改为：净额 `SUM(amount_cents)`、退款 `-SUM(退款行 amount_cents)`、订单 `COUNT(DISTINCT 销售行 order_id)`、销量 `销售行 qty - 退款行 qty`。 |
| 回归测试 | `tests/test_regressions.py::test_summary_counters_follow_kb001`。修复前红：`assert 0.0 == 10.0`（退款金额为 0），见 `reports/red-tests.log`。每日接口本身已经按行汇总退款，M06 的偏差来自 #1，本提交未改 `daily_metrics`。 |
