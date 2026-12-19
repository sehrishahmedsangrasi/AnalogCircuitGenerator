import pytest
from core.e96 import snap, e96_values
from core.spec import validate_spec, SpecError
from core.extract import extract_offline
from core.design import design
from core.netlist import build_netlist
from core.simulate import analyse


def spec(**kw):
    base = dict(input_v=0.02, output_v=2.0, supply_v=5, bandwidth_hz=1000)
    base.update(kw)
    return validate_spec(base)


def test_e96_snap():
    assert snap(9900) == 9760 or snap(9900) == 10000
    assert 100000.0 in e96_values(1e3, 1e6)


def test_validation_rejects_bad():
    with pytest.raises(SpecError):
        validate_spec({"input_v": "abc", "output_v": 1})
    with pytest.raises(SpecError):
        validate_spec({"input_v": 0.001, "output_v": 90})
    with pytest.raises(SpecError):
        validate_spec("not json")


def test_validation_accepts_fenced_json():
    s = validate_spec('```json\n{"input_v":0.02,"output_v":2}\n```')
    assert abs(s.gain - 100) < 1e-9


def test_offline_extract_example():
    s = extract_offline("Amplify a 20 mV sensor signal to about 2 V, low noise, 5 V supply")
    assert abs(s.input_v - 0.02) < 1e-9 and s.output_v == 2 and s.supply_v == 5 and s.low_noise


def test_noninverting_gain100():
    d = design(spec())
    assert d.topology == "non_inverting"
    assert abs(d.gain_designed - 100) / 100 < 0.01
    assert d.feasible


def test_attenuation_is_inverting():
    d = design(spec(input_v=4, output_v=1))
    assert d.topology == "inverting" and abs(d.gain_designed - 0.25) / 0.25 < 0.02


def test_differential_uses_ina():
    d = design(spec(input_v=0.005, output_v=1, signal_type="differential"))
    assert d.topology == "instrumentation" and abs(d.gain_designed - 200) / 200 < 0.02


def test_output_too_big_for_supply_is_infeasible():
    d = design(spec(output_v=3.0))
    assert not d.feasible and any("does not fit" in w for w in d.warnings)


def test_bandwidth_failure_flagged():
    d = design(spec(bandwidth_hz=1e6))   # gain 100 with 10 MHz GBW -> 100 kHz
    assert not d.feasible


def test_netlists_contain_expected_parts():
    for kw in ({}, {"polarity": "inverting"}, {"signal_type": "differential"}):
        n = build_netlist(design(spec(**kw)))
        assert ".ac" in n and "XU1" in n and "wrdata" in n


def test_analyse_finds_bandwidth():
    pts = [(10 ** (i / 10), 100 / (1 + (10 ** (i / 10) / 1e5) ** 2) ** 0.5) for i in range(0, 80)]
    g, bw = analyse(pts)
    assert abs(g - 100) < 1 and abs(bw - 1e5) / 1e5 < 0.05

def test_output_current_sets_load_and_large_resistors():
    s = validate_spec({"input_v": 0.2, "output_v": 2, "supply_v": 15, "bandwidth_hz": 1000, "output_current_a": 1e-4})
    d = design(s)
    assert d.topology == "non_inverting" and d.feasible
    assert 20e3 <= d.load_ohm <= 30e3
    assert d.components["Rf"] + d.components["Rg"] >= 80e3
    assert abs(d.output_current_a - 1e-4) / 1e-4 < 0.05


def test_missing_supply_and_bandwidth_marked_assumed():
    s = validate_spec({"input_v": 0.02, "output_v": 2})
    assert "supply_v" in s.assumed and "bandwidth_hz" in s.assumed


def test_741_uses_datasheet_values():
    s = validate_spec({"input_v": 0.2, "output_v": 2, "opamp_part": "741C"})
    assert s.supply_v == 30 and "supply_v" in s.assumed
    d = design(s)
    assert d.part_name and abs(d.bw_estimate_hz - 1e6 / d.gain_designed) < 1


