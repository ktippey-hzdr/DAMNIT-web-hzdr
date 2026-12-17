"""DAMNIT with damaged files: one bad file must not stop the other campaigns.

Each input the multi-campaign build and the web API read is emptied, cut off or
overwritten in turn. What must hold: the rest is still built and served, nothing
a person decided is lost, and the log names the file.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from damnit_api.consumer import kafka
from damnit_api.consumer.kafka import KafkaSpoolConsumer, deserialize_value
from damnit_api.consumer.spool import SpoolConfig, _load_staged_identities
from damnit_api.main import create_app
from damnit_api.metadata.hzdr_event import UNASSIGNED_EXPERIMENT_ID
from damnit_api.metadata.hzdr_nexus import (
    append_experiment_ruling,
    append_review_decision,
    load_experiment_rulings,
    load_review_decisions,
    review_sidecar_path,
)
from damnit_api.metadata.hzdr_sources import clear_sources_cache
from damnit_api.shared.settings import settings

from .test_hzdr_multi_campaign import (
    OTHER,
    RADBIO,
    Site,
    _no_scicat,  # noqa: F401  (autouse: never post to SciCat)
    run_builder,
    trigger,
    write_export,
)


class TopicPartition(NamedTuple):
    topic: str
    partition: int


DAMAGE = {
    "empty": lambda data: b"",
    "cut off": lambda data: data[: len(data) // 2],
    "overwritten": lambda data: b"\x00\xff not this file \n" * 200,
}


@pytest.fixture(params=sorted(DAMAGE))
def damage(request):
    def _damage(path: Path) -> None:
        path.write_bytes(DAMAGE[request.param](path.read_bytes()))

    return _damage


@pytest.fixture
def site(tmp_path) -> Site:
    """Two campaigns with exports, and triggers only LabFrog's claims place."""
    site = Site(tmp_path)
    write_export(site.curated, RADBIO, [1, 2])
    write_export(site.curated, OTHER, [5])
    site.unassigned(trigger(1), trigger(2), trigger(5), trigger(9))
    return site


def schedule_file(tmp_path: Path) -> Path:
    path = tmp_path / "schedule.json"
    window = {"start": "2026-06-10", "end": "2026-06-10"}
    path.write_text(
        json.dumps({
            "schema": "labfrog-campaign-schedule-v1",
            "timezone": "Europe/Berlin",
            "campaigns": [{"campaign": RADBIO, "experiment_id": RADBIO, **window}],
        }),
        encoding="utf-8",
    )
    return path


# --- the build ---------------------------------------------------------------


def test_a_damaged_export_stops_only_its_own_campaign(site, damage, monkeypatch):
    assert run_builder(monkeypatch, site.argv(RADBIO, OTHER)) == 0
    before = site.sources()[OTHER]
    damage(site.curated / OTHER / f"{OTHER}.sqlite")
    site.unassigned(trigger(1), trigger(2), trigger(3), trigger(5), trigger(9))
    (site.curated / RADBIO / f"{RADBIO}.sqlite").unlink()
    write_export(site.curated, RADBIO, [1, 2, 3])

    assert run_builder(monkeypatch, site.argv(RADBIO, OTHER)) == 1  # reported

    assert set(site.shots(RADBIO)) == {1, 2, 3}
    # The damaged campaign keeps what was published, untouched.
    assert site.sources()[OTHER] == before


def test_one_bad_line_in_the_shared_spool_costs_only_that_line(
    site, monkeypatch, caplog
):
    spool = site.spool / "_unassigned" / "trigger.jsonl"
    lines = spool.read_bytes().splitlines()
    lines[1:1] = [b'{"event_id": "cut', b"\x00\xff\x00", b"[]", b'{"event_id": "x"}']
    spool.write_bytes(b"\n".join(lines) + b"\n")
    kept = spool.read_bytes()

    with caplog.at_level(logging.WARNING):
        assert run_builder(monkeypatch, site.argv(RADBIO, OTHER)) == 0

    assert set(site.shots(RADBIO)) == {1, 2}
    assert set(site.shots(OTHER)) == {5}
    assert set(site.shots(UNASSIGNED_EXPERIMENT_ID)) == {9}
    assert "trigger.jsonl:2" in caplog.text
    assert spool.read_bytes() == kept  # the evidence stays where it is


