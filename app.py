import json
import streamlit as st
from config import MODEL_ID
from core.extract import extract_spec, get_api_key
from core.spec import SpecError
from core.design import design
from core.simulate import simulate
from core.diagram import to_dot
from core.explain import explain, expected_output

st.set_page_config(page_title="AI Analog Circuit Designer", page_icon="🔧", layout="wide")
st.title("🔧 AI-assisted Analog Circuit Architecture Designer")
st.caption("The LLM only extracts specs and explains results. Python equations pick the topology and E96 values; ngspice verifies.")

with st.sidebar:
    st.subheader("Status")
    st.write(f"Model: `{MODEL_ID}`")
    st.write("Gemini key: " + ("✅ found" if get_api_key() else "❌ not set (offline regex mode)"))
    st.markdown("**Assumptions**\n- Generic op-amp (GBW 10 MHz, 100 dB) unless a known part is named (only µA741 so far)\n- Symmetric ±supply/2, 0.1 V headroom\n- 1 % E96 resistors, 10 kΩ load")
    st.markdown("**Try:**")
    examples = ["Amplify a 20 mV sensor signal to about 2 V, low noise, 5 V supply",
                "Strain gauge bridge 5 mV differential to 1 V, 5 V supply, 1 kHz",
                "Attenuate a 4 V signal to 1 V, inverting, 5 V supply"]
    for e in examples:
        if st.button(e, use_container_width=True):
            st.session_state["pending"] = e

if "history" not in st.session_state:
    st.session_state["history"] = []


def render(item, idx):
    spec, des, sim = item["spec"], item["design"], item["sim"]
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Extracted by:** {item['source']}")
        st.json(spec.to_dict())
        if spec.assumed:
            st.info("You did not state: **" + ", ".join(spec.assumed) + "**. Default values were assumed (shown above).")
        st.markdown(f"### Topology: `{des.topology}`")
        st.write(des.reason)
        eo = expected_output(spec, des)
        st.info(f"**{eo['text']}** {eo['mechanism']}")
        st.write(f"**Load:** {des.to_dict()['load_pretty']} — {des.load_note}. "
                 f"Calculated output current: {des.output_current_a*1e6:,.0f} µA.")
        st.table({"Component": list(des.to_dict()["components_pretty"].keys()),
                  "Value (E96)": list(des.to_dict()["components_pretty"].values())})
    with c2:
        st.graphviz_chart(to_dot(des))
        bw = "n/a" if sim["bw_hz"] is None else f"{sim['bw_hz']:,.0f} Hz"
        m1, m2, m3 = st.columns(3)
        m1.metric("Gain (target)", f"{spec.gain:.4g}")
        m2.metric("Gain (checked)", f"{sim['gain']:.4g}")
        m3.metric("-3 dB BW", bw)
        st.write(f"Checked with: **{sim['tool']}**")
        st.caption(sim["model_note"])
        if sim["pass"]:
            st.success("Verdict: " + sim["verdict"] + ".")
        else:
            st.warning(sim["verdict"] + ". " + sim["message"])
        with st.expander("What was checked and what was not"):
            st.markdown("**Run:** " + "; ".join(sim["analyses_done"]))
            st.markdown("**Not run:** " + "; ".join(sim["not_checked"]))
        for w in des.warnings:
            st.warning(w)
    st.markdown("**Explanation**")
    st.write(item["explanation"])
    st.download_button("Download netlist (.cir)", sim["netlist"], file_name="amplifier.cir",
                       key=f"dl_netlist_{idx}")


for i, item in enumerate(st.session_state["history"]):
    with st.chat_message("user"):
        st.write(item["prompt"])
    with st.chat_message("assistant"):
        render(item, i)

prompt = st.chat_input("Describe your analog requirement...") or st.session_state.pop("pending", None)
if prompt:
    with st.chat_message("user"):
        st.write(prompt)
    with st.chat_message("assistant"):
        try:
            spec, source = extract_spec(prompt)
            des = design(spec)
            sim = simulate(des, spec)
            item = {"prompt": prompt, "spec": spec, "source": source, "design": des, "sim": sim,
                    "explanation": explain(spec, des, sim)}
            st.session_state["history"].append(item)
            render(item, len(st.session_state["history"]) - 1)
        except SpecError as e:
            st.error(f"I could not turn that into a valid spec: {e}")