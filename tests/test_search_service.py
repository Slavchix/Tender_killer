from __future__ import annotations

from tender_killer import search_service
from tender_killer.pipeline import PipelineStats
from tender_killer.search_service import run_search_payload


def test_run_search_payload_passes_site_filter_collection_to_runner():
    class FakeSettings:
        telegram_bot_token = "token"
        telegram_chat_id = "123"

    captured = {}

    def fake_runner(settings, collection):
        captured["settings"] = settings
        captured["profile"] = collection.active_profiles()[0].profile
        return PipelineStats(
            fetched=3,
            saved=2,
            matched=1,
            matched_new=1,
            matched_existing=0,
            notified=0,
            failed_sources=1,
            failed_source_names=("mosreg_market",),
            failed_source_errors=("mosreg_market: timeout",),
            source_counts=(("moscow_supplier_portal", 1),),
            law_counts=(("44-ФЗ", 1),),
            region_counts=(("Москва", 1),),
        )

    payload = run_search_payload(
        FakeSettings(),
        fake_runner,
        {"filters": {"source": "moscow_supplier_portal", "status": "active", "q": "paper"}},
    )

    assert payload["ok"] is True
    assert payload["notifications_enabled"] is True
    assert payload["stats"]["fetched"] == 3
    assert payload["stats"]["matched_new"] == 1
    assert payload["stats"]["source_counts"] == [{"value": "moscow_supplier_portal", "count": 1}]
    assert payload["stats"]["law_counts"] == [{"value": "44-ФЗ", "count": 1}]
    assert payload["stats"]["region_counts"] == [{"value": "Москва", "count": 1}]
    assert payload["stats"]["failed_source_names"] == ["mosreg_market"]
    assert captured["settings"].telegram_bot_token == "token"
    assert captured["profile"].sources == ("moscow",)
    assert captured["profile"].keywords == ("paper",)


def test_run_search_payload_disables_saved_active_refresh_by_default(monkeypatch):
    class FakeSettings:
        telegram_bot_token = ""
        telegram_chat_id = ""
        database_path = "unused.sqlite"
        dry_run = True
        source_incremental_overlap_minutes = 60

    captured = {}

    class FakePipeline:
        def __init__(self, **kwargs):
            captured["refresh_saved_active_tenders"] = kwargs["refresh_saved_active_tenders"]

        def run(self):
            return PipelineStats()

    monkeypatch.setattr(search_service, "TenderPipeline", FakePipeline)
    monkeypatch.setattr(search_service, "build_adapters_for_collection", lambda collection, settings: [])

    payload = search_service.run_search_payload(FakeSettings(), filters_payload={"filters": {"source": "moscow"}})

    assert payload["ok"] is True
    assert captured["refresh_saved_active_tenders"] is False