def test_741_on_5v_is_infeasible():
    s = validate_spec({"input_v": 0.2, "output_v": 2, "supply_v": 5, "opamp_part": "741C"})
    d = design(s)
    assert not d.feasible and any("too low" in w for w in d.warnings)


def test_impossible_output_current_is_flagged():
    s = validate_spec({"input_v": 0.2, "output_v": 2, "supply_v": 15, "output_current_a": 1e-6})
    assert not design(s).feasible


def test_offline_extract_textbook_741():
    s = extract_offline("Design a non-inverting amplifier using a 741C op amp. Input voltage: 0.2 V, "
                        "Required voltage gain: +10, Required output current: 0.1 mA")
    assert abs(s.output_v - 2) < 1e-9 and abs(s.output_current_a - 1e-4) < 1e-12
    assert s.opamp_part.endswith("741c") and "supply_v" in s.assumed
def test_offline_741_total_supply_not_taken_as_output():
    s = extract_offline("Design an amplifier using a uA741C with a 0.2 V input, gain 10 and 5 V total supply.")
    assert s.supply_v == 5 and abs(s.gain - 10) < 1e-9 and abs(s.output_v - 2) < 1e-9
    assert not design(s).feasible


def test_offline_pm_supply_not_taken_as_signal():
    s = extract_offline("Design a non-inverting uA741C amplifier. Input = 0.2 V, gain = 10, output current = 0.1 mA "
                        "and total supply = 30 V (+/-15 V).")
    assert s.supply_v == 30 and abs(s.gain - 10) < 1e-9


def test_negative_input_is_rejected():
    with pytest.raises(SpecError):
        extract_offline("Design an amplifier with input voltage -0.5 V, output 2 V and 5 V supply.")
    with pytest.raises(SpecError):
        validate_spec({"input_v": -0.5, "output_v": 2})


def test_supply_regex_does_not_grab_signal_voltage():
    s = extract_offline("Amplify 0.1 V to 1 V using a 5 V supply.")
    assert s.supply_v == 5 and abs(s.input_v - 0.1) < 1e-9 and abs(s.output_v - 1) < 1e-9


def test_offline_labelled_input_output():
    s = extract_offline("Design a non-inverting amplifier with an input of 0.1 V and output of 0.025 V using a 5 V supply.")
    assert abs(s.input_v - 0.1) < 1e-9 and abs(s.output_v - 0.025) < 1e-9
    assert design(s).topology == "inverting"

def test_unsupported_requests_are_rejected_clearly():
    from core.guard import check_supported
    for text in ("Design a second-order Sallen-Key low-pass filter with a cutoff frequency of 1 kHz.",
                 "Amplify a 100 mV signal and centre the output around a 2.5 V reference.",
                 "Design a two-stage amplifier with high CMRR and low noise."):
        with pytest.raises(SpecError):
            check_supported(text)
        with pytest.raises(SpecError):
            extract_offline(text)


def test_guard_does_not_block_normal_prompts():
    import json
    from core.guard import check_supported
    for t in json.load(open("eval/prompts.json", encoding="utf-8")):
        if t.get("category") not in ("E", "F"):
            check_supported(t["prompt"])

T2 = ("Design an inverting operational amplifier with the following specifications:\n\nInput voltage: 0.2 V\n"
      "Required voltage gain: -10\nSupply voltage: ±15 V (30 V total)\nRequired bandwidth: 1 kHz\nLoad resistance: 10 kΩ\n\n"
      "Generate a labelled circuit diagram showing the input resistor, feedback resistor, grounded non-inverting terminal, "
      "inverting terminal, power supplies and output.")
