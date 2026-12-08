from __future__ import annotations

import json
from zipfile import ZipFile
from io import BytesIO

from tender_killer.finance_service import add_finance_partner_operation
from tender_killer.finance_service import add_general_finance_operation
from tender_killer.finance_service import build_finance_export_response
from tender_killer.finance_service import build_finance_summary
from tender_killer.finance_service import build_finance_template_response
from tender_killer.finance_service import create_finance_deal_from_tender
from tender_killer.finance_service import get_finance_deal
from tender_killer.finance_service import get_finance_tax_settings
from tender_killer.finance_service import list_finance_partners
from tender_killer.finance_service import update_finance_tax_settings
from tender_killer.finance_service import update_finance_deal_status
from tender_killer.finance_service import update_finance_operation
from tender_killer.models import ProductProfile
from tender_killer.models import Tender
from tender_killer.storage import TenderStore
from tender_killer.tender_detail_service import get_tender_payload
from tender_killer.workflow_service import save_tender_workflow


def _store_with_priced_tender(tmp_path) -> TenderStore:
    store = TenderStore(tmp_path / "tenders.sqlite")
    store.initialize()
    store.upsert_tender(
        Tender(
            source="mosreg_market",
            external_id="finance-1",
            url="https://market.mosreg.ru/Trade/ViewTrade/finance-1",
            title="Поставка бумаги",
            customer="Школа N 1",
            price=100000.0,
            status="Прием предложений",
            raw_payload={"customers": [{"inn": "7700000000"}]},
        )
    )
    store.upsert_product_profiles(
        "mosreg_market",
        "finance-1",
        [
            ProductProfile(
                tender_source="mosreg_market",
                tender_external_id="finance-1",
                position_index=1,
                product_name="Бумага А4",
                quantity=10,
                unit="пачка",
                profile_status="priced",
                raw_payload={
                    "economics": {"unit_cost": 4000.0, "logistics_cost": 3000.0},
                    "economics_price_source": {
                        "source": "manual_feed",
                        "supplier_name": "Поставщик",
                        "source_url": "https://supplier.test/paper",
                    },
                },
            )
        ],
    )
    return store


def test_create_finance_deal_from_tender_creates_snapshot_positions_and_operations(tmp_path):
    store = _store_with_priced_tender(tmp_path)

    payload = create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")

    assert payload["created"] is True
    assert payload["deal"]["deal_code"] == "TK-2026-001"
    assert payload["deal"]["contract_price_plan"] == 100000.0
    assert payload["positions"][0]["product_name"] == "Бумага А4"
    assert payload["positions"][0]["total_cost_plan"] == 43000.0
    categories = {operation["category"] for operation in payload["operations"]}
    assert {"contract_payment", "goods"}.issubset(categories)
    income_operation = next(operation for operation in payload["operations"] if operation["category"] == "contract_payment")
    assert income_operation["operation_date_plan"] is None
    snapshot = json.loads(payload["deal"]["economics_snapshot_json"])
    assert snapshot["supplier_cost"] == 43000.0


def test_create_finance_deal_from_tender_is_idempotent(tmp_path):
    store = _store_with_priced_tender(tmp_path)

    first = create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")
    second = create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")

    assert first["deal"]["id"] == second["deal"]["id"]
    assert second["created"] is False


def test_finance_deal_is_created_on_financial_workflow_status_but_not_in_progress(tmp_path):
    store = _store_with_priced_tender(tmp_path)

    save_tender_workflow(store.database_path, "mosreg_market", "finance-1", {"workflow_status": "in_progress"})
    in_progress = get_tender_payload(store.database_path, "mosreg_market", "finance-1")
    assert in_progress["finance_deal"] is None

    save_tender_workflow(store.database_path, "mosreg_market", "finance-1", {"workflow_status": "paid"})
    paid = get_tender_payload(store.database_path, "mosreg_market", "finance-1")
    assert paid["finance_deal"]["finance_status"] == "paid"
    deal = get_finance_deal(store.database_path, int(paid["finance_deal"]["id"]))
    assert deal["calculated_summary"]["revenue_paid"] == 100000.0


