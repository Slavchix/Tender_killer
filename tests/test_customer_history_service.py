from __future__ import annotations

from tender_killer.customer_history_service import build_customer_history_profile
from tender_killer.models import Tender
from tender_killer.storage import TenderStore


def test_build_customer_history_profile_matches_by_inn_and_summarizes_history(tmp_path):
    store = TenderStore(tmp_path / "tenders.sqlite")
    store.initialize()
    for index, (title, price, applications) in enumerate(
        (
            ("Поставка бумаги А4", 100000.0, 0),
            ("Поставка бумаги офисной", 120000.0, 2),
            ("Поставка картриджей", 300000.0, 0),
        ),
        start=1,
    ):
        store.upsert_tender(
            Tender(
                source="mosreg_market",
                external_id=f"old-{index}",
                url=f"https://example.test/old-{index}",
                title=title,
                customer="School",
                price=price,
                status="Завершена",
                raw_payload={
                    "customers": [{"inn": "5047152960"}],
                    "ApplicationsCount": applications,
                },
            )
        )
    current = Tender(
        source="mosreg_market",
        external_id="current",
        url="https://example.test/current",
        title="Поставка бумаги для офиса",
        customer="Another stored name",
        price=150000.0,
        status="Прием предложений",
        raw_payload={"customers": [{"inn": "5047152960"}]},
    )
    store.upsert_tender(current)

    profile = build_customer_history_profile(
        store.database_path,
        {
            "source": current.source,
            "external_id": current.external_id,
            "title": current.title,
            "customer": current.customer,
            "customer_inn": "5047152960",
            "price": current.price,
            "raw_payload": current.raw_payload,
        },
    )

    assert profile["version"] == 1
    assert profile["status"] == "ready"
    assert profile["identity"]["basis"] == "customer_inn"
    assert profile["total"] == 3
    assert profile["loaded_count"] == 3
    assert profile["summary"]["median_price"] == 120000.0
    assert profile["summary"]["no_participants_count"] == 2
    assert profile["summary"]["current_to_median_delta_percent"] == 25.0
    assert profile["similar"][0]["title"] == "Поставка бумаги офисной"
    assert profile["recent"][0]["url"] == "https://example.test/old-3"


def test_build_customer_history_profile_falls_back_to_customer_name(tmp_path):
    store = TenderStore(tmp_path / "tenders.sqlite")
    store.initialize()
    store.upsert_tender(
        Tender(
            source="moscow_supplier_portal",
            external_id="old",
            url="https://example.test/old",
            title="Поставка табличек",
            customer="ГБУ Школа",
            price=50000.0,
            raw_payload={},
        )
    )

    profile = build_customer_history_profile(
        store.database_path,
        {
            "source": "mosreg_market",
            "external_id": "current",
            "title": "Поставка табличек",
            "customer": "ГБУ Школа",
            "price": 60000.0,
            "raw_payload": {},
        },
    )

    assert profile["status"] == "ready"
    assert profile["identity"]["basis"] == "customer_name"
    assert profile["total"] == 1
    assert profile["recent"][0]["external_id"] == "old"
