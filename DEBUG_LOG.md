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

## 3. 知识库只加载 `.md`，`.txt` / `.html` 被静默跳过

| 项 | 内容 |
|---|---|
| 现象 | R03「Super Souper 周五晚上营业到几点」缺 KB-062（旧 OA 导出的 `.txt`）；R04「三文鱼那次断供」缺 KB-022（供应商英文邮件 `.txt`）；R05「发票怎么开」缺 KB-061（官网 FAQ `.html`）。 |
| 假设 | 先怀疑文件名编码或 doc_id 正则不认；直接看文件都在、编号也规范。又怀疑 HTML 解析把正文丢了。最后在 `load_knowledge_base` 的循环入口看到 `SUPPORTED_SUFFIXES` 只有 `.md`，文件在遍历时就被 `continue` 掉了，根本没进解析。 |
| 验证 | 用真实知识库跑重建：修复前缓存里只有 25 篇、没有任何 `.txt/.html`；修复后重建输出「35 篇文档，186 个片段」。单测修复前只认出 `{'KB-001'}`，修复后 `{'KB-001','KB-002','KB-003'}`，且 HTML 只留可见正文（`alert` 不出现）。 |
| 根因 | `starter/kbqa/loader.py:13`：`SUPPORTED_SUFFIXES = {".md", ".markdown"}`。契约与知识库 README 都说明 `.txt` 与 `.html` 是正式文档（无 YAML 头，信息在正文里）。 |
| 修复 | 本提交 `fix(loader): index .txt and .html documents too`，白名单补 `.txt/.html/.htm`；已有 GB18030 解码与 HTML 可见正文解析直接复用。 |
| 回归测试 | `tests/test_regressions.py::test_loader_indexes_txt_and_html`。修复前红：`assert {'KB-001'} == {'KB-001','KB-002','KB-003'}`，见 `reports/red-tests.log`。 |

## 4. 建索引时按 doc_id 去重，每篇文档只剩最后一块

| 项 | 内容 |
|---|---|
| 现象 | `/api/health` 的 `kb_chunks` 只有 25，而文档有 35 篇；R02「牛肉poke 含哪些过敏原」缺 KB-040，这篇文档其实已经加载；很多问题只在那几篇文档里打转，长文档后半段永远检索不到。 |
| 假设 | 先怀疑切块器只切了一块。对真实文档单独跑 `chunk_documents`，KB-001 能切出十几块；所以问题在「切完之后」。又怀疑缓存没更新（见下一条），但即使刚重建，索引里每篇仍只有一块。 |
| 验证 | 比较 `len(chunk_documents(documents))` 与 `len(index.chunks)`：真实知识库是 186 对 25；`.cache/index.json` 里每篇文档也确实只有一条 chunk。修复后用 `make rebuild` 输出「35 篇文档，186 个片段」。 |
| 根因 | `starter/kbqa/index.py:161`：`list({chunk.doc_id: chunk for chunk in chunk_documents(documents)}.values())`。字典推导以 `doc_id` 为键，同一篇的后续块覆盖前面的块，最后只留下**最后一块**；过敏原表、退款时限这类正文中段因此丢失。 |
| 修复 | 本提交 `fix(index): keep every chunk instead of one per doc`，直接使用 `chunk_documents(documents)` 的完整结果。 |
| 回归测试 | `tests/test_regressions.py::test_index_keeps_every_chunk`。修复前红：`assert 1 > 1`（长文只切出 1 块），见 `reports/red-tests.log`。本提交后全量测试 `22 passed`。 |

## 5. 索引缓存键不感知知识库内容，仓库里还提交了陈旧索引

| 项 | 内容 |
|---|---|
| 现象 | 修好 #3、#4 后，`make rebuild` 仍可能读回旧索引；基线提交里的 `.cache/index.json` 只有 25 篇文档，缺 KB-011、KB-013、KB-025～KB-029、KB-061、KB-062 等 10 份，恰好就是 R01/R05/R08/R10/R11/R13/R15 要的金标文档。 |
| 假设 | 先以为这些文件没被加载（那是 #3/#4），但即使文件已进文档列表，索引内容仍不更新。接着怀疑 `make rebuild` 没有真正重建：看 `rebuild.py` 调 `load_index` 时没传 `rebuild=True`，而 `content_key` 只哈希三个版本号，不哈希知识库内容，所以旧缓存的 key 一直「有效」。 |
| 验证 | 直接调用 `content_key`：改掉知识库里一个 `.txt` 的内容，前后哈希完全相同（红测里的两个 `8651fac…`）。修复后再重建，缓存键变为新的 `32db02fa638d`，片段数 186；换一份知识库（第二轮）时键会再次变化。 |
| 根因 | 1) `starter/kbqa/index.py:23-27` 的 `content_key` 只拼 `INDEX_VERSION/CHUNKER_VERSION/TOKENIZER_VERSION`；2) `starter/kbqa/rebuild.py:22` 调 `load_index(..., rebuild=False)`；3) `starter/.cache/index.json` 被提交进仓库，是一份与当时知识库不一致的生成物。 |
| 修复 | 本提交 `fix(index): key the cache by KB content and force rebuild on rebuild`：缓存键加入相对路径与文件内容；`make rebuild` 显式 `rebuild=True`；把 `.cache/` 加入 `.gitignore` 并取消跟踪，不再提交生成索引。 |
| 回归测试 | `tests/test_regressions.py::test_index_cache_key_tracks_kb_content`。修复前红：改动知识库前后哈希相等（`assert '8651fac…' != '8651fac…'`），见 `reports/red-tests.log`。本提交后全量测试 `23 passed`。 |

## 6. `/api/health` 的 `kb_docs` 把目录说明文件也数进去了

| 项 | 内容 |
|---|---|
| 现象 | N01：`kb_docs` 返回 36，期望 35。知识库目录里实际有 36 个文件，其中 `README.md` 明确写着「不是知识库文档，不列入文档清单」。 |
| 假设 | 先怀疑有重复 doc_id 或多加载了一篇；对照索引 `docs_meta` 是 35 篇，说明加载没错，是 health 的计数方式不同。 |
| 验证 | `kb_docs` 的实现是 `kb_dir.rglob("*")` 数所有普通文件；契约 §1 要求「实际进入索引的文档数，不是目录里的文件数」。修复后返回 35，与 `len(index.docs_meta)` 一致。 |
| 根因 | `starter/kbqa/service.py:70`：`sum(1 for path in self.settings.kb_dir.rglob("*") if path.is_file())`。 |
| 修复 | 本提交 `fix(health): report indexed document count`，改为 `len(self.index.docs_meta)`。`valid_sales_rows` 的偏差来自 #1，本提交未改。 |
| 回归测试 | `tests/test_regressions.py::test_health_counts_indexed_docs_and_clean_rows`。修复前红：`assert 4 == 3`（把 README 也数成了文档），见 `reports/red-tests.log`。本提交后全量测试 `24 passed`。 |
