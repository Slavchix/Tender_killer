from __future__ import annotations

import sqlite3


def initialize_schema(connection: sqlite3.Connection) -> None:
    ensure_tenders_table(connection)
    ensure_price_snapshots_table(connection)
    ensure_notifications_table(connection)
    ensure_items_table(connection)
    ensure_workflow_table(connection)
    ensure_documents_table(connection)
    ensure_analysis_table(connection)
    ensure_analysis_history_table(connection)
    ensure_product_profiles_table(connection)
    ensure_price_candidates_table(connection)
    ensure_price_book_entries_table(connection)
    ensure_price_discovery_jobs_table(connection)
    ensure_source_runs_table(connection)
    ensure_finance_tables(connection)
    ensure_app_state_table(connection)


def ensure_tenders_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tenders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            url TEXT NOT NULL,
            title TEXT NOT NULL,
            customer TEXT,
            region TEXT,
            price REAL,
            currency TEXT NOT NULL,
            status TEXT,
            status_normalized TEXT,
            published_at TEXT,
            deadline_at TEXT,
            delivery_place TEXT,
            law TEXT,
            region_code TEXT,
            source_family TEXT,
            procedure_type TEXT,
            legal_method TEXT,
            platform_mechanism TEXT,
            procedure_group TEXT,
            procedure_display_label TEXT,
            procedure_confidence REAL,
            procedure_classification_json TEXT,
            customer_inn TEXT,
            category TEXT,
            okpd2 TEXT,
            documents_json TEXT NOT NULL,
            raw_payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(source, external_id)
        )
        """
    )
    ensure_tender_normalized_columns(connection)
    ensure_tender_customer_history_indexes(connection)


def ensure_price_snapshots_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tender_price_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            price_kind TEXT NOT NULL,
            price REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'RUB',
            observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            raw_payload_json TEXT NOT NULL DEFAULT '{}',
            FOREIGN KEY (source, external_id) REFERENCES tenders(source, external_id)
                ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_tender_price_snapshots_lookup
        ON tender_price_snapshots(source, external_id, price_kind, observed_at)
        """
    )


def ensure_notifications_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS notifications (
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            notified_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (source, external_id)
        )
        """
    )


def ensure_items_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tender_items (
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            position_index INTEGER NOT NULL,
            name TEXT NOT NULL,
            details TEXT,
            quantity REAL,
            unit TEXT,
            unit_price REAL,
            total_price REAL,
            okpd2 TEXT,
            classifier_code TEXT,
            classifier_type TEXT,
            raw_payload_json TEXT NOT NULL,
            PRIMARY KEY (source, external_id, position_index),
            FOREIGN KEY (source, external_id) REFERENCES tenders(source, external_id)
                ON DELETE CASCADE
        )
        """
    )
    ensure_item_classifier_columns(connection)


def ensure_workflow_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tender_workflow (
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            workflow_status TEXT NOT NULL DEFAULT 'new',
            workflow_note TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (source, external_id)
        )
        """
    )


def ensure_documents_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tender_documents (
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            document_index INTEGER NOT NULL,
            name TEXT,
            document_type TEXT,
            url TEXT NOT NULL,
            source_document_id TEXT,
            local_path TEXT,
            downloaded_at TEXT,
            text_status TEXT NOT NULL DEFAULT 'pending',
            text_content TEXT,
            text_extracted_at TEXT,
            text_error TEXT,
            raw_payload_json TEXT NOT NULL,
            PRIMARY KEY (source, external_id, url),
            FOREIGN KEY (source, external_id) REFERENCES tenders(source, external_id)
                ON DELETE CASCADE
        )
        """
    )
    ensure_document_text_columns(connection)


def ensure_analysis_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tender_analysis (
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            summary TEXT NOT NULL,
            requirements_json TEXT NOT NULL,
            risks_json TEXT NOT NULL,
            red_flags_json TEXT NOT NULL,
            recommended_status TEXT NOT NULL,
            confidence REAL NOT NULL,
            raw_payload_json TEXT NOT NULL,
            analyzed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (source, external_id),
            FOREIGN KEY (source, external_id) REFERENCES tenders(source, external_id)
                ON DELETE CASCADE
        )
        """
    )


def ensure_analysis_history_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tender_analysis_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            run_number INTEGER NOT NULL,
            analyzed_at TEXT NOT NULL,
            status TEXT NOT NULL,
            confidence REAL NOT NULL,
            summary TEXT NOT NULL,
            snapshot_json TEXT NOT NULL,
            changes_json TEXT NOT NULL,
            FOREIGN KEY (source, external_id) REFERENCES tenders(source, external_id)
                ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_tender_analysis_history_lookup
        ON tender_analysis_history(source, external_id, run_number DESC)
        """
    )


