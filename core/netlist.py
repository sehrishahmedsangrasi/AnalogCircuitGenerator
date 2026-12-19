"""Build an ngspice netlist from a Design. Pure string templates: no LLM."""
import math
from config import OPAMP_A0
from core.design import Design


def opamp_subckt(gbw_hz: float) -> str:
    fp = gbw_hz / OPAMP_A0                 # dominant pole
    cp = 1 / (2 * math.pi * 1e3 * fp)      # with Rp = 1k
    return f""".subckt OPAMP inp inn out
Rin inp inn 1e12
E1 n1 0 inp inn {OPAMP_A0:g}
Rp n1 n2 1k
Cp n2 0 {cp:.6g}
Eo out 0 n2 0 1
.ends OPAMP
"""


def build_netlist(d: Design, f_start=1.0, f_stop=1e8) -> str:
    c = d.components
    RL = f"Rload out 0 {d.load_ohm:g}"
    head = f"* {d.topology} amplifier (auto-generated)\n" + opamp_subckt(d.gbw_hz)
    if d.topology == "non_inverting":
        if c["Rf"] == 0:   # follower
            body = f"Vin in 0 AC 1\nXU1 in out out OPAMP\n{RL}\n"
        else:
            body = (f"Vin in 0 AC 1\nXU1 in inn out OPAMP\nRf out inn {c['Rf']:g}\n"
                    f"Rg inn 0 {c['Rg']:g}\n{RL}\n")
    elif d.topology == "inverting":
        body = (f"Vin in 0 AC 1\nRin in inn {c['Rin']:g}\nRf inn out {c['Rf']:g}\n"
                f"XU1 0 inn out OPAMP\n{RL}\n")
    else:  # 3 op-amp instrumentation amplifier; out = G*(Vp - Vm)
        body = (f"Vp p 0 AC 0.5\nVm m 0 AC 0.5 180\n"
                f"XU1 p n1 o1 OPAMP\nXU2 m n2 o2 OPAMP\n"
                f"R1a o1 n1 {c['R1']:g}\nRg n1 n2 {c['Rg']:g}\nR1b n2 o2 {c['R1']:g}\n"
                f"R3a o2 a {c['R2']:g}\nR3b o1 b {c['R2']:g}\n"
                f"R3f a out {c['R2']:g}\nR3g b 0 {c['R2']:g}\nXU3 b a out OPAMP\n{RL}\n")
    ctl = (f".ac dec 40 {f_start:g} {f_stop:g}\n.control\nrun\n"
           "wrdata sim_out.txt mag(v(out))\nquit\n.endc\n.end\n")
    return head + body + ctl