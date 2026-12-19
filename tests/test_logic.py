"""Pure tests for trend, window, pre-heat/away and zone copy logic."""

import importlib.util
from pathlib import Path

# Load the pure module directly: importing the package would pull in
# Home Assistant through __init__, which these tests must not need.
_spec = importlib.util.spec_from_file_location(
    "caleffi_logic",
    Path(__file__).parents[1]
    / "custom_components/caleffi_code/logic.py",
)
_logic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_logic)
WindowOpenDetector = _logic.WindowOpenDetector
analyze_trend = _logic.analyze_trend
plan_climate_actions = _logic.plan_climate_actions
plan_zone_copy = _logic.plan_zone_copy
preheat_lead_minutes = _logic.preheat_lead_minutes
record_sample = _logic.record_sample

DAY = 86400


def daily(start_value, slope_per_day, days):
    return [[d * DAY, start_value + slope_per_day * d] for d in range(days + 1)]


def test_trend_forecast_and_gates():
    # 90% declining 1%/day for 20 days -> 70%, 40 days to 30%.
    trend = analyze_trend(daily(90, -1, 20), threshold=30)
    assert trend["stato"] == "in_calo"
    assert trend["pendenza_al_giorno"] == -1.0
    assert trend["giorni_stimati"] == 40.0
    assert trend["entro_orizzonte"] is False
    assert analyze_trend(daily(90, -1, 20), threshold=30,
                         horizon_days=60)["entro_orizzonte"] is True
    # Too few samples / too short a span: no invented forecast.
    short = analyze_trend(daily(90, -1, 3), threshold=30)
    assert short["stato"] == "dati_insufficienti"
    assert short["giorni_stimati"] is None
    few = analyze_trend([[0, 90], [20 * DAY, 70]], threshold=30)
    assert few["stato"] == "dati_insufficienti"
    # Flat battery: stable, no days.
    flat = analyze_trend(daily(80, 0, 30), threshold=30)
    assert flat["stato"] == "stabile" and flat["giorni_stimati"] is None
    # Already below threshold.
    low = analyze_trend(daily(40, -1, 15), threshold=30)
    assert low["stato"] == "sotto_soglia" and low["giorni_stimati"] == 0.0
    # Noisy zig-zag with a slight decline: fit too poor to forecast.
    noisy = [[d * DAY, 80 + (8 if d % 2 else -8) - 0.2 * d]
             for d in range(21)]
    assert analyze_trend(noisy, threshold=30)["stato"] == "incerto"
    # Battery replaced (jump up): old history is dropped.
    samples = daily(50, -1, 20) + [[21 * DAY, 100], [28 * DAY, 99],
                                   [35 * DAY, 98], [42 * DAY, 97],
                                   [49 * DAY, 96]]
    trend = analyze_trend(samples, threshold=30, reset_jump=10)
    assert trend["campioni"] == 5 and trend["stato"] == "in_calo"
    assert trend["giorni_stimati"] > 300
    # RSSI degrading toward threshold.
    rssi = analyze_trend(daily(100, -0.5, 20), threshold=70,
                         min_slope_per_day=0.1)
    assert rssi["stato"] == "in_calo" and rssi["giorni_stimati"] == 40.0


def test_record_sample_dedupe_and_prune():
    samples = []
    assert record_sample(samples, 0, 90) is True
    assert record_sample(samples, 3600, 90) is False  # unchanged, too soon
    assert record_sample(samples, 3600, 89) is True   # changed
    assert record_sample(samples, 7 * 3600, 89) is True  # old enough
    assert record_sample(samples, 8 * 3600, None) is False
    assert len(samples) == 3
    old = [[0, 90], [10 * DAY, 89]]
    record_sample(old, 200 * DAY, 80, retention_days=180)
    assert old[0][0] == 200 * DAY  # pruned beyond retention


