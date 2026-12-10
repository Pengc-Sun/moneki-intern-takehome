# 调试记录（第一轮）

- 初始得分：**7.00 / 22.00**，见 `reports/baseline/report.md`（提交 `db0514a`）。
- 修复后得分：**22.00 / 22.00**，见 `reports/after-fixes/report.md`。
- 下面每个问题都单独一个提交、单独推送；「修复」一栏指向该提交。
- `reports/red-tests.log` 是回归测试在修复前全部为红的原始输出。

系统的“今天”按契约固定为 2026-09-01；数据口径一律以知识库 `KB-001`（v3，2026-05-01 生效）为准。

## 得分推进（每个提交后单独评测）

评测方法：对每个提交单独 `git worktree` 出干净副本，删掉 `.cache` 与 `var`，执行 `make rebuild` 后起服务，再用同一份 `eval/run_eval.py` 跑 22 题。
原始报告在 `reports/progression/<步骤>/`。

| 步骤 | 提交 | 修复 | 总分 | 全绿题数 | 本步新转绿 | 分类得分（metrics / retrieval / health） |
|---|---|---|---|---|---|---|
| 0 基线 | `db0514a` | 接手时 | **7.00 / 22.00** | 7 / 22 | M04 M05 R06 R07 R09 R12 R14 | 2 / 5 / 0 |
| 1 | `51edf05` | 清洗去重按七字段 | **9.00 / 22.00** | 9 / 22 | M03 M06 | 4 / 5 / 0 |
| 2 | `cfe81c5` | 汇总指标含退款、订单去重 | **11.00 / 22.00** | 11 / 22 | M01 M02 | 6 / 5 / 0 |
| 3 | `79ef54a` | 加载 `.txt/.html` | **11.00 / 22.00** | 11 / 22 | 无 | 6 / 5 / 0 |
| 4 | `d6bd067` | 索引保留全部片段 | **15.00 / 22.00** | 15 / 22 | R02 R03 R08 R10 | 6 / 9 / 0 |
| 5 | `9d0fb52` | 缓存键含知识库内容 | **15.00 / 22.00** | 15 / 22 | 无 | 6 / 9 / 0 |
| 6 | `b5fa170` | `kb_docs` 数索引文档 | **16.00 / 22.00** | 16 / 22 | N01 | 6 / 9 / 1 |
| 7 | `262239c` | 中文二元组分词 | **22.00 / 22.00** | 22 / 22 | R01 R04 R05 R11 R13 R15 | 6 / 15 / 1 |

第 3、5 步分数没动，正是题目说的「问题互相遮挡」：`.txt/.html` 虽然进了文档列表，但索引每篇只留最后一块（#4），KB-062 的营业时间中段仍取不到；缓存键修的是第二轮换库的正确性，干净环境本来就会重建，所以当前题库分数不变。把后面两处修掉，分数才继续走。

## 1. 清洗去重把合法多行订单当成重复行

| 项 | 内容 |
|---|---|
| 现象 | M01 订单数 4279（应 4286）、销量 6500（应 6572）、净营业额少 1635；M06 的 06-12 净营业额少 22、客单价低 0.82；`/api/health` 的 `valid_sales_rows` 是 17839，按 KB-001 应为 18168。 |
| 假设 | 先怀疑退款行被整行丢掉，解释不了净营业额差 1635（当月退款只有 711）。又怀疑日期方向解析错、空金额回填错。排除办法：按 KB-001 §2–3 写独立脚本逐条重算，看到「重复行」在基线里删了 429 行，而按七字段口径只应删 100 行，差额正好 329，与 18168−17839 完全对上。 |
| 验证 | 独立脚本按 KB-001 规范化 + 按「七个字段完全相同」去重，得到 `kept 18168 / sales 18086 / refunds 82`；M01–M04 的净营业额、退款、订单数、销量、客单价与题库期望逐项相等。基线清洗台账则是 `6_duplicate_row: 429, kept_rows: 17839`。 |
| 根因 | `starter/kbqa/cleaning.py:143-146`：`seen` 集合里只放 `order_id`，判断也只用 `if order_id in seen`。同一订单点两个商品时 `order_id` 相同，第二行被误删，违反 KB-001 §3.6「共用订单号的不同商品行必须保留」。 |
| 修复 | 本提交 `fix(cleaning): 按 KB-001 七字段去重，保留多行订单`。判断与写入都改用完整 `key`。 |
| 修复后得分 | **9.00 / 22.00**（+2：M03、M06 转绿），见上方推进表。 |
| 回归测试 | `tests/test_regressions.py::test_duplicates_and_multi_row_orders`。修复前红：`assert 2 == 1`（把两条不同商品行算成了重复），见 `reports/red-tests.log`。同提交的 `test_daily_metrics_refund_on_its_own_date` 修复前红：`assert 20.0 == 30.0`；M06 的偏差就是这一处连带出来的。 |

