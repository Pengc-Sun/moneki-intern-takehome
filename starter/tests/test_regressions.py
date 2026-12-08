"""第一轮回归测试：每条都对应 DEBUG_LOG.md 里的一个根因。

这些测试都从 KB-001 的口径出发，用临时构造的数据，不依赖 data/ 里的具体数字。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from kbqa.cleaning import build_clean_db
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
