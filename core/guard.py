"""Deterministic safety nets (Python decides, not the LLM):
 - reject request types this MVP cannot design, with a clear message
 - normalise a negative stated gain
 - drop output-current / load values the LLM invented"""
import re
from core.spec import SpecError

# "Output reference: 0 V" (or ground) means NO offset, so it is allowed.
ZERO_REF = [
    r"\bvref\s*(?:of|is|=|:)?\s*0(?:\.0*)?\s*v\b",
    r"(?:output\s+)?reference(?:\s+voltage)?\s*(?:of|is|=|:)?\s*0(?:\.0*)?\s*v\b",
    r"(?:output\s+)?reference(?:\s+voltage)?\s*(?:of|is|=|:)?\s*(?:ground|gnd)\b",
]
UNSUPPORTED = [
    ("filter",
     r"\bfilters?\b|sallen|low[- ]?pass|high[- ]?pass|band[- ]?pass|band[- ]?stop|\bnotch\b|cut-?off",
     "Filters (low-pass, high-pass, band-pass, Sallen-Key) are not supported in this MVP; they are planned for the final "
     "version. This tool designs single-stage op-amp amplifiers: inverting, non-inverting and instrumentation."),
    ("multi_stage",
     r"two[- ]stage|three[- ]stage|multi[- ]?stage|cascad|second stage",
     "Multi-stage designs are not supported in this MVP. Ask for a single amplifier stage."),
    ("output_reference",
     r"\bcentre|\bcenter|output reference|reference voltage|\bvref\b|\boffset\b|mid[- ]?rail|mid[- ]?supply",
     "An output reference or DC offset (for example 'centred around 2.5 V') is not supported yet, and ignoring it would give "
     "a wrong gain. Please describe the signal amplitude and the gain you want, without a reference voltage."),
]

NEG_GAIN = re.compile(r"gain\D{0,25}?[-−–]\s*\d")
CURRENT_UNIT = re.compile(r"\d\s*(?:m|µ|μ|u)?a\b|\d\s*amps?\b|milliamp|microamp")


def strip_zero_reference(t: str) -> str:
    for p in ZERO_REF:
        t = re.sub(p, " ", t)
    return t


def check_supported(text: str) -> None:
    t = strip_zero_reference(text.lower())
    for _key, pattern, message in UNSUPPORTED:
        if re.search(pattern, t):
            raise SpecError(message)


def has_negative_gain(text: str) -> bool:
    return bool(NEG_GAIN.search(text.lower()))


def normalize_raw(raw, text: str):
    """A stated negative gain (gain -10) means: inverting stage, positive magnitudes."""
    if isinstance(raw, dict) and has_negative_gain(text):
        for k in ("input_v", "output_v"):
            try:
                raw[k] = abs(float(raw[k]))
            except (TypeError, ValueError, KeyError):
                pass
        raw["polarity"] = "inverting"
    return raw


def drop_invented_values(spec, text: str):
    """The LLM sometimes turns 'load 10 kOhm' into an output current. If the prompt has no current unit, remove it."""
    t = text.lower()
    if spec.output_current_a and not CURRENT_UNIT.search(t):
        spec.output_current_a = 0.0
        spec.notes = (spec.notes + " Output current was not stated by the user and was ignored.").strip()
    if spec.load_ohm and not re.search(r"load|ω|ohm|resist", t):
        spec.load_ohm = 0.0
    return spec