## 2. 汇总指标把退款行排除，订单数按明细行数算

| 项 | 内容 |
|---|---|
| 现象 | M01 的 `refund_amount` 恒为 0（应 711），净营业额 156082（应 157717）；M02 同样：退款 0（应 214）、净营业额少 455。修完 #1 之后，测试里净营业额仍是 40（应 30），订单数按销售明细行算而不是按订单号去重。 |
| 假设 | 一开始以为退款行在清洗阶段就被删了；查库发现退款行还在（82 行、金额为负），所以问题在指标 SQL，不在清洗。另一个错误假设是「客单价 = 营业额 ÷ 明细行数」，交接文档和 v2 口径都这么写，但 KB-001 §4 明确改成除以有效订单数。 |
| 验证 | 对数：M01 的退款期望 711 与退款行金额之和绝对值一致；用独立脚本按 KB-001 §4 计算 `net=157717 / refund=711 / orders=4286 / qty=6572 / aov=36.8`，与题库期望逐项相等。单测里修复前 `refund_amount` 是 `0.0`、净营业额是 `40.0`，修复后为 `10.0`、`30.0`。 |
| 根因 | `starter/kbqa/tools.py:90-103`：SQL 里写死 `WHERE ... AND is_refund = 0`，把退款行整行排除；第二列直接返回常量 `0`；订单数用 `COUNT(*)`（明细行数）；销量只加销售行。 |
| 修复 | 本提交 `fix(metrics): net revenue includes refunds, orders distinct by order_id`。SQL 改为：净额 `SUM(amount_cents)`、退款 `-SUM(退款行 amount_cents)`、订单 `COUNT(DISTINCT 销售行 order_id)`、销量 `销售行 qty - 退款行 qty`。 |
| 修复后得分 | **11.00 / 22.00**（+2：M01、M02 转绿），指标类满分。 |
| 回归测试 | `tests/test_regressions.py::test_summary_counters_follow_kb001`。修复前红：`assert 0.0 == 10.0`（退款金额为 0），见 `reports/red-tests.log`。每日接口本身已经按行汇总退款，M06 的偏差来自 #1，本提交未改 `daily_metrics`。 |

## 3. 知识库只加载 `.md`，`.txt` / `.html` 被静默跳过

| 项 | 内容 |
|---|---|
| 现象 | R03「Super Souper 周五晚上营业到几点」缺 KB-062（旧 OA 导出的 `.txt`）；R04「三文鱼那次断供」缺 KB-022（供应商英文邮件 `.txt`）；R05「发票怎么开」缺 KB-061（官网 FAQ `.html`）。 |
| 假设 | 先怀疑文件名编码或 doc_id 正则不认；直接看文件都在、编号也规范。又怀疑 HTML 解析把正文丢了。最后在 `load_knowledge_base` 的循环入口看到 `SUPPORTED_SUFFIXES` 只有 `.md`，文件在遍历时就被 `continue` 掉了，根本没进解析。 |
| 验证 | 用真实知识库跑重建：修复前缓存里只有 25 篇、没有任何 `.txt/.html`；修复后重建输出「35 篇文档，186 个片段」。单测修复前只认出 `{'KB-001'}`，修复后 `{'KB-001','KB-002','KB-003'}`，且 HTML 只留可见正文（`alert` 不出现）。 |
| 根因 | `starter/kbqa/loader.py:13`：`SUPPORTED_SUFFIXES = {".md", ".markdown"}`。契约与知识库 README 都说明 `.txt` 与 `.html` 是正式文档（无 YAML 头，信息在正文里）。 |
| 修复 | 本提交 `fix(loader): index .txt and .html documents too`，白名单补 `.txt/.html/.htm`；已有 GB18030 解码与 HTML 可见正文解析直接复用。 |
| 修复后得分 | **11.00 / 22.00**（与上一步相同）。这一步确实把文档加载进来了，但检索仍被 #4「每篇只留一块」和 #7「整句分词」遮挡，所以分数不动。 |
| 回归测试 | `tests/test_regressions.py::test_loader_indexes_txt_and_html`。修复前红：`assert {'KB-001'} == {'KB-001','KB-002','KB-003'}`，见 `reports/red-tests.log`。 |

