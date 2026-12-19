# PRD: AI-Assisted Analog Circuit Architecture Designer
**Version 2 (updated after MVP build)** · Dec 20, 2026 · Author: Sehrish
**Status:** MVP built and tested; final version planned.

## 1. Overview
**Problem.** Engineers and students spend time turning a requirement ("amplify a 20 mV sensor signal to about 2 V, low noise, 5 V supply") into a topology and
resistor values before any simulation starts.

**Solution.** A chat tool that turns a plain-English analog requirement into a verified op-amp circuit design with component values, a diagram, a simulation check
and an explanation.

**Design principle.** The language model only reads the request and explains the result. Python rules and equations choose the design, and a circuit simulator
(ngspice) checks it. No component value or connection is taken from the LLM.

**Scope.** Board-level analog signal conditioning with op-amps: amplifiers first, filters in the final version. Not transistor-level IC design, not layout or PCB,
and not production-certified designs.

## 2. Prior work and our contribution
| Built on (cited, not claimed) | Our contribution |
|---|---|
| Hosted LLM API (Google Gemini) | Prompt and strict JSON schema for requirement extraction, with Python validation |
| ngspice simulator | Topology rules and design equations in Python; netlist generation; verdict logic |
| Published approaches: AnalogCoder, EEsizer (simulation in the loop), AnalogSAGE, Masala-CHAI, CircuitRubric | The pipeline linking guard, extraction, design, simulation and explanation, with honest reporting of what was and was not checked |
| Texas Instruments datasheets and application notes | The deployed app, test sets and measured results |

## 3. Users and example
Primary users: electronics students, embedded and hardware engineers, and hobbyists who know what a circuit must do but not which topology fits.

*Input:* "Amplify a 20 mV sensor signal to 2 V using a 5 V supply."
*Output:* extracted specs (gain 100); non-inverting amplifier with the reason; Rf and Rg from the E96 series; Graphviz diagram; ngspice gain and bandwidth against
target; expected output voltage; plain-language explanation; downloadable netlist.

## 4. MVP scope (delivered)
**In scope:** Streamlit chat app; JSON requirement extraction with validation; three topologies (inverting, non-inverting, three-op-amp instrumentation amplifier);
rule-based topology selection with reason; E96 resistor design; output-swing, bandwidth and supply checks; ngspice AC check of gain and bandwidth; Graphviz diagram with
supplies and load; LLM explanation from computed values; netlist download; test sets; deployment.

**Out of scope for the MVP:** training any model; transistor-level, layout, PCB, RF and power design; filters, oscillators and multi-stage chains; live part-number lookup.

### Deviations from the original PRD (as built)
- Missing fields: the app returns a clear message naming the missing item instead of asking an interactive question.
- Values the user did not state (for example supply or bandwidth) use defaults and are listed as **assumed** in the result.
- A deterministic guard rejects unsupported request types (filters, multi-stage, non-zero output reference) with a clear explanation.
- A small part table with one entry (µA741C, values from the TI datasheet) was added early to avoid claiming results for a part that was not modelled.
- The verdict is worded "PASSED the AC gain and bandwidth check only" because DC, transient and common-mode checks are not run in the MVP.

## 5. Functional requirements
| ID | Requirement | Phase | Status |
|---|---|---|---|
| FR-1 | Natural-language requirement entered in a chat interface | MVP | Delivered |
| FR-2 | Specs extracted into a validated JSON object; missing required fields reported clearly | MVP | Delivered (message, not dialogue) |
| FR-3 | One of three topologies chosen by written rules, with the reason | MVP | Delivered |
| FR-4 | Resistor values computed in Python and snapped to E96 | MVP | Delivered |
| FR-5 | Output fit against the supply checked, with a warning | MVP | Delivered |
| FR-6 | ngspice netlist generated and run; simulated gain and bandwidth compared with target | MVP | Delivered (AC analysis) |
| FR-7 | Architecture diagram drawn | MVP | Delivered |
| FR-8 | Plain-language explanation using only computed values | MVP | Delivered |
| FR-9 | Public deployment running the test set | MVP | Deployment link: https://ai-circuit-designer.streamlit.app/ ; test sets run locally and on the deployed app |
| FR-10 | Simulate-and-fix loop, up to 3 attempts, each shown | Final | Planned |
| FR-11 | Sallen-Key second-order low-pass and high-pass filters | Final | Planned |
| FR-12 | Op-amp table with datasheet checks; retrieval with citations | Final | Planned |
| FR-13 | Netlist download and one-page PDF report | Final | Netlist delivered; PDF planned |

