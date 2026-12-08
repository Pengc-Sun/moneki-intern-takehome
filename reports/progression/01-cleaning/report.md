# 评测报告

- 服务地址：`http://127.0.0.1:8031`
- 题库：`/tmp/moneki-progress-01-cleaning/eval/public_questions.jsonl`
- 生成时间：2026-12-08 21:00:39
- 知识库：载入 35 份文档（用于 quote 逐字校验）

## 总分

**9.00 / 22.00（40.9%）**，9 题全绿 / 共 22 题。

每题耗时：中位数 0.00 秒，最大 0.00 秒，合计 0.0 秒。

## 分类别

| 类别 | 得分 | 满分 | 比例 | 全绿题数 |
|---|---|---|---|---|
| 指标接口（`metrics`） | 4.00 | 6.00 | 66.7% | 4 / 6 |
| 检索质量（`retrieval`） | 5.00 | 15.00 | 33.3% | 5 / 15 |
| 健康检查（`health`） | 0.00 | 1.00 | 0.0% | 0 / 1 |

## `/api/health` 快照

```json
{
  "status": "ok",
  "llm_mode": "mock",
  "kb_docs": 36,
  "kb_chunks": 32,
  "valid_sales_rows": 18168,
  "today": "2026-09-01",
  "data_period": {
    "start": "2026-05-01",
    "end": "2026-08-31"
  },
  "cleaning_report": {
    "raw_rows": 18506,
    "removed": {
      "1_unparseable_date": 8,
      "2_empty_amount": 150,
      "3_qty_le_zero": 30,
      "4_store_not_in_stores": 10,
      "5_product_not_in_products": 40,
      "6_duplicate_row": 100,
      "note_unparseable_amount": 0
    },
    "kept_rows": 18168,
    "kept_sales_rows": 18086,
    "kept_refund_rows": 82
  },
  "index_key": "8651fac326e2",
  "kb_warnings": [
    "跳过没有 KB 编号的文件：README.md"
  ]
}
```

## 没通过的题（13 道）

### M01（metrics，0.00 / 1.00 分）

- 第 1 轮（未通过）：GET /api/metrics/summary
  - 回答：{"start": "2026-06-01", "end": "2026-06-30", "store_id": null, "product_id": null, "net_revenue": 158428.0, "refund_amount": 0.0, "orders": 4343, "aov": 36.48, "qty": 6601}
  - ❌ `expect.aov`：aov 差了 -0.32（容差 0.01）
    - 期望：36.8
    - 实际：36.48
  - ❌ `expect.net_revenue`：net_revenue 差了 711.00（容差 0.01）
    - 期望：157717.0
    - 实际：158428.0
  - ❌ `expect.orders`：orders 差了 57.00（容差 0.0）
    - 期望：4286
    - 实际：4343
  - ❌ `expect.qty`：qty 差了 29.00（容差 0.0）
    - 期望：6572
    - 实际：6601
  - ❌ `expect.refund_amount`：refund_amount 差了 -711.00（容差 0.01）
    - 期望：711.0
    - 实际：0.0

### M02（metrics，0.00 / 1.00 分）

- 第 1 轮（未通过）：GET /api/metrics/summary
  - 回答：{"start": "2026-07-01", "end": "2026-07-31", "store_id": "S02", "product_id": null, "net_revenue": 41312.0, "refund_amount": 0.0, "orders": 895, "aov": 46.16, "qty": 1338}
  - ❌ `expect.aov`：aov 差了 -0.38（容差 0.01）
    - 期望：46.54
    - 实际：46.16
  - ❌ `expect.net_revenue`：net_revenue 差了 214.00（容差 0.01）
    - 期望：41098.0
    - 实际：41312.0
  - ❌ `expect.orders`：orders 差了 12.00（容差 0.0）
    - 期望：883
    - 实际：895
  - ❌ `expect.qty`：qty 差了 5.00（容差 0.0）
    - 期望：1333
    - 实际：1338
  - ❌ `expect.refund_amount`：refund_amount 差了 -214.00（容差 0.01）
    - 期望：214.0
    - 实际：0.0

### R01（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：外卖订单多久内可以申请退款
  - 回答：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]
  - ❌ `gold_all`：top-5 里缺少 KB-013
    - 期望：["KB-013"]
    - 实际：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]

### R02（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：牛肉poke 含哪些过敏原
  - 回答：["KB-031", "KB-050", "KB-001", "KB-003", "KB-020"]
  - ❌ `gold_all`：top-5 里缺少 KB-040
    - 期望：["KB-040"]
    - 实际：["KB-031", "KB-050", "KB-001", "KB-003", "KB-020"]