## 4. 建索引时按 doc_id 去重，每篇文档只剩最后一块

| 项 | 内容 |
|---|---|
| 现象 | `/api/health` 的 `kb_chunks` 只有 25，而文档有 35 篇；R02「牛肉poke 含哪些过敏原」缺 KB-040，这篇文档其实已经加载；很多问题只在那几篇文档里打转，长文档后半段永远检索不到。 |
| 假设 | 先怀疑切块器只切了一块。对真实文档单独跑 `chunk_documents`，KB-001 能切出十几块；所以问题在「切完之后」。又怀疑缓存没更新（见下一条），但即使刚重建，索引里每篇仍只有一块。 |
| 验证 | 比较 `len(chunk_documents(documents))` 与 `len(index.chunks)`：真实知识库是 186 对 25；`.cache/index.json` 里每篇文档也确实只有一条 chunk。修复后用 `make rebuild` 输出「35 篇文档，186 个片段」。 |
| 根因 | `starter/kbqa/index.py:161`：`list({chunk.doc_id: chunk for chunk in chunk_documents(documents)}.values())`。字典推导以 `doc_id` 为键，同一篇的后续块覆盖前面的块，最后只留下**最后一块**；过敏原表、退款时限这类正文中段因此丢失。 |
| 修复 | 本提交 `fix(index): keep every chunk instead of one per doc`，直接使用 `chunk_documents(documents)` 的完整结果。 |
| 修复后得分 | **15.00 / 22.00**（+4：R02、R03、R08、R10 转绿）。 |
| 回归测试 | `tests/test_regressions.py::test_index_keeps_every_chunk`。修复前红：`assert 1 > 1`（长文只切出 1 块），见 `reports/red-tests.log`。本提交后全量测试 `22 passed`。 |

## 5. 索引缓存键不感知知识库内容，仓库里还提交了陈旧索引

| 项 | 内容 |
|---|---|
| 现象 | 修好 #3、#4 后，`make rebuild` 仍可能读回旧索引；基线提交里的 `.cache/index.json` 只有 25 篇文档，缺 KB-011、KB-013、KB-025～KB-029、KB-061、KB-062 等 10 份，恰好就是 R01/R05/R08/R10/R11/R13/R15 要的金标文档。 |
| 假设 | 先以为这些文件没被加载（那是 #3/#4），但即使文件已进文档列表，索引内容仍不更新。接着怀疑 `make rebuild` 没有真正重建：看 `rebuild.py` 调 `load_index` 时没传 `rebuild=True`，而 `content_key` 只哈希三个版本号，不哈希知识库内容，所以旧缓存的 key 一直「有效」。 |
| 验证 | 直接调用 `content_key`：改掉知识库里一个 `.txt` 的内容，前后哈希完全相同（红测里的两个 `8651fac…`）。修复后再重建，缓存键变为新的 `32db02fa638d`，片段数 186；换一份知识库（第二轮）时键会再次变化。 |
| 根因 | 1) `starter/kbqa/index.py:23-27` 的 `content_key` 只拼 `INDEX_VERSION/CHUNKER_VERSION/TOKENIZER_VERSION`；2) `starter/kbqa/rebuild.py:22` 调 `load_index(..., rebuild=False)`；3) `starter/.cache/index.json` 被提交进仓库，是一份与当时知识库不一致的生成物。 |
| 修复 | 本提交 `fix(index): key the cache by KB content and force rebuild on rebuild`：缓存键加入相对路径与文件内容；`make rebuild` 显式 `rebuild=True`；把 `.cache/` 加入 `.gitignore` 并取消跟踪，不再提交生成索引。 |
| 修复后得分 | **15.00 / 22.00**（与上一步相同）。这是预期内：它保的是第二轮换数据/知识库后不会读旧索引；当前题库每次评测都从干净环境重建，所以分数不变。 |
| 回归测试 | `tests/test_regressions.py::test_index_cache_key_tracks_kb_content`。修复前红：改动知识库前后哈希相等（`assert '8651fac…' != '8651fac…'`），见 `reports/red-tests.log`。本提交后全量测试 `23 passed`。 |

