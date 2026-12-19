"""Spec extraction: Gemini (JSON output, with a backup model) and an offline regex fallback."""
import os
import re
import time
from config import MODEL_ID, FALLBACK_MODEL_IDS
from core.spec import SCHEMA_PROMPT, Spec, validate_spec, parse_raw, SpecError
from core.guard import check_supported, normalize_raw, drop_invented_values, strip_zero_reference, has_negative_gain

_UNITS_V = {"uv": 1e-6, "µv": 1e-6, "mv": 1e-3, "v": 1.0}
_UNITS_HZ = {"hz": 1.0, "khz": 1e3, "mhz": 1e6}


def get_api_key():
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        try:
            import streamlit as st
            key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            key = None
    return key


def extract_with_llm(text: str, retries: int = 0, wait: float = 20.0):
    """Ask Gemini for JSON. Tries the main model, then the backup models (same key).
    On API errors (503 overloaded, rate limit) it waits and retries. Returns (spec, model_used)."""
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=get_api_key())
    last = None
    for model in [MODEL_ID] + [m for m in FALLBACK_MODEL_IDS if m != MODEL_ID]:
        for attempt in range(retries + 1):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=f"{SCHEMA_PROMPT}\n\nRequirement:\n{text}",
                    config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0),
                )
                raw = normalize_raw(parse_raw(resp.text), text)
                spec = drop_invented_values(validate_spec(raw), text)
                return spec, model
            except SpecError:
                raise
            except Exception as e:
                last = e
                if attempt < retries:
                    time.sleep(wait)
    raise last


def _strip_pm(t):
    """'+/-15 V' describes a supply, not a signal: remove it before looking for signal voltages."""
    return re.sub(r"(?:\+/-|±|\+-)\s*\d+\.?\d*\s*(?:µv|uv|mv|v)\b", " ", t)


def extract_offline(text: str) -> Spec:
    """Simple regex extractor (backup only). Good enough for 'amplify 20 mV to 2 V, 5 V supply, 10 kHz'."""
    check_supported(text)
    t0 = strip_zero_reference(text.lower().replace("μ", "µ"))
    t = _strip_pm(t0)
    if re.search(r"(?<![\w.)])-\s*\d+\.?\d*\s*(?:µv|uv|mv|v)\b", t):
        raise SpecError("Negative voltages are not supported. Give positive signal amplitudes.")
    volts = [(float(n) * _UNITS_V[u]) for n, u in re.findall(r"(\d+\.?\d*)\s*(µv|uv|mv|v)\b", t)]
    supply = None
    m = (re.search(r"(\d+\.?\d*)\s*(?:v|volts?)\s+(?:dc\s+)?(?:(?:total|single|dual|power)\s+)*(?:supply|rail|battery)", t)
         or re.search(r"(\d+\.?\d*)\s*(?:v|volts?)\s+total\b", t)
         or re.search(r"\b(?:supply|rail|battery|vcc)\b(?:\s+voltage)?\s*(?:of|is|=|:)?\s*(\d+\.?\d*)\s*v\b", t))
    if m:
        supply = float(m.group(1))
    else:
        pm = re.search(r"(?:\+/-|±|\+-)\s*(\d+\.?\d*)\s*v\b", t0)   # +/-15 V means 30 V total
        if pm:
            supply = 2 * float(pm.group(1))
    sig = [v for v in volts if v > 0 and (supply is None or abs(v - supply) > 1e-9)]
    raw = {"supply_v": supply}
    g = re.search(r"gain\D{0,25}?(\d+\.?\d*)", t)
    gain = float(g.group(1)) if g else None

    def labelled(word):
        mm = re.search(r"\b" + word + r"(?:\s+voltage|\s+signal)?\s*(?:of|is|=|:|should be)\s*(\d+\.?\d*)\s*(µv|uv|mv|v)\b", t)
        return float(mm.group(1)) * _UNITS_V[mm.group(2)] if mm else None

    in_lab, out_lab = labelled("input"), labelled("output")
    if in_lab is not None and out_lab is not None:
        raw["input_v"], raw["output_v"] = in_lab, out_lab
    elif gain and sig:
        # A stated gain wins over guessing endpoints (extra voltages are often supply values).
        base = in_lab if in_lab is not None else (max(sig) if "attenuat" in t else min(sig))
        raw["input_v"], raw["output_v"] = base, base * gain
        if len(sig) >= 2 and abs(max(sig) / min(sig) - gain) / gain > 0.05:
            raw["notes"] = "Stated gain and the voltages disagree; the stated gain was used."
    elif len(sig) >= 2:
        lo, hi = min(sig[:2]), max(sig[:2])
        raw["input_v"], raw["output_v"] = (hi, lo) if "attenuat" in t else (lo, hi)
    elif gain:
        raw["input_v"], raw["output_v"] = 0.01, 0.01 * gain
        raw["notes"] = "Input amplitude not stated: 10 mV assumed."
    else:
        raise SpecError("Could not find an input and output level (e.g. '20 mV to 2 V') or a gain.")
    b = re.search(r"(\d+\.?\d*)\s*(khz|mhz|hz)", t)
    raw["bandwidth_hz"] = float(b.group(1)) * _UNITS_HZ[b.group(2)] if b else None
    c = re.search(r"(\d+\.?\d*)\s*(ma|µa|ua)\b", t)
    if c:
        raw["output_current_a"] = float(c.group(1)) * (1e-3 if c.group(2) == "ma" else 1e-6)
    ld = re.search(r"load(?:\s+resistance)?\s*(?:of|is|=|:)?\s*(\d+\.?\d*)\s*(k|meg)?\s*(?:ω|ohms?)", t)
    if ld:
        raw["load_ohm"] = float(ld.group(1)) * {"k": 1e3, "meg": 1e6}.get(ld.group(2), 1.0)
    p = re.search(r"\b(?:µ|u)?a?741\w*", t)
    if p:
        raw["opamp_part"] = p.group(0)
    if re.search(r"differential|bridge|strain|load cell|common[- ]mode|instrumentation|thermocouple", t):
        raw["signal_type"] = "differential"
    raw["low_noise"] = "noise" in t
    pol = "any"
    mm = re.search(r"\b(non[- ]?)?inverting\b", t)      # the FIRST mention decides
    if mm:
        pol = "non_inverting" if mm.group(1) else "inverting"
    if has_negative_gain(text):
        pol = "inverting"
    raw["polarity"] = pol
    return validate_spec(raw)


def extract_spec(text: str, allow_fallback: bool = True, retries: int = 2, wait: float = 3.0):
    """Returns (spec, source). Tries Gemini (main model, then backup model) with retries; if everything fails
    it falls back to the regex extractor and says so. With allow_fallback=False the API failure is raised instead
    (the evaluator uses this so Gemini failures stay visible)."""
    check_supported(text)
    if get_api_key():
        try:
            spec, model = extract_with_llm(text, retries, wait)
            return spec, f"Gemini ({model})"
        except SpecError:
            raise
        except Exception as e:  # network / quota / overloaded
            detail = f"{type(e).__name__}: {str(e)[:90]}"
            if not allow_fallback:
                raise RuntimeError(f"Gemini failed: {detail}")
            return extract_offline(text), f"offline regex (Gemini failed: {detail}) - limited parsing, check the values"
    return extract_offline(text), "offline regex (no GEMINI_API_KEY set) - limited parsing, check the values"