"""第二轮回归测试：每条对应 DEBUG_LOG.md 第二轮里的一个根因。

用例全部自构造（临时 POS 库 + 临时知识库），不依赖 data/ 与 knowledge_base/ 里的具体内容，
也不修改这两个目录。口径依据：KB-001 §4、契约开头与 §1、知识库 README 第二节第 4 条。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from kbqa.cleaning import build_clean_db
from kbqa.index import build_index
from kbqa.loader import load_knowledge_base
from kbqa.retriever import Retriever
from kbqa.tools import DataTools

#: conftest 的 `client` 夹具会把 `Retriever.search` 整个换成固定返回。
#: 这里在模块导入期（任何夹具运行之前）先存下真方法，测试里再装回去。
_REAL_SEARCH = Retriever.search


@pytest.fixture()
def real_search():
    """保证本文件的测试跑的是真检索，而不是 conftest 里的桩。"""
    Retriever.search = _REAL_SEARCH
    yield
    Retriever.search = _REAL_SEARCH


# ---------------------------------------------------------------------------
# 问题 1：amount 为 0 的明细既不是销售行也不是退款行（KB-001 §4）
# ---------------------------------------------------------------------------


def _make_zero_amount_db(path: Path) -> None:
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
            # 06-01：正常销售行 + 同一订单里两笔 0 金额明细（三种写法各一种）
            ("A1", "2026-06-01", "S01", "P01", "2", "¥20.00", "现金"),
            ("A2", "2026-06-01", "S01", "P01", "1", "0.00", "现金"),
            ("A2", "2026-06-01", "S01", "P02", "1", "¥0.00", "现金"),
            # 06-02：全天只有 0 金额明细
            ("A3", "2026-06-02", "S01", "P01", "1", "0", "现金"),
            # 06-03：正常销售行 + 退款行
            ("A4", "2026-06-03", "S01", "P01", "1", "10.00", "现金"),
            ("A5", "2026-06-03", "S01", "P01", "1", "-10.00", "现金"),
        ]
        conn.executemany("INSERT INTO sales VALUES (?,?,?,?,?,?,?)", rows)
        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def zero_tools(tmp_path):
    source = tmp_path / "pos.db"
    _make_zero_amount_db(source)
    clean = tmp_path / "clean.db"
    build_clean_db(source, clean)
    return DataTools(clean)


def test_zero_amount_rows_are_neither_sales_nor_refund(zero_tools):
    """KB-001 §4：销售行是 amount > 0，退款行是 amount < 0，0 两边都不是。

    契约 §1 的 valid_sales_rows 是「销售行 + 退款行」，所以 0 金额行不能算进去。
    """
    assert zero_tools.valid_sales_rows() == 3


def test_zero_amount_rows_excluded_from_summary(zero_tools):
    """0 金额行不能进订单数与销量；它们对净营业额本来就没有贡献。"""
    data = zero_tools.query_metrics("2026-06-01", "2026-06-03")

    assert data["orders"] == 2          # A1、A4；A2/A3 是 0 金额，不算订单
    assert data["qty"] == 2              # 销售 2+1 减退款 1
    assert data["net_revenue"] == 20.0
    assert data["refund_amount"] == 10.0
    assert data["aov"] == 10.0


def test_zero_amount_only_day_has_no_orders(zero_tools):
    """只有 0 金额明细的那天：不算有订单，客单价是空而不是 0。"""
    days = {item["date"]: item for item in zero_tools.daily_metrics("2026-06-01", "2026-06-03")["days"]}

    assert days["2026-06-02"]["orders"] == 0
    assert days["2026-06-02"]["net_revenue"] == 0.0
    assert days["2026-06-02"]["aov"] is None


# ---------------------------------------------------------------------------
# 问题 2：doc_id 取文件名开头的编号（契约开头）
# ---------------------------------------------------------------------------


def test_doc_id_comes_from_filename_not_front_matter(tmp_path):
    """文件头里的 doc_id 写错了也以文件名为准。"""
    (tmp_path / "KB-074_调价通知.md").write_text(
        "---\ndoc_id: KB-047\ntitle: 调价通知\ntype: 通知\nstatus: 现行\n"
        "effective_from: 2026-08-01\n---\n\n# 调价通知\n\n冷萃乌龙茶自 2026 年 8 月 1 日起调价。\n",
        encoding="utf-8",
    )

    documents, _ = load_knowledge_base(tmp_path)

    assert [document.doc_id for document in documents] == ["KB-074"]


def test_doc_id_from_filename_reaches_the_index(tmp_path):
    """检索结果里的 doc_id 与 chunk_id 前缀都必须是文件名编号。"""
    (tmp_path / "KB-074_调价通知.md").write_text(
        "---\ndoc_id: KB-047\ntitle: 调价通知\ntype: 通知\n---\n\n# 调价通知\n\n冷萃乌龙茶调价。\n",
        encoding="utf-8",
    )
    index = build_index(tmp_path)

    assert set(index.docs_meta) == {"KB-074"}
    assert {chunk.doc_id for chunk in index.chunks} == {"KB-074"}
    assert all(chunk.chunk_id.startswith("KB-074#") for chunk in index.chunks)


def test_file_without_kb_prefix_is_not_a_document(tmp_path):
    """没有 KB 编号的文件不是文档，哪怕文件头里写了 doc_id。"""
    (tmp_path / "KB-001_手册.md").write_text(
        "---\ndoc_id: KB-001\ntitle: 手册\n---\n\n# 手册\n\n正文。\n", encoding="utf-8"
    )
    (tmp_path / "目录说明.md").write_text(
        "---\ndoc_id: KB-999\ntitle: 目录说明\n---\n\n本文件只是目录说明。\n", encoding="utf-8"
    )

    documents, warnings = load_knowledge_base(tmp_path)

    assert [document.doc_id for document in documents] == ["KB-001"]
    assert any("目录说明.md" in warning for warning in warnings)


# ---------------------------------------------------------------------------
# 问题 3：问过去某个时间的规定，要返回当时生效的那一版
# ---------------------------------------------------------------------------


def _policy(doc_id: str, title: str, effective_from: str, body: str, superseded_by: str = "") -> str:
    header = [
        "---",
        "doc_id: %s" % doc_id,
        "title: %s" % title,
        "type: 政策",
        "status: %s" % ("已废止" if superseded_by else "现行"),
        "effective_from: %s" % effective_from,
    ]
    if superseded_by:
        header.append("superseded_by: %s" % superseded_by)
    header.append("---")
    return "\n".join(header) + "\n\n# %s\n\n%s\n" % (title, body)


def _write_versioned_kb(root: Path, with_third_refund_version: bool = False) -> None:
    """两族有版本的制度 + 几篇干扰文档，保证 top-5 需要真排序。"""
    root.mkdir(parents=True, exist_ok=True)
    (root / "KB-012_退款政策_v1.md").write_text(
        _policy(
            "KB-012", "退款政策 v1", "2025-10-01",
            "## 一、受理条件\n\n顾客在购买后 7 天内凭小票可以申请退款，堂食、自提、外卖订单都适用。",
            superseded_by="KB-013",
        ),
        encoding="utf-8",
    )
    (root / "KB-013_退款政策_v2.md").write_text(
        _policy(
            "KB-013", "退款政策 v2", "2026-06-15",
            "## 一、受理窗口\n\n外卖订单在送达后 24 小时内提出，超过 24 小时不再受理。",
            superseded_by="KB-014" if with_third_refund_version else "",
        ),
        encoding="utf-8",
    )
    (root / "KB-010_会员储值政策_v1.md").write_text(
        _policy(
            "KB-010", "会员储值政策 v1", "2026-01-01",
            "## 二、储值与赠送\n\n单笔充值满 500 元，赠送 50 元。",
            superseded_by="KB-011",
        ),
        encoding="utf-8",
    )
    (root / "KB-011_会员储值政策_v2.md").write_text(
        _policy(
            "KB-011", "会员储值政策 v2", "2026-07-01",
            "## 二、储值与赠送\n\n单笔充值满 500 元，赠送 60 元。",
        ),
        encoding="utf-8",
    )
    if with_third_refund_version:
        (root / "KB-014_退款政策_v3.md").write_text(
            _policy(
                "KB-014", "退款政策 v3", "2026-08-01",
                "## 一、受理窗口\n\n外卖订单在送达后 12 小时内提出，超过 12 小时不再受理。",
            ),
            encoding="utf-8",
        )
    # 干扰文档：都含「外卖」「订单」「退款」「充值」这类词，防止靠词频蒙对。
    (root / "KB-020_停业通知.md").write_text(
        "---\ndoc_id: KB-020\ntitle: S03 临时停业通知\ntype: 通知\nstatus: 现行\n"
        "effective_from: 2026-06-05\n---\n\n# S03 临时停业通知\n\n"
        "因设备检修，S03 于 2026 年 6 月 8 日至 6 月 10 日停业三天，已下单的外卖订单全额退款。\n",
        encoding="utf-8",
    )
    (root / "KB-030_门店档案.md").write_text(
        "---\ndoc_id: KB-030\ntitle: 门店档案 S01\ntype: 档案\nstatus: 现行\n---\n\n"
        "# 门店档案 S01\n\n本店支持外卖订单与会员储值充值，退款按总部制度执行。\n",
        encoding="utf-8",
    )
    (root / "KB-040_过敏原对照表.md").write_text(
        "---\ndoc_id: KB-040\ntitle: 过敏原对照表\ntype: 参考\nstatus: 现行\n---\n\n"
        "# 过敏原对照表\n\n三文鱼含鱼类过敏原，外卖订单下单时需备注。\n",
        encoding="utf-8",
    )
    (root / "KB-050_店长周报.md").write_text(
        "---\ndoc_id: KB-050\ntitle: 店长周报\ntype: 周报\nstatus: 现行\n---\n\n"
        "# 店长周报\n\n本周外卖订单退款 3 单，充值 500 元的会员新增 5 位。\n",
        encoding="utf-8",
    )


@pytest.fixture()
def versioned_service(tmp_path, monkeypatch, real_search):
    """把服务指向临时知识库，这样 /api/retrieve 走的是真链路。"""
    from kbqa import config
    from kbqa.service import Service

    data_dir = tmp_path / "data"
    kb_dir = tmp_path / "kb"
    data_dir.mkdir()
    _make_zero_amount_db(data_dir / "pos.db")
    _write_versioned_kb(kb_dir)

    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("KB_DIR", str(kb_dir))
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)
    return Service()


def _doc_ids(service, query: str) -> list[str]:
    return [item["doc_id"] for item in service.retrieve(query, 5)["results"]]


def test_retrieve_returns_version_effective_that_month(versioned_service):
    """2026 年 5 月生效的是退款政策 v1（KB-012），不是现行版。"""
    ids = _doc_ids(versioned_service, "2026年5月的时候外卖订单的退款期限是多久")

    assert "KB-012" in ids
    assert "KB-013" not in ids


def test_retrieve_returns_version_effective_that_month_for_topup(versioned_service):
    """2026 年 6 月生效的是储值政策 v1（KB-010），v2 要 7 月才生效。"""
    ids = _doc_ids(versioned_service, "2026年6月的时候充500送多少")

    assert "KB-010" in ids
    assert "KB-011" not in ids


def test_retrieve_returns_superseded_version_when_asked_about_its_period(tmp_path, monkeypatch, real_search):
    """退款政策出了 v3、KB-013 改为已废止之后，问今年 7 月仍要拿到 KB-013。"""
    from kbqa import config
    from kbqa.service import Service

    data_dir = tmp_path / "data"
    kb_dir = tmp_path / "kb"
    data_dir.mkdir()
    _make_zero_amount_db(data_dir / "pos.db")
    _write_versioned_kb(kb_dir, with_third_refund_version=True)

    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("KB_DIR", str(kb_dir))
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)
    service = Service()

    ids = _doc_ids(service, "今年7月的时候外卖订单多久内可以退款")

    assert "KB-013" in ids
    assert "KB-014" not in ids


def test_retrieve_without_time_still_returns_current_version(versioned_service):
    """不带时间的问句不能被这次改动带偏：仍然按今天（2026-09-01）判生效。"""
    ids = _doc_ids(versioned_service, "外卖订单多久内可以申请退款")

    assert "KB-013" in ids
    assert "KB-012" not in ids
