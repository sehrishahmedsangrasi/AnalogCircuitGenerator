# AI-Assisted Analog Circuit Architecture Designer

Type an analog requirement in plain English and get a **verified op-amp circuit design**: extracted specs, the chosen topology with the reason,
E96 resistor values, a diagram, an ngspice check of gain and bandwidth, the expected output voltage, and a plain-language explanation.

> *"Amplify a 20 mV sensor signal to 2 V using a 5 V supply."* → non-inverting amplifier, Rf = 113 kΩ, Rg = 1.15 kΩ, gain 99.3 verified in ngspice.

**Live demo:** https://ai-circuit-designer.streamlit.app/

## Core idea: the LLM never designs the circuit

| Step | Who does it |
|---|---|
| Read the request and extract specs as JSON | Gemini (LLM), validated by Python |
| Reject unsupported requests (filters, multi-stage, output offsets) | Python rules |
| Choose the topology, calculate E96 resistor values, check supply and bandwidth | Python rules and equations |
| Simulate the circuit and measure gain and bandwidth | ngspice |
| Pass or fail verdict | Python (never the LLM) |
| Explain the result in plain language | Gemini, from computed values only |

```
English request → guard → Gemini (JSON) → validation → topology + E96 design → ngspice AC check → diagram + explanation
```

## What it supports (MVP)

- Three single-stage topologies: **inverting**, **non-inverting** (including voltage follower) and a **three-op-amp instrumentation amplifier**.
- Gain from 0.01 to 10,000, supplies from 1.8 to 40 V, optional load resistance and output-current budget.
- Optional named part: µA741C (datasheet gain-bandwidth, minimum supply and swing limits, cited from TI).
- Honest reporting: values you did not state are listed as **assumed**, infeasible designs never show a pass, and the verdict says exactly what was checked.

### Not supported yet (rejected or flagged)
Filters, multi-stage designs, output reference or DC offset, negative input ranges, true single-supply biasing, DC / transient / CMRR / noise analysis,
and real manufacturer SPICE models. The simulation uses a generic single-pole op-amp (GBW 10 MHz) unless a known part is named, and checks AC gain and
bandwidth only. See [docs/MVP_LIMITS.md](docs/MVP_LIMITS.md) for the full list.

## Quick start

**Requirements:** Python 3.10+, [ngspice](https://ngspice.sourceforge.io/), and optionally a free Gemini API key from Google AI Studio.

```bash
git clone <this-repo-url>
cd <repo-folder>
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

- **ngspice:** Linux `sudo apt install ngspice`, macOS `brew install ngspice`, Windows: download from the ngspice site and add the `bin` folder to PATH
  (or set `NGSPICE_PATH` to `ngspice_con.exe`). Without ngspice the app still runs but labels its numbers as equations, not a simulation.
- **Gemini key:** set the `GEMINI_API_KEY` environment variable, or copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and paste the key.
  Without a key the app falls back to a limited regex extractor. Never commit your key.
- **Model ids** live in `config.py`; change them there if Google renames a model.

## Deploy (free)
Streamlit Community Cloud: connect the repository, set the main file to `app.py`, add `GEMINI_API_KEY` under *Secrets*.
`packages.txt` installs ngspice on the server.

## Testing and evaluation

```bash
pytest -q                                                   # unit tests
python -m eval.run_eval --delay 10                          # 30-prompt test set (uses Gemini if a key is set)
python -m eval.run_eval --file eval/prompts_paraphrase.json # same request, different wordings
python -m eval.run_eval --file eval/prompts_unsupported.json
```

| Test set | Purpose | Result |
|---|---|---|
| 30 prompts (normal, edge, infeasible, missing info, invalid, textbook-style) | topology, gain and verdict | 30/30 as expected |
| 12 paraphrases (4 groups of 3 wordings) | consistent answers across wording | 12/12 |
| 3 unsupported requests | clear rejection, no misleading design | 3/3 rejected |

The expected answers in the 30-prompt set were written by the team, so they are also cross-checked against independent worked examples
(IGNOU Example 14.2, Penn State ME345 Lecture 24, McMaster ECE 2EI4 Lecture 7, TI SBOA270 and SBOA282). The tool picks its own E96 values, so resistor
values differ from the sources while the gain ratio matches. Results are saved to `eval/results.csv`.

## Project structure

```
app.py                 Streamlit chat interface
config.py              model ids and design assumptions
core/
  spec.py              JSON schema, validation, assumed-field tracking
  guard.py             rejects unsupported requests, normalises negative gain
  extract.py           Gemini extraction (retries, backup model) + regex fallback
  design.py            topology rules, E96 resistor search, feasibility checks
  parts.py             op-amp table (µA741C)
  netlist.py           ngspice netlist generation
  simulate.py          runs ngspice, measures gain and bandwidth, builds the verdict
  diagram.py           Graphviz diagrams
  explain.py           expected output, mechanism text, LLM explanation
tests/                 unit tests
eval/                  test prompts and evaluator
docs/                  PRD and MVP limits
```

## Roadmap (final version)
Simulate-and-fix loop (up to 3 attempts), a small verified op-amp table, single-supply designs with an output reference, transient clipping and
common-mode rejection checks, Sallen-Key low-pass and high-pass filters, retrieval with citations over a small knowledge base, a one-page PDF report,
and a 40+ prompt evaluation. Details and priorities are in [docs/PRD.md](docs/PRD.md).

## Prior work and sources
This project is an application built on existing methods and tools; it does not claim a new method.
AnalogCoder, EEsizer (LLM transistor sizing with simulation in the loop), AnalogSAGE, Masala-CHAI, CircuitRubric; Google Gemini API; ngspice; Streamlit;
Graphviz; Texas Instruments UA741 datasheet and application notes SBOA270 and SBOA282.

## Privacy note
On Gemini's free tier, prompts may be used by Google to improve its products. Send only demo or test prompts, nothing confidential.

## Disclaimer
Designs are educational starting points checked by a simplified small-signal simulation. They are not production-ready, tolerance-checked or certified.

## License
MIT (see `LICENSE`).