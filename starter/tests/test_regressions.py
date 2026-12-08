"""第一轮回归测试：每条都对应 DEBUG_LOG.md 里的一个根因。

这些测试都从 KB-001 的口径出发，用临时构造的数据，不依赖 data/ 里的具体数字。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from kbqa.cleaning import build_clean_db
from kbqa.index import build_index, content_key
from kbqa.loader import load_knowledge_base
from kbqa.tools import DataTools


def _make_pos_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE stores (store_id TEXT, store_name TEXT, category TEXT, district TEXT);
            CREATE TABLE products (product_id TEXT, product_name TEXT,
                                   product_category TEXT, unit_price REAL);
            CREATE TABLE sales (order_id TEXT, date TEXT, store_id TEXT,
                                product_id TEXT, qty TEXT, amount TEXT, payment TEXT);
            INSERT INTO stores VALUES ('S01', '测试店', '中餐', '测试区');
            INSERT INTO products VALUES ('P01', '商品一', '主食', 10.0);
            INSERT INTO products VALUES ('P02', '商品二', '小食', 10.0);
            """
        )
        rows = [
            # 可恢复写法：大小写与空格不同，规范化后仍是 S01 / P01
            ("A1", "2026-06-01", " s01 ", " p01 ", "2", "¥20.00", "现金"),
            # 与上一行七个字段完全一致 —— 真正的重复行，应剔除
            ("A1", "2026-06-01", "S01", "P01", "2", "¥20.00", "现金"),
            # 同一订单的第二个商品 —— 合法多行订单，必须保留
            ("A1", "2026-06-01", "S01", "P02", "1", "10.00", "现金"),
            # 退款行：金额为负、qty 为正
            ("A2", "2026-06-02", "S01", "P01", "1", "-10.00", "现金"),
            ("A3", "2026-06-02", "S01", "P01", "1", "10.00", "现金"),
            # 旧 POS 格式：日在前
            ("A4", "25-07-2026", "S01", "P01", "1", "10.00", "现金"),
        ]
        conn.executemany("INSERT INTO sales VALUES (?,?,?,?,?,?,?)", rows)
        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def tools(tmp_path):
    source = tmp_path / "pos.db"
    _make_pos_db(source)
    clean = tmp_path / "clean.db"
    build_clean_db(source, clean)
    return DataTools(clean)


def test_duplicates_and_multi_row_orders(tmp_path):
    """KB-001 §3.6：七字段完全相同的才是重复行，同一订单的不同商品行要留下。"""
    source = tmp_path / "pos.db"
    _make_pos_db(source)
    report = build_clean_db(source, tmp_path / "clean.db")

    assert report.removed["6_duplicate_row"] == 1
    assert report.kept_rows == 5
    assert report.kept_sales_rows == 4
    assert report.kept_refund_rows == 1


def test_summary_counters_follow_kb001(tools):
    """净营业额含退款、订单数按 order_id 去重、销量是净销量、客单价除以订单数。"""
    data = tools.query_metrics("2026-06-01", "2026-06-30")

    assert data["net_revenue"] == 30.0
    assert data["refund_amount"] == 10.0
    assert data["orders"] == 2
    assert data["qty"] == 3
    assert data["aov"] == 15.0


def test_daily_metrics_refund_on_its_own_date(tools):
    """退款按退款行自己的日期归属；没有营业额的日期也要出现。"""
    days = {item["date"]: item for item in tools.daily_metrics("2026-06-01", "2026-06-03")["days"]}

    assert days["2026-06-01"]["net_revenue"] == 30.0
    assert days["2026-06-01"]["orders"] == 1
    assert days["2026-06-02"]["net_revenue"] == 0.0
    assert days["2026-06-02"]["orders"] == 1
    assert days["2026-06-03"]["orders"] == 0
    assert days["2026-06-03"]["aov"] is None


