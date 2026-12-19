"""Graphviz DOT strings, rendered in Streamlit with st.graphviz_chart (no Graphviz install needed).
Resistors are boxes, op-amps are labelled boxes, small circles are circuit nodes. Supplies and load are drawn."""
from core.design import Design
from core.e96 import fmt

HEAD = ('digraph circuit { rankdir=LR; nodesep=0.5; ranksep=0.7; '
        'node [fontname="Helvetica", shape=box, style=rounded]; edge [fontname="Helvetica", fontsize=10]; ')
OPAMP = 'style="filled", fillcolor="#e8f0fe"'
JUNC = 'shape=circle, width=0.5, fixedsize=true, style=solid'
PLAIN = 'shape=plaintext'


def to_dot(d: Design) -> str:
    c = d.components
    load = f'RL [label="Load = {fmt(d.load_ohm)}Ω"]; '
    out_nodes = f'OUT [label="out", {JUNC}]; Vout [{PLAIN}]; GND [{PLAIN}, label="GND"]; '
    out_edges = 'OUT -> Vout; OUT -> RL; RL -> GND; '
    supplies = f'VCC [{PLAIN}, label="+Vcc"]; VEE [{PLAIN}, label="−Vee"]; VCC -> U1 [style=dashed]; VEE -> U1 [style=dashed]; '
    if d.topology == "non_inverting":
        if c["Rf"] == 0:  # voltage follower
            return (HEAD + f'Vin [{PLAIN}]; U1 [label="Op-amp", {OPAMP}]; {out_nodes}{load}'
                    f'Vin -> U1 [label="+"]; U1 -> OUT; OUT -> U1 [label="− tied to output"]; {supplies}{out_edges}}}')
        return (HEAD + f'Vin [{PLAIN}]; U1 [label="Op-amp", {OPAMP}]; {out_nodes}{load}'
                f'Rf [label="Rf = {fmt(c["Rf"])}Ω"]; Rg [label="Rg = {fmt(c["Rg"])}Ω"]; J [label="−", {JUNC}]; '
                f'Vin -> U1 [label="+"]; J -> U1 [label="− input"]; U1 -> OUT; OUT -> Rf; Rf -> J; J -> Rg; Rg -> GND; '
                f'{supplies}{out_edges}}}')
    if d.topology == "inverting":
        return (HEAD + f'Vin [{PLAIN}]; U1 [label="Op-amp", {OPAMP}]; {out_nodes}{load}'
                f'Rin [label="Rin = {fmt(c["Rin"])}Ω"]; Rf [label="Rf = {fmt(c["Rf"])}Ω"]; J [label="−", {JUNC}]; '
                f'Vin -> Rin; Rin -> J; J -> U1 [label="− input"]; GND -> U1 [label="+ input (grounded)"]; '
                f'U1 -> OUT; OUT -> Rf; Rf -> J; {supplies}{out_edges}}}')
    # 3 op-amp instrumentation amplifier: Vout = G * (V+ - V-), G = 1 + 2*R1/Rg
    return (HEAD + f'Vp [{PLAIN}, label="V+"]; Vm [{PLAIN}, label="V−"]; '
            f'U1 [label="Buffer U1", {OPAMP}]; U2 [label="Buffer U2", {OPAMP}]; '
            f'R1a [label="R1 = {fmt(c["R1"])}Ω"]; R1b [label="R1 = {fmt(c["R1"])}Ω"]; '
            f'Rg [label="Rg = {fmt(c["Rg"])}Ω\\n(sets gain)"]; J1 [label="−", {JUNC}]; J2 [label="−", {JUNC}]; '
            f'U3 [label="Difference amp U3\\n(4 × R2 = {fmt(c["R2"])}Ω)\\nunity gain", {OPAMP}]; {out_nodes}{load}'
            f'SUP [{PLAIN}, label="±supply to all 3 op-amps"]; '
            'Vp -> U1 [label="+"]; Vm -> U2 [label="+"]; '
            'U1 -> R1a [label="out"]; R1a -> J1; J1 -> U1 [label="− input"]; '
            'U2 -> R1b [label="out"]; R1b -> J2; J2 -> U2 [label="− input"]; '
            'J1 -> Rg [dir=none]; Rg -> J2 [dir=none]; '
            'U1 -> U3 [label="+"]; U2 -> U3 [label="−"]; GND -> U3 [label="reference 0 V"]; U3 -> OUT; '
            'SUP -> U1 [style=dashed]; SUP -> U2 [style=dashed]; SUP -> U3 [style=dashed]; '
            f'{out_edges}}}')