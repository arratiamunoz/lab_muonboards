"""Common offline scan scoring. PTRIG occupancy is not a trigger rate."""
import numpy as np

GAINS = ("HG", "LG")

def core(samples):
    center = np.median(samples)
    scale = max(1., 1.4826 * np.median(np.abs(samples - center)))
    kept = samples[np.abs(samples - center) <= 4 * scale]
    return (float(kept.mean()), float(kept.std()), len(kept)) if len(kept) else (np.nan, np.nan, 0)

def tail_count(samples, mean, adc=100, multiplicity=2):
    """Event count from an (events × channels) array and matched pedestal means."""
    samples, mean = np.asarray(samples), np.asarray(mean)
    if samples.ndim != 2 or mean.shape != (samples.shape[1],):
        raise ValueError("mismatched events and pedestal")
    if not np.all(np.isfinite(mean)):
        raise ValueError("tail fraction requires a measured pedestal for each active channel")
    return int(np.count_nonzero(np.count_nonzero(samples > mean + adc, axis=1) >= multiplicity))

def score(hg, lg, minimum=28):
    a, b = [a[np.isfinite(a) & (a > 0)] for a in map(np.asarray, (hg, lg))]
    if min(len(a), len(b)) < minimum:
        return float("nan")
    return float(np.sqrt(np.quantile(a, .25) * np.quantile(b, .25)))

def weighted_score(raw, tail_pct, half_weight_pct=10):
    if not (0 <= tail_pct <= 100 and half_weight_pct > 0):
        raise ValueError("invalid tail percentage or penalty scale")
    return raw / (1 + tail_pct / half_weight_pct)
