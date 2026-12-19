"""Run ngspice in batch mode and extract DC-ish gain and -3 dB bandwidth. Falls back to equations if ngspice is missing."""
import os, shutil, subprocess, tempfile
from config import GAIN_TOL
from core.design import Design
from core.netlist import build_netlist
from core.spec import Spec


def parse_wrdata(path):
    """Return [(freq, magnitude)]. wrdata columns differ between versions: take first non-zero value after freq."""
    pts = []
    for line in open(path):
        parts = line.split()
        try:
            nums = [float(x) for x in parts]
        except ValueError:
            continue
        if len(nums) < 2:
            continue
        val = next((x for x in nums[1:] if x != 0), 0.0)
        pts.append((nums[0], val))
    return pts


def analyse(pts):
    """gain at lowest frequency, and first frequency where magnitude drops below gain/sqrt(2)."""
    gain0 = pts[0][1]
    target = gain0 / (2 ** 0.5)
    bw = None
    for (f1, m1), (f2, m2) in zip(pts, pts[1:]):
        if m1 >= target > m2:   # log-linear interpolation
            import math
            frac = (m1 - target) / (m1 - m2)
            bw = 10 ** (math.log10(f1) + frac * (math.log10(f2) - math.log10(f1)))
            break
    return gain0, bw


def simulate(d: Design, spec: Spec) -> dict:
    result = {"tool": None, "gain": None, "bw_hz": None, "pass": False, "message": ""}
    exe = os.getenv("NGSPICE_PATH") or shutil.which("ngspice") or shutil.which("ngspice_con")
    netlist = build_netlist(d, f_stop=max(1e8, d.bw_estimate_hz * 100))
    result["netlist"] = netlist
    if exe is None:
        result.update(tool="equations (ngspice NOT installed)", gain=d.gain_designed, bw_hz=d.bw_estimate_hz,
                      message="ngspice not found, so these numbers are the first-order equations, NOT a simulation.")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            cir = os.path.join(tmp, "amp.cir")
            open(cir, "w").write(netlist)
            try:
                subprocess.run([exe, "-b", "amp.cir"], cwd=tmp, capture_output=True, text=True, timeout=60)
                pts = parse_wrdata(os.path.join(tmp, "sim_out.txt"))
                gain, bw = analyse(pts)
                result.update(tool="ngspice", gain=gain, bw_hz=bw)
            except Exception as e:
                result.update(tool="equations (ngspice failed)", gain=d.gain_designed, bw_hz=d.bw_estimate_hz,
                              message=f"ngspice run failed ({type(e).__name__}); showing equation values instead.")
    result["analyses_done"] = ["AC small-signal sweep: low-frequency gain and −3 dB bandwidth"]
    result["not_checked"] = ["DC operating point and output swing / clipping", "Transient response",
                             "Common-mode rejection (CMRR)", "Noise, offset, slew rate, temperature",
                             "Real manufacturer op-amp model"]
    if d.part_name:
        result["model_note"] = (f"Single-pole model using the datasheet gain-bandwidth product ({d.gbw_hz/1e6:g} MHz) of the "
                                f"{d.part_name}. This is NOT the manufacturer's full model.")
    elif spec.opamp_part:
        result["model_note"] = (f"You named '{spec.opamp_part}', which is not in this app's part table. A generic single-pole "
                                f"op-amp (GBW {d.gbw_hz/1e6:g} MHz) was simulated instead, so the bandwidth does not apply to that part.")
    else:
        result["model_note"] = f"Generic single-pole op-amp (GBW {d.gbw_hz/1e6:g} MHz, 100 dB DC gain); no specific part."
    g_ok = abs(result["gain"] - spec.gain) / spec.gain <= GAIN_TOL
    bw_ok = result["bw_hz"] is None or result["bw_hz"] >= spec.bandwidth_hz
    result["gain_ok"], result["bw_ok"] = g_ok, bw_ok
    result["pass"] = bool(g_ok and bw_ok and d.feasible and result["tool"] == "ngspice")
    if result["pass"]:
        result["verdict"] = "PASSED the AC gain and bandwidth check only; the other checks were not run"
    else:
        why = []
        if not g_ok:
            why.append("gain outside tolerance")
        if not bw_ok:
            why.append("bandwidth below requirement")
        if not d.feasible:
            why.append("design flagged infeasible (see warnings)")
        if result["tool"] != "ngspice":
            why.append("ngspice did not run")
        result["verdict"] = "NOT verified as passing: " + ", ".join(why)
    return result