## 6. `/api/health` 的 `kb_docs` 把目录说明文件也数进去了

| 项 | 内容 |
|---|---|
| 现象 | N01：`kb_docs` 返回 36，期望 35。知识库目录里实际有 36 个文件，其中 `README.md` 明确写着「不是知识库文档，不列入文档清单」。 |
| 假设 | 先怀疑有重复 doc_id 或多加载了一篇；对照索引 `docs_meta` 是 35 篇，说明加载没错，是 health 的计数方式不同。 |
| 验证 | `kb_docs` 的实现是 `kb_dir.rglob("*")` 数所有普通文件；契约 §1 要求「实际进入索引的文档数，不是目录里的文件数」。修复后返回 35，与 `len(index.docs_meta)` 一致。 |
| 根因 | `starter/kbqa/service.py:70`：`sum(1 for path in self.settings.kb_dir.rglob("*") if path.is_file())`。 |
| 修复 | 本提交 `fix(health): report indexed document count`，改为 `len(self.index.docs_meta)`。`valid_sales_rows` 的偏差来自 #1，本提交未改。 |
| 修复后得分 | **16.00 / 22.00**（+1：N01 转绿）。 |
| 回归测试 | `tests/test_regressions.py::test_health_counts_indexed_docs_and_clean_rows`。修复前红：`assert 4 == 3`（把 README 也数成了文档），见 `reports/red-tests.log`。本提交后全量测试 `24 passed`。 |

## 7. 中文问句按空白切词，整句变成一个 token

| 项 | 内容 |
|---|---|
| 现象 | 修完 #1–#6 后分数到 16/22，剩下 6 道检索题。R01/R04/R05/R13/R15 返回的文档列表完全一样（`KB-001, KB-003, KB-062, KB-020, KB-021`），这些结果大多是 0 分补齐的 padding；R11 还出现同一文档重复占位。 |
| 假设 | 先怀疑别名词典覆盖不够，但「发票怎么开」「台风几点闭店」「员工折扣」都不是商品/门店别名，扩写无从下手。反过来看，能过的检索题几乎都带商品名或门店名（`牛肉poke`、`Super Souper`），是别名扩写兜住了。于是检查分词器：`tokenize` 是 `normalise(text).split()`，中文没有空格，整句就是**一个** token，BM25 只能匹配完全相同的句子。 |
| 验证 | 用修复前的 `tokenize` 跑两句：`'外卖订单多久内可以申请退款' -> ['外卖订单多久内可以申请退款']`、`'员工折扣几折' -> ['员工折扣几折']`（见 `reports/red-tests-tokenizer.log`）。改为汉字二元组后，同一句切成 `外卖/卖订/订单/…/退款`；重建索引并复跑公开题库，检索 15 题全绿，总分 16 → 22。 |
| 根因 | `starter/kbqa/tokenizer.py:20-22`：`tokenize` 按空白切分，没有处理连续汉字。注释里提到的「二元组」并没有真正实现。 |
| 修复 | 本提交 `fix(tokenizer): split CJK text into bigrams for BM25`：英文/数字按整词，连续汉字按二元组切（单字保留）；`TOKENIZER_VERSION` 升到 `tokenizer-3`，配合 #5 的内容缓存键自动重建索引。 |
| 修复后得分 | **22.00 / 22.00**（+6：R01、R04、R05、R11、R13、R15 转绿），检索类满分。 |
| 回归测试 | `tests/test_regressions.py::test_tokenize_chinese_into_searchable_terms`（修复前：`assert '退款' in ['外卖订单多久内可以申请退款']`）与 `::test_retrieval_finds_chinese_policy_doc`（不靠别名，KB-001 必须是得分最高的一块）。本提交后全量测试 `26 passed`，公开评测 **22.00 / 22.00**，见 `reports/after-fixes/report.md`。 |

## AI 用法

