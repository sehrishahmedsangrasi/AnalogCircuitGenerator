"""Spec schema + validation. The LLM output is NEVER trusted: everything passes through validate_spec()."""
from dataclasses import dataclass, asdict, field
import json
import re
from core.parts import lookup

SIGNAL_TYPES = ("single_ended", "differential")
POLARITIES = ("any", "inverting", "non_inverting")


class SpecError(ValueError):
    pass


@dataclass
class Spec:
    input_v: float            # input signal amplitude in VOLTS (e.g. 20 mV -> 0.02)
    output_v: float           # wanted output amplitude in VOLTS
    supply_v: float           # total supply span in volts (5 V -> +/-2.5 V)
    bandwidth_hz: float       # required -3 dB bandwidth in Hz
    signal_type: str = "single_ended"
    polarity: str = "any"
    low_noise: bool = False
    notes: str = ""
    output_current_a: float = 0.0   # total output current budget in AMPS (0 = not specified)
    opamp_part: str = ""            # part number the user named, if any
    assumed: list = field(default_factory=list)   # fields the user did NOT state (defaults were used)
    load_ohm: float = 0.0           # load resistance the user stated, in OHMS (0 = not stated)

    @property
    def gain(self) -> float:
        return self.output_v / self.input_v

    def to_dict(self):
        d = asdict(self)
        d["gain"] = round(self.gain, 4)
        return d


SCHEMA_PROMPT = """You extract analog amplifier requirements into JSON. Output ONLY a JSON object with keys:
- input_v: number, input signal amplitude in VOLTS (convert mV/uV to volts)
- output_v: number, wanted output amplitude in VOLTS
- supply_v: number, total supply voltage in volts, or null if the user did not state it
- bandwidth_hz: number, required bandwidth in Hz, or null if the user did not state it
- signal_type: "single_ended" or "differential" (use "differential" for bridge, strain gauge, load cell, differential pair, instrumentation, or common-mode noise rejection)
- polarity: "any", "inverting" or "non_inverting" (only if the user insists)
- low_noise: true or false
- load_ohm: number in OHMS (10 kOhm -> 10000) if the user states a load resistance, else null. A load resistance is NOT an output current: never convert it into output_current_a.
- output_current_a: number in AMPS (0.1 mA -> 0.0001), only if the user states a current in A/mA/uA, else null
- opamp_part: string, the op-amp part number if the user names one (e.g. "741C"), else ""
- notes: short string, anything else relevant
If the user states a NEGATIVE GAIN (for example gain -10), set polarity to "inverting" and give output_v as the POSITIVE magnitude input_v*10.
If the user gives a NEGATIVE input or output voltage, return it as the negative number given (do not take the absolute value).
If a gain is given instead of voltages (e.g. "gain of 50") and an input voltage is given, set output_v = input_v * gain.
If a gain is given with no voltages at all, set input_v to 0.01 and output_v to 0.01*gain and say so in notes.
NEVER invent values the user did not state: use null. Do NOT choose components, topologies or resistor values. Extraction only."""


def parse_raw(raw):
    """JSON string (possibly in a code fence) -> dict. Raises SpecError if it is not valid JSON."""
    if isinstance(raw, str):
        txt = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
        try:
            raw = json.loads(txt)
        except json.JSONDecodeError as e:
            raise SpecError(f"Model did not return valid JSON: {e}")
    return raw


def validate_spec(raw) -> Spec:
    """Accepts dict or JSON string. Raises SpecError with a human-readable reason."""
    raw = parse_raw(raw)
    if not isinstance(raw, dict):
        raise SpecError("Spec must be a JSON object.")

    assumed = []
    part_name = str(raw.get("opamp_part") or "")[:40]
    part = lookup(part_name)

    def num(key, default=None, lo=None, hi=None, optional=False):
        v = raw.get(key)
        if v is None or v == "":
            if optional:
                return 0.0
            if default is None:
                label = {"input_v": "input signal level", "output_v": "output level"}.get(key, key)
                raise SpecError(f"I could not find the {label} in your request. Give an input level and an output level "
                                f"(or a gain), for example 'amplify 20 mV to 2 V'. This MVP designs single-stage op-amp amplifiers.")
            assumed.append(key)
            return default
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise SpecError(f"Field {key} must be a number, got {v!r}")
        if v < 0:
            raise SpecError(f"Field {key} is negative ({v:g}). Only positive signal amplitudes are supported.")
        if lo is not None and v < lo or hi is not None and v > hi:
            raise SpecError(f"Field {key}={v} outside allowed range [{lo}, {hi}]")
        return v

    input_v = num("input_v", lo=1e-7, hi=100)
    output_v = num("output_v", lo=1e-4, hi=100)
    supply_default = part["typical_supply_v"] if part else 5.0
    supply_v = num("supply_v", default=supply_default, lo=1.8, hi=40)
    bw = num("bandwidth_hz", default=1000, lo=0.1, hi=1e8)
    i_out = num("output_current_a", lo=1e-7, hi=1.0, optional=True)
    load = num("load_ohm", lo=1.0, hi=1e7, optional=True)
    st = raw.get("signal_type", "single_ended")
    pol = raw.get("polarity", "any")
    if st not in SIGNAL_TYPES:
        raise SpecError(f"signal_type must be one of {SIGNAL_TYPES}")
    if pol not in POLARITIES:
        raise SpecError(f"polarity must be one of {POLARITIES}")
    spec = Spec(input_v, output_v, supply_v, bw, st, pol, bool(raw.get("low_noise", False)),
                str(raw.get("notes", ""))[:300], i_out, part_name, assumed, load_ohm=load)
    if not 0.01 <= spec.gain <= 10000:
        raise SpecError(f"Required gain {spec.gain:.3g} is outside the supported range 0.01 to 10000.")
    return spec