**Non-functional requirements:** response in under 30 seconds on the demo path; no value or connection used from the LLM without passing the Python checks;
every external source, tool or dataset cited.

## 6. Architecture and tech stack
```
English request → guard (Python) → Gemini JSON extraction → validation (Python) → topology rules + E96 design (Python)
              → ngspice AC check → verdict (Python) → diagram + explanation (Gemini, from computed values)
```
| Layer | Choice |
|---|---|
| Interface | Streamlit chat app |
| LLM | Gemini API (gemini-2.5-flash, backup model on the same key); regex backup extractor |
| Rules and equations | Python |
| Simulation | ngspice with a generic single-pole op-amp model (datasheet gain-bandwidth for known parts) |
| Diagram | Graphviz via Streamlit |
| Deployment | Streamlit Community Cloud (free), ngspice installed through `packages.txt` |

## 7. MVP results
**Test sets** (`eval/`): a 30-prompt set (normal, edge, infeasible, missing information, invalid, textbook-style), a 12-prompt paraphrase set (same request in different wording) and 3
unsupported requests.

| Measure | Result |
|---|---|
| 30-prompt set handled as expected (27 design prompts with correct topology, gain and verdict; 3 invalid prompts rejected) | 30/30 |
| Paraphrase consistency (4 groups of 3 wordings) | 12/12 |
| Unsupported requests rejected clearly instead of producing a misleading design | 3/3 |
| Designs expected to pass, verified by ngspice within the 5 % gain tolerance | all |
| Designs expected to fail (output too large, bandwidth too high, part supply too low), correctly flagged | all |

**Independent cross-checks.** The expected answers in our own test set were written by the team, so we also compared topology and gain against worked examples from
IGNOU Example 14.2, Penn State ME345 Lecture 24, McMaster ECE 2EI4 Lecture 7, and TI application notes SBOA270 and SBOA282. The tool chooses its own E96 values, so resistor values
differ from the sources while the gain ratio matches. The exact resistor values of SBOA282 were not verified; gain 10 was used as its reference.

**Known limitations of the MVP (reported, not hidden).** AC small-signal analysis only (no DC operating point, clipping, transient, noise or common-mode test); symmetric ± supply model;
no output reference, negative or asymmetric input ranges; generic op-amp except µA741C; large outputs can select low resistor values that demand high output current;
the explanation text can be wordy; free-tier Gemini limits can force the limited regex fallback.

## 8. Final version scope (achievable, in priority order)
Items are delivered in this order. Anything not finished is reported as not delivered.

| # | Deliverable | Acceptance test |
|---|---|---|
| 1 | Simulate-and-fix loop, up to 3 attempts, each attempt logged and shown | A prompt that fails the first simulation passes after an automatic adjustment, or the app reports why it cannot |
| 2 | Op-amp table of about 5 common parts, each value taken from its datasheet and cited; checks of supply range, gain-bandwidth, output swing and channel count | A named part is checked against the supply and gain-bandwidth; an unsuitable part gives a clear warning |
| 3 | Single-supply designs with an output reference voltage and asymmetric or negative input ranges | A bridge example with a 2.5 V reference on a 5 V supply gives the correct gain and swing |
| 4 | Transient check with supply clipping and a common-mode rejection test with 1 % resistor tolerance (instrumentation amplifier) | Clipping is shown for an over-range input; CMRR reported as a measured number |
| 5 | Sallen-Key second-order low-pass and high-pass filters (unity gain), verified by AC simulation | Simulated cutoff within 10 % of target for the test prompts |
| 6 | Lightweight retrieval (keyword/TF-IDF) over a small curated, cited knowledge base used in explanations | Each explanation shows the source entries it used |
| 7 | One-page PDF design report | Download button produces the report for any passing design |
| 8 | Explanation check: every number in the LLM text must match a computed value, otherwise regenerate | Mismatch test case is rejected and regenerated |
| 9 | Evaluation of at least 40 prompts reported per topology, plus independent textbook cases | Results table in the report |