用了 Qoder（QoderCN 编程 Agent）读代码、跑 `pytest`、写独立核对脚本、改代码和整理记录；用 `sqlite3` 直接查 `data/pos.db`，用仓库自带的 `eval/run_eval.py` 打分。没有配置任何大模型 Key，也没有让模型参与运行时。

AI 给过、但被我否掉的诊断和修复：

- **错误诊断：退款是行数偏差的主因。** 我一开始让 AI 从「退款金额为 0」入手，它给出的方向是修退款汇总。但独立脚本按 KB-001 重算后发现：退款行并没有被清洗删掉（82 行），`valid_sales_rows` 少的 329 行来自去重按 `order_id` 误删多行订单。如果不先算这一遍，修完退款后行数仍然对不上。
- **错误判断：M06 是每日汇总的 bug。** 起初以为 `daily_metrics` 的退款归属写错了；实际它已经按行求和，M06 的 22 元差额是 #1 的去重连带出来的，修完 #1 后 M06 自动变绿。我把这条写进 #1，而不是硬改每日接口。
- **错误测试：检索回归测试一开始是「假绿」。** AI 写的第一版 `test_retrieval_finds_chinese_policy_doc` 在整句分词下也通过了——因为无命中时补齐逻辑按文档顺序补了 KB-001，测试只断言了 `doc_id`。我加了 `score > 0 and not padded` 才发现它根本没测到检索。
- **错误测试：和 `conftest.py` 的全局桩冲突。** 该测试单独跑绿、全量跑红，因为 `conftest` 把 `Retriever.search` 换成了固定返回 KB-013。定位后改成直接验证 `BM25Index.score_terms` 的排序，不再依赖被替换的检索入口。
- **AI 的错误假设：`.txt/.html` 没进索引是因为解析失败。** 实际是 `SUPPORTED_SUFFIXES` 白名单在解析前就把文件跳过了；加日志/数文档列表才看清。

我的确认方式统一是「独立重算 + 公开评测 + 回归测试」三重核对：先用不依赖服务代码的脚本按 KB-001 算出期望值，再让服务跑同一区间对比，最后把行为固化成 pytest；不只看 AI 的解释或单次输出。

---

# 调试记录（第二轮）

第二轮结果：基础 34 / 34，进阶 0 / 8。三类未通过情形都由文字描述给出，不提供数据包，
所以每一条都是**先自己构造数据和文档复现，确认是红的，再改**。

这里记的是根因与修复；逐条用例的断言、红灯原文与实测结果单独整理在 `ROUND2_TEST_LOG.md`。

## 怎么构造复现用例

- **单测层**：`starter/tests/test_regressions_round2.py`，全部用 `tmp_path` 里的临时 POS 库和临时知识库。
  修复前 **9 红 1 绿**，原始输出在 `reports/round2/red-tests.log`；那条绿的是刻意留的防回归守卫
  （不带时间的问句仍要拿到现行版），它一开始就不该红。
- **端到端层**：复制一份 `data/pos.db` 与 `knowledge_base/` 到 `/tmp/moneki-round2`，在副本上插 0 金额行、
  加 `KB-074`、把 `KB-013` 改成已废止并加一份 v3，然后用 `make rebuild DATA_DIR=… KB_DIR=… VAR_DIR=…`
  重建、起真实服务、打真实接口。全过程没有动仓库里的 `data/`、`knowledge_base/`、`eval/`。
  步骤与实测输出见 `reports/round2/e2e-repro.md`。

公开题库在干净环境重建后复跑：**22.00 / 22.00**，无回归（`reports/round2/after-fixes/`）。

| 步骤 | 提交 | 修复 | 公开题 | 本步新转绿（第二轮用例） |
|---|---|---|---|---|
| 0 | `efbd3a7` | 补复现用例 | 22.00 / 22.00 | —（9 红 1 绿） |
| 1 | `5fa41db` | 0 金额明细不算销售行 | 22.00 / 22.00 | 3 条 |
| 2 | `c2abc79` | doc_id 取文件名编号 | 22.00 / 22.00 | 3 条 |
| 3 | `2bf17d0` | 按问句时间判生效版本 | 22.00 / 22.00 | 3 条 |

