"""Rules + equations choose the topology and component values. No LLM involved."""
from dataclasses import dataclass, field
from config import HEADROOM_V, DEFAULT_GBW_HZ
from core.e96 import e96_values, fmt, snap
from core.parts import lookup
from core.spec import Spec

I_FB_FRACTION = 0.25      # when an output current is specified, the feedback network may use at most 25 % of it
DEFAULT_LOAD_OHM = 10e3
DEFAULT_LOAD_NOTE = "default 10 kΩ test load (no output current was specified)"


@dataclass
class Design:
    topology: str                       # "inverting" | "non_inverting" | "instrumentation"
    reason: str
    components: dict                    # name -> ohms
    gain_target: float
    gain_designed: float                # with the snapped E96 values
    bw_estimate_hz: float               # GBW / closed-loop gain (first-order estimate)
    gbw_hz: float = DEFAULT_GBW_HZ
    warnings: list = field(default_factory=list)
    feasible: bool = True
    load_ohm: float = DEFAULT_LOAD_OHM
    load_note: str = DEFAULT_LOAD_NOTE
    output_current_a: float = 0.0       # CALCULATED total output current (load + feedback network)
    part_name: str = ""                 # known part from the table, "" for generic

    def to_dict(self):
        return {
            "topology": self.topology, "reason": self.reason,
            "components_ohms": self.components,
            "components_pretty": {k: fmt(v) + "Ω" for k, v in self.components.items()},
            "load_pretty": fmt(self.load_ohm) + "Ω", "load_note": self.load_note,
            "output_current_calc_ua": round(self.output_current_a * 1e6, 1),
            "gain_target": round(self.gain_target, 4),
            "gain_designed": round(self.gain_designed, 4),
            "gain_error_pct": round(100 * (self.gain_designed - self.gain_target) / self.gain_target, 3),
            "bw_estimate_hz": round(self.bw_estimate_hz, 1),
            "gbw_hz": self.gbw_hz, "part": self.part_name or "generic op-amp",
            "warnings": self.warnings, "feasible": self.feasible,
        }


def choose_topology(spec: Spec):
    g = spec.gain
    if spec.signal_type == "differential":
        if g < 1:
            return "instrumentation", "Differential source needs high common-mode rejection; the INA gain formula needs G ≥ 1, so this will be flagged."
        return "instrumentation", ("Differential/bridge-type source: an instrumentation amplifier rejects common-mode "
                                   "noise, has very high input impedance, and sets gain with one resistor.")
    if spec.polarity == "inverting":
        return "inverting", "You asked for an inverting stage."
    if spec.polarity == "non_inverting":
        if g < 1:
            return "inverting", "Non-inverting stages cannot attenuate (gain ≥ 1), so an inverting stage is used instead."
        return "non_inverting", "You asked for a non-inverting stage."
    if g < 1:
        return "inverting", "Gain below 1 cannot be made with a non-inverting stage; inverting stage attenuates with Rf < Rin."
    return "non_inverting", ("Single-ended gain ≥ 1: non-inverting stage keeps the sensor's phase and gives very high input "
                             "impedance, so it does not load the sensor.")


def _search_ratio(target_ratio, rg_vals, rf_vals, ok=None):
    """Find E96 pair (rg, rf) with rf/rg closest to target; ties -> smaller rg (lower thermal noise).
    `ok(rg, rf)` can reject pairs (used for the output-current limit). Returns None if nothing qualifies."""
    best = None
    for rg in rg_vals:
        for rf in rf_vals:
            if ok is not None and not ok(rg, rf):
                continue
            err = abs(rf / rg - target_ratio) / target_ratio
            key = (round(err, 6), rg)
            if best is None or key < best[0]:
                best = (key, rg, rf)
    return None if best is None else (best[1], best[2])


def feedback_current(topo, comps, vout):
    """Current the op-amp output must push into its own feedback network (amps)."""
    if topo == "non_inverting":
        return 0.0 if comps["Rf"] == 0 else vout / (comps["Rf"] + comps["Rg"])
    if topo == "inverting":
        return vout / comps["Rf"]
    return 0.0   # instrumentation: output-stage feedback current not modelled (warned below)


