"""LLM explains COMPUTED results only. Template fallback when there is no API key.
The expected output voltage and the 'how it works' sentence come from Python templates, never from the LLM."""
import json
from config import MODEL_ID, FALLBACK_MODEL_IDS
from core.extract import get_api_key

PROMPT = """You are an analog electronics tutor. Explain the result below in 110-170 words, plain text, no greeting, no headers.
Rules:
- Use ONLY the numbers in DATA. Round sensibly (gain to 3 significant digits, frequencies in kHz). Never invent components or values.
- First state the expected output voltage with its sign: use expected_output.text. Then explain how the circuit works using expected_output.mechanism.
- State the verdict exactly as given in simulation.verdict.
- If spec.assumed is not empty, say which inputs the user did not give and that defaults were assumed.
- Say which analyses were run and which were NOT run (simulation.analyses_done, simulation.not_checked).
- Repeat simulation.model_note. Never say a specific real op-amp was simulated beyond what model_note says.
- Mention the load resistor and where it came from (design.load_note) and any warnings.
DATA:
"""


def expected_output(spec, design) -> dict:
    """Expected output voltage (with sign) and a one-sentence mechanism, from fixed templates."""
    g = design.gain_designed
    vout = spec.input_v * g
    if design.topology == "inverting":
        sign, polarity = -1, "inverted: 180° out of phase with the input"
        mech = (f"The + input is grounded, so the − input is a virtual ground. The input current Vin/Rin must flow through Rf, "
                f"giving Vout = −Vin × Rf/Rin = −Vin × {g:.4g}; the minus sign is why the output is inverted.")
    elif design.topology == "instrumentation":
        sign, polarity = 1, "same polarity as (V+ − V−)"
        mech = (f"Stage 1 (two buffers with Rg between them) amplifies only the differential signal by 1 + 2·R1/Rg = {g:.4g} and "
                f"passes common-mode unchanged. Stage 2 (a unity-gain difference amplifier) subtracts the two outputs, which rejects "
                f"common-mode: Vout = {g:.4g} × (V+ − V−).")
    elif design.components.get("Rf", 1) == 0:
        sign, polarity = 1, "same polarity as the input"
        mech = "The output is tied to the − input, so Vout = Vin (voltage follower, gain 1)."
    else:
        sign, polarity = 1, "same polarity as the input"
        mech = (f"A fraction Rg/(Rf+Rg) of the output is fed back to the − input. The op-amp adjusts its output until both inputs "
                f"match, so Vout = Vin × (1 + Rf/Rg) = Vin × {g:.4g}.")
    text = f"Expected output for {spec.input_v:g} V in: {sign * vout:+.4g} V ({polarity})."
    return {"expected_vout_v": round(sign * vout, 6), "text": text, "mechanism": mech}


def _kHz(x):
    return "n/a" if x is None else ("{:,.1f} kHz".format(x / 1e3) if x >= 1e3 else "{:,.0f} Hz".format(x))


def template_explanation(spec, design, sim) -> str:
    d = design.to_dict()
    eo = expected_output(spec, design)
    comps_txt = ", ".join("{} = {}".format(k, v) for k, v in d["components_pretty"].items())
    s = ("{} {} Topology: {}. {} Resistors (E96): {}. Load: {} ({}). Designed gain {:.4g} ({:+.2f}% error). "
         "{} Checked with {}: gain {:.4g}, -3 dB bandwidth {} (required {}). Verdict: {}.").format(
        eo["text"], eo["mechanism"], d["topology"].replace("_", "-"), d["reason"], comps_txt,
        d["load_pretty"], d["load_note"], d["gain_designed"], d["gain_error_pct"], sim["model_note"], sim["tool"],
        sim["gain"], _kHz(sim["bw_hz"]), _kHz(spec.bandwidth_hz), sim["verdict"])
    if spec.assumed:
        s += " You did not state: " + ", ".join(spec.assumed) + " (defaults assumed)."
    s += " Not checked: " + "; ".join(sim["not_checked"]) + "."
    if d["warnings"]:
        s += " Warnings: " + " ".join(d["warnings"])
    return s


def explain(spec, design, sim):
    data = {"spec": spec.to_dict(), "design": design.to_dict(), "expected_output": expected_output(spec, design),
            "simulation": {k: v for k, v in sim.items() if k != "netlist"}}
    if get_api_key():
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=get_api_key())
            for model in [MODEL_ID] + [m for m in FALLBACK_MODEL_IDS if m != MODEL_ID]:
                try:
                    r = client.models.generate_content(model=model, contents=PROMPT + json.dumps(data, default=str),
                                                       config=types.GenerateContentConfig(temperature=0.2))
                    return r.text
                except Exception:
                    continue
        except Exception:
            pass
    return template_explanation(spec, design, sim)