公开题分数三步都不动，这是预期内的：公开数据里本身没有 0 金额行（`7_zero_amount: 0`）、
没有 doc_id 冲突、也没有带时间的检索题。这三处保的是**换一份数据和知识库之后**仍然成立。

## 1. 0 金额明细被当成销售行

| 项 | 内容 |
|---|---|
| 现象 | 金额写成 `0.00`、`¥0.00`、`0` 的明细被算进了 `valid_sales_rows`、汇总指标的订单数与销量；只有这类明细的日期被算成有订单，客单价返回 0 而不是空。 |
| 假设 | 先怀疑解析层：`¥0.00` 会不会被当成空金额？查 `parse_amount`，三种写法都能正常解析成 0 分，所以不是解析问题，而且「被剔除」与「被多算」的现象正好相反。第二个假设是分类层把 0 归到了销售行——这与现象一致，去代码里对。 |
| 验证 | 构造 3 行 0 金额明细（三种写法各一），其中 `2026-09-02` 整天只有这类明细。修复前：`valid_sales_rows` 比清洗后应有的行数多 3；`2026-06-10` 的订单数与销量被多算；`2026-09-02` 返回 `orders 1 / aov 0.0`。修复后：行数回到 18168，`2026-09-02` 返回 `orders 0 / aov null`。真实数据重建的台账里 `7_zero_amount: 0`，说明公开数据根本没覆盖这种行。 |
| 根因 | `starter/kbqa/cleaning.py:147`：`kept.append(key + (1 if cents < 0 else 0,))`，`cents == 0` 落进 `else`，被标成 `is_refund=0` 的销售行。而 KB-001 §4 只定义了两类：销售行是 `amount > 0`，退款行是 `amount < 0`，0 两边都不是；契约 §1 的 `valid_sales_rows` 明写是「销售行 + 退款行」。 |
| 修复 | 本提交 `fix(cleaning): 0 金额明细既不是销售行也不是退款行`。在 §3 六条剔除规则**之后**、按 §4 分类时丢弃，并单独记一个 `7_zero_amount` 台账项——不改动原有六条规则的顺序与计数，重复行仍然先按七字段判。放在清洗层而不是各个指标 SQL 里，是因为 `payment_mix`、`top_products`、`unit_price_check` 同样按 `is_refund=0` 数销售行，只改指标会漏。 |
| 回归测试 | `tests/test_regressions_round2.py::test_zero_amount_rows_are_neither_sales_nor_refund`、`::test_zero_amount_rows_excluded_from_summary`、`::test_zero_amount_only_day_has_no_orders`。修复前红：行数、`orders`、`aov` 三处都不符。 |

## 2. doc_id 用了文件头里的编号，不是文件名的

| 项 | 内容 |
|---|---|
| 现象 | 文件名以 `KB-074` 开头、文件头写 `doc_id: KB-047` 的那份通知，检索命中时返回的 `doc_id` 是 `KB-047`，应为 `KB-074`。 |
| 假设 | 先怀疑是索引或 `chunk_id` 生成时读错了来源。实际 `chunk_id` 是用 `document.doc_id` 拼的，索引的 `docs_meta` 也来自同一个 `Document`，所以只有一个来源会错：加载器。 |
| 验证 | 构造 `KB-074_冷萃乌龙茶调价通知.md`（文件头 `doc_id: KB-047`）。修复前 `load_knowledge_base` 给出 `KB-047`；修复后给出 `KB-074` 并带一条告警，`chunk_id` 前缀同步变成 `KB-074#`。真实知识库 35 篇的文件名与文件头全部一致，修复后无新增告警，文档数不变。 |
| 根因 | `starter/kbqa/loader.py:240`：`doc_id = str(meta.get("doc_id") or (match.group(1) if match else "")).strip()`——文件头优先于文件名。契约开头写的是「`doc_id` 指知识库文件名开头的编号」，知识库 README 第二节第 1 条也说编号由运营部统一分配、写在文件名里。 |
| 修复 | 本提交 `fix(loader): doc_id 一律取文件名开头的编号`。文件名编号是唯一权威；文件名没有 `KB-xxx` 就不算文档（目录说明这类文件即使写了 `doc_id` 也不算），两者不一致时记一条告警。选「文件名必须存在」而不是「文件名优先、缺失时回退文件头」，是因为回退出来的 `doc_id` 并不满足契约对 `doc_id` 的定义。 |
| 回归测试 | `::test_doc_id_comes_from_filename_not_front_matter`、`::test_doc_id_from_filename_reaches_the_index`、`::test_file_without_kb_prefix_is_not_a_document`。修复前红：`assert ['KB-047'] == ['KB-074']`、`assert {'KB-047'} == {'KB-074'}`、`assert ['KB-001', 'KB-999'] == ['KB-001']`。 |