**Stretch (only if time remains):** a second free LLM provider as an extra fallback; schematic-style drawings.
**Not committed:** AnalogCoder-style netlist generation for unsupported requests, retrieval over the Masala-CHAI dataset (licence to be checked), multi-stage chains, noise analysis.
**Still out of scope:** training or fine-tuning a model; transistor-level design, layout and PCB; guarantees of production readiness, tolerance, temperature or EMC.

## 9. Success metrics
| Metric | MVP target | MVP measured | Final target |
|---|---|---|---|
| Topology and gain extracted correctly | 90 % | 100 % of design prompts in the 30-prompt set | 95 % (per-field scoring added) |
| Correct topology chosen | 80 % | 100 % of design prompts | 90 % |
| Simulated gain within 5 % of target (feasible designs) | 80 % | all verified designs | 90 % |
| Unsupported or invalid requests rejected clearly | not set | 6/6 (3 invalid, 3 unsupported) | 100 % |
| Response time on the demo path | under 30 s | to be measured on the deployed app | under 30 s |
| Time saved versus manual design | measure once | to be measured | measure on 5 prompts |
| Designs fixed by the retry loop | not built | not built | measure and report |

Targets are goals; measured values are reported including failures. The time comparison will state its baseline method (manual calculator plus simulator for one design).

## 10. Risks and mitigations
| Risk | Mitigation |
|---|---|
| LLM extracts a wrong spec | Strict schema, Python validation, assumed-field disclosure, guard, tests with independent examples |
| LLM invents values or connections | Values come only from Python; the LLM never writes them |
| ngspice unavailable on the host | Tested on deployment; labelled equation fallback |
| Free-tier API limits or outages | Retries, backup model, regex fallback, cached demo prompts, early demo recording |
| Over-claiming verification | Verdict states exactly which checks ran; limitations listed |
| Scope growth | Frozen topology list for the MVP; prioritised final list with explicit "not committed" items |

## 11. Timeline
- **MVP (delivered):** schema and extraction, topology and design rules, ngspice check, diagram and explanation, test sets, deployment.
- **Final version (about three weeks):**
  - Week 1: items 1, 2 and 3 (loop, op-amp table, single-supply and reference).
  - Week 2: items 4 and 5, then item 7 (transient and CMRR checks, filters, PDF report).
  - Week 3: items 6, 8 and 9 (retrieval, explanation check, full evaluation), polish, demo and presentation.

## 12. Deliverables, tools and sources
**Deliverables per hackathon:** deployed solution, 5-minute demo video, presentation, quantified impact assessment, and this note of external tools and sources.

**External tools and services:** Google Gemini API (free tier), ngspice, Streamlit and Streamlit Community Cloud, Graphviz rendering in Streamlit, Python libraries (see `requirements.txt`), GitHub.
**Sources:** Texas Instruments UA741 datasheet (SLOS094), TI application notes SBOA270 and SBOA282, IGNOU Example 14.2, Penn State ME345 Lecture 24, McMaster ECE 2EI4 Lecture 7.
**Prior work (cited, not claimed):** AnalogCoder, EEsizer, AnalogSAGE, Masala-CHAI, CircuitRubric.
**AI assistance:** large language model assistants (Claude for code help; a second assistant for test-prompt generation and review) were used during development. Design decisions, testing and verification were carried out by the author.