def ensure_product_profiles_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS product_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_source TEXT NOT NULL,
            tender_external_id TEXT NOT NULL,
            position_index INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            normalized_name TEXT,
            details TEXT,
            category TEXT,
            quantity REAL,
            unit TEXT,
            unit_price REAL,
            total_price REAL,
            okpd2 TEXT,
            classifier_code TEXT,
            classifier_type TEXT,
            classifiers_json TEXT NOT NULL,
            required_characteristics_json TEXT NOT NULL,
            standards_json TEXT NOT NULL,
            cert_documents_json TEXT NOT NULL,
            fulfillment_requirements_json TEXT NOT NULL,
            brand_model_json TEXT NOT NULL,
            origin_country_requirements_json TEXT NOT NULL,
            search_phrases_json TEXT NOT NULL,
            stop_words_json TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            profile_status TEXT NOT NULL,
            confidence REAL,
            source TEXT,
            raw_payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(tender_source, tender_external_id, position_index)
        )
        """
    )
    ensure_product_profile_columns(connection)


def ensure_source_runs_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS source_runs (
            source TEXT NOT NULL PRIMARY KEY,
            last_success_at TEXT,
            last_seen_published_at TEXT,
            last_error_at TEXT,
            last_error TEXT,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    ensure_source_run_columns(connection)


def ensure_price_candidates_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS price_candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_source TEXT NOT NULL,
            tender_external_id TEXT NOT NULL,
            position_index INTEGER NOT NULL,
            origin TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            provider TEXT,
            product_name TEXT,
            supplier_name TEXT,
            source_url TEXT,
            source_query TEXT,
            source_kind TEXT,
            unit_price REAL,
            currency TEXT NOT NULL DEFAULT 'RUB',
            vat_mode TEXT,
            availability TEXT,
            offer_status TEXT,
            review_status TEXT NOT NULL DEFAULT 'pending',
            confidence TEXT,
            confidence_reasons_json TEXT NOT NULL DEFAULT '[]',
            match_reasons_json TEXT NOT NULL DEFAULT '[]',
            supplier_option_index INTEGER,
            observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT,
            raw_payload_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(tender_source, tender_external_id, position_index, fingerprint)
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_price_candidates_profile
        ON price_candidates(tender_source, tender_external_id, position_index, review_status, confidence)
        """
    )