def design(spec: Spec, gbw_hz: float = DEFAULT_GBW_HZ) -> Design:
    topo, reason = choose_topology(spec)
    g = spec.gain
    warns, feasible = [], True
    part = lookup(spec.opamp_part)
    if part:
        gbw_hz = part["gbw_hz"]
    headroom = part["headroom_v"] if part else HEADROOM_V
    half_supply = spec.supply_v / 2

    if part:
        if spec.supply_v < part["min_supply_v"]:
            feasible = False
            warns.append(f"{part['name']} needs at least {part['min_supply_v']:g} V total supply ({part['source']}); "
                         f"{spec.supply_v:g} V is too low for this part.")
        elif spec.supply_v > part["max_supply_v"]:
            warns.append(f"{spec.supply_v:g} V is above the recommended maximum of {part['max_supply_v']:g} V for {part['name']}.")
    if spec.output_v > half_supply - headroom:
        warns.append(f"Output amplitude {spec.output_v:g} V does not fit: with a {spec.supply_v:g} V supply "
                     f"(±{half_supply:g} V) the op-amp can swing about ±{half_supply - headroom:g} V. Raise the supply or lower the gain.")
        feasible = False

    min_total = spec.output_v / (I_FB_FRACTION * spec.output_current_a) if spec.output_current_a else 0.0
    lo, hi = (100, 10e3) if spec.low_noise else (1e3, 100e3)   # low-noise => smaller resistors
    if topo == "non_inverting":
        rg_vals = e96_values(lo, hi)
        rf_vals = e96_values(lo, 1e6)
        if g <= 1.0001:  # unity gain: voltage follower
            comps, g_real = {"Rf": 0.0, "Rg": float("inf")}, 1.0
            reason += " (Gain ≈ 1, so this is a voltage follower.)"
        else:
            ok = (lambda rg, rf: rg + rf >= min_total) if min_total else None
            rg, rf = _search_ratio(g - 1, rg_vals, rf_vals, ok) or _search_ratio(g - 1, rg_vals, rf_vals)
            comps, g_real = {"Rf": rf, "Rg": rg}, 1 + rf / rg
        bw = gbw_hz / g_real
    elif topo == "inverting":
        rin_vals = e96_values(lo, hi)
        rf_vals = e96_values(lo / 10, 1e6)
        ok = (lambda rin, rf: rf >= min_total) if min_total else None
        rin, rf = _search_ratio(g, rin_vals, rf_vals, ok) or _search_ratio(g, rin_vals, rf_vals)
        comps, g_real = {"Rin": rin, "Rf": rf}, rf / rin
        bw = gbw_hz / (1 + g_real)
        warns.append("Inverting stage: output is 180° out of phase with the input and input impedance equals Rin.")
    else:  # instrumentation (3 op-amp)
        r1 = 10e3
        if g < 1:
            feasible = False
            warns.append("An instrumentation amplifier built this way needs gain ≥ 1.")
            comps, g_real, bw = {"R1": r1, "Rg": 1e9, "R2": 10e3}, 1.0, gbw_hz
        else:
            rg_vals = e96_values(10, 100e3)
            rg_best = min(rg_vals, key=lambda r: abs((1 + 2 * r1 / r) - g))
            comps = {"R1": r1, "Rg": rg_best, "R2": 10e3}
            g_real = 1 + 2 * r1 / rg_best
            bw = gbw_hz / g_real                       # first stage sets the bandwidth
            if rg_best == min(rg_vals) and abs(g_real - g) / g > 0.02:
                warns.append("Requested gain is above what Rg can reach with R1 = 10 kΩ; reduce gain or split into two stages.")
                feasible = False

    # ---- load resistor and output current ----
    load_ohm, load_note = DEFAULT_LOAD_OHM, DEFAULT_LOAD_NOTE
    if spec.load_ohm:
        load_ohm, load_note = spec.load_ohm, "the load resistance you stated"
    i_fb = feedback_current(topo, comps, spec.output_v)
    if spec.output_current_a:
        i_spec = spec.output_current_a
        i_load = i_spec - i_fb
        if topo == "instrumentation":
            warns.append("Output-stage feedback current of the instrumentation amplifier is not included in the load calculation.")
        if i_load <= 0:
            feasible = False
            warns.append(f"The feedback network alone draws {i_fb*1e6:.0f} µA, which is more than the {i_spec*1e6:.0f} µA "
                         f"output-current budget. Larger feedback resistors would be needed than this search could use.")
        elif not spec.load_ohm:
            load_ohm = snap(spec.output_v / i_load)
            load_note = (f"computed from the output-current spec: RL = Vout / (Iout − Ifeedback) = "
                         f"{spec.output_v:g} V / ({i_spec*1e6:.0f} µA − {i_fb*1e6:.1f} µA), snapped to E96")
    i_total = spec.output_v / load_ohm + i_fb
    if spec.output_current_a and abs(i_total - spec.output_current_a) / spec.output_current_a > 0.05:
        feasible = False
        warns.append(f"Calculated output current {i_total*1e6:.0f} µA differs from the requested "
                     f"{spec.output_current_a*1e6:.0f} µA by more than 5 %.")

    err = abs(g_real - g) / g
    if err > 0.02:
        warns.append(f"E96 snapping leaves a {100*err:.1f} % gain error.")
    if bw < spec.bandwidth_hz:
        warns.append(f"Estimated bandwidth {bw:,.0f} Hz is below the required {spec.bandwidth_hz:,.0f} Hz "
                     f"(op-amp GBW {gbw_hz/1e6:g} MHz). Use a faster op-amp or split the gain over two stages.")
        feasible = False
    return Design(topo, reason, comps, g, g_real, bw, gbw_hz, warns, feasible,
                  load_ohm, load_note, i_total, part["name"] if part else "")