T3 = ("Design a three-operational-amplifier instrumentation amplifier for a differential sensor signal.\nRequirements:\n\n"
      "Differential input voltage: 10 mV\nRequired voltage gain: approximately 10\nSupply voltage: ±15 V (30 V total)\n"
      "Required bandwidth: 1 kHz\nLoad resistance: 10 kΩ\nOutput reference: 0 V\n\nGenerate a labelled circuit diagram showing all "
      "three op-amps, both differential inputs, gain-setting resistor, feedback networks, reference and output.")


def test_textbook_inverting_negative_gain_offline():
    from core.explain import expected_output
    s = extract_offline(T2)
    assert s.polarity == "inverting" and abs(s.gain - 10) < 1e-9 and s.supply_v == 30 and s.load_ohm == 10000
    assert s.bandwidth_hz == 1000 and not s.assumed
    d = design(s)
    assert d.topology == "inverting" and d.load_ohm == 10000 and d.feasible
    assert abs(expected_output(s, d)["expected_vout_v"] + 2.0) < 0.05


def test_textbook_instrumentation_zero_reference_offline():
    s = extract_offline(T3)
    d = design(s)
    assert d.topology == "instrumentation" and abs(d.gain_designed - 10.05) < 0.1 and s.supply_v == 30 and d.feasible


def test_zero_reference_allowed_but_nonzero_rejected():
    from core.guard import check_supported
    check_supported("Output reference: 0 V")
    check_supported("output reference ground")
    for bad in ("Output reference voltage: 2.5 V", "centre the output around 2.5 V"):
        with pytest.raises(SpecError):
            check_supported(bad)


def test_llm_negative_gain_is_normalised():
    from core.guard import normalize_raw
    raw = normalize_raw({"input_v": 0.2, "output_v": -2, "polarity": "any"}, "Required voltage gain: -10")
    s = validate_spec(raw)
    assert s.polarity == "inverting" and abs(s.output_v - 2) < 1e-9


def test_negative_voltage_still_rejected_without_negative_gain():
    from core.guard import normalize_raw
    with pytest.raises(SpecError):
        validate_spec(normalize_raw({"input_v": -0.5, "output_v": 2}, "input voltage -0.5 V, output 2 V"))


def test_stated_load_is_kept_and_invented_current_dropped():
    from core.guard import drop_invented_values
    s = validate_spec({"input_v": 0.1, "output_v": 10, "supply_v": 30, "bandwidth_hz": 1000,
                       "load_ohm": 10000, "output_current_a": 0.001})
    s = drop_invented_values(s, "Design a non-inverting amplifier. Input 100 mV, gain 100, Load: 10 kΩ")
    assert s.output_current_a == 0.0
    d = design(s)
    assert d.load_ohm == 10000 and "stated" in d.load_note


def test_supply_formats():
    assert extract_offline("Amplify 0.1 V to 1 V. Supply voltage: ±15 V (30 V total).").supply_v == 30
    assert extract_offline("Amplify 0.1 V to 1 V with +/-12 V rails.").supply_v == 24


def test_diagrams_are_balanced_and_show_supply_and_load():
    from core.diagram import to_dot
    for kw in ({}, {"polarity": "inverting"}, {"signal_type": "differential"}, {"input_v": 1, "output_v": 1}):
        dot = to_dot(design(spec(**kw)))
        assert dot.count("{") == dot.count("}") and "Load" in dot and ("Vcc" in dot or "supply" in dot)

def test_vref_zero_allowed_but_vref_nonzero_rejected():
    from core.guard import check_supported
    check_supported("Design a three-op-amp instrumentation amplifier. Differential input amplitude: 0.5 V. "
                    "Output amplitude: 5 V. Supply voltage: ±15 V (30 V total). Vref = 0 V.")
    with pytest.raises(SpecError):
        check_supported("Instrumentation amplifier with Vref = 2.5 V")
    s = extract_offline("Design a three-op-amp instrumentation amplifier. Differential input amplitude: 0.5 V. "
                        "Output amplitude: 5 V. Supply voltage: ±15 V (30 V total). Vref = 0 V.")
    assert abs(s.gain - 10) < 1e-9 and s.supply_v == 30