def ensure_price_book_entries_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS price_book_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fingerprint TEXT NOT NULL UNIQUE,
            provider TEXT,
            product_name TEXT NOT NULL,
            supplier_name TEXT,
            normalized_name TEXT,
            tokens_json TEXT NOT NULL DEFAULT '[]',
            unit TEXT,
            unit_price REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'RUB',
            vat_mode TEXT,
            availability TEXT,
            delivery_note TEXT,
            source_url TEXT,
            source_kind TEXT,
            source_query TEXT,
            source_tender_source TEXT,
            source_tender_external_id TEXT,
            source_position_index INTEGER,
            source_candidate_id INTEGER,
            quality_status TEXT,
            confidence TEXT,
            pricing_passport_json TEXT NOT NULL DEFAULT '{}',
            raw_payload_json TEXT NOT NULL DEFAULT '{}',
            observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            confirmed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            entry_status TEXT NOT NULL DEFAULT 'active',
            archived_at TEXT,
            archive_reason TEXT,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    columns = _columns(connection, "price_book_entries")
    for column, definition in {
        "entry_status": "TEXT NOT NULL DEFAULT 'active'",
        "archived_at": "TEXT",
        "archive_reason": "TEXT",
    }.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE price_book_entries ADD COLUMN {column} {definition}")
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_price_book_entries_lookup
        ON price_book_entries(entry_status, normalized_name, unit, updated_at DESC)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_price_book_entries_source
        ON price_book_entries(source_tender_source, source_tender_external_id, source_position_index)
        """
    )


def ensure_price_discovery_jobs_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS price_discovery_jobs (
            job_id TEXT NOT NULL PRIMARY KEY,
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            status TEXT NOT NULL,
            total_profiles INTEGER NOT NULL DEFAULT 0,
            searched_count INTEGER NOT NULL DEFAULT 0,
            limited_count INTEGER NOT NULL DEFAULT 0,
            partial INTEGER NOT NULL DEFAULT 0,
            positions_json TEXT NOT NULL DEFAULT '[]',
            result_json TEXT,
            error TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            owner_token TEXT NOT NULL DEFAULT ''
        )
        """
    )
    columns = {row[1] for row in connection.execute("PRAGMA table_info(price_discovery_jobs)").fetchall()}
    if "owner_token" not in columns:
        connection.execute("ALTER TABLE price_discovery_jobs ADD COLUMN owner_token TEXT NOT NULL DEFAULT ''")
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_price_discovery_jobs_tender_status
        ON price_discovery_jobs(source, external_id, status, updated_at DESC)
        """
    )


def ensure_app_state_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS app_state (
            key TEXT NOT NULL PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def ensure_finance_tables(connection: sqlite3.Connection) -> None:
    ensure_finance_deals_table(connection)
    ensure_finance_positions_table(connection)
    ensure_finance_operations_table(connection)
    ensure_finance_tax_settings_table(connection)
    ensure_finance_categories_table(connection)
    ensure_finance_recurring_templates_table(connection)
    ensure_finance_partners_table(connection)
    ensure_finance_partner_operations_table(connection)
    ensure_finance_monthly_closures_table(connection)
    ensure_finance_import_exports_table(connection)


def ensure_finance_deals_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_deals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deal_code TEXT,
            source TEXT NOT NULL,
            external_id TEXT NOT NULL,
            title TEXT,
            customer_name TEXT,
            customer_inn TEXT,
            source_family TEXT,
            procedure_type TEXT,
            workflow_status TEXT,
            finance_status TEXT NOT NULL DEFAULT 'created',
            contract_price_plan REAL DEFAULT 0,
            contract_price_confirmed REAL DEFAULT 0,
            contract_price_paid REAL DEFAULT 0,
            revenue_recognized_at TEXT,
            supply_date TEXT,
            acceptance_date TEXT,
            payment_due_at TEXT,
            payment_received_at TEXT,
            is_goods_supplied INTEGER DEFAULT 0,
            is_acceptance_signed INTEGER DEFAULT 0,
            is_payment_received INTEGER DEFAULT 0,
            tax_system TEXT DEFAULT 'usn_income',
            tax_period_year INTEGER,
            notes TEXT,
            economics_snapshot_json TEXT,
            decision_snapshot_json TEXT,
            tender_snapshot_json TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            closed_at TEXT,
            UNIQUE(source, external_id),
            UNIQUE(deal_code)
        )
        """
    )
    _ensure_finance_deal_columns(connection)
    _ensure_finance_deal_codes(connection)
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_finance_deals_deal_code
        ON finance_deals(deal_code)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_deals_status_payment
        ON finance_deals(finance_status, payment_due_at, updated_at DESC)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_deals_customer
        ON finance_deals(customer_inn, customer_name)
        """
    )


def _ensure_finance_deal_columns(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "finance_deals")
    for column, definition in {
        "deal_code": "TEXT",
        "supply_date": "TEXT",
        "acceptance_date": "TEXT",
    }.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE finance_deals ADD COLUMN {column} {definition}")


def _ensure_finance_deal_codes(connection: sqlite3.Connection) -> None:
    rows = connection.execute(
        """
        SELECT id, tax_period_year, created_at
        FROM finance_deals
        WHERE deal_code IS NULL OR deal_code = ''
        ORDER BY id
        """
    ).fetchall()
    for row in rows:
        year = _finance_deal_code_year(row["tax_period_year"], row["created_at"])
        connection.execute(
            "UPDATE finance_deals SET deal_code = ? WHERE id = ?",
            (f"TK-{year}-{int(row['id']):03d}", int(row["id"])),
        )


def _finance_deal_code_year(tax_period_year: object, created_at: object) -> str:
    year = str(tax_period_year or "")[:4]
    if year.isdigit():
        return year
    created_year = str(created_at or "")[:4]
    return created_year if created_year.isdigit() else "2026"


def ensure_finance_positions_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deal_id INTEGER NOT NULL,
            position_index INTEGER,
            product_name TEXT,
            quantity_tender REAL,
            unit_tender TEXT,
            quantity_purchase REAL,
            unit_purchase TEXT,
            pack_quantity REAL,
            unit_cost_plan REAL DEFAULT 0,
            logistics_per_unit_plan REAL DEFAULT 0,
            documents_per_unit_plan REAL DEFAULT 0,
            other_per_unit_plan REAL DEFAULT 0,
            total_cost_plan REAL DEFAULT 0,
            unit_cost_fact REAL DEFAULT 0,
            logistics_per_unit_fact REAL DEFAULT 0,
            documents_per_unit_fact REAL DEFAULT 0,
            other_per_unit_fact REAL DEFAULT 0,
            total_cost_fact REAL DEFAULT 0,
            supplier_name TEXT,
            source_url TEXT,
            price_source_json TEXT,
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (deal_id) REFERENCES finance_deals(id) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_positions_deal
        ON finance_positions(deal_id, position_index)
        """
    )


