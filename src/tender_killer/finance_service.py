from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile
from io import BytesIO

from tender_killer.database import connect_database
from tender_killer.schema import ensure_finance_tables
from tender_killer.storage import TenderStore
from tender_killer.tender_detail_service import get_tender_payload


FINANCE_STATUSES = {
    "created",
    "contract_signed",
    "purchased",
    "supplied",
    "accepted",
    "waiting_payment",
    "paid",
    "closed",
    "loss",
    "cancelled",
}
OPERATION_TYPES = {"income", "expense", "tax", "contribution", "fee", "adjustment"}
OPERATION_CATEGORIES = {
    "contract_payment",
    "goods",
    "logistics",
    "unloading",
    "lifting",
    "packaging",
    "certification",
    "documents",
    "bank_fee",
    "platform_fee",
    "contract_security",
    "independent_guarantee",
    "guarantee",
    "accounting",
    "software",
    "replacement",
    "penalty",
    "risk_reserve",
    "tax_usn",
    "insurance_contribution",
    "tender_killer_development",
    "bank_service",
    "electronic_signature",
    "server",
    "domain",
    "communications",
    "legal",
    "advertising",
    "office",
    "other_overhead",
    "other",
}
MANAGEMENT_EXPENSE_TYPES = {"expense", "fee", "adjustment"}
PARTNER_OPERATION_TYPES = {
    "start_contribution",
    "additional_investment",
    "partner_loan",
    "loan_repayment",
    "personal_expense",
    "reimbursement",
    "profit_distribution",
    "withdrawal",
}


def create_finance_deal_from_tender(
    database_path: str | Path,
    source: str,
    external_id: str,
    *,
    trigger: str = "manual",
) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    tender = get_tender_payload(database_path, source, external_id)
    snapshot = _snapshot_from_tender(tender, trigger=trigger)
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        existing = _finance_deal_row_by_tender(connection, source, external_id)
        if existing is not None:
            payload = _get_finance_deal_from_connection(connection, int(existing["id"]))
            payload["created"] = False
            payload["message"] = "Финансовая сделка уже создана."
            return payload
        snapshot["deal"]["deal_code"] = _next_finance_deal_code(connection, snapshot["deal"].get("tax_period_year"))
        cursor = connection.execute(
            """
            INSERT INTO finance_deals (
                deal_code, source, external_id, title, customer_name, customer_inn, source_family,
                procedure_type, workflow_status, finance_status, contract_price_plan,
                contract_price_confirmed, contract_price_paid, revenue_recognized_at,
                supply_date, acceptance_date, payment_received_at, is_goods_supplied, is_acceptance_signed,
                is_payment_received, tax_system, tax_period_year,
                notes, economics_snapshot_json, decision_snapshot_json, tender_snapshot_json,
                created_at, updated_at
            )
            VALUES (
                :deal_code, :source, :external_id, :title, :customer_name, :customer_inn, :source_family,
                :procedure_type, :workflow_status, :finance_status, :contract_price_plan,
                :contract_price_confirmed, :contract_price_paid, :revenue_recognized_at,
                :supply_date, :acceptance_date, :payment_received_at, :is_goods_supplied, :is_acceptance_signed,
                :is_payment_received, :tax_system, :tax_period_year,
                :notes, :economics_snapshot_json, :decision_snapshot_json, :tender_snapshot_json,
                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            """,
            snapshot["deal"],
        )
        deal_id = int(cursor.lastrowid)
        position_ids: dict[int, int] = {}
        for position in snapshot["positions"]:
            position_cursor = connection.execute(
                """
                INSERT INTO finance_positions (
                    deal_id, position_index, product_name, quantity_tender, unit_tender,
                    quantity_purchase, unit_purchase, pack_quantity, unit_cost_plan,
                    logistics_per_unit_plan, documents_per_unit_plan, other_per_unit_plan,
                    total_cost_plan, unit_cost_fact, logistics_per_unit_fact,
                    documents_per_unit_fact, other_per_unit_fact, total_cost_fact,
                    supplier_name, source_url, price_source_json, notes,
                    created_at, updated_at
                )
                VALUES (
                    :deal_id, :position_index, :product_name, :quantity_tender, :unit_tender,
                    :quantity_purchase, :unit_purchase, :pack_quantity, :unit_cost_plan,
                    :logistics_per_unit_plan, :documents_per_unit_plan, :other_per_unit_plan,
                    :total_cost_plan, 0, 0, 0, 0, 0,
                    :supplier_name, :source_url, :price_source_json, :notes,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
                """,
                {**position, "deal_id": deal_id},
            )
            if position.get("position_index") is not None:
                position_ids[int(position["position_index"])] = int(position_cursor.lastrowid)
        for operation in snapshot["operations"]:
            position_index = _integer(operation.pop("position_index", None))
            connection.execute(
                """
                INSERT INTO finance_operations (
                    deal_id, position_id, operation_type, category, amount_plan,
                    amount_fact, operation_date_plan, operation_date_fact,
                    counterparty, document_type, document_number, payment_status,
                    vat_mode, comment, created_at, updated_at
                )
                VALUES (
                    :deal_id, :position_id, :operation_type, :category, :amount_plan,
                    :amount_fact, :operation_date_plan, :operation_date_fact,
                    :counterparty, :document_type, :document_number, :payment_status,
                    :vat_mode, :comment, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
                """,
                {
                    **operation,
                    "deal_id": deal_id,
                    "position_id": position_ids.get(position_index or 0),
                },
            )
        payload = _get_finance_deal_from_connection(connection, deal_id)
    payload["created"] = True
    payload["message"] = "Финансовая сделка создана из снимка экономики."
    return payload


def refresh_finance_deal_snapshot(database_path: str | Path, deal_id: int) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        row = _finance_deal_row(connection, deal_id)
        if row is None:
            raise KeyError(f"Finance deal {deal_id} not found.")
        source = str(row["source"])
        external_id = str(row["external_id"])
    tender = get_tender_payload(database_path, source, external_id)
    snapshot = _snapshot_from_tender(tender, trigger="snapshot_refresh")
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        connection.execute(
            """
            UPDATE finance_deals
            SET title = :title,
                customer_name = :customer_name,
                customer_inn = :customer_inn,
                source_family = :source_family,
                procedure_type = :procedure_type,
                workflow_status = :workflow_status,
                contract_price_plan = :contract_price_plan,
                economics_snapshot_json = :economics_snapshot_json,
                decision_snapshot_json = :decision_snapshot_json,
                tender_snapshot_json = :tender_snapshot_json,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
            """,
            {**snapshot["deal"], "id": deal_id},
        )
        existing_positions = {
            int(row["position_index"] or 0): int(row["id"])
            for row in connection.execute(
                "SELECT id, position_index FROM finance_positions WHERE deal_id = ?",
                (deal_id,),
            ).fetchall()
            if row["position_index"] is not None
        }
        for position in snapshot["positions"]:
            position_index = _integer(position.get("position_index"))
            position_id = existing_positions.get(position_index or 0)
            if position_id is None:
                connection.execute(
                    """
                    INSERT INTO finance_positions (
                        deal_id, position_index, product_name, quantity_tender, unit_tender,
                        quantity_purchase, unit_purchase, pack_quantity, unit_cost_plan,
                        logistics_per_unit_plan, documents_per_unit_plan, other_per_unit_plan,
                        total_cost_plan, supplier_name, source_url, price_source_json, notes,
                        created_at, updated_at
                    )
                    VALUES (
                        :deal_id, :position_index, :product_name, :quantity_tender, :unit_tender,
                        :quantity_purchase, :unit_purchase, :pack_quantity, :unit_cost_plan,
                        :logistics_per_unit_plan, :documents_per_unit_plan, :other_per_unit_plan,
                        :total_cost_plan, :supplier_name, :source_url, :price_source_json, :notes,
                        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                    )
                    """,
                    {**position, "deal_id": deal_id},
                )
                continue
            connection.execute(
                """
                UPDATE finance_positions
                SET product_name = :product_name,
                    quantity_tender = :quantity_tender,
                    unit_tender = :unit_tender,
                    quantity_purchase = :quantity_purchase,
                    unit_purchase = :unit_purchase,
                    pack_quantity = :pack_quantity,
                    unit_cost_plan = :unit_cost_plan,
                    logistics_per_unit_plan = :logistics_per_unit_plan,
                    documents_per_unit_plan = :documents_per_unit_plan,
                    other_per_unit_plan = :other_per_unit_plan,
                    total_cost_plan = :total_cost_plan,
                    supplier_name = :supplier_name,
                    source_url = :source_url,
                    price_source_json = :price_source_json,
                    notes = :notes,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = :id
                """,
                {**position, "id": position_id},
            )
        payload = _get_finance_deal_from_connection(connection, deal_id)
    payload["refreshed"] = True
    payload["message"] = "Снимок экономики обновлен. Фактические операции не изменялись."
    return payload