def test_window_detector():
    det = WindowOpenDetector(drop_c=1.5, window_minutes=15)
    assert det.observe(0, 21.0, True) is False
    assert det.observe(300, 20.8, True) is False
    # Single spiky drop: not confirmed by previous sample.
    assert det.observe(600, 19.4, True) is False
    assert det.is_open is False
    # Sustained drop confirms.
    assert det.observe(900, 19.3, True) is True
    assert det.is_open is True and det.baseline == 21.0
    # Still open while cold, clears on recovery.
    assert det.observe(1200, 19.2, True) is False and det.is_open
    assert det.observe(1500, 20.7, True) is False and not det.is_open

    # Heating off: setback drop is not a window (default).
    det2 = WindowOpenDetector()
    for i, temp in enumerate([21.0, 20.0, 19.4, 19.3]):
        assert det2.observe(i * 300, temp, False) is False
    assert det2.is_open is False
    # Slow drift below threshold rate never triggers.
    det3 = WindowOpenDetector(drop_c=1.5, window_minutes=15)
    for i in range(8):
        assert det3.observe(i * 300, 21.0 - 0.15 * i, True) is False
    # Timeout clears a stuck-open state.
    det4 = WindowOpenDetector(max_open_minutes=30)
    det4.observe(0, 21.0, True)
    det4.observe(300, 19.8, True)
    assert det4.observe(600, 19.4, True) is True
    det4.observe(600 + 31 * 60, 19.4, True)
    assert det4.is_open is False


ZONES = {
    "SN_1": {"name": "Sala cucina", "quick_fun": "auto", "temp_set": 21.0,
             "temp_room": 20.0, "raw": {}},
    "SN_2": {"name": "Studio", "quick_fun": "manual", "temp_set": 19.0,
             "temp_room": 18.5, "raw": {}},
    "SN_3": {"name": "Taverna", "quick_fun": "off", "temp_set": 16.0,
             "temp_room": 15.0, "raw": {}},
    "SN_4": {"name": "Bagno", "quick_fun": "eco", "temp_set": 20.0,
             "temp_room": 19.0, "raw": {}},
}


def plan(**overrides):
    args = dict(
        enabled=True, now=100000.0, zones=ZONES, presence=None,
        away_since=None, previous_presets={}, return_ts=None,
        outdoor_temp=None, preheat_done_for=None, frost_active=set(),
    )
    args.update(overrides)
    return plan_climate_actions(**args)


def test_preheat_away_frost():
    # Disabled by default: nothing, whatever the inputs.
    assert plan(enabled=False, presence="away", away_since=0) == []
    # Away only after the delay, only auto/manual/party zones.
    assert plan(presence="away", away_since=100000 - 10 * 60) == []
    actions = plan(presence="away", away_since=100000 - 31 * 60)
    assert {a["zone_key"] for a in actions} == {"SN_1", "SN_2"}
    assert all(a["preset"] == "eco" and a["reason"] == "assenza"
               for a in actions)
    assert actions[0]["previous"]["preset"] in ("auto", "manual")
    # Unknown presence: no away action.
    assert plan(presence="unknown", away_since=0) == []
    # Restore on home only zones still in the away preset.
    zones = {k: dict(v) for k, v in ZONES.items()}
    zones["SN_1"]["quick_fun"] = "eco"
    zones["SN_2"]["quick_fun"] = "manual"  # user changed it: hands off
    actions = plan(
        zones=zones, presence="home",
        previous_presets={
            "SN_1": {"preset": "auto", "temp_set": 21.0},
            "SN_2": {"preset": "manual", "temp_set": 19.0},
        },
    )
    assert [a["zone_key"] for a in actions] == ["SN_1"]
    assert actions[0]["reason"] == "rientro"
    # Weather-compensated lead, capped.
    assert preheat_lead_minutes(None, base_lead_min=45,
                                lead_per_degree_min=5, ref_outdoor_c=5,
                                max_lead_min=180) == 45
    assert preheat_lead_minutes(-5, base_lead_min=45,
                                lead_per_degree_min=5, ref_outdoor_c=5,
                                max_lead_min=180) == 95
    assert preheat_lead_minutes(-30, base_lead_min=45,
                                lead_per_degree_min=5, ref_outdoor_c=5,
                                max_lead_min=180) == 180
    # Pre-heat inside the lead window: only eco/holiday zones resume,
    # off/manual untouched; comfort temp capped by max_temp.
    actions = plan(return_ts=100000 + 30 * 60, outdoor_temp=0,
                   comfort_temp_c=24, max_temp_c=23)
    assert [a["zone_key"] for a in actions] == ["SN_4"]
    assert actions[0]["temp_set"] == 23
    # Too early, already done, or already home: nothing.
    assert plan(return_ts=100000 + 5 * 3600) == []
    assert plan(return_ts=100000 + 30 * 60,
                preheat_done_for=100000 + 30 * 60) == []
    # comfort 0 = resume schedule (auto, no setpoint).
    actions = plan(return_ts=100000 + 30 * 60)
    assert actions[0]["preset"] == "auto" and actions[0]["temp_set"] is None
    # Frost beats everything and overrides off zones, once.
    zones = {k: dict(v) for k, v in ZONES.items()}
    zones["SN_3"]["temp_room"] = 4.5
    actions = plan(zones=zones, presence="away", away_since=0)
    assert [a["zone_key"] for a in actions] == ["SN_3"]
    assert actions[0]["reason"] == "antigelo"
    assert actions[0]["temp_set"] == 6
    assert plan(zones=zones, frost_active={"SN_3"}) == []


