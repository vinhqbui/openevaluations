import json
import shutil
from pathlib import Path

import pytest

from oe import schema
from oe.import_scholion import convert_dir, import_tree

FIX = Path(__file__).parent / "fixtures"


def make_results(tmp_path):
    root = tmp_path / "results"
    for name, rows, meta in [
        ("2026-10-27-haiku/04-final-shipped-av", "av-rows.jsonl", "base-meta.json"),
        ("2026-10-29-relay-cold-pilot", "relay-rows.jsonl", "relay-meta.json"),
    ]:
        d = root / name
        d.mkdir(parents=True)
        shutil.copy(FIX / rows, d / "rows.jsonl")
        shutil.copy(FIX / meta, d / "meta.json")
    # a retrieval result dir: rows without "arm" must be skipped
    r = root / "2026-10-27-haiku/e1-retrieval-main"
    r.mkdir(parents=True)
    (r / "rows.jsonl").write_text('{"task":"x","method":"pack","budget":2000}\n')
    (r / "meta.json").write_text('{"budgets":[2000]}')
    return root


def test_import_tree_writes_one_valid_file_per_agent_run(tmp_path):
    out = tmp_path / "runs"
    written = import_tree(make_results(tmp_path), out)
    assert sorted(p.name for p in written) == [
        "scholion-2026-10-27-haiku-04-final-shipped-av.jsonl",
        "scholion-2026-10-29-relay-cold-pilot.jsonl",
    ]
    for p in written:
        assert schema.validate_file(p) == []


def test_convert_maps_fields(tmp_path):
    root = make_results(tmp_path)
    run, ss = convert_dir(root / "2026-10-29-relay-cold-pilot", run_id="x")
    assert run["agent"] == {"name": "claude-code", "version": "2.1.312"}
    assert run["model"] == {"provider": "deepseek", "name": "deepseek-flash"}
    assert run["dataset"]["name"] == "scholion-relay"
    assert run["date"] == "2026-10-29T04:31:00Z"
    assert run["config"]["arms"] == ["cold"]
    skipped = [s for s in ss if s["status"] == "skipped"]
    assert len(skipped) == 11
    ok = [s for s in ss if s["status"] == "ok"][0]
    assert ok["cost_source"] in ("estimated", "capped")
    assert ok["tokens_billed"] > 0 and ok["reward"] in (0.0, 1.0)


def _nested_result(tmp_path, meta):
    # the layout of Margincode's results since 2026-11: one PREREG.md at the result's root and
    # one directory per cell, some a level deeper (2026-11-14-m0/deepseek/m0-cold)
    root = tmp_path / "results"
    for cell in ("2026-11-e4-scale/n500", "2026-11-e4-scale/deepseek/cold"):
        d = root / cell
        d.mkdir(parents=True)
        shutil.copy(FIX / "relay-rows.jsonl", d / "rows.jsonl")
        (d / "meta.json").write_text(json.dumps(meta))
    (root / "2026-11-e4-scale" / "PREREG.md").write_text("# rules\n")
    return root


def test_a_cell_under_a_preregistered_result_points_at_its_prereg(tmp_path):
    meta = json.loads((FIX / "relay-meta.json").read_text())
    root = _nested_result(tmp_path, meta)
    run, _ = convert_dir(root / "2026-11-e4-scale/n500", run_id="x", root=root)
    assert run["prereg"] == "../PREREG.md"
    run, _ = convert_dir(root / "2026-11-e4-scale/deepseek/cold", run_id="x", root=root)
    assert run["prereg"] == "../../PREREG.md"
    (root / "PREREG.md").write_text("# not this result's\n")  # never above the results root
    (root / "2026-11-e4-scale" / "PREREG.md").unlink()
    run, _ = convert_dir(root / "2026-11-e4-scale/n500", run_id="x", root=root)
    assert run["prereg"] is None


def test_an_unknown_revision_is_null_and_the_cell_condition_is_kept(tmp_path):
    meta = dict(json.loads((FIX / "relay-meta.json").read_text()), av_rev="unknown", noise=500, noise_seed=1,
                memory="raw", plain_records=True, agent_isolation="benchagent")
    root = _nested_result(tmp_path, meta)
    run, _ = convert_dir(root / "2026-11-e4-scale/n500", run_id="x", root=root)
    assert run["dataset"]["rev"] is None and run["harness"]["scholion_rev"] is None
    assert run["harness"]["extra"] == {"av_mcp": True, "noise": 500, "noise_seed": 1, "memory": "raw",
                                       "plain_records": True, "agent_isolation": "benchagent"}


def test_import_tree_sets_the_source_and_prereg_of_nested_cells(tmp_path):
    meta = json.loads((FIX / "relay-meta.json").read_text())
    root = _nested_result(tmp_path, meta)
    written = import_tree(root, tmp_path / "runs", source_url="https://example.org/results/")
    run = json.loads(written[-1].read_text().splitlines()[0])
    assert run["id"] == "scholion-2026-11-e4-scale-n500"
    assert run["source"] == "https://example.org/results/2026-11-e4-scale/n500"
    assert run["prereg"] == "../PREREG.md"
    assert all(schema.validate_file(p) == [] for p in written)


def test_validate_rejects_bad_files(tmp_path):
    p = tmp_path / "bad.jsonl"
    p.write_text(json.dumps({"type": "session", "run_id": "x"}) + "\n")
    assert schema.validate_file(p)  # first line must be the run

    root = make_results(tmp_path)
    good = import_tree(root, tmp_path / "runs")[0]
    lines = good.read_text().splitlines()
    run = json.loads(lines[0])
    run["dataset"]["visibility"] = "private"
    p.write_text("\n".join([json.dumps(run)] + lines[1:]) + "\n")
    errs = schema.validate_file(p)
    assert any("private" in e for e in errs)

    s = json.loads(lines[1])
    s["run_id"] = "other"
    p.write_text("\n".join([lines[0], json.dumps(s)]) + "\n")
    assert any("run_id" in e for e in schema.validate_file(p))


def test_import_scholion_links_runs_to_the_open_margincode_repository_by_default(tmp_path):
    from oe.cli import main

    root = _nested_result(tmp_path, json.loads((FIX / "relay-meta.json").read_text()))
    assert main(["import-scholion", str(root), "--out", str(tmp_path / "runs")]) == 0
    run = json.loads((tmp_path / "runs" / "scholion-2026-11-e4-scale-n500.jsonl").read_text().splitlines()[0])
    assert run["source"] == ("https://github.com/margincode-dev/open-margincode/tree/main/bench/results/"
                             "2026-11-e4-scale/n500")


def test_the_handoff_page_names_the_records_channel_margincode(tmp_path):
    from oe import site

    out = tmp_path / "runs"
    import_tree(make_results(tmp_path), out)
    run = json.loads((out / "scholion-2026-10-29-relay-cold-pilot.jsonl").read_text().splitlines()[0])
    assert run["dataset"]["name"] == "scholion-relay"
    assert site.RELAY_CHANNELS["av"] == site.RELAY_CHANNELS["records"] == "records (Margincode)"