### R03（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：Super Souper 周五晚上营业到几点
  - 回答：["KB-030", "KB-053", "KB-034", "KB-027", "KB-052"]
  - ❌ `gold_all`：top-5 里缺少 KB-062
    - 期望：["KB-062"]
    - 实际：["KB-030", "KB-053", "KB-034", "KB-027", "KB-052"]

### R04（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：三文鱼那次断供供应商赔了多少钱
  - 回答：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]
  - ❌ `gold_all`：top-5 里缺少 KB-022
    - 期望：["KB-022"]
    - 实际：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]

### R05（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：发票怎么开
  - 回答：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]
  - ❌ `gold_all`：top-5 里缺少 KB-061
    - 期望：["KB-061"]
    - 实际：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]

### R08（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：现在单笔充值 500 送多少
  - 回答：["KB-027", "KB-001", "KB-003", "KB-020", "KB-021"]
  - ❌ `gold_all`：top-5 里缺少 KB-011
    - 期望：["KB-011"]
    - 实际：["KB-027", "KB-001", "KB-003", "KB-020", "KB-021"]

### R10（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：S04 为什么不卖吞拿鱼三明治了
  - 回答：["KB-033", "KB-060", "KB-001", "KB-003", "KB-020"]
  - ❌ `gold_all`：top-5 里缺少 KB-029
    - 期望：["KB-029"]
    - 实际：["KB-033", "KB-060", "KB-001", "KB-003", "KB-020"]

### R11（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：冷萃乌龙茶首月的目标销量是多少
  - 回答：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]
  - ❌ `gold_all`：top-5 里缺少 KB-028
    - 期望：["KB-028"]
    - 实际：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]

### R13（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：台风那天几点提前闭店
  - 回答：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]
  - ❌ `gold_any`：top-5 里一个金标文档都没有
    - 期望：["KB-026", "KB-053"]
    - 实际：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]

### R15（retrieval，0.00 / 1.00 分）

- 第 1 轮（未通过）：员工折扣几折，能不能和活动叠加
  - 回答：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]
  - ❌ `gold_all`：top-5 里缺少 KB-014
    - 期望：["KB-014"]
    - 实际：["KB-001", "KB-003", "KB-020", "KB-021", "KB-023"]

### N01（health，0.00 / 1.00 分）

- 第 1 轮（未通过）：GET /api/health
  - 回答：{"status": "ok", "llm_mode": "mock", "kb_docs": 36, "kb_chunks": 32, "valid_sales_rows": 18168, "today": "2026-09-01", "data_period": {"start": "2026-05-01", "end": "2026-08-31"}, "cleaning_report": {"raw_rows": 18506, "removed": {"1_unparseable_date": 8, "2_empty_amount": 150, "3_qty_le_zero": 30, …
  - ❌ `expect.kb_docs`：kb_docs 差了 1.00（容差 0.0）
    - 期望：35
    - 实际：36

## 全部题目

| 题号 | 类别 | 得分 | 满分 | 耗时（秒） |
|---|---|---|---|---|
| M01 | metrics | 0.00 | 1.00 | 0.00 |
| M02 | metrics | 0.00 | 1.00 | 0.00 |
| M03 | metrics | 1.00 | 1.00 | 0.00 |
| M04 | metrics | 1.00 | 1.00 | 0.00 |
| M05 | metrics | 1.00 | 1.00 | 0.00 |
| M06 | metrics | 1.00 | 1.00 | 0.00 |
| R01 | retrieval | 0.00 | 1.00 | 0.00 |
| R02 | retrieval | 0.00 | 1.00 | 0.00 |
| R03 | retrieval | 0.00 | 1.00 | 0.00 |
| R04 | retrieval | 0.00 | 1.00 | 0.00 |
| R05 | retrieval | 0.00 | 1.00 | 0.00 |
| R06 | retrieval | 1.00 | 1.00 | 0.00 |
| R07 | retrieval | 1.00 | 1.00 | 0.00 |
| R08 | retrieval | 0.00 | 1.00 | 0.00 |
| R09 | retrieval | 1.00 | 1.00 | 0.00 |
| R10 | retrieval | 0.00 | 1.00 | 0.00 |
| R11 | retrieval | 0.00 | 1.00 | 0.00 |
| R12 | retrieval | 1.00 | 1.00 | 0.00 |
| R13 | retrieval | 0.00 | 1.00 | 0.00 |
| R14 | retrieval | 1.00 | 1.00 | 0.00 |
| R15 | retrieval | 0.00 | 1.00 | 0.00 |
| N01 | health | 0.00 | 1.00 | 0.00 |