def ensure_finance_operations_table(connection: sqlite3.Connection) -> None:
    _create_finance_operations_table(connection)
    if _finance_operations_deal_id_is_not_null(connection):
        _rebuild_finance_operations_nullable_deal(connection)
    _ensure_finance_operation_columns(connection)
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_operations_deal
        ON finance_operations(deal_id, operation_type, category)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_operations_scope
        ON finance_operations(operation_scope, operation_type, category)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_operations_dates
        ON finance_operations(operation_date_fact, operation_date_plan)
        """
    )


def _create_finance_operations_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_operations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deal_id INTEGER,
            position_id INTEGER,
            linked_operation_id INTEGER,
            recurring_template_id INTEGER,
            operation_scope TEXT DEFAULT 'deal',
            operation_type TEXT NOT NULL,
            category TEXT NOT NULL,
            amount_plan REAL DEFAULT 0,
            amount_fact REAL DEFAULT 0,
            operation_date_plan TEXT,
            operation_date_fact TEXT,
            counterparty TEXT,
            document_type TEXT,
            document_number TEXT,
            payment_status TEXT DEFAULT 'planned',
            vat_mode TEXT,
            comment TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (deal_id) REFERENCES finance_deals(id) ON DELETE CASCADE,
            FOREIGN KEY (position_id) REFERENCES finance_positions(id) ON DELETE SET NULL,
            FOREIGN KEY (linked_operation_id) REFERENCES finance_operations(id) ON DELETE SET NULL
        )
        """
    )


def _finance_operations_deal_id_is_not_null(connection: sqlite3.Connection) -> bool:
    for row in connection.execute("PRAGMA table_info(finance_operations)").fetchall():
        if row[1] == "deal_id":
            return bool(row[3])
    return False


def _rebuild_finance_operations_nullable_deal(connection: sqlite3.Connection) -> None:
    legacy_table = "finance_operations_legacy_not_null"
    connection.execute(f"DROP TABLE IF EXISTS {legacy_table}")
    connection.execute(f"ALTER TABLE finance_operations RENAME TO {legacy_table}")
    _create_finance_operations_table(connection)
    connection.execute(
        """
        INSERT INTO finance_operations (
            id, deal_id, position_id, operation_type, category, amount_plan, amount_fact,
            operation_date_plan, operation_date_fact, counterparty, document_type,
            document_number, payment_status, vat_mode, comment, created_at, updated_at,
            operation_scope
        )
        SELECT
            id, deal_id, position_id, operation_type, category, amount_plan, amount_fact,
            operation_date_plan, operation_date_fact, counterparty, document_type,
            document_number, payment_status, vat_mode, comment, created_at, updated_at,
            CASE WHEN deal_id IS NULL THEN 'general' ELSE 'deal' END
        FROM finance_operations_legacy_not_null
        """
    )
    connection.execute(f"DROP TABLE IF EXISTS {legacy_table}")


