"""site/js/oe.js helpers, run under node (skipped where node is not installed)."""

import json
import shutil
import subprocess

import pytest

from oe import REPO

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")


def oe_js(expr):
    """The JSON value of `expr`, evaluated with site/js/oe.js loaded as window.OE."""
    script = (
        "const vm = require('vm'), fs = require('fs');"
        "const ctx = {window: {}, document: {}}; vm.createContext(ctx);"
        f"vm.runInContext(fs.readFileSync({json.dumps(str(REPO / 'site' / 'js' / 'oe.js'))}, 'utf8'), ctx);"
        f"ctx.OE = ctx.window.OE; process.stdout.write(JSON.stringify(vm.runInContext({json.dumps(expr)}, ctx)));"
    )
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


def test_version_label_never_doubles_the_v():
    # goose's row holds its release tag "v1.60.2"; the other CLIs' rows hold bare versions
    assert oe_js('["v1.60.2", "2.1.329", "1.19.6", "0.166.0", null].map(OE.version)') == \
        ["v1.60.2", "v2.1.329", "v1.19.6", "v0.166.0", "v?"]


def test_series_title_leads_with_the_model():
    s = '{dataset: "tallyho-cold", agent: "claude-code", model: "claude-haiku-5-5", runner: "harbor"}'
    assert oe_js(f"OE.seriesTitle({s}, 'cold')") == "claude-haiku-5-5 · tallyho-cold · claude-code cold · harbor"


def test_by_model_keeps_models_apart_newest_first():
    items = json.dumps([
        {"m": "deepseek-flash", "d": "2026-11-04", "id": 1},
        {"m": "claude-haiku-5-5", "d": "2026-11-20", "id": 2},
        {"m": "deepseek-flash", "d": "2026-11-02", "id": 3},
        {"m": "deepseek-v4-pro", "d": "2026-11-10", "id": 4},
    ])
    groups = oe_js(f"OE.byModel({items}, x => x.m, x => x.d).map(g => [g.model, g.items.map(x => x.id)])")
    assert groups == [["claude-haiku-5-5", [2]], ["deepseek-v4-pro", [4]], ["deepseek-flash", [1, 3]]]


def test_an_av_row_names_its_margincode_release_and_a_cold_row_names_none():
    assert oe_js('[OE.armLabel("av", {av_release: "0.0.2"}), OE.armLabel("av", {}), OE.armLabel("cold", {})]') == \
        ["av · Margincode 0.0.2", "av", "cold"]


def test_a_chart_lists_the_releases_of_its_points_once_each_in_order():
    pts = '[{av_release: "0.0.2"}, {av_release: "0.0.2"}, {av_release: "0.0.4"}, {}]'
    assert oe_js(f"[OE.releases({pts}), OE.releases([{{}}])]") == ["Margincode 0.0.2, 0.0.4", ""]


def test_a_run_source_names_its_margincode_result_under_either_repository_name():
    srcs = json.dumps([
        "https://github.com/margincode-dev/open-margincode/tree/main/bench/results/2026-11-14-m0/deepseek/m0-cold",
        "https://github.com/vinhqbui/scholion/tree/main/bench/results/2026-10-29-relay-lean",
        "https://github.com/vinhqbui/openevaluations/actions/runs/1",
        None,
    ])
    assert oe_js(f"{srcs}.map(OE.resultDir)") == ["2026-11-14-m0", "2026-10-29-relay-lean", None, None]


def test_an_arm_is_looked_up_by_run_id_and_compared_by_cost_per_accepted():
    runs = json.dumps([{"id": "a", "arms": {"av": {"cost_per_accepted": 0.0143}, "notes": {"cost_per_accepted": 0.0237}}}])
    assert oe_js(f"[OE.arm({runs}, 'a', 'av').cost_per_accepted, OE.arm({runs}, 'a', 'cold'), OE.arm({runs}, 'b', 'av')]") == \
        [0.0143, None, None]
    assert oe_js("[OE.delta(OE.ratio(0.0143, 0.0237)), OE.ratio(null, 1), OE.ratio(1, 0)]") == ["−39.7%", None, None]


def test_a_handoff_cell_is_looked_up_by_run_id_and_arm_with_its_run():
    runs = json.dumps([{"run_id": "a", "model": {"name": "m"}, "cells": [{"arm": "cold", "channel": "repo-only", "accepted": 3},
                                                                       {"arm": "av", "channel": "records (Margincode)", "accepted": 2}]}])
    assert oe_js(f"(function (c) {{ return [c.run.model.name, c.cell.channel, c.cell.accepted]; }})(OE.cell({runs}, 'a', 'av'))") == \
        ["m", "records (Margincode)", 2]
    assert oe_js(f"[OE.cell({runs}, 'a', 'notes'), OE.cell({runs}, 'b', 'av')]") == [None, None]
