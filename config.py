"""One place for settings. Change MODEL_ID here (or set env GEMINI_MODEL) to swap models."""
import os

# Confirm the current free Flash model id in Google AI Studio and edit this ONE line.
MODEL_ID = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Design assumptions (documented in the app too)
HEADROOM_V = 0.1          # output must stay this far from each supply rail (rail-to-rail op-amp)
DEFAULT_GBW_HZ = 10e6     # generic op-amp gain-bandwidth product (replaced by datasheet table in final version)
OPAMP_A0 = 1e5            # open-loop DC gain used in simulation (100 dB)
GAIN_TOL = 0.05           # pass if simulated gain within 5 % of target

# If the main model is overloaded (503) the app tries these next, with the same API key. Confirm names in AI Studio.
FALLBACK_MODEL_IDS = [m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-2.5-flash-lite").split(",") if m.strip()]