def _ensure_finance_operation_columns(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "finance_operations")
    definitions = {
        "linked_operation_id": "INTEGER",
        "recurring_template_id": "INTEGER",
        "operation_scope": "TEXT DEFAULT 'deal'",
    }
    for column, definition in definitions.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE finance_operations ADD COLUMN {column} {definition}")
    connection.execute(
        """
        UPDATE finance_operations
        SET operation_scope = CASE WHEN deal_id IS NULL THEN 'general' ELSE 'deal' END
        WHERE operation_scope IS NULL OR operation_scope = ''
        """
    )


def ensure_finance_tax_settings_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_tax_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER NOT NULL UNIQUE,
            tax_system TEXT DEFAULT 'usn_income',
            usn_rate_percent REAL DEFAULT 6,
            fixed_contribution_amount REAL DEFAULT 0,
            additional_contribution_rate_percent REAL DEFAULT 1,
            additional_contribution_threshold REAL DEFAULT 300000,
            has_employees INTEGER DEFAULT 0,
            tax_reduction_mode TEXT DEFAULT 'ip_without_employees',
            nds_warning_threshold REAL DEFAULT 20000000,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def ensure_finance_categories_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_type TEXT NOT NULL,
            code TEXT NOT NULL,
            label TEXT NOT NULL,
            is_system INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(category_type, code)
        )
        """
    )
    for category_type, code, label in _finance_category_seed_rows():
        connection.execute(
            """
            INSERT OR IGNORE INTO finance_categories (
                category_type, code, label, is_system, is_active, created_at, updated_at
            )
            VALUES (?, ?, ?, 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (category_type, code, label),
        )