def list_finance_deals(database_path: str | Path, filters: dict[str, str] | None = None) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    filters = filters or {}
    limit = max(1, min(_integer(filters.get("limit"), 50) or 50, 200))
    offset = max(0, _integer(filters.get("offset"), 0) or 0)
    where, params = _finance_deals_where(filters)
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        total = int(
            connection.execute(f"SELECT COUNT(*) FROM finance_deals{where}", params).fetchone()[0]
        )
        rows = connection.execute(
            f"""
            SELECT *
            FROM finance_deals
            {where}
            ORDER BY updated_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
        deals = []
        for row in rows:
            deal_id = int(row["id"])
            operations = _operation_rows(connection, deal_id)
            positions = _position_rows(connection, deal_id)
            tax_settings = _tax_settings_for_year(connection, _tax_year_from_row(row))
            deals.append(
                {
                    **_deal_row_to_payload(row),
                    "calculated_summary": _calculate_deal_summary(row, positions, operations, tax_settings),
                }
            )
    return {
        "ok": True,
        "deals": deals,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_next": offset + limit < total,
        "has_previous": offset > 0,
    }


def get_finance_deal(database_path: str | Path, deal_id: int) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        return _get_finance_deal_from_connection(connection, deal_id)


def add_finance_position(database_path: str | Path, deal_id: int, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        if _finance_deal_row(connection, deal_id) is None:
            raise KeyError(f"Finance deal {deal_id} not found.")
        connection.execute(
            """
            INSERT INTO finance_positions (
                deal_id, position_index, product_name, quantity_tender, unit_tender,
                quantity_purchase, unit_purchase, pack_quantity, unit_cost_plan,
                logistics_per_unit_plan, documents_per_unit_plan, other_per_unit_plan,
                total_cost_plan, supplier_name, source_url, price_source_json, notes,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (
                deal_id,
                _integer(data.get("position_index")),
                _text(data.get("product_name")),
                _number(data.get("quantity_tender")),
                _text(data.get("unit_tender")),
                _number(data.get("quantity_purchase")),
                _text(data.get("unit_purchase")),
                _number(data.get("pack_quantity")),
                _money(data.get("unit_cost_plan")),
                _money(data.get("logistics_per_unit_plan")),
                _money(data.get("documents_per_unit_plan")),
                _money(data.get("other_per_unit_plan")),
                _money(data.get("total_cost_plan")),
                _text(data.get("supplier_name")),
                _text(data.get("source_url")),
                _json_dumps(data.get("price_source") if isinstance(data.get("price_source"), dict) else {}),
                _text(data.get("notes")),
            ),
        )
        return _get_finance_deal_from_connection(connection, deal_id)


def add_finance_operation(database_path: str | Path, deal_id: int, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        if _finance_deal_row(connection, deal_id) is None:
            raise KeyError(f"Finance deal {deal_id} not found.")
        _insert_finance_operation(connection, data, deal_id=deal_id, operation_scope="deal")
        _sync_paid_fields_from_operations(connection, deal_id)
        return _get_finance_deal_from_connection(connection, deal_id)


def add_general_finance_operation(database_path: str | Path, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        operation_id = _insert_finance_operation(connection, data, deal_id=None, operation_scope="general")
        operation = connection.execute("SELECT * FROM finance_operations WHERE id = ?", (operation_id,)).fetchone()
    return {
        "ok": True,
        "operation": _operation_row_to_payload(operation),
        "summary": build_finance_summary(database_path),
    }


def list_finance_operations(database_path: str | Path, filters: dict[str, str] | None = None) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    filters = filters or {}
    limit = max(1, min(_integer(filters.get("limit"), 100) or 100, 500))
    offset = max(0, _integer(filters.get("offset"), 0) or 0)
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        where, params = _finance_operations_where(filters)
        total = int(connection.execute(f"SELECT COUNT(*) FROM finance_operations{where}", params).fetchone()[0])
        rows = connection.execute(
            f"""
            SELECT *
            FROM finance_operations
            {where}
            ORDER BY COALESCE(operation_date_fact, operation_date_plan, created_at) DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    return {
        "ok": True,
        "operations": [_operation_row_to_payload(row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_next": offset + limit < total,
        "has_previous": offset > 0,
    }


def update_finance_operation(database_path: str | Path, operation_id: int, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        row = connection.execute("SELECT * FROM finance_operations WHERE id = ?", (operation_id,)).fetchone()
        if row is None:
            raise KeyError(f"Finance operation {operation_id} not found.")
        merged = {**_operation_row_to_payload(row), **data}
        operation = _operation_payload(merged)
        connection.execute(
            """
            UPDATE finance_operations
            SET position_id = :position_id,
                operation_type = :operation_type,
                category = :category,
                amount_plan = :amount_plan,
                amount_fact = :amount_fact,
                operation_date_plan = :operation_date_plan,
                operation_date_fact = :operation_date_fact,
                counterparty = :counterparty,
                document_type = :document_type,
                document_number = :document_number,
                payment_status = :payment_status,
                vat_mode = :vat_mode,
                comment = :comment,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
            """,
            {**operation, "id": operation_id},
        )
        deal_id = _integer(row["deal_id"])
        if deal_id:
            _sync_paid_fields_from_operations(connection, deal_id)
            return _get_finance_deal_from_connection(connection, deal_id)
        updated = connection.execute("SELECT * FROM finance_operations WHERE id = ?", (operation_id,)).fetchone()
    return {
        "ok": True,
        "operation": _operation_row_to_payload(updated),
        "summary": build_finance_summary(database_path),
    }


def delete_finance_operation(database_path: str | Path, operation_id: int) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        row = connection.execute("SELECT deal_id FROM finance_operations WHERE id = ?", (operation_id,)).fetchone()
        if row is None:
            raise KeyError(f"Finance operation {operation_id} not found.")
        deal_id = _integer(row["deal_id"])
        connection.execute("DELETE FROM finance_operations WHERE id = ?", (operation_id,))
        if deal_id:
            _sync_paid_fields_from_operations(connection, deal_id)
            return _get_finance_deal_from_connection(connection, deal_id)
    return {"ok": True, "deleted": True, "summary": build_finance_summary(database_path)}


def update_finance_deal_status(database_path: str | Path, deal_id: int, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    allowed_fields = {
        "finance_status",
        "contract_price_confirmed",
        "contract_price_paid",
        "revenue_recognized_at",
        "supply_date",
        "acceptance_date",
        "payment_due_at",
        "payment_received_at",
        "is_goods_supplied",
        "is_acceptance_signed",
        "is_payment_received",
        "tax_system",
        "tax_period_year",
        "notes",
        "closed_at",
    }
    assignments: list[str] = []
    params: dict[str, Any] = {"id": int(deal_id)}
    for field in allowed_fields:
        if field not in data:
            continue
        value = data[field]
        if field == "finance_status":
            value = _finance_status(value)
        elif field in {"contract_price_confirmed", "contract_price_paid"}:
            value = _money(value)
        elif field in {"is_goods_supplied", "is_acceptance_signed", "is_payment_received"}:
            value = 1 if _truthy(value) else 0
        elif field == "tax_period_year":
            value = _integer(value)
        else:
            value = _text(value)
        params[field] = value
        assignments.append(f"{field} = :{field}")
    if not assignments:
        return get_finance_deal(database_path, deal_id)
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        if _finance_deal_row(connection, deal_id) is None:
            raise KeyError(f"Finance deal {deal_id} not found.")
        connection.execute(
            f"""
            UPDATE finance_deals
            SET {", ".join(assignments)},
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
            """,
            params,
        )
        return _get_finance_deal_from_connection(connection, deal_id)


def list_finance_partners(database_path: str | Path) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        _ensure_default_finance_partners(connection)
        partner_rows = connection.execute("SELECT * FROM finance_partners ORDER BY id").fetchall()
        operation_rows = connection.execute(
            """
            SELECT *
            FROM finance_partner_operations
            ORDER BY COALESCE(operation_date, created_at) DESC, id DESC
            """
        ).fetchall()
    partners = [_partner_summary_payload(row, operation_rows) for row in partner_rows]
    return {
        "ok": True,
        "partners": partners,
        "operations": [_partner_operation_row_to_payload(row) for row in operation_rows],
        "totals": _partner_totals(partners),
        "note": "Партнерские вложения и распределение прибыли не считаются выручкой или расходом сделки.",
    }


def create_finance_partner(database_path: str | Path, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    name = _text(data.get("name"))
    if not name:
        raise ValueError("Partner name is required.")
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        connection.execute(
            """
            INSERT INTO finance_partners (name, share_percent, is_active, created_at, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (name, _money(data.get("share_percent")), 1 if data.get("is_active", True) else 0),
        )
    return list_finance_partners(database_path)


def update_finance_partner(database_path: str | Path, partner_id: int, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    allowed = {"name", "share_percent", "is_active"}
    assignments: list[str] = []
    params: dict[str, Any] = {"id": int(partner_id)}
    for field in allowed:
        if field not in data:
            continue
        value = data[field]
        if field == "share_percent":
            value = _money(value)
        elif field == "is_active":
            value = 1 if _truthy(value) else 0
        else:
            value = _text(value)
        params[field] = value
        assignments.append(f"{field} = :{field}")
    if not assignments:
        return list_finance_partners(database_path)
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        if connection.execute("SELECT id FROM finance_partners WHERE id = ?", (int(partner_id),)).fetchone() is None:
            raise KeyError(f"Finance partner {partner_id} not found.")
        connection.execute(
            f"""
            UPDATE finance_partners
            SET {", ".join(assignments)}, updated_at = CURRENT_TIMESTAMP
            WHERE id = :id
            """,
            params,
        )
    return list_finance_partners(database_path)


def add_finance_partner_operation(database_path: str | Path, partner_id: int, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    operation = _partner_operation_payload(data)
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        if connection.execute("SELECT id FROM finance_partners WHERE id = ?", (int(partner_id),)).fetchone() is None:
            raise KeyError(f"Finance partner {partner_id} not found.")
        connection.execute(
            """
            INSERT INTO finance_partner_operations (
                partner_id, deal_id, operation_type, amount, operation_date, document_type,
                document_number, comment, created_at, updated_at
            )
            VALUES (
                :partner_id, :deal_id, :operation_type, :amount, :operation_date, :document_type,
                :document_number, :comment, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            """,
            {**operation, "partner_id": int(partner_id)},
        )
    return list_finance_partners(database_path)


def get_finance_tax_settings(database_path: str | Path, year: int | None = None) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    normalized_year = int(year or datetime.now(UTC).year)
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        settings = _tax_settings_for_year(connection, normalized_year)
    return {
        "ok": True,
        "year": normalized_year,
        "settings": _tax_settings_payload(settings),
        "note": "Расчет предварительный: сверяйте УСН, взносы и отчетность с онлайн-бухгалтерией или бухгалтером.",
    }


def update_finance_tax_settings(database_path: str | Path, year: int, data: dict[str, Any]) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    normalized_year = int(year or datetime.now(UTC).year)
    allowed = {
        "tax_system",
        "usn_rate_percent",
        "fixed_contribution_amount",
        "additional_contribution_rate_percent",
        "additional_contribution_threshold",
        "has_employees",
        "tax_reduction_mode",
        "nds_warning_threshold",
    }
    assignments: list[str] = []
    params: dict[str, Any] = {"year": normalized_year}
    for field in allowed:
        if field not in data:
            continue
        value = data[field]
        if field in {
            "usn_rate_percent",
            "fixed_contribution_amount",
            "additional_contribution_rate_percent",
            "additional_contribution_threshold",
            "nds_warning_threshold",
        }:
            value = _money(value)
        elif field == "has_employees":
            value = 1 if _truthy(value) else 0
        else:
            value = _text(value)
        params[field] = value
        assignments.append(f"{field} = :{field}")
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        _tax_settings_for_year(connection, normalized_year)
        if assignments:
            connection.execute(
                f"""
                UPDATE finance_tax_settings
                SET {", ".join(assignments)}, updated_at = CURRENT_TIMESTAMP
                WHERE year = :year
                """,
                params,
            )
    return get_finance_tax_settings(database_path, normalized_year)


def build_finance_summary(
    database_path: str | Path,
    period_start: str | None = None,
    period_end: str | None = None,
) -> dict[str, Any]:
    TenderStore(database_path).initialize()
    filters = {
        "period_start": period_start or "",
        "period_end": period_end or "",
        "limit": "200",
        "offset": "0",
    }
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        where, params = _finance_deals_where(filters)
        rows = connection.execute(
            f"SELECT * FROM finance_deals{where} ORDER BY updated_at DESC, id DESC",
            params,
        ).fetchall()
        deal_summaries = []
        by_status: dict[str, int] = defaultdict(int)
        by_month: dict[str, dict[str, float]] = defaultdict(lambda: _empty_money_bucket())
        by_category: dict[str, dict[str, float]] = defaultdict(lambda: {"plan": 0.0, "fact": 0.0})
        totals = _empty_summary_totals()
        for row in rows:
            deal_id = int(row["id"])
            positions = _position_rows(connection, deal_id)
            operations = _operation_rows(connection, deal_id)
            tax_settings = _tax_settings_for_year(connection, _tax_year_from_row(row))
            summary = _calculate_deal_summary(row, positions, operations, tax_settings)
            deal_payload = _deal_row_to_payload(row)
            deal_summaries.append({**deal_payload, "calculated_summary": summary})
            by_status[str(row["finance_status"] or "created")] += 1
            month_key = _month_key(row["created_at"])
            _add_to_bucket(by_month[month_key], summary)
            for operation in operations:
                if operation["operation_type"] == "income":
                    continue
                category = str(operation["category"] or "other")
                by_category[category]["plan"] += _money(operation["amount_plan"])
                by_category[category]["fact"] += _money(operation["amount_fact"])
            for key in totals:
                totals[key] += _money(summary.get(key))

        general_operations = _general_operation_rows(connection, filters)
        overhead_plan = 0.0
        overhead_fact = 0.0
        overhead_mixed = 0.0
        actual_tax_paid = 0.0
        for operation in general_operations:
            operation_type = str(operation["operation_type"] or "")
            category = str(operation["category"] or "other_overhead")
            if operation_type in MANAGEMENT_EXPENSE_TYPES:
                plan_amount = _money(operation["amount_plan"])
                fact_amount = _money(operation["amount_fact"])
                overhead_plan += plan_amount
                overhead_fact += fact_amount
                overhead_mixed += fact_amount if fact_amount > 0 else plan_amount
                by_category[category]["plan"] += plan_amount
                by_category[category]["fact"] += fact_amount
                month_key = _month_key(operation["operation_date_fact"] or operation["operation_date_plan"] or operation["created_at"])
                by_month[month_key]["expenses_fact"] += fact_amount
                by_month[month_key]["net_profit_expected"] -= fact_amount if fact_amount > 0 else plan_amount
            elif operation_type == "tax":
                actual_tax_paid += _money(operation["amount_fact"])

        tax_year = _integer((period_start or "")[:4], datetime.now(UTC).year) or datetime.now(UTC).year
        annual_settings = _tax_settings_for_year(connection, tax_year)
        tax_block = _aggregate_tax_block(totals["revenue_paid"], annual_settings)
        totals["tax_due_by_cash_income"] = tax_block["tax_due_by_cash_income"]
        totals["estimated_contributions"] = tax_block["estimated_contributions"]
        totals["overhead_expenses_plan"] = overhead_plan
        totals["overhead_expenses_fact"] = overhead_fact
        totals["overhead_expenses_mixed"] = overhead_mixed
        totals["actual_tax_paid"] = actual_tax_paid
        totals["net_profit_expected"] = (
            totals["revenue_confirmed_or_expected"]
            - totals["expenses_mixed"]
            - totals["overhead_expenses_mixed"]
            - totals["tax_reserve_expected"]
        )
        tax_cash_out = actual_tax_paid if actual_tax_paid > 0 else totals["tax_due_by_cash_income"]
        totals["net_profit_cash"] = (
            totals["revenue_paid"]
            - totals["expenses_fact"]
            - totals["overhead_expenses_fact"]
            - tax_cash_out
            - totals["estimated_contributions"]
        )
        partner_rows = connection.execute("SELECT * FROM finance_partners ORDER BY id").fetchall()
        partner_operation_rows = connection.execute("SELECT * FROM finance_partner_operations ORDER BY id").fetchall()
        partner_payloads = [_partner_summary_payload(row, partner_operation_rows) for row in partner_rows]
        partner_totals = _partner_totals(partner_payloads)
    loss_deals = [
        deal for deal in deal_summaries
        if _money(deal["calculated_summary"].get("net_profit_expected")) < 0
    ]
    top_profitable = sorted(
        deal_summaries,
        key=lambda deal: _money(deal["calculated_summary"].get("net_profit_expected")),
        reverse=True,
    )[:5]
    return {
        "ok": True,
        **_rounded_summary_totals(totals),
        "deals_count": len(deal_summaries),
        "loss_deals_count": len(loss_deals),
        "by_month": _sorted_buckets(by_month),
        "by_category": [
            {"category": category, "plan": _round_money(values["plan"]), "fact": _round_money(values["fact"])}
            for category, values in sorted(by_category.items())
        ],
        "by_status": dict(sorted(by_status.items())),
        "top_profitable_deals": top_profitable,
        "loss_deals": loss_deals,
        "general_operations": [_operation_row_to_payload(row) for row in general_operations],
        "partners": partner_payloads,
        "partner_totals": partner_totals,
        "tax_note": (
            "Ожидаемая прибыль считается по принятой/ожидаемой сумме контракта. "
            "Налог УСН считается по фактическому поступлению денег. "
            "Общие расходы бизнеса не включены в прибыль отдельной сделки, но учтены в общей прибыли за период."
        ),
        "needs_accountant_review": bool(tax_block.get("needs_accountant_review")),
    }


def build_finance_template_response(database_path: str | Path) -> dict[str, Any]:
    sheets = {
        "Инструкция": [
            ["Раздел", "Подсказка"],
            ["Сделки", "Заполните выигранные или исполняемые закупки."],
            ["Доходы", "Доход УСН появится только после фактической оплаты."],
            ["Расходы", "Расходы уменьшают управленческую прибыль, но не базу УСН Доходы."],
        ],
        "Сделки": [[
            "Источник", "ID закупки", "Название", "Заказчик", "Статус", "Сумма контракта",
            "Принято", "Оплачено", "Дата оплаты", "Комментарий",
        ]],
        "Позиции": [[
            "ID сделки", "Позиция", "Товар", "Кол-во", "Ед.", "План себестоимости", "Поставщик",
        ]],
        "Доходы": [["ID сделки", "Дата план", "Дата факт", "Сумма план", "Сумма факт", "Документ", "Комментарий"]],
        "Расходы": [["ID сделки", "Категория", "Дата план", "Дата факт", "План", "Факт", "Контрагент", "Комментарий"]],
        "Общие_расходы": [[
            "Категория", "Дата план", "Дата факт", "План", "Факт", "Контрагент", "Документ", "Комментарий",
        ]],
        "Партнеры": [["Партнер", "Доля %", "Вложения", "Займы", "Компенсации", "Вывод", "Баланс"]],
        "Операции_партнеров": [[
            "Партнер", "Тип", "Сделка", "Сумма", "Дата", "Документ", "Комментарий",
        ]],
        "Налоги_и_взносы": [["Год", "УСН %", "Оплаченный доход", "Налог к уплате", "Взносы", "Примечание"]],
        "Справочники": [
            ["Финансовые статусы", ", ".join(sorted(FINANCE_STATUSES))],
            ["Типы операций", ", ".join(sorted(OPERATION_TYPES))],
            ["Типы операций партнеров", ", ".join(sorted(PARTNER_OPERATION_TYPES))],
            ["Категории", ", ".join(sorted(OPERATION_CATEGORIES))],
        ],
    }
    _record_export(database_path, "template", "finance_template.xlsx", sum(len(rows) for rows in sheets.values()))
    return _xlsx_response("finance_template.xlsx", sheets)


def build_finance_export_response(
    database_path: str | Path,
    period_start: str | None = None,
    period_end: str | None = None,
) -> dict[str, Any]:
    summary = build_finance_summary(database_path, period_start, period_end)
    deals_payload = list_finance_deals(
        database_path,
        {"period_start": period_start or "", "period_end": period_end or "", "limit": "200", "offset": "0"},
    )
    details = [get_finance_deal(database_path, int(deal["id"])) for deal in deals_payload["deals"]]
    sheets = {
        "Сводка": _summary_rows(summary),
        "Сделки": _deals_rows(details),
        "Позиции": _positions_rows(details),
        "Доходы": _operations_rows(details, "income"),
        "Расходы": _expense_rows(details),
        "Общие_расходы": _general_expense_rows(summary),
        "Партнеры": _partner_rows(summary),
        "Операции_партнеров": _partner_operation_rows(summary),
        "Налоги": _tax_rows(summary),
        "План_факт": _plan_fact_rows(details),
        "Дебиторка": _receivables_rows(details),
        "Убыточные_сделки": _loss_rows(summary.get("loss_deals") or []),
    }
    file_name = "finance_report.xlsx"
    _record_export(database_path, "export", file_name, sum(len(rows) for rows in sheets.values()), period_start, period_end)
    return _xlsx_response(file_name, sheets)


def find_finance_deal_for_tender(database_path: str | Path, source: str, external_id: str) -> dict[str, Any] | None:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        row = _finance_deal_row_by_tender(connection, source, external_id)
        return _deal_row_to_payload(row) if row is not None else None


def _snapshot_from_tender(tender: dict[str, Any], *, trigger: str) -> dict[str, Any]:
    economics = tender.get("economics") if isinstance(tender.get("economics"), dict) else {}
    decision = tender.get("decision") if isinstance(tender.get("decision"), dict) else {}
    profiles = tender.get("product_profiles") if isinstance(tender.get("product_profiles"), list) else []
    economics_items = {
        int(item.get("position_index") or index): item
        for index, item in enumerate(economics.get("items") or [], start=1)
        if isinstance(item, dict)
    }
    contract_price = _money(
        economics.get("revenue")
        or (tender.get("market_state") or {}).get("current_offer_price")
        or tender.get("price")
    )
    workflow_status = _text(tender.get("workflow_status") or "new") or "new"
    initial_finance_status = _initial_finance_status(workflow_status, trigger)
    confirmed_price = contract_price if initial_finance_status in {"accepted", "waiting_payment", "paid", "closed"} else 0.0
    paid_price = contract_price if initial_finance_status == "paid" else 0.0
    today = datetime.now(UTC).date().isoformat()
    now_year = datetime.now(UTC).year
    tender_snapshot = _tender_snapshot(tender, trigger)
    deal = {
        "source": _text(tender.get("source")),
        "external_id": _text(tender.get("external_id")),
        "title": _text(tender.get("title")),
        "customer_name": _text(tender.get("customer")),
        "customer_inn": _text(tender.get("customer_inn")),
        "source_family": _text(tender.get("source_family")),
        "procedure_type": _text(tender.get("procedure_type") or tender.get("procedure_display_label")),
        "workflow_status": workflow_status,
        "finance_status": initial_finance_status,
        "contract_price_plan": contract_price,
        "contract_price_confirmed": confirmed_price,
        "contract_price_paid": paid_price,
        "revenue_recognized_at": today if confirmed_price else None,
        "supply_date": today if initial_finance_status in {"supplied", "accepted", "waiting_payment", "paid", "closed"} else None,
        "acceptance_date": today if initial_finance_status in {"accepted", "waiting_payment", "paid", "closed"} else None,
        "payment_received_at": today if paid_price else None,
        "is_goods_supplied": 1 if initial_finance_status in {"supplied", "accepted", "waiting_payment", "paid", "closed"} else 0,
        "is_acceptance_signed": 1 if initial_finance_status in {"accepted", "waiting_payment", "paid", "closed"} else 0,
        "is_payment_received": 1 if paid_price else 0,
        "tax_system": "usn_income",
        "tax_period_year": _integer((tender.get("deadline_at") or "")[:4], now_year) or now_year,
        "notes": f"Создано из карточки: {trigger}",
        "economics_snapshot_json": _json_dumps(economics),
        "decision_snapshot_json": _json_dumps(decision),
        "tender_snapshot_json": _json_dumps(tender_snapshot),
    }
    positions: list[dict[str, Any]] = []
    operations: list[dict[str, Any]] = [
        {
            "position_index": None,
            "operation_type": "income",
            "category": "contract_payment",
            "amount_plan": contract_price,
            "amount_fact": 0.0,
            "operation_date_plan": None,
            "operation_date_fact": None,
            "counterparty": deal["customer_name"],
            "document_type": "контракт",
            "document_number": None,
            "payment_status": "planned",
            "vat_mode": None,
            "comment": "Плановый доход по контракту из снимка экономики.",
        }
    ]
    source_profiles = profiles or _profiles_from_items(tender.get("items") or [])
    for index, profile in enumerate(source_profiles, start=1):
        if not isinstance(profile, dict):
            continue
        position_index = int(profile.get("position_index") or index)
        economics_item = economics_items.get(position_index, {})
        position = _finance_position_from_profile(profile, economics_item)
        positions.append(position)
        if position["total_cost_plan"] > 0:
            operations.append(
                {
                    "position_index": position_index,
                    "operation_type": "expense",
                    "category": "goods",
                    "amount_plan": position["total_cost_plan"],
                    "amount_fact": 0.0,
                    "operation_date_plan": None,
                    "operation_date_fact": None,
                    "counterparty": position.get("supplier_name"),
                    "document_type": "поставка",
                    "document_number": None,
                    "payment_status": "planned",
                    "vat_mode": _price_source_vat(position),
                    "comment": "Плановая себестоимость позиции из экономики.",
                }
            )
    return {"deal": deal, "positions": positions, "operations": operations}


def _initial_finance_status(workflow_status: str, trigger: str) -> str:
    if not str(trigger or "").startswith("workflow:"):
        return "created"
    return {
        "contract_signed": "contract_signed",
        "contracting": "contract_signed",
        "supplied": "supplied",
        "accepted": "accepted",
        "waiting_payment": "waiting_payment",
        "paid": "paid",
    }.get(workflow_status, "created")


def _profiles_from_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    profiles = []
    for index, item in enumerate(items, start=1):
        if isinstance(item, dict):
            profiles.append(
                {
                    "position_index": item.get("position_index") or index,
                    "product_name": item.get("name"),
                    "quantity": item.get("quantity"),
                    "unit": item.get("unit"),
                    "unit_price": item.get("unit_price"),
                    "total_price": item.get("total_price"),
                    "raw_payload": item.get("raw_payload") if isinstance(item.get("raw_payload"), dict) else {},
                }
            )
    return profiles


def _finance_position_from_profile(profile: dict[str, Any], economics_item: dict[str, Any]) -> dict[str, Any]:
    raw_payload = profile.get("raw_payload") if isinstance(profile.get("raw_payload"), dict) else {}
    price_passport = economics_item.get("price_passport") if isinstance(economics_item.get("price_passport"), dict) else {}
    price_source = raw_payload.get("economics_price_source") if isinstance(raw_payload.get("economics_price_source"), dict) else {}
    supplier_name = (
        _text(price_passport.get("supplier_name"))
        or _text(price_source.get("supplier_name"))
        or _text(price_passport.get("source_label"))
        or _selected_supplier_name(raw_payload)
    )
    source_url = (
        _text(price_passport.get("url"))
        or _text(price_source.get("source_url"))
        or _text(price_source.get("url"))
    )
    quantity = _number(profile.get("quantity")) or _number(economics_item.get("quantity")) or 0.0
    purchase_quantity = _number(economics_item.get("procurement_quantity")) or quantity
    total_cost = _money(
        economics_item.get("estimated_total_cost")
        or economics_item.get("landed_cost")
        or economics_item.get("total_cost")
        or profile.get("total_price")
    )
    logistics_total = _money(economics_item.get("logistics_cost"))
    documents_total = _money(economics_item.get("documents_cost"))
    other_total = _money(economics_item.get("other_costs")) + _money(economics_item.get("packaging_cost"))
    per_unit_basis = purchase_quantity if purchase_quantity > 0 else quantity
    return {
        "position_index": _integer(profile.get("position_index")),
        "product_name": _text(profile.get("product_name")) or _text(economics_item.get("product_name")),
        "quantity_tender": quantity or None,
        "unit_tender": _text(profile.get("unit") or economics_item.get("unit")),
        "quantity_purchase": purchase_quantity or None,
        "unit_purchase": _text((price_passport.get("unit_normalization") or {}).get("supplier_unit")) or _text(profile.get("unit")),
        "pack_quantity": _number(economics_item.get("pack_quantity")),
        "unit_cost_plan": _money(economics_item.get("normalized_unit_cost") or economics_item.get("unit_cost")),
        "logistics_per_unit_plan": _per_unit(logistics_total, per_unit_basis),
        "documents_per_unit_plan": _per_unit(documents_total, per_unit_basis),
        "other_per_unit_plan": _per_unit(other_total, per_unit_basis),
        "total_cost_plan": total_cost,
        "supplier_name": supplier_name,
        "source_url": source_url,
        "price_source_json": _json_dumps(
            {
                "price_passport": price_passport,
                "economics_price_source": price_source,
                "selected_supplier": raw_payload.get("selected_supplier_option"),
            }
        ),
        "notes": _text(economics_item.get("cost_model")) or "product",
    }


def _selected_supplier_name(raw_payload: dict[str, Any]) -> str | None:
    selected = raw_payload.get("selected_supplier_option")
    options = raw_payload.get("supplier_options")
    if isinstance(selected, int) and isinstance(options, list) and 0 <= selected < len(options):
        option = options[selected]
        if isinstance(option, dict):
            return _text(option.get("supplier_name") or option.get("name"))
    return None


def _price_source_vat(position: dict[str, Any]) -> str | None:
    price_source = _json_object(position.get("price_source_json"))
    passport = price_source.get("price_passport") if isinstance(price_source.get("price_passport"), dict) else {}
    economics_source = (
        price_source.get("economics_price_source")
        if isinstance(price_source.get("economics_price_source"), dict)
        else {}
    )
    return _text(passport.get("vat_mode") or economics_source.get("vat_mode"))


def _tender_snapshot(tender: dict[str, Any], trigger: str) -> dict[str, Any]:
    return {
        "source": tender.get("source"),
        "external_id": tender.get("external_id"),
        "url": tender.get("url"),
        "title": tender.get("title"),
        "customer": tender.get("customer"),
        "customer_inn": tender.get("customer_inn"),
        "price": tender.get("price"),
        "currency": tender.get("currency"),
        "status": tender.get("status"),
        "workflow_status": tender.get("workflow_status"),
        "deadline_at": tender.get("deadline_at"),
        "source_family": tender.get("source_family"),
        "procedure_type": tender.get("procedure_type"),
        "procedure_display_label": tender.get("procedure_display_label"),
        "snapshot_trigger": trigger,
        "snapshot_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def _finance_deals_where(filters: dict[str, str]) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if filters.get("status") or filters.get("finance_status"):
        clauses.append("finance_status = ?")
        params.append(filters.get("status") or filters.get("finance_status"))
    if filters.get("payment_status"):
        if filters["payment_status"] == "paid":
            clauses.append("is_payment_received = 1")
        elif filters["payment_status"] == "waiting":
            clauses.append("is_payment_received = 0")
    if filters.get("source"):
        clauses.append("source = ?")
        params.append(filters["source"])
    if filters.get("customer_inn"):
        clauses.append("customer_inn = ?")
        params.append(filters["customer_inn"])
    if filters.get("period_start"):
        clauses.append("created_at >= ?")
        params.append(filters["period_start"])
    if filters.get("period_end"):
        clauses.append("created_at <= ?")
        params.append(filters["period_end"])
    search = str(filters.get("search") or filters.get("q") or "").strip()
    if search:
        like = f"%{search}%"
        clauses.append("(title LIKE ? OR customer_name LIKE ? OR external_id LIKE ?)")
        params.extend([like, like, like])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


def _get_finance_deal_from_connection(connection, deal_id: int) -> dict[str, Any]:
    row = _finance_deal_row(connection, deal_id)
    if row is None:
        raise KeyError(f"Finance deal {deal_id} not found.")
    positions = _position_rows(connection, deal_id)
    operations = _operation_rows(connection, deal_id)
    tax_settings = _tax_settings_for_year(connection, _tax_year_from_row(row))
    return {
        "ok": True,
        "deal": _deal_row_to_payload(row),
        "positions": [_position_row_to_payload(position) for position in positions],
        "operations": [_operation_row_to_payload(operation) for operation in operations],
        "calculated_summary": _calculate_deal_summary(row, positions, operations, tax_settings),
        "snapshots_summary": _snapshots_summary(row),
    }


def _calculate_deal_summary(
    deal_row,
    position_rows: list[Any],
    operation_rows: list[Any],
    tax_settings: dict[str, Any],
) -> dict[str, Any]:
    plan = _money(deal_row["contract_price_plan"])
    confirmed = _money(deal_row["contract_price_confirmed"])
    if not confirmed and int(deal_row["is_acceptance_signed"] or 0):
        confirmed = plan
    income_fact = sum(
        _money(operation["amount_fact"])
        for operation in operation_rows
        if operation["operation_type"] == "income"
    )
    paid = max(_money(deal_row["contract_price_paid"]), income_fact)
    revenue_confirmed_or_expected = confirmed or plan
    expenses_plan = _management_expense_total(operation_rows, "amount_plan")
    expenses_fact = _management_expense_total(operation_rows, "amount_fact")
    if not operation_rows:
        expenses_plan = sum(_money(position["total_cost_plan"]) for position in position_rows)
        expenses_fact = sum(_money(position["total_cost_fact"]) for position in position_rows)
    expenses_mixed = 0.0
    for operation in operation_rows:
        if operation["operation_type"] not in MANAGEMENT_EXPENSE_TYPES:
            continue
        fact = _money(operation["amount_fact"])
        expenses_mixed += fact if fact > 0 else _money(operation["amount_plan"])
    if not operation_rows:
        expenses_mixed = sum(
            _money(position["total_cost_fact"]) or _money(position["total_cost_plan"])
            for position in position_rows
        )
    tax_reserve_expected = _round_money(revenue_confirmed_or_expected * _money(tax_settings["usn_rate_percent"]) / 100)
    tax_block = _aggregate_tax_block(paid, tax_settings)
    gross_profit_expected = _round_money(revenue_confirmed_or_expected - expenses_mixed)
    gross_profit_fact = _round_money((confirmed or paid or plan) - (expenses_fact or expenses_mixed))
    receivables = _round_money(max(0.0, revenue_confirmed_or_expected - paid))
    return {
        "revenue_expected": _round_money(plan),
        "revenue_confirmed": _round_money(confirmed),
        "revenue_paid": _round_money(paid),
        "revenue_confirmed_or_expected": _round_money(revenue_confirmed_or_expected),
        "expenses_plan": _round_money(expenses_plan),
        "expenses_fact": _round_money(expenses_fact),
        "expenses_mixed": _round_money(expenses_mixed),
        "gross_profit_expected": gross_profit_expected,
        "gross_profit_fact": gross_profit_fact,
        "tax_reserve_expected": tax_reserve_expected,
        "tax_due_by_cash_income": tax_block["tax_due_by_cash_income"],
        "estimated_contributions": tax_block["estimated_contributions"],
        "net_profit_expected": _round_money(gross_profit_expected - tax_reserve_expected),
        "net_profit_cash": _round_money(
            paid - expenses_fact - tax_block["tax_due_by_cash_income"] - tax_block["estimated_contributions"]
        ),
        "receivables": receivables,
        "needs_accountant_review": tax_block["needs_accountant_review"],
        "explanation": (
            "Прибыль по сделке рассчитана по принятой/ожидаемой сумме контракта. "
            "Налог УСН считается по фактическому поступлению денег."
        ),
    }


def _management_expense_total(operation_rows: list[Any], field: str) -> float:
    return sum(
        _money(operation[field])
        for operation in operation_rows
        if operation["operation_type"] in MANAGEMENT_EXPENSE_TYPES
    )


def _aggregate_tax_block(revenue_paid: float, settings: dict[str, Any]) -> dict[str, Any]:
    usn_rate = _money(settings.get("usn_rate_percent"))
    usn_tax_accrued = _round_money(revenue_paid * usn_rate / 100)
    additional_contribution = _round_money(
        max(0.0, revenue_paid - _money(settings.get("additional_contribution_threshold")))
        * _money(settings.get("additional_contribution_rate_percent"))
        / 100
    )
    fixed_contribution = _money(settings.get("fixed_contribution_amount"))
    estimated_contributions = _round_money(fixed_contribution + additional_contribution)
    has_employees = bool(settings.get("has_employees"))
    if has_employees:
        tax_due = _round_money(max(usn_tax_accrued * 0.5, usn_tax_accrued - estimated_contributions))
    else:
        tax_due = _round_money(max(0.0, usn_tax_accrued - estimated_contributions))
    return {
        "tax_due_by_cash_income": tax_due,
        "estimated_contributions": estimated_contributions,
        "needs_accountant_review": has_employees,
    }


def _tax_settings_for_year(connection, year: int) -> dict[str, Any]:
    normalized_year = year or datetime.now(UTC).year
    row = connection.execute("SELECT * FROM finance_tax_settings WHERE year = ?", (normalized_year,)).fetchone()
    if row is None:
        connection.execute(
            """
            INSERT INTO finance_tax_settings (
                year, tax_system, usn_rate_percent, fixed_contribution_amount,
                additional_contribution_rate_percent, additional_contribution_threshold,
                has_employees, tax_reduction_mode, nds_warning_threshold,
                created_at, updated_at
            )
            VALUES (?, 'usn_income', 6, 0, 1, 300000, 0, 'ip_without_employees', 20000000,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (normalized_year,),
        )
        row = connection.execute("SELECT * FROM finance_tax_settings WHERE year = ?", (normalized_year,)).fetchone()
    return dict(row)


def _next_finance_deal_code(connection, year: Any) -> str:
    normalized_year = _integer(year, datetime.now(UTC).year) or datetime.now(UTC).year
    prefix = f"TK-{normalized_year}-"
    rows = connection.execute(
        "SELECT deal_code FROM finance_deals WHERE deal_code LIKE ?",
        (f"{prefix}%",),
    ).fetchall()
    max_number = 0
    for row in rows:
        suffix = str(row["deal_code"] or "").removeprefix(prefix)
        max_number = max(max_number, _integer(suffix, 0) or 0)
    return f"{prefix}{max_number + 1:03d}"


def _sync_paid_fields_from_operations(connection, deal_id: int) -> None:
    paid = connection.execute(
        """
        SELECT COALESCE(SUM(amount_fact), 0)
        FROM finance_operations
        WHERE deal_id = ? AND operation_type = 'income'
        """,
        (deal_id,),
    ).fetchone()[0]
    paid_value = _money(paid)
    updates = ["contract_price_paid = ?", "updated_at = CURRENT_TIMESTAMP"]
    params: list[Any] = [paid_value]
    if paid_value > 0:
        updates.extend(["is_payment_received = 1", "payment_received_at = COALESCE(payment_received_at, CURRENT_TIMESTAMP)"])
    connection.execute(f"UPDATE finance_deals SET {', '.join(updates)} WHERE id = ?", [*params, deal_id])


def _operation_payload(data: dict[str, Any]) -> dict[str, Any]:
    operation_type = str(data.get("operation_type") or "expense").strip()
    if operation_type not in OPERATION_TYPES:
        raise ValueError(f"Unknown finance operation type: {operation_type}")
    category = str(data.get("category") or ("contract_payment" if operation_type == "income" else "other")).strip()
    if category not in OPERATION_CATEGORIES:
        category = "other"
    return {
        "position_id": _integer(data.get("position_id")),
        "operation_type": operation_type,
        "category": category,
        "amount_plan": _money(data.get("amount_plan")),
        "amount_fact": _money(data.get("amount_fact")),
        "operation_date_plan": _text(data.get("operation_date_plan")),
        "operation_date_fact": _text(data.get("operation_date_fact")),
        "counterparty": _text(data.get("counterparty")),
        "document_type": _text(data.get("document_type")),
        "document_number": _text(data.get("document_number")),
        "payment_status": _text(data.get("payment_status")) or "planned",
        "vat_mode": _text(data.get("vat_mode")),
        "comment": _text(data.get("comment")),
    }


def _insert_finance_operation(connection, data: dict[str, Any], *, deal_id: int | None, operation_scope: str) -> int:
    operation = _operation_payload(data)
    cursor = connection.execute(
        """
        INSERT INTO finance_operations (
            deal_id, position_id, linked_operation_id, recurring_template_id, operation_scope,
            operation_type, category, amount_plan, amount_fact, operation_date_plan,
            operation_date_fact, counterparty, document_type, document_number, payment_status,
            vat_mode, comment, created_at, updated_at
        )
        VALUES (
            :deal_id, :position_id, :linked_operation_id, :recurring_template_id, :operation_scope,
            :operation_type, :category, :amount_plan, :amount_fact, :operation_date_plan,
            :operation_date_fact, :counterparty, :document_type, :document_number, :payment_status,
            :vat_mode, :comment, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
        )
        """,
        {
            **operation,
            "deal_id": deal_id,
            "linked_operation_id": _integer(data.get("linked_operation_id")),
            "recurring_template_id": _integer(data.get("recurring_template_id")),
            "operation_scope": _text(operation_scope) or ("deal" if deal_id else "general"),
        },
    )
    return int(cursor.lastrowid)


def _finance_status(value: Any) -> str:
    status = str(value or "created").strip()
    if status not in FINANCE_STATUSES:
        raise ValueError(f"Unknown finance status: {status}")
    return status


def _finance_deal_row(connection, deal_id: int):
    return connection.execute("SELECT * FROM finance_deals WHERE id = ?", (int(deal_id),)).fetchone()


def _finance_deal_row_by_tender(connection, source: str, external_id: str):
    return connection.execute(
        "SELECT * FROM finance_deals WHERE source = ? AND external_id = ?",
        (source, external_id),
    ).fetchone()


def _position_rows(connection, deal_id: int) -> list[Any]:
    return connection.execute(
        "SELECT * FROM finance_positions WHERE deal_id = ? ORDER BY position_index, id",
        (deal_id,),
    ).fetchall()


def _operation_rows(connection, deal_id: int) -> list[Any]:
    return connection.execute(
        "SELECT * FROM finance_operations WHERE deal_id = ? ORDER BY created_at, id",
        (deal_id,),
    ).fetchall()


def _general_operation_rows(connection, filters: dict[str, str] | None = None) -> list[Any]:
    where, params = _finance_operations_where({**(filters or {}), "scope": "general"})
    return connection.execute(
        f"""
        SELECT *
        FROM finance_operations
        {where}
        ORDER BY COALESCE(operation_date_fact, operation_date_plan, created_at) DESC, id DESC
        """,
        params,
    ).fetchall()


def _finance_operations_where(filters: dict[str, str]) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    scope = str(filters.get("scope") or filters.get("operation_scope") or "").strip()
    if scope == "general":
        clauses.append("(deal_id IS NULL OR operation_scope = 'general')")
    elif scope == "deal":
        clauses.append("(deal_id IS NOT NULL AND COALESCE(operation_scope, 'deal') = 'deal')")
    operation_type = _text(filters.get("operation_type"))
    if operation_type:
        clauses.append("operation_type = ?")
        params.append(operation_type)
    category = _text(filters.get("category"))
    if category:
        clauses.append("category = ?")
        params.append(category)
    deal_id = _integer(filters.get("deal_id"))
    if deal_id:
        clauses.append("deal_id = ?")
        params.append(deal_id)
    period_start = _text(filters.get("period_start"))
    if period_start:
        clauses.append("COALESCE(operation_date_fact, operation_date_plan, created_at) >= ?")
        params.append(period_start)
    period_end = _text(filters.get("period_end"))
    if period_end:
        clauses.append("COALESCE(operation_date_fact, operation_date_plan, created_at) <= ?")
        params.append(period_end)
    return (f" WHERE {' AND '.join(clauses)}" if clauses else "", params)


def _deal_row_to_payload(row) -> dict[str, Any]:
    payload = dict(row)
    for key in (
        "contract_price_plan",
        "contract_price_confirmed",
        "contract_price_paid",
    ):
        payload[key] = _round_money(payload.get(key))
    for key in ("is_goods_supplied", "is_acceptance_signed", "is_payment_received"):
        payload[key] = bool(payload.get(key))
    return payload


def _position_row_to_payload(row) -> dict[str, Any]:
    payload = dict(row)
    payload["price_source"] = _json_object(payload.pop("price_source_json", None))
    return payload


def _operation_row_to_payload(row) -> dict[str, Any]:
    payload = dict(row)
    payload["amount_plan"] = _round_money(payload.get("amount_plan"))
    payload["amount_fact"] = _round_money(payload.get("amount_fact"))
    payload["operation_scope"] = payload.get("operation_scope") or ("deal" if payload.get("deal_id") else "general")
    return payload


def _ensure_default_finance_partners(connection) -> None:
    existing = connection.execute("SELECT COUNT(*) FROM finance_partners").fetchone()[0]
    if existing:
        return
    defaults = [("Партнер 1", 33.34), ("Партнер 2", 33.33), ("Партнер 3", 33.33)]
    connection.executemany(
        """
        INSERT INTO finance_partners (name, share_percent, is_active, created_at, updated_at)
        VALUES (?, ?, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """,
        defaults,
    )


def _partner_operation_payload(data: dict[str, Any]) -> dict[str, Any]:
    operation_type = str(data.get("operation_type") or "additional_investment").strip()
    if operation_type not in PARTNER_OPERATION_TYPES:
        raise ValueError(f"Unknown finance partner operation type: {operation_type}")
    return {
        "deal_id": _integer(data.get("deal_id")),
        "operation_type": operation_type,
        "amount": _money(data.get("amount")),
        "operation_date": _text(data.get("operation_date")),
        "document_type": _text(data.get("document_type")),
        "document_number": _text(data.get("document_number")),
        "comment": _text(data.get("comment")),
    }


def _partner_operation_row_to_payload(row) -> dict[str, Any]:
    payload = dict(row)
    payload["amount"] = _round_money(payload.get("amount"))
    return payload


def _partner_summary_payload(row, operation_rows: list[Any]) -> dict[str, Any]:
    operations = [
        _partner_operation_row_to_payload(operation)
        for operation in operation_rows
        if int(operation["partner_id"]) == int(row["id"])
    ]
    totals_by_type: dict[str, float] = defaultdict(float)
    for operation in operations:
        totals_by_type[str(operation["operation_type"])] += _money(operation["amount"])
    contributions = _round_money(totals_by_type["start_contribution"] + totals_by_type["additional_investment"])
    loans_in = _round_money(totals_by_type["partner_loan"])
    loans_repaid = _round_money(totals_by_type["loan_repayment"])
    personal_expenses = _round_money(totals_by_type["personal_expense"])
    reimbursements = _round_money(totals_by_type["reimbursement"])
    distributions = _round_money(totals_by_type["profit_distribution"])
    withdrawals = _round_money(totals_by_type["withdrawal"])
    balance = _round_money(
        contributions
        + loans_in
        + personal_expenses
        - loans_repaid
        - reimbursements
        - distributions
        - withdrawals
    )
    return {
        "id": int(row["id"]),
        "name": row["name"],
        "share_percent": _round_money(row["share_percent"]),
        "is_active": bool(row["is_active"]),
        "operations": operations,
        "totals": {
            "contributions": contributions,
            "loans_in": loans_in,
            "loans_repaid": loans_repaid,
            "personal_expenses": personal_expenses,
            "reimbursements": reimbursements,
            "profit_distributions": distributions,
            "withdrawals": withdrawals,
            "balance": balance,
        },
    }


def _partner_totals(partners: list[dict[str, Any]]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for partner in partners:
        for key, value in (partner.get("totals") or {}).items():
            totals[key] += _money(value)
    return {key: _round_money(value) for key, value in sorted(totals.items())}


def _tax_settings_payload(settings: dict[str, Any]) -> dict[str, Any]:
    payload = dict(settings)
    for key in (
        "usn_rate_percent",
        "fixed_contribution_amount",
        "additional_contribution_rate_percent",
        "additional_contribution_threshold",
        "nds_warning_threshold",
    ):
        payload[key] = _round_money(payload.get(key))
    payload["has_employees"] = bool(payload.get("has_employees"))
    return payload


def _snapshots_summary(row) -> dict[str, Any]:
    economics = _json_object(row["economics_snapshot_json"])
    decision = _json_object(row["decision_snapshot_json"])
    tender = _json_object(row["tender_snapshot_json"])
    return {
        "economics_status": economics.get("status"),
        "supplier_cost": economics.get("supplier_cost"),
        "estimated_total_cost": economics.get("estimated_total_cost"),
        "margin_percent": economics.get("margin_percent"),
        "decision_label": decision.get("label"),
        "snapshot_at": tender.get("snapshot_at"),
        "snapshot_trigger": tender.get("snapshot_trigger"),
    }


def _tax_year_from_row(row) -> int:
    year = _integer(row["tax_period_year"])
    if year:
        return year
    for key in ("payment_received_at", "payment_due_at", "created_at"):
        value = str(row[key] or "")
        year = _integer(value[:4])
        if year:
            return year
    return datetime.now(UTC).year


def _record_export(
    database_path: str | Path,
    kind: str,
    file_name: str,
    rows_count: int,
    period_start: str | None = None,
    period_end: str | None = None,
) -> None:
    TenderStore(database_path).initialize()
    with connect_database(database_path) as connection:
        ensure_finance_tables(connection)
        connection.execute(
            """
            INSERT INTO finance_import_exports (
                kind, period_start, period_end, file_name, status, rows_count, errors_json, created_at
            )
            VALUES (?, ?, ?, ?, 'ok', ?, '[]', CURRENT_TIMESTAMP)
            """,
            (kind, period_start, period_end, file_name, int(rows_count)),
        )


def _xlsx_response(file_name: str, sheets: dict[str, list[list[Any]]]) -> dict[str, Any]:
    return {
        "filename": file_name,
        "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "body": _build_xlsx(sheets),
    }


def _build_xlsx(sheets: dict[str, list[list[Any]]]) -> bytes:
    buffer = BytesIO()
    safe_sheets = {name[:31] or "Лист": rows for name, rows in sheets.items()}
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _content_types_xml(len(safe_sheets)))
        archive.writestr("_rels/.rels", _root_rels_xml())
        archive.writestr("xl/workbook.xml", _workbook_xml(list(safe_sheets)))
        archive.writestr("xl/_rels/workbook.xml.rels", _workbook_rels_xml(len(safe_sheets)))
        archive.writestr("xl/styles.xml", _styles_xml())
        for index, rows in enumerate(safe_sheets.values(), start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _worksheet_xml(rows))
    return buffer.getvalue()


def _content_types_xml(sheet_count: int) -> str:
    sheets = "".join(
        f'<Override PartName="/xl/worksheets/sheet{index}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for index in range(1, sheet_count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{sheets}</Types>"
    )


def _root_rels_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>'
    )


def _workbook_xml(sheet_names: list[str]) -> str:
    sheets = "".join(
        f'<sheet name="{escape(name)}" sheetId="{index}" r:id="rId{index}"/>'
        for index, name in enumerate(sheet_names, start=1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{sheets}</sheets></workbook>"
    )


def _workbook_rels_xml(sheet_count: int) -> str:
    rels = "".join(
        f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{index}.xml"/>'
        for index in range(1, sheet_count + 1)
    )
    rels += (
        f'<Relationship Id="rId{sheet_count + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{rels}</Relationships>"
    )


def _styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
        '</styleSheet>'
    )


def _worksheet_xml(rows: list[list[Any]]) -> str:
    max_width = max((len(row) for row in rows), default=1)
    cols = "".join(f'<col min="{index}" max="{index}" width="18" customWidth="1"/>' for index in range(1, max_width + 1))
    row_xml = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for column_index, value in enumerate(row, start=1):
            cells.append(_cell_xml(_cell_ref(row_index, column_index), value))
        row_xml.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<cols>{cols}</cols><sheetData>{''.join(row_xml)}</sheetData></worksheet>"
    )


def _cell_xml(ref: str, value: Any) -> str:
    if value is None:
        return f'<c r="{ref}"/>'
    if isinstance(value, bool):
        return f'<c r="{ref}" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return f'<c r="{ref}"><v>{float(value)}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'


def _cell_ref(row: int, column: int) -> str:
    letters = ""
    current = column
    while current:
        current, remainder = divmod(current - 1, 26)
        letters = chr(65 + remainder) + letters
    return f"{letters}{row}"


def _summary_rows(summary: dict[str, Any]) -> list[list[Any]]:
    return [
        ["Показатель", "Значение"],
        ["К получению", summary.get("receivables")],
        ["Получено", summary.get("revenue_paid")],
        ["Потрачено факт", summary.get("expenses_fact")],
        ["Общие расходы факт", summary.get("overhead_expenses_fact")],
        ["Ожидаемая чистая прибыль", summary.get("net_profit_expected")],
        ["Кассовая прибыль", summary.get("net_profit_cash")],
        ["Налоговый резерв", summary.get("tax_reserve_expected")],
        ["Партнерский баланс", (summary.get("partner_totals") or {}).get("balance")],
        ["Убыточные сделки", summary.get("loss_deals_count")],
    ]


def _deals_rows(details: list[dict[str, Any]]) -> list[list[Any]]:
    rows = [[
        "Код", "ID", "Закупка", "Заказчик", "Статус", "Сумма к оплате", "Получено",
        "Расходы факт", "Налоговый резерв", "Ожидаемая прибыль", "К получению",
    ]]
    for detail in details:
        deal = detail["deal"]
        summary = detail["calculated_summary"]
        rows.append([
            deal.get("deal_code"), deal["id"], deal["title"], deal["customer_name"], deal["finance_status"],
            summary["revenue_confirmed_or_expected"], summary["revenue_paid"], summary["expenses_fact"],
            summary["tax_reserve_expected"], summary["net_profit_expected"], summary["receivables"],
        ])
    return rows


def _positions_rows(details: list[dict[str, Any]]) -> list[list[Any]]:
    rows = [["ID сделки", "Позиция", "Товар", "Кол-во", "Ед.", "План", "Факт", "Поставщик", "Ссылка"]]
    for detail in details:
        for position in detail["positions"]:
            rows.append([
                detail["deal"]["id"], position["position_index"], position["product_name"],
                position["quantity_tender"], position["unit_tender"], position["total_cost_plan"],
                position["total_cost_fact"], position["supplier_name"], position["source_url"],
            ])
    return rows


def _operations_rows(details: list[dict[str, Any]], operation_type: str) -> list[list[Any]]:
    rows = [["ID сделки", "ID операции", "Категория", "План", "Факт", "Дата план", "Дата факт", "Контрагент", "Комментарий"]]
    for detail in details:
        for operation in detail["operations"]:
            if operation["operation_type"] != operation_type:
                continue
            rows.append([
                detail["deal"]["id"], operation["id"], operation["category"], operation["amount_plan"],
                operation["amount_fact"], operation["operation_date_plan"], operation["operation_date_fact"],
                operation["counterparty"], operation["comment"],
            ])
    return rows


def _expense_rows(details: list[dict[str, Any]]) -> list[list[Any]]:
    rows = [["ID сделки", "ID операции", "Тип", "Категория", "План", "Факт", "Контрагент", "Комментарий"]]
    for detail in details:
        for operation in detail["operations"]:
            if operation["operation_type"] == "income":
                continue
            rows.append([
                detail["deal"]["id"], operation["id"], operation["operation_type"], operation["category"],
                operation["amount_plan"], operation["amount_fact"], operation["counterparty"], operation["comment"],
            ])
    return rows


def _general_expense_rows(summary: dict[str, Any]) -> list[list[Any]]:
    rows = [["ID операции", "Тип", "Категория", "План", "Факт", "Дата план", "Дата факт", "Контрагент", "Документ", "Комментарий"]]
    for operation in summary.get("general_operations") or []:
        rows.append([
            operation.get("id"), operation.get("operation_type"), operation.get("category"),
            operation.get("amount_plan"), operation.get("amount_fact"),
            operation.get("operation_date_plan"), operation.get("operation_date_fact"),
            operation.get("counterparty"),
            " ".join(str(part) for part in (operation.get("document_type"), operation.get("document_number")) if part),
            operation.get("comment"),
        ])
    return rows


def _partner_rows(summary: dict[str, Any]) -> list[list[Any]]:
    rows = [["ID", "Партнер", "Активен", "Доля %", "Вложения", "Займы", "Компенсации", "Вывод", "Баланс"]]
    for partner in summary.get("partners") or []:
        totals = partner.get("totals") or {}
        rows.append([
            partner.get("id"), partner.get("name"), partner.get("is_active"), partner.get("share_percent"),
            totals.get("contributions"), totals.get("loans_in"), totals.get("reimbursements"),
            totals.get("withdrawals"), totals.get("balance"),
        ])
    return rows


def _partner_operation_rows(summary: dict[str, Any]) -> list[list[Any]]:
    rows = [["ID", "Партнер", "Тип", "ID сделки", "Сумма", "Дата", "Документ", "Комментарий"]]
    for partner in summary.get("partners") or []:
        for operation in partner.get("operations") or []:
            rows.append([
                operation.get("id"), partner.get("name"), operation.get("operation_type"),
                operation.get("deal_id"), operation.get("amount"), operation.get("operation_date"),
                " ".join(str(part) for part in (operation.get("document_type"), operation.get("document_number")) if part),
                operation.get("comment"),
            ])
    return rows


def _tax_rows(summary: dict[str, Any]) -> list[list[Any]]:
    return [
        ["Показатель", "Значение"],
        ["Оплаченный доход", summary.get("revenue_paid")],
        ["УСН к уплате по оплате", summary.get("tax_due_by_cash_income")],
        ["Фактически оплаченный налог", summary.get("actual_tax_paid")],
        ["Отклонение налога", _round_money(_money(summary.get("tax_due_by_cash_income")) - _money(summary.get("actual_tax_paid")))],
        ["Налоговый резерв по ожиданию", summary.get("tax_reserve_expected")],
        ["Оценка взносов", summary.get("estimated_contributions")],
        ["Комментарий", summary.get("tax_note")],
    ]


def _plan_fact_rows(details: list[dict[str, Any]]) -> list[list[Any]]:
    rows = [["ID сделки", "Закупка", "План доход", "Факт доход", "План расход", "Факт расход"]]
    for detail in details:
        summary = detail["calculated_summary"]
        rows.append([
            detail["deal"]["id"], detail["deal"]["title"], summary["revenue_expected"],
            summary["revenue_paid"], summary["expenses_plan"], summary["expenses_fact"],
        ])
    return rows


def _receivables_rows(details: list[dict[str, Any]]) -> list[list[Any]]:
    rows = [["ID сделки", "Закупка", "Заказчик", "К получению", "Дата оплаты"]]
    for detail in details:
        receivables = _money(detail["calculated_summary"].get("receivables"))
        if receivables <= 0:
            continue
        rows.append([
            detail["deal"]["id"], detail["deal"]["title"], detail["deal"]["customer_name"],
            receivables, detail["deal"]["payment_due_at"],
        ])
    return rows


def _loss_rows(deals: list[dict[str, Any]]) -> list[list[Any]]:
    rows = [["ID сделки", "Закупка", "Заказчик", "Ожидаемая прибыль"]]
    for deal in deals:
        rows.append([
            deal["id"], deal["title"], deal["customer_name"],
            deal["calculated_summary"]["net_profit_expected"],
        ])
    return rows


def _empty_summary_totals() -> dict[str, float]:
    return {
        "revenue_expected": 0.0,
        "revenue_confirmed": 0.0,
        "revenue_paid": 0.0,
        "revenue_confirmed_or_expected": 0.0,
        "expenses_plan": 0.0,
        "expenses_fact": 0.0,
        "expenses_mixed": 0.0,
        "gross_profit_expected": 0.0,
        "gross_profit_fact": 0.0,
        "tax_reserve_expected": 0.0,
        "tax_due_by_cash_income": 0.0,
        "estimated_contributions": 0.0,
        "overhead_expenses_plan": 0.0,
        "overhead_expenses_fact": 0.0,
        "overhead_expenses_mixed": 0.0,
        "actual_tax_paid": 0.0,
        "net_profit_expected": 0.0,
        "net_profit_cash": 0.0,
        "receivables": 0.0,
    }


def _empty_money_bucket() -> dict[str, float]:
    return {
        "revenue_expected": 0.0,
        "revenue_paid": 0.0,
        "expenses_fact": 0.0,
        "net_profit_expected": 0.0,
        "receivables": 0.0,
    }


def _add_to_bucket(bucket: dict[str, float], summary: dict[str, Any]) -> None:
    for key in bucket:
        bucket[key] += _money(summary.get(key))


def _sorted_buckets(buckets: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    return [
        {"period": key, **{name: _round_money(value) for name, value in values.items()}}
        for key, values in sorted(buckets.items())
    ]


def _rounded_summary_totals(totals: dict[str, float]) -> dict[str, float]:
    return {key: _round_money(value) for key, value in totals.items()}


def _month_key(value: Any) -> str:
    text = str(value or "")
    return text[:7] if len(text) >= 7 else "без даты"


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(str(value).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _money(value: Any) -> float:
    number = _number(value)
    return _round_money(number or 0.0)


def _round_money(value: Any) -> float:
    number = _number(value)
    return round(number or 0.0, 2)


def _per_unit(total: float, quantity: float | None) -> float:
    if not quantity or quantity <= 0:
        return 0.0
    return _round_money(total / quantity)


def _integer(value: Any, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def _text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _truthy(value: Any) -> bool:
    return str(value).casefold() in {"1", "true", "yes", "on", "да"} or value is True


def _json_dumps(value: Any) -> str:
    return json.dumps(value if value is not None else {}, ensure_ascii=False, sort_keys=True)


def _json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or not value.strip():
        return {}
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}
