"""Run the test set through the full pipeline (from the repo root).
  python -m eval.run_eval                      # uses Gemini if a key is set, 6 s pause between prompts, no silent fallback
  python -m eval.run_eval --delay 10           # slower, for tight free-tier rate limits
  python -m eval.run_eval --offline            # regex extractor only (tests the fallback)
  python -m eval.run_eval --allow-fallback     # let Gemini failures fall back to regex (reported per row)
  python -m eval.run_eval --file eval/prompts.json
Category E prompts must be REJECTED with an error message; every other prompt is checked for topology, gain and verdict.
Category F (known unsupported) is recorded but never scored."""
import argparse, csv, json, time
from collections import Counter, defaultdict
from core.extract import extract_spec, extract_offline, get_api_key
from core.spec import SpecError
from core.design import design
from core.simulate import simulate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="eval/prompts.json")
    ap.add_argument("--delay", type=float, default=6.0, help="seconds between Gemini calls")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--allow-fallback", action="store_true")
    args = ap.parse_args()

    tests = json.load(open(args.file, encoding="utf-8"))
    use_llm = bool(get_api_key()) and not args.offline
    rows = []
    for n, t in enumerate(tests):
        if use_llm and n:
            time.sleep(args.delay)
        exp_g, exp_topo = t.get("gain"), t.get("topology", "")
        row = {"id": t["id"], "category": t.get("category", ""), "prompt": t["prompt"],
               "expected_topology": exp_topo, "expected_gain": exp_g, "expect_fail": bool(t.get("expect_fail")),
               "extractor": "Gemini" if use_llm else "offline regex"}
        invalid_expected = t.get("category") == "E"
        informational = t.get("category") == "F"      # known unsupported: recorded, never scored
        row["expected_result"] = t.get("expected_result", "")
        try:
            if use_llm:
                spec, src = extract_spec(t["prompt"], allow_fallback=args.allow_fallback, retries=3, wait=20)
            else:
                spec, src = extract_offline(t["prompt"]), "offline regex"
            row["extractor"] = "Gemini" if src.startswith("Gemini") else "offline regex"
            row["extractor_detail"] = src
            if invalid_expected:
                row.update(result="NOT REJECTED", correct=False, note=f"accepted as gain {spec.gain:.3g}", spec_gain=round(spec.gain, 4))
            elif informational:
                row.update(result="ACCEPTED - REVIEW MANUALLY (not scored)", correct=None,
                           note=f"unsupported request produced gain {spec.gain:.3g}; check the design is not misleading",
                           spec_gain=round(spec.gain, 4))
            else:
                d = design(spec)
                s = simulate(d, spec)
                topo_ok = (not exp_topo) or d.topology == exp_topo
                gain_ok = exp_g is not None and abs(spec.gain - exp_g) / exp_g < 0.05
                verdict_ok = (not s["pass"]) if t.get("expect_fail") else bool(s["pass"])
                notes = []
                if s["tool"] != "ngspice":
                    notes.append("ngspice did not run")
                if spec.assumed:
                    notes.append("assumed: " + ",".join(spec.assumed))
                row.update(result="ok" if (topo_ok and gain_ok and verdict_ok) else "WRONG",
                           topology=d.topology, spec_gain=round(spec.gain, 4), sim_gain=round(s["gain"], 4),
                           topo_ok=topo_ok, gain_ok=gain_ok, feasible=d.feasible, passed=s["pass"],
                           verdict_ok=verdict_ok, tool=s["tool"], load_ohm=d.load_ohm, note="; ".join(notes),
                           correct=topo_ok and gain_ok and verdict_ok)
        except SpecError as e:
            if invalid_expected:
                row.update(result="rejected (correct)", correct=True, note=str(e)[:120])
            elif informational:
                row.update(result="rejected cleanly (not scored)", correct=None, note=str(e)[:160])
            else:
                row.update(result="REJECTED (should be accepted)", correct=False, note=str(e)[:120])
        except Exception as e:   # never let one prompt stop the run
            row.update(result="ERROR", correct=False, note=f"{type(e).__name__}: {str(e)[:120]}")
        rows.append(row)
        print(f"{row['id']:>3} [{row['category']}] {row['result']:<30} {row.get('note', '')}")

    scored = [r for r in rows if r["correct"] is not None]
    info = [r for r in rows if r["correct"] is None]
    total = len(scored)
    ok = sum(1 for r in scored if r["correct"])
    by_cat = defaultdict(lambda: [0, 0])
    for r in scored:
        by_cat[r["category"]][1] += 1
        by_cat[r["category"]][0] += int(r["correct"])
    ext = Counter(r["extractor"] for r in rows)
    print("\n--- Summary ---")
    for c in sorted(by_cat):
        print(f"Category {c or '?'}: {by_cat[c][0]}/{by_cat[c][1]}")
    if info:
        clean = sum(1 for r in info if r["result"].startswith("rejected"))
        print(f"Category F (known unsupported, NOT scored): {clean} rejected cleanly, {len(info) - clean} accepted (review these rows)")
    print("Extractor used:", dict(ext))
    errors = [r["id"] for r in rows if r["result"] == "ERROR"]
    if errors:
        print("Rows with errors (check Gemini limits):", errors)
    print(f"Fully correct: {ok}/{total}")
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open("eval/results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    print("Saved eval/results.csv")


if __name__ == "__main__":
    main()