def ensure_finance_recurring_templates_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_recurring_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            amount REAL DEFAULT 0,
            frequency TEXT DEFAULT 'once',
            next_due_date TEXT,
            counterparty TEXT,
            comment TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def ensure_finance_partners_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_partners (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            share_percent REAL DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def ensure_finance_partner_operations_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_partner_operations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            partner_id INTEGER NOT NULL,
            deal_id INTEGER,
            operation_type TEXT NOT NULL,
            amount REAL DEFAULT 0,
            operation_date TEXT,
            document_type TEXT,
            document_number TEXT,
            comment TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (partner_id) REFERENCES finance_partners(id) ON DELETE CASCADE,
            FOREIGN KEY (deal_id) REFERENCES finance_deals(id) ON DELETE SET NULL
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_finance_partner_operations_partner
        ON finance_partner_operations(partner_id, operation_type, operation_date)
        """
    )


def ensure_finance_monthly_closures_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_monthly_closures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            period_key TEXT NOT NULL UNIQUE,
            status TEXT DEFAULT 'open',
            reviewed_at TEXT,
            comment TEXT,
            checklist_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def ensure_finance_import_exports_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS finance_import_exports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            period_start TEXT,
            period_end TEXT,
            file_name TEXT,
            status TEXT,
            rows_count INTEGER DEFAULT 0,
            errors_json TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def _finance_category_seed_rows() -> list[tuple[str, str, str]]:
    return [
        ("direct_expense", "goods", "Закупка товара"),
        ("direct_expense", "logistics", "Доставка"),
        ("direct_expense", "unloading", "Разгрузка"),
        ("direct_expense", "lifting", "Подъем"),
        ("direct_expense", "packaging", "Упаковка"),
        ("direct_expense", "certification", "Сертификация"),
        ("direct_expense", "documents", "Документы"),
        ("direct_expense", "bank_fee", "Комиссия банка"),
        ("direct_expense", "platform_fee", "Комиссия площадки"),
        ("direct_expense", "contract_security", "Обеспечение исполнения"),
        ("direct_expense", "independent_guarantee", "Независимая гарантия"),
        ("direct_expense", "replacement", "Возврат или замена товара"),
        ("direct_expense", "penalty", "Штрафы и пени"),
        ("direct_expense", "risk_reserve", "Резерв риска"),
        ("direct_expense", "other", "Прочее"),
        ("overhead", "tender_killer_development", "Разработка Tender Killer"),
        ("overhead", "bank_service", "Обслуживание банка"),
        ("overhead", "accounting", "Бухгалтерия"),
        ("overhead", "electronic_signature", "Электронная подпись"),
        ("overhead", "server", "Сервер"),
        ("overhead", "domain", "Домен"),
        ("overhead", "communications", "Связь"),
        ("overhead", "software", "Программные подписки"),
        ("overhead", "legal", "Юридические услуги"),
        ("overhead", "advertising", "Реклама"),
        ("overhead", "office", "Офис"),
        ("overhead", "other_overhead", "Прочие административные расходы"),
    ]


def ensure_document_text_columns(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "tender_documents")
    for column, definition in {
        "text_content": "TEXT",
        "text_extracted_at": "TEXT",
        "text_error": "TEXT",
    }.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE tender_documents ADD COLUMN {column} {definition}")


def ensure_item_classifier_columns(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "tender_items")
    for column in ("classifier_code", "classifier_type"):
        if column not in columns:
            connection.execute(f"ALTER TABLE tender_items ADD COLUMN {column} TEXT")


def ensure_product_profile_columns(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "product_profiles")
    definitions = {
        "id": "INTEGER",
        "normalized_name": "TEXT",
        "details": "TEXT",
        "category": "TEXT",
        "quantity": "REAL",
        "unit": "TEXT",
        "unit_price": "REAL",
        "total_price": "REAL",
        "okpd2": "TEXT",
        "classifier_code": "TEXT",
        "classifier_type": "TEXT",
        "classifiers_json": "TEXT NOT NULL DEFAULT '[]'",
        "required_characteristics_json": "TEXT NOT NULL DEFAULT '[]'",
        "standards_json": "TEXT NOT NULL DEFAULT '[]'",
        "cert_documents_json": "TEXT NOT NULL DEFAULT '[]'",
        "fulfillment_requirements_json": "TEXT NOT NULL DEFAULT '[]'",
        "brand_model_json": "TEXT NOT NULL DEFAULT '[]'",
        "origin_country_requirements_json": "TEXT NOT NULL DEFAULT '[]'",
        "search_phrases_json": "TEXT NOT NULL DEFAULT '[]'",
        "stop_words_json": "TEXT NOT NULL DEFAULT '[]'",
        "evidence_json": "TEXT NOT NULL DEFAULT '[]'",
        "profile_status": "TEXT NOT NULL DEFAULT 'draft'",
        "confidence": "REAL NOT NULL DEFAULT 0",
        "source": "TEXT NOT NULL DEFAULT 'item'",
        "raw_payload_json": "TEXT NOT NULL DEFAULT '{}'",
        "created_at": "TEXT NOT NULL DEFAULT ''",
        "updated_at": "TEXT NOT NULL DEFAULT ''",
    }
    for column, definition in definitions.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE product_profiles ADD COLUMN {column} {definition}")


def ensure_tender_normalized_columns(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "tenders")
    definitions = {
        "law": "TEXT",
        "status_normalized": "TEXT",
        "region_code": "TEXT",
        "source_family": "TEXT",
        "procedure_type": "TEXT",
        "legal_method": "TEXT",
        "platform_mechanism": "TEXT",
        "procedure_group": "TEXT",
        "procedure_display_label": "TEXT",
        "procedure_confidence": "REAL",
        "procedure_classification_json": "TEXT",
        "customer_inn": "TEXT",
    }
    for column, definition in definitions.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE tenders ADD COLUMN {column} {definition}")


def ensure_tender_customer_history_indexes(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "tenders")
    if {"customer_inn", "updated_at"}.issubset(columns):
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_tenders_customer_inn_updated
            ON tenders(customer_inn, updated_at)
            """
        )
    if {"customer", "updated_at"}.issubset(columns):
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_tenders_customer_name_updated
            ON tenders(customer COLLATE NOCASE, updated_at)
            """
        )


def ensure_source_run_columns(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "source_runs")
    definitions = {
        "last_success_at": "TEXT",
        "last_seen_published_at": "TEXT",
        "last_error_at": "TEXT",
        "last_error": "TEXT",
        "updated_at": "TEXT NOT NULL DEFAULT ''",
    }
    for column, definition in definitions.items():
        if column not in columns:
            connection.execute(f"ALTER TABLE source_runs ADD COLUMN {column} {definition}")


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {str(row["name"]) for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