def test_zone_copy_plan():
    plan_ok = plan_zone_copy(ZONES, "Sala cucina", ["Studio", "SN_3"])
    assert plan_ok["ok"] and plan_ok["errori"] == []
    assert plan_ok["sorgente"]["preset"] == "auto"
    studio, taverna = plan_ok["azioni"]
    assert studio["a"] == {"preset": "auto", "temp_set": 21.0}
    assert studio["modificata"] is True and taverna["modificata"] is True
    # Slug resolution and unchanged detection.
    same = plan_zone_copy(ZONES, "sala_cucina", ["Sala cucina"])
    assert not same["ok"]  # source == target rejected
    # Unknown / ambiguous / empty targets are errors, not writes.
    bad = plan_zone_copy(ZONES, "Sala cucina", ["Narnia"])
    assert not bad["ok"] and bad["azioni"] == []
    assert not plan_zone_copy(ZONES, "Sala cucina", [])["ok"]
    assert not plan_zone_copy(ZONES, "???", ["Studio"])["ok"]
    assert not plan_zone_copy(ZONES, "Sala cucina", ["Studio"],
                              include_preset=False,
                              include_setpoint=False)["ok"]
    # Setpoint-only copy keeps target preset in the preview.
    partial = plan_zone_copy(ZONES, "Sala cucina", ["Studio"],
                             include_preset=False)
    assert partial["azioni"][0]["a"] == {"preset": "manual",
                                         "temp_set": 21.0}
    # Off source warns; schedule fields warn and are not claimed copied.
    zones = {k: dict(v) for k, v in ZONES.items()}
    zones["SN_1"]["raw"] = {"schedule": {"mon": []}}
    warned = plan_zone_copy(zones, "Taverna", ["Studio"])
    assert any("spenta" in w for w in warned["avvisi"])
    warned2 = plan_zone_copy(zones, "Sala cucina", ["Studio"])
    assert any("settimanale" in w for w in warned2["avvisi"])
    # Out-of-range source setpoint is rejected.
    zones["SN_1"]["temp_set"] = 45.0
    assert not plan_zone_copy(zones, "Sala cucina", ["Studio"])["ok"]


if __name__ == "__main__":
    test_trend_forecast_and_gates()
    test_record_sample_dedupe_and_prune()
    test_window_detector()
    test_preheat_away_frost()
    test_zone_copy_plan()
    print("all logic tests passed")