def _write_kb(root: Path) -> None:
    (root / "KB-001_手册.md").write_text(
        "---\ndoc_id: KB-001\ntitle: 手册\ntype: 手册\n---\n\n# 手册\n\n正文甲。\n",
        encoding="utf-8",
    )
    (root / "KB-002_旧通知.txt").write_text("标题：旧通知\n自 2026-06-01 起执行。\n", encoding="utf-8")
    (root / "KB-003_FAQ.html").write_text(
        "<html><head><title>FAQ - 公司站点</title><style>.x{color:red}</style></head>"
        "<body><h1>常见问题</h1><p>发票请找前台。</p><script>alert('x')</script></body></html>",
        encoding="utf-8",
    )
    (root / "README.md").write_text("目录说明，不是知识库文档。\n", encoding="utf-8")


def test_loader_indexes_txt_and_html(tmp_path):
    """KB-061(.html)、KB-022/KB-062(.txt) 也是文档，不能只收 .md。"""
    _write_kb(tmp_path)
    documents, warnings = load_knowledge_base(tmp_path)

    ids = {document.doc_id for document in documents}
    assert ids == {"KB-001", "KB-002", "KB-003"}
    by_id = {document.doc_id: document for document in documents}
    assert "发票请找前台" in by_id["KB-003"].text
    assert "alert" not in by_id["KB-003"].text
    assert any("README.md" in warning for warning in warnings)


def test_index_keeps_every_chunk(tmp_path):
    """一篇文档要切成多块存进索引，不能按 doc_id 只留一块。"""
    paragraphs = "\n\n".join("第%d段：%s" % (i, "内容" * 60) for i in range(1, 12))
    (tmp_path / "KB-001_长文.md").write_text(
        "---\ndoc_id: KB-001\ntitle: 长文\n---\n\n# 长文\n\n" + paragraphs + "\n",
        encoding="utf-8",
    )
    index = build_index(tmp_path)

    assert len(index.chunks) > 1
    assert len({chunk.chunk_id for chunk in index.chunks}) == len(index.chunks)


def test_index_cache_key_tracks_kb_content(tmp_path):
    """换知识库内容后缓存键必须变化，否则 make rebuild 会继续读旧索引。"""
    _write_kb(tmp_path)
    before = content_key(tmp_path)

    (tmp_path / "KB-002_旧通知.txt").write_text("标题：新通知\n内容改了。\n", encoding="utf-8")
    after = content_key(tmp_path)

    assert before != after


def test_health_counts_indexed_docs_and_clean_rows(tmp_path, monkeypatch):
    """kb_docs 数真正进索引的文档（README.md 不算），valid_sales_rows 数清洗后的行。"""
    from kbqa import config
    from kbqa.service import Service

    data_dir = tmp_path / "data"
    kb_dir = tmp_path / "kb"
    data_dir.mkdir()
    kb_dir.mkdir()
    _make_pos_db(data_dir / "pos.db")
    _write_kb(kb_dir)

    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("KB_DIR", str(kb_dir))
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)

    service = Service()
    body = service.health()

    assert body["kb_docs"] == 3
    assert body["valid_sales_rows"] == 5
    assert body["kb_chunks"] == 3


def test_tokenize_chinese_into_searchable_terms():
    """中文没有空格，整句当一个 token 等于没有检索，必须切成可命中的词。"""
    from kbqa.tokenizer import tokenize

    terms = tokenize("外卖订单多久内可以申请退款")

    assert "退款" in terms
    assert len(terms) > 1


def test_retrieval_finds_chinese_policy_doc(tmp_path):
    """不靠商品/门店别名、只靠中文正文也能把正确文档打到最高分。"""
    from kbqa.tokenizer import tokenize

    (tmp_path / "KB-001_退款.md").write_text(
        "---\ndoc_id: KB-001\ntitle: 退款政策\n---\n\n"
        "# 退款政策\n\n外卖订单在订单送达后 24 小时内可以申请退款。\n",
        encoding="utf-8",
    )
    (tmp_path / "KB-002_折扣.md").write_text(
        "---\ndoc_id: KB-002\ntitle: 员工折扣\n---\n\n"
        "# 员工折扣\n\n员工本人用餐可以享受八折优惠。\n",
        encoding="utf-8",
    )
    index = build_index(tmp_path)
    query = "外卖订单多久内可以申请退款"
    scores = index.score_terms({term: 1.0 for term in tokenize(query)})

    best = max(scores, key=scores.get)
    assert index.chunks[best].doc_id == "KB-001"
