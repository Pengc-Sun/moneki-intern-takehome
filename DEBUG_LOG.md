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
