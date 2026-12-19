"""E96 (1 %) resistor series helpers."""
E96 = [1.00,1.02,1.05,1.07,1.10,1.13,1.15,1.18,1.21,1.24,1.27,1.30,1.33,1.37,1.40,1.43,
       1.47,1.50,1.54,1.58,1.62,1.65,1.69,1.74,1.78,1.82,1.87,1.91,1.96,2.00,2.05,2.10,
       2.15,2.21,2.26,2.32,2.37,2.43,2.49,2.55,2.61,2.67,2.74,2.80,2.87,2.94,3.01,3.09,
       3.16,3.24,3.32,3.40,3.48,3.57,3.65,3.74,3.83,3.92,4.02,4.12,4.22,4.32,4.42,4.53,
       4.64,4.75,4.87,4.99,5.11,5.23,5.36,5.49,5.62,5.76,5.90,6.04,6.19,6.34,6.49,6.65,
       6.81,6.98,7.15,7.32,7.50,7.68,7.87,8.06,8.25,8.45,8.66,8.87,9.09,9.31,9.53,9.76]


def e96_values(r_min: float, r_max: float):
    """All E96 values between r_min and r_max ohms (inclusive)."""
    out = []
    decade = 1e-1
    while decade <= 1e7:
        for m in E96:
            v = round(m * decade, 6)
            if r_min <= v <= r_max:
                out.append(v)
        decade *= 10
    return sorted(set(out))


def snap(value: float) -> float:
    """Nearest E96 value to `value` (ohms)."""
    return min(e96_values(value / 1.2, value * 1.2), key=lambda v: abs(v - value))


def fmt(r: float) -> str:
    """Pretty print ohms: 4700 -> '4.7k', 100000 -> '100k'."""
    if r >= 1e6:
        return f"{r/1e6:.4g}M"
    if r >= 1e3:
        return f"{r/1e3:.4g}k"
    return f"{r:.4g}"
