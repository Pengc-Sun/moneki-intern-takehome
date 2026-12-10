# 第二轮：三类情形的端到端复现与验证

单元测试见 `starter/tests/test_regressions_round2.py`（修复前 9 红 1 绿，原始输出在 `red-tests.log`）。
这里记录的是**走真实重建命令 + 真实 HTTP 接口**的那一遍，用来确认换数据/换知识库后依然成立。

## 怎么构造用例

不改 `data/`、`knowledge_base/`、`eval/`，另起一份临时目录：

```bash
R=/tmp/moneki-round2
cp data/pos.db                       "$R/data/pos.db"
cp -R knowledge_base                 "$R/knowledge_base"
```

1. **0 金额明细**：往 `sales` 表插 3 行，金额分别写成 `0.00`、`¥0.00`、`0`。
   其中 `2026-09-02` 这一天**只有**这类明细，用来验证按天指标。
2. **doc_id 冲突**：新增 `notices/KB-074_冷萃乌龙茶调价通知.md`，文件头写 `doc_id: KB-047`。
3. **制度换版**：新增 `policies/KB-090_退款政策_v3.md`（`effective_from: 2026-08-01`），
   并把 `KB-013` 的头改成 `status: 已废止` + `superseded_by: KB-090`。

重建与服务（走的就是 README 里那条命令）：

```bash
cd starter
make rebuild DATA_DIR=$R/data KB_DIR=$R/knowledge_base VAR_DIR=$R/var
DATA_DIR=$R/data KB_DIR=$R/knowledge_base VAR_DIR=$R/var \
  .venv/bin/python -m uvicorn kbqa.server:app --host 127.0.0.1 --port 8012
```

## 修复后的实测结果

重建台账（`7_zero_amount` 是本次新增的分类项）：

```
"removed": {..., "6_duplicate_row": 100, "7_zero_amount": 3}, "kept_rows": 18168
索引完成：37 篇文档，189 个片段
告警：KB-074_冷萃乌龙茶调价通知.md：文件头写的 doc_id 是 KB-047，按契约以文件名开头的 KB-074 为准
```

### 情形 1：0 金额明细

| 接口 | 结果 |
|---|---|
| `GET /api/health` | `valid_sales_rows = 18168`（3 行 0 金额已排除，`7_zero_amount = 3`） |
| `GET /api/metrics/summary?start=2026-06-10&end=2026-06-10` | `orders 101 / qty 138 / aov 32.74`，与插入 0 金额行之前一致 |
| `GET /api/metrics/daily?start=2026-09-02&end=2026-09-02` | `net_revenue 0.0 / orders 0 / aov null` |

修复前这三处分别是：行数 18171、当天订单数与销量被多算、`2026-09-02` 返回 `orders 1 / aov 0.0`。

### 情形 2：doc_id 取文件名编号

```
POST /api/retrieve {"query": "冷萃乌龙茶什么时候调价", "top_k": 5}
-> ['KB-074', 'KB-028', 'KB-040', 'KB-029', 'KB-022']
```

修复前首条是 `KB-047`。

### 情形 3：按当时生效的那一版检索

| 问句 | 返回的 doc_id | 期望 |
|---|---|---|
| 2026年5月的时候外卖订单的退款期限是多久 | `KB-012, KB-001, KB-061, KB-014, KB-010` | 含 KB-012 ✓ |
| 2026年6月的时候充500送多少 | `KB-050, KB-010, KB-051, KB-052, KB-003` | 含 KB-010 ✓ |
| 今年7月的时候外卖订单多久内可以退款 | `KB-013, KB-061, KB-001, KB-050, KB-011` | 含 KB-013 ✓（KB-090 未出现） |
| 外卖订单多久内可以申请退款（不带时间） | `KB-011, KB-090, KB-061, KB-001, KB-040` | 现行版 KB-090 ✓ |

最后一行是防回归守卫：不带时间的问句仍按今天（2026-09-01）判生效，
所以拿到的是 8 月才生效的 v3，而不是已废止的 KB-013。

## 公开题库回归

同一份 `eval/public_questions.jsonl`，在干净环境 `make rebuild` 后起服务：

```
总分 22.00 / 22.00（100.0%）-> reports/round2/after-fixes/report.md
```

`kb_docs 35 / kb_chunks 186 / valid_sales_rows 18168`。
公开数据里本身没有 0 金额行（`7_zero_amount: 0`），所以这次修复对公开题的数字没有影响，
它保的是换数据之后不再把 0 金额行算进去。