## 3. 问过去某个时间的规定，返回的不是当时生效的那一版

| 项 | 内容 |
|---|---|
| 现象 | 检索「2026年5月的时候外卖订单的退款期限是多久」，前 5 条没有 KB-012；「2026年6月的时候充500送多少」没有 KB-010；退款政策再出一版、KB-013 改为已废止后，「今年7月的时候外卖订单多久内可以退款」也没有 KB-013。 |
| 假设 | 第一个假设是检索器根本没有「版本/生效时间」的概念。读 `retriever.py` 后否掉了：`_eligible` 会按 `effective_from` 与后继版本的生效日期决定哪一版在场，`_effective_to` 与 `_in_chain` 也已经把取代链建好了。能力在，缺的是调用方——查 `service.retrieve`，它只传了 `query` 和 `top_k`，`as_of` 走默认值（今天）。 |
| 验证 | 构造两族有版本的制度（退款 v1/v2、储值 v1/v2）加 4 篇含「外卖/订单/退款/充值」的干扰文档。修复前：5 月的问句返回 `KB-020, KB-050, KB-013, KB-030, KB-040`，KB-012 被「该版本自 2026-06-15 起已被 KB-013 取代」排除；6 月的问句同理拿不到 KB-010。再把 KB-013 改成已废止并加一份 8 月生效的 v3：修复前 7 月的问句返回 `KB-050, KB-014, KB-030, KB-040, KB-020`，KB-013 不在。修复后三条问句分别拿到 KB-012、KB-010、KB-013，且不带时间的问句仍然拿到现行版。 |
| 根因 | `starter/kbqa/service.py:92`：`self.retriever.search(query or "", top_k=wanted)` 没有传 `as_of`。问答链路（`answerer._search`）是传 `plan.as_of` 的，只有 `/api/retrieve` 这条路漏了，于是检索评测里所有带时间的问句都按 2026-09-01 判生效。 |
| 修复 | 本提交 `fix(retrieve): 按问句里的时间判定当时生效的那一版`。在 `retrieve` 里用 `parse_time` 解析问句、把 `spec.as_of` 传给检索器。只传 `as_of`，不传 `year` 与 `window`：这两项是问答链路的排序微调，对「哪一版当时有效」没有必要，而它们会改动已有题目的排序（`YEAR_PENALTY`、`WINDOW_BOOST`）。不带时间的问句 `as_of` 仍是今天，行为不变。 |
| 回归测试 | `::test_retrieve_returns_version_effective_that_month`、`::test_retrieve_returns_version_effective_that_month_for_topup`、`::test_retrieve_returns_superseded_version_when_asked_about_its_period`，外加守卫 `::test_retrieve_without_time_still_returns_current_version`（这条修复前后都绿）。 |

## 第二轮里我判断错的地方

- **一开始把「进阶 0/8」归因成需要新功能。** 读题面说「原来的服务本身就答不对」时，我以为要加能力。
  实际三条里有两条半是**已有能力没接上**：版本判定在检索器里早就有，只是 `/api/retrieve` 没传时间；
  0 金额在口径里本来就没有定义，是分类写错。先去找「能力在哪、谁没调用」，比先设计新东西快得多。
- **差点用「给这三类情形加特判」的方式修。** 例如在检索时直接给 `effective_from <= 问句时间` 的文档加分。
  那样能过题，但换一份知识库（编号、日期、版本数都变）就失效，而且契约 §5 明写不要把答案写死在代码里。
  最终选择把时间解析接进已有的 `as_of`，不新增任何针对具体文档的规则。
- **`conftest.py` 的全局桩差点让新测试「假绿」。** 它会把 `Retriever.search` 整个换成固定返回 KB-013。
  这次在模块导入期先存下真方法、测试里再装回去，否则第二轮的检索用例会测到桩而不是测到代码。

