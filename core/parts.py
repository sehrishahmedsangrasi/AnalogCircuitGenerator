"""Tiny op-amp table. ONLY values checked against a manufacturer page. Add parts only after reading their datasheet."""

PARTS = {
    "741": {
        "name": "µA741C",
        "gbw_hz": 1e6,            # typ, TI UA741 product page
        "min_supply_v": 7.0,      # total supply (V+ minus V-), TI UA741 product page
        "max_supply_v": 30.0,     # recommended +/-15 V
        "typical_supply_v": 30.0, # datasheet characteristics are given at +/-15 V
        "headroom_v": 2.0,        # output swings to about 2 V from each rail (TI product page)
        "rail_to_rail": False,
        "source": "TI UA741 product page / datasheet SLOS094",
    },
}


def lookup(text):
    """Find a known part from free text like 'uA741C', '741C', 'LM741'. Returns dict or None."""
    if not text:
        return None
    t = "".join(ch for ch in str(text).lower() if ch.isalnum())
    for key, part in PARTS.items():
        if key in t:
            return part
    return None