def test_finance_summary_uses_paid_revenue_for_usn_and_confirmed_revenue_for_receivables(tmp_path):
    store = _store_with_priced_tender(tmp_path)
    payload = create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")
    deal_id = int(payload["deal"]["id"])
    goods_operation = next(operation for operation in payload["operations"] if operation["category"] == "goods")
    income_operation = next(operation for operation in payload["operations"] if operation["category"] == "contract_payment")

    update_finance_deal_status(
        store.database_path,
        deal_id,
        {
            "finance_status": "accepted",
            "contract_price_confirmed": 90000,
            "is_acceptance_signed": True,
        },
    )
    accepted = get_finance_deal(store.database_path, deal_id)
    assert accepted["calculated_summary"]["receivables"] == 90000.0
    assert accepted["calculated_summary"]["tax_reserve_expected"] == 5400.0
    assert accepted["calculated_summary"]["tax_due_by_cash_income"] == 0.0

    update_finance_operation(
        store.database_path,
        int(goods_operation["id"]),
        {"amount_fact": 80000, "payment_status": "paid"},
    )
    with_expense = get_finance_deal(store.database_path, deal_id)
    assert with_expense["calculated_summary"]["net_profit_expected"] == 4600.0
    assert with_expense["calculated_summary"]["tax_due_by_cash_income"] == 0.0

    update_finance_operation(
        store.database_path,
        int(income_operation["id"]),
        {"amount_fact": 90000, "payment_status": "paid", "operation_date_fact": "2026-07-24"},
    )
    paid = get_finance_deal(store.database_path, deal_id)
    assert paid["calculated_summary"]["revenue_paid"] == 90000.0
    assert paid["calculated_summary"]["receivables"] == 0.0
    assert paid["calculated_summary"]["tax_due_by_cash_income"] == 5400.0


def test_finance_summary_aggregates_deals_and_keeps_expenses_out_of_usn_base(tmp_path):
    store = _store_with_priced_tender(tmp_path)
    payload = create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")
    income_operation = next(operation for operation in payload["operations"] if operation["category"] == "contract_payment")
    goods_operation = next(operation for operation in payload["operations"] if operation["category"] == "goods")

    update_finance_operation(store.database_path, int(goods_operation["id"]), {"amount_fact": 99000})
    update_finance_operation(store.database_path, int(income_operation["id"]), {"amount_fact": 100000})
    summary = build_finance_summary(store.database_path)

    assert summary["revenue_paid"] == 100000.0
    assert summary["expenses_fact"] == 99000.0
    assert summary["tax_due_by_cash_income"] == 6000.0
    assert summary["loss_deals_count"] == 1


def test_general_finance_operation_reduces_business_profit_but_not_deal_profit(tmp_path):
    store = _store_with_priced_tender(tmp_path)
    payload = create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")
    deal_id = int(payload["deal"]["id"])
    deal_before = get_finance_deal(store.database_path, deal_id)["calculated_summary"]

    added = add_general_finance_operation(
        store.database_path,
        {
            "operation_type": "expense",
            "category": "accounting",
            "amount_plan": 1200,
            "amount_fact": 1000,
            "counterparty": "Бухгалтерия",
        },
    )
    deal_after = get_finance_deal(store.database_path, deal_id)["calculated_summary"]
    summary = build_finance_summary(store.database_path)

    assert added["operation"]["deal_id"] is None
    assert summary["overhead_expenses_fact"] == 1000.0
    assert summary["net_profit_expected"] == deal_before["net_profit_expected"] - 1000.0
    assert deal_after["net_profit_expected"] == deal_before["net_profit_expected"]


def test_partner_operations_do_not_become_revenue_or_deal_expense(tmp_path):
    store = _store_with_priced_tender(tmp_path)
    create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")
    partners = list_finance_partners(store.database_path)
    partner_id = int(partners["partners"][0]["id"])

    updated = add_finance_partner_operation(
        store.database_path,
        partner_id,
        {"operation_type": "additional_investment", "amount": 50000, "comment": "Стартовый капитал"},
    )
    summary = build_finance_summary(store.database_path)

    assert updated["totals"]["balance"] == 50000.0
    assert summary["partner_totals"]["balance"] == 50000.0
    assert summary["revenue_paid"] == 0.0
    assert summary["expenses_fact"] == 0.0


def test_tax_settings_can_be_updated_for_selected_year(tmp_path):
    store = _store_with_priced_tender(tmp_path)

    updated = update_finance_tax_settings(
        store.database_path,
        2026,
        {
            "usn_rate_percent": 7,
            "fixed_contribution_amount": 12345,
            "additional_contribution_threshold": 400000,
        },
    )
    loaded = get_finance_tax_settings(store.database_path, 2026)

    assert updated["settings"]["usn_rate_percent"] == 7.0
    assert loaded["settings"]["fixed_contribution_amount"] == 12345.0
    assert loaded["settings"]["additional_contribution_threshold"] == 400000.0


def test_finance_excel_template_and_export_are_valid_xlsx_files(tmp_path):
    store = _store_with_priced_tender(tmp_path)
    create_finance_deal_from_tender(store.database_path, "mosreg_market", "finance-1")

    template = build_finance_template_response(store.database_path)
    export = build_finance_export_response(store.database_path)

    for payload in (template, export):
        assert payload["content_type"].endswith("spreadsheetml.sheet")
        with ZipFile(BytesIO(payload["body"])) as archive:
            names = set(archive.namelist())
        assert "xl/workbook.xml" in names
        assert "xl/worksheets/sheet1.xml" in names
