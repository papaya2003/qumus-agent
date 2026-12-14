"""Single molecules (v1 molecule level, qumus-lab L4): the brain lists and runs them one by one.

A station offers a molecule as a non-job command whose describe summary starts with "L4"
(stations/catalog.py); the hands see them with list_molecules and run one with run_molecule.
"""

from __future__ import annotations

import asyncio

import pytest
from conftest import _close, make_fake_lab

from qumus2.agents.tooling import default_registry
from qumus2.app import build_services
from qumus2.contract.models import CommandSpec
from qumus2.stations.catalog import FlowCatalog, is_molecule
from qumus2.stations.fake_lab import new_sample
from qumus2.stations.link import load_labclient


def call(s, agent, tool, args):
    return asyncio.run(s.gateway.call(agent, tool, args))[0]


def spec(name, summary, **raw):
    return CommandSpec(name, {"type": "object", "properties": {}},
                       local_only=raw.pop("local_only", False), raw={"summary": summary, **raw})


def test_catalog_keeps_only_l4_non_job_remote_commands():
    cat = FlowCatalog(known={})
    cat.learn("stacking", {
        "load_stamp": spec("load_stamp", "L4 (v1 molecule). Stamp into the holder.",
                           deadline_s={"default": 600, "maximum": 3600}),
        "stack_device": spec("stack_device", "L4 looking job", job=True),
        "jog": spec("jog", "L4 jog", local_only=True),
        "go_to_point": spec("go_to_point", "Move to a named point."),
        "job_cancel": spec("job_cancel", "L4 control"),
    })
    mols = cat.molecules()
    assert list(mols["stacking"]) == ["load_stamp"]
    assert mols["stacking"]["load_stamp"]["deadline_s"] == {"default": 600, "maximum": 3600}
    assert cat.flow_names() == ["stack_device"]  # jobs are unchanged
    # contract v1 stations say `description`
    assert is_molecule("load_chip", CommandSpec("load_chip", {}, raw={"description": "L4 (v1). Chip."}))
    # a station that answers again replaces its list
    cat.learn("stacking", {})
    assert cat.molecules() == {"stacking": {}}


def test_hands_see_and_run_a_molecule(services):
    s, lab = services, services.fake_lab
    reg = default_registry()
    assert {"list_molecules", "run_molecule"} <= {t.name for t in reg.for_agent("hands")}
    assert "run_molecule" not in {t.name for t in reg.for_agent("eyes")}

    listed = call(s, "hands", "list_molecules", {})
    assert listed.status == "ok"
    mols = listed.data["molecules"]
    assert set(mols["exfoliation"]) == {"load_chip", "unload_chip"}
    assert set(mols["stacking"]) == {"load_stamp", "pick_up"}
    assert mols["exfoliation"]["load_chip"]["does"].startswith("L4")
    assert "place" in mols["exfoliation"]["load_chip"]["params"]
    # jobs are not molecules
    assert "exfoliate_chips" not in mols["exfoliation"]

    # the molecule moves a chip on the lab side; the brain's ledger follows right after
    s.store.upsert_sample("chip_002", "chip", props={"brain_note": "picked"})

    seen = {}

    def load(params):
        seen["note"] = lab.store.get_sample(params["sample_id"])["props"].get("brain_note")
        lab.put_sample(new_sample("chip", "exfoliation_stage") | {"id": params["sample_id"]})
        return {"on_stage": params["sample_id"]}
    lab.molecule_outcomes["load_chip"] = load
    r = call(s, "hands", "run_molecule", {"module": "exfoliation", "action": "load_chip",
                                          "params": {"place": "left_chip_2", "sample_id": "chip_002"},
                                          "reason": "the person asked to put chip_002 on the stage"})
    assert r.status == "ok", r.summary
    assert r.data["result"] == {"on_stage": "chip_002"}
    assert ("exfoliation", "load_chip", {"place": "left_chip_2", "sample_id": "chip_002"}) in lab.commands
    assert seen["note"] == "picked"  # the brain's records reached the lab before the molecule
    assert s.store.get_sample("chip_002")["location"] == "exfoliation_stage"  # synced after


def test_run_molecule_refuses_unknown_and_reports_failure(services):
    s, lab = services, services.fake_lab
    r = call(s, "hands", "run_molecule", {"module": "exfoliation", "action": "exfoliate_chips",
                                          "params": {}, "reason": "try a job as a molecule"})
    assert r.status == "error" and "offers no molecule" in r.summary and "load_chip" in r.summary
    r = call(s, "hands", "run_molecule", {"module": "microscope", "action": "load_chip",
                                          "params": {}, "reason": "wrong module"})
    assert r.status == "error" and "no microscope module" in r.summary
    before = len(lab.commands)
    r = call(s, "eyes", "run_molecule", {"module": "stacking", "action": "load_stamp",
                                         "params": {}, "reason": "eyes cannot move"})
    assert r.status == "denied" and len(lab.commands) == before

    def jam(params):
        raise ValueError("stamp holder did not grip")
    lab.molecule_outcomes["load_stamp"] = jam
    r = call(s, "hands", "run_molecule", {"module": "stacking", "action": "load_stamp",
                                          "params": {"place": "stamp_slot_1"}, "reason": "asked"})
    assert r.status == "needs_attention" and "did not grip" in r.summary


@pytest.mark.skipif(load_labclient() is None, reason="lab-contract checkout not found")
def test_molecule_through_contract2(tmp_path):
    lab = make_fake_lab(contract2=True)
    s = build_services(tmp_path / "qumus.db", stations=lab.stations(), mirror_poll_s=0.05)
    try:
        assert s.jobs.contracts()["stacking"] == 2
        assert s.jobs.molecules()["stacking"]["pick_up"]["deadline_s"] == {"default": 600.0,
                                                                            "maximum": 1800.0}
        link = s.jobs.links["stacking"]
        sent = []
        send = link.service.send
        link.service.send = lambda action, params=None, **kw: (sent.append(kw), send(action, params, **kw))[1]
        assert s.jobs.run_molecule("stacking", "pick_up", {}) == {"done": "pick_up"}
        assert sent == [{"deadline_s": 1800.0}]  # the station's own maximum for that molecule
        svc = lab.station2.services["stacking"]
        rec = next(r for r in svc.records.values() if r["action"] == "pick_up")
        assert rec["result"] == "ok" and rec["client"] == "qumus-agent"
    finally:
        _close(s)
        lab.close()