@pytest.mark.parametrize(
    "nonsense",
    [
        {"timestamp": "yesterday, about noon"},
        {"timestamp": None},
        {"shot_number": "seven"},
        {"shot_number": -3},
        {"shot_number": 10**30},
        {"metadata": ["a", "list"]},
        {"metadata": {"trigger": "not an object", "attribution": 7}},
        {"payload_ref": None},
        {"payload_ref": {"offset": "x", "partition": []}},
        {"event_id": 12},
        {"kind": None, "source": None},
        {"shot_id": {"a": 1}},
        {"experiment_id": 5},
        {"values": {"x": float("nan")}},
    ],
    ids=str,
)
def test_a_nonsense_event_does_not_stop_a_build(site, nonsense, monkeypatch):
    strange = {**trigger(6), **nonsense}
    site.unassigned(trigger(1), trigger(2), strange, trigger(5), trigger(9))
    assert run_builder(monkeypatch, site.argv(RADBIO, OTHER)) == 0
    assert set(site.shots(RADBIO)) == {1, 2}
    assert set(site.shots(OTHER)) == {5}


def test_a_spool_with_bytes_that_are_no_text_still_starts_the_consumer(tmp_path):
    spool = tmp_path / "trigger.jsonl"
    line = json.dumps(trigger(1)).encode() + b"\n"
    spool.write_bytes(
        line + b"\x00\xff\xfe\n" + json.dumps(trigger(2)).encode() + b"\n"
    )
    assert len(_load_staged_identities(spool)) == 2


def test_a_damaged_schedule_falls_back_to_the_last_good_one(
    site, tmp_path, damage, monkeypatch, caplog
):
    schedule = schedule_file(tmp_path)
    argv = site.argv(RADBIO, OTHER, extra=("--campaign-schedule", str(schedule)))
    assert run_builder(monkeypatch, argv) == 0
    assert 9 in site.shots(RADBIO)  # placed by the schedule
    damage(schedule)

    with caplog.at_level(logging.WARNING):
        assert run_builder(monkeypatch, argv) == 0

    assert 9 in site.shots(RADBIO)
    assert "schedule" in caplog.text


def test_a_schedule_with_no_good_copy_still_refuses(site, tmp_path, monkeypatch):
    """Routing without it would be a guess: say so and publish nothing."""
    schedule = schedule_file(tmp_path)
    schedule.write_text("{", encoding="utf-8")
    argv = site.argv(RADBIO, extra=("--campaign-schedule", str(schedule)))
    with pytest.raises(ValueError, match="not valid JSON"):
        run_builder(monkeypatch, argv)
    assert not site.catalog.exists()


# --- Kafka -------------------------------------------------------------------


def test_a_message_that_is_no_json_does_not_stop_the_others(tmp_path):
    """It used to be fetched again for ever, and no shot arrived any more."""
    position = TopicPartition("draco.trigger", 0)
    values = [json.dumps(trigger(1)).encode(), b"\x00\xff not json", b'{"cut']
    values += [b"[" * 100_000, json.dumps(trigger(2)).encode()]

    class Broker:
        def poll(self, **_):
            return {
                position: [
                    SimpleNamespace(value=deserialize_value(value), offset=offset)
                    for offset, value in enumerate(values)
                ]
            }

    config = SpoolConfig(campaign=RADBIO, consumer_group="g", spool_dir=tmp_path)
    reader = KafkaSpoolConsumer(config, Broker())  # pyright: ignore[reportArgumentType]
    with patch.object(kafka, "_offset_and_metadata", lambda offset: offset):
        messages, offsets = reader._poll()

    assert [message["shot_number"] for message in messages] == [1, 2]
    assert list(offsets.values()) == [5]
    kept = sorted((tmp_path / kafka.UNDECODABLE_DIR).iterdir())
    assert [path.read_bytes() for path in kept] == values[1:4]


# --- what people decided -----------------------------------------------------


def _confirm(catalog: Path, event_id: str) -> None:
    append_review_decision(
        catalog,
        source_key=RADBIO,
        event_id=event_id,
        action="confirm",
        by="reviewer",
        shot_key="1",
    )


def test_a_decision_cut_off_by_a_crash_spoils_no_other(tmp_path):
    catalog = tmp_path / "hzdr_sources.json"
    _confirm(catalog, "one")
    append_experiment_ruling(catalog, shot_number=7, experiment_id=OTHER, by="pi")
    sidecar = review_sidecar_path(catalog)
    with sidecar.open("ab") as handle:
        handle.write(b'{"source_key": "Beam')  # the power went

    assert set(load_review_decisions(catalog, RADBIO)) == {"one"}
    assert load_experiment_rulings([sidecar]) == {7: OTHER}

    _confirm(catalog, "two")  # must not be glued to the fragment
    append_experiment_ruling(catalog, shot_number=8, experiment_id=OTHER, by="pi")
    assert set(load_review_decisions(catalog, RADBIO)) == {"one", "two"}
    assert load_experiment_rulings([sidecar]) == {7: OTHER, 8: OTHER}


def test_a_damaged_decision_is_named_and_the_rest_count(tmp_path, caplog):
    catalog = tmp_path / "hzdr_sources.json"
    _confirm(catalog, "one")
    sidecar = review_sidecar_path(catalog)
    with sidecar.open("ab") as handle:
        handle.write(b"\x00\xff\x00\n[]\n")
    _confirm(catalog, "two")

    with caplog.at_level(logging.WARNING):
        assert set(load_review_decisions(catalog, RADBIO)) == {"one", "two"}
        assert load_experiment_rulings([sidecar]) == {}
    assert "line 2" in caplog.text


# --- the catalog -------------------------------------------------------------


def _give_scicat_ids(site: Site) -> None:
    payload = json.loads(site.catalog.read_text(encoding="utf-8"))
    for source in payload["sources"]:
        source["metadata"]["scicat_pid"] = f"pid-{source['key']}"
    site.catalog.write_text(json.dumps(payload), encoding="utf-8")


def test_a_damaged_catalog_is_rebuilt_from_its_copy(site, damage, monkeypatch):
    """Losing the catalog would lose each campaign's SciCat id, and the next
    build would register the campaign a second time."""
    assert run_builder(monkeypatch, site.argv(RADBIO, OTHER)) == 0
    _give_scicat_ids(site)
    # The next build that publishes keeps a copy of the catalog it found.
    site.named(OTHER, trigger(50, experiment_id=OTHER))
    assert run_builder(monkeypatch, site.argv(RADBIO, OTHER)) == 0
    damage(site.catalog)

    site.named(OTHER, *(trigger(n, experiment_id=OTHER) for n in (50, 51)))
    assert run_builder(monkeypatch, site.argv(OTHER)) == 0

    # RADBIO was not built in that run; it is still there, with its id.
    assert site.sources()[RADBIO]["metadata"]["scicat_pid"] == f"pid-{RADBIO}"
    assert list(site.output.glob("hzdr_sources.json.damaged-*"))


def test_a_lost_catalog_gets_every_campaign_back(site, monkeypatch):
    """Nothing changed since, so a quiet build would publish nothing."""
    argv = site.argv(RADBIO, OTHER)
    assert run_builder(monkeypatch, argv) == 0
    before = set(site.sources())
    for path in site.output.glob("hzdr_sources.json*"):
        path.unlink()
    assert run_builder(monkeypatch, argv) == 0
    assert set(site.sources()) == before


