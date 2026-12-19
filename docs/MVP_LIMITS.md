# MVP limits: AI analog circuit designer (paste this to the tester LLM)

## Your job
Write test questions for a small tool that turns a plain-English analog requirement into an op-amp circuit. For each question give:
prompt | expected topology | expected gain | hand-check formula | expected feasible yes/no | what it tests | category (A-G below).
Use only the abilities listed under "Supported". Put anything from "Not supported" only in category F, labelled "known unsupported".
Make about 30 questions: roughly 10 normal, 5 edge, 5 infeasible, 4 missing-info, 3 invalid, 3 known-unsupported.

## What the tool does
Pipeline: LLM extracts specs as JSON (validated) -> Python rules pick the topology and E96 (1%) resistor values -> ngspice runs an AC sweep -> Graphviz diagram + explanation.
The LLM never chooses components. Python decides pass or fail.

## Supported (the only things to test as normal)
- Topologies: inverting, non-inverting (gain about 1 gives a voltage follower), 3-op-amp instrumentation amplifier.
- Topology rules: differential sources (bridge, strain gauge, load cell, thermocouple, "common-mode noise", "instrumentation") -> instrumentation amp.
  Gain below 1 -> inverting. The user saying "inverting" or "non-inverting" is honoured (non-inverting with gain below 1 switches to inverting).
  Otherwise single-ended with gain 1 or more -> non-inverting.
- Inputs are AMPLITUDES in volts (peak). Gain = Vout/Vin. A stated gain with an input voltage gives Vout = Vin x gain.
- Allowed ranges: gain 0.01-10000; input 0.1 uV-100 V; output 0.1 mV-100 V; total supply 1.8-40 V; bandwidth 0.1 Hz-100 MHz; output current 0.1 uA-1 A.
- Formulas: non-inverting G = 1 + Rf/Rg; inverting G = -Rf/Rin (the tool reports magnitude); instrumentation G = 1 + 2*R1/Rg with R1 = R2 = 10 kOhm fixed.
  Instrumentation gain is only achievable from about 1.2 to 2001 (Rg from 100 kOhm down to 10 Ohm).
- Resistor ranges: normal Rg/Rin 1k-100k, Rf up to 1M; "low noise" uses smaller resistors (Rg/Rin 100 Ohm-10k).
  Resistor VALUES may differ from a textbook; only the gain ratio must match (within about 1-2% from E96 rounding).
- Bandwidth estimate = GBW / closed-loop gain. Default generic op-amp: GBW 10 MHz, 100 dB DC gain. Example: gain 100 -> about 100 kHz.
- Supply model: symmetric +/- (supply/2). Output amplitude must be <= supply/2 - 0.1 V (generic part), otherwise "does not fit" and infeasible.
- Load: default 10 kOhm. If an OUTPUT CURRENT is specified, the feedback network is limited to 25% of it, and the load is computed:
  RL = Vout / (Iout - Ifeedback), snapped to E96. (Instrumentation amp: feedback current not included, a warning is shown.)
- One known part: uA741C (say "741" or "uA741C"). Datasheet values used: GBW 1 MHz, min total supply 7 V, output headroom 2 V from each rail,
  recommended up to 30 V total. If the user names a 741 but no supply, 30 V is assumed. Other part numbers are NOT modelled (generic op-amp used, with a note).
- Missing values: if the user gives no supply -> 5 V assumed (30 V for a 741); no bandwidth -> 1 kHz assumed. Both are listed as "assumed" in the output.
- PASS means only: ngspice ran, gain within 5% of target, bandwidth at or above the requirement, and the design is flagged feasible.
  The verdict wording is "PASSED the AC gain and bandwidth check only; other checks were not run".

## Not supported (do not test as normal; use only in category F)
Filters (Sallen-Key etc.), multi-stage designs, comparators, current/transimpedance amplifiers, DC offsets, an output reference voltage (e.g. output centred on 2.5 V),
asymmetric or negative input ranges, true single-supply biasing, a stated gain that conflicts with the voltage endpoints, op-amp selection from a catalogue
(only the 741 exists), CMRR, noise, slew rate, DC operating point, transient analysis, temperature, real manufacturer SPICE models, PCB or schematic drawings.
Known weakness: prompts with an output reference (like "centred on 2.5 V") will be extracted wrongly; this is a known bug, not a pass.

## Question categories
A normal in-scope | B edge (gain exactly 1, gain 0.25, gain near INA limits 1.2 and 2001) | C infeasible expected (output too large for supply,
bandwidth too high, 741 on 5 V, INA gain above 2001, impossible output current) | D missing information (no supply, no bandwidth; check "assumed" is shown)
| E invalid or gibberish (no numbers, absurd gain such as 100000, negative values) expect a clear error message and no crash | F known unsupported
| G textbook style with named op-amp and output current.

## Verified example answers (computed from the real code)
| Prompt | Topology | Result |
|---|---|---|
| Amplify 20 mV to 2 V, 5 V supply, 1 kHz | non-inverting | Rf 113k, Rg 1.15k, G 99.26, BW about 100 kHz, feasible |
| 0.1 V to 1 V, inverting, 5 V supply | inverting | Rin 1k, Rf 10k, G 10 |
| Attenuate 4 V to 1 V, 5 V supply | inverting | Rin 1.02k, Rf 255 Ohm, G 0.25 |
| 1 V in, 1 V out | non-inverting | voltage follower, G 1 |
| Strain gauge 5 mV differential to 1 V, 5 V supply, 1 kHz | instrumentation | Rg 100 Ohm, G 201, BW about 49.8 kHz, feasible |
| Differential 1 mV to 3 V, 5 V supply | instrumentation | INFEASIBLE (gain 3000 above 2001, output does not fit) |
| 0.1 V to 2 V, 5 V supply, 1 MHz bandwidth | non-inverting | INFEASIBLE (bandwidth about 500 kHz) |
| 20 mV to 2.5 V, 5 V supply | non-inverting | INFEASIBLE (2.5 V does not fit +/-2.5 V supply) |
| 741C, 0.2 V in, gain 10, output current 0.1 mA, supply +/-15 V (30 V) | non-inverting | Rf 102k, Rg 11.3k, RL about 24.3k, BW about 100 kHz, feasible |
| Same with 741C on a 5 V supply | non-inverting | INFEASIBLE (741 needs at least 7 V) |

## How a human checks each answer
1. Topology matches the expected one.
2. Hand-compute gain from the shown resistors with the formulas above; it must be within about 2% of the target.
3. "Checked with: ngspice" appears and the simulated gain is within 5% of the target.
4. Infeasible cases must show a warning and must NOT show a PASS verdict.
5. Assumed fields (supply, bandwidth) are listed when the user did not give them.