def test_a_share_that_hiccups_is_not_a_damaged_catalog(site, monkeypatch):
    """A failed read must never make the builder replace the catalog."""
    argv = site.argv(RADBIO, OTHER)
    assert run_builder(monkeypatch, argv) == 0
    before = site.catalog.read_bytes()
    read_bytes = Path.read_bytes

    def hiccup(path):
        if path.name == site.catalog.name:
            raise OSError(5, "Input/output error")
        return read_bytes(path)

    with monkeypatch.context() as patched:
        patched.setattr(Path, "read_bytes", hiccup)
        assert run_builder(patched, [*argv, "--force"]) > 0
    assert site.catalog.read_bytes() == before


ROUTES = (
    "/metadata/hzdr/sources",
    "/metadata/hzdr/source-summaries",
    "/metadata/hzdr/campaigns",
    f"/metadata/hzdr/sources/{RADBIO}",
    f"/metadata/hzdr/sources/{RADBIO}/producer-status",
    f"/metadata/hzdr/sources/{RADBIO}/scicat",
    f"/metadata/hzdr/sources/{RADBIO}/review",
    f"/metadata/hzdr/sources/{RADBIO}/shots",
    f"/metadata/hzdr/sources/{RADBIO}/shots/1",
    f"/metadata/hzdr/sources/{RADBIO}/shots/1/datasets/entry/shots/shot_number",
)


@pytest.fixture
def served(site, monkeypatch):
    assert run_builder(monkeypatch, site.argv(RADBIO, OTHER)) == 0
    monkeypatch.setattr(settings.metadata, "provider", "local")
    monkeypatch.setattr(settings.metadata, "sources_file", site.catalog)
    monkeypatch.setattr(settings.metadata, "labfrog_curated_dir", site.curated)
    clear_sources_cache()
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        yield site, client
    clear_sources_cache()


def _answers(client) -> dict[str, int]:
    return {route: client.get(route).status_code for route in ROUTES}


def _wrong(answers: dict[str, int], allowed: set[int]) -> dict[str, int]:
    return {route: code for route, code in answers.items() if code not in allowed}


def test_every_page_works_before_anything_is_damaged(served):
    _, client = served
    assert _wrong(_answers(client), {200}) == {}


def test_pages_keep_showing_the_last_good_catalog(served, damage):
    site, client = served
    good = client.get("/metadata/hzdr/sources").json()
    damage(site.catalog)
    assert _wrong(_answers(client), {200}) == {}
    assert client.get("/metadata/hzdr/sources").json() == good


def test_a_catalog_with_no_good_copy_is_explained(served, damage):
    site, client = served
    damage(site.catalog)
    for leftover in site.catalog.parent.glob("hzdr_sources.json.*"):
        leftover.unlink()
    clear_sources_cache()
    assert _wrong(_answers(client), {200, 503}) == {}
    reply = client.get("/metadata/hzdr/sources")
    assert reply.status_code == 503
    assert "catalog" in reply.json()["detail"]


def test_one_bad_campaign_entry_hides_only_itself(served):
    site, client = served
    payload = json.loads(site.catalog.read_text(encoding="utf-8"))
    payload["sources"].insert(0, {"key": "broken", "shots": "not a list"})
    site.catalog.write_text(json.dumps(payload), encoding="utf-8")
    clear_sources_cache()
    reply = client.get("/metadata/hzdr/sources")
    assert reply.status_code == 200
    assert {RADBIO, OTHER} <= {source["key"] for source in reply.json()}


def test_a_damaged_campaign_file_still_shows_the_shot(served, damage):
    site, client = served
    damage(site.output / RADBIO / f"{RADBIO}.nxs")
    answers = _answers(client)
    assert answers.pop(ROUTES[-1]) == 503
    assert "cannot be read" in client.get(ROUTES[-1]).json()["detail"]
    assert _wrong(answers, {200}) == {}


def test_a_damaged_export_leaves_the_campaign_list_working(served, damage):
    site, client = served
    damage(site.curated / OTHER / f"{OTHER}.sqlite")
    assert client.get("/metadata/hzdr/campaigns").status_code == 200
