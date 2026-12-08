"""Sanity checks on the model and its saved results.  Run: python test_analysis.py"""
import json, math
from pathlib import Path
import numpy as np
import analysis as A

ROOT = Path(__file__).parent
S = json.loads((ROOT / "results" / "summary.json").read_text())
W = json.loads((ROOT / "results" / "web.json").read_text())
bom = A.load_bom()

# physics building blocks
assert abs(A.arrhenius(0.5, A.T_REF) - 1) < 1e-12
cap = dict(wearout="ecap", life_param=1000.0, t_rated_c=105.0, dt_self_k=0.0, beta=3.0, ea_ev=0.4)
l10 = lambda e, b: e * (-math.log(0.9)) ** (1 / b)
assert abs(l10(A.eta(cap, {**A.PROFILE, "t_amb": 95.0}), 3) - 2000) < 1e-6        # 10 C cooler -> 2x life
relay = dict(wearout="relay", life_param=100000.0, beta=2.0, dt_self_k=0.0, ea_ev=0.3)
assert abs(l10(A.eta(relay, {**A.PROFILE, "relay_load_mult": 1.0, "relay_ops_h": 10.0}), 2) - 10000) < 1e-6

# renewal: constant hazard -> exactly the cumulative hazard; wear-out -> never fewer than first failures
rng = np.random.default_rng(0)
D = A.draws(bom, A.PROFILE, rng)
T = 10 * A.YEAR
M = A.renew(bom, A.PROFILE, D, T, 120)
H = A.cum_hazard(bom, A.PROFILE, D, [T])[:, :, 0]
for i, r in enumerate(bom):
    if r["wearout"] == "none":
        assert np.allclose(M[i], H[i])
    else:
        first = r["qty"] * (1 - np.exp(-H[i] / r["qty"]))
        assert (M[i] >= first - 1e-9).all() and (M[i] <= H[i] + 1e-9).all(), r["ref"]  # Weibull beta>1: renewal <= minimal repair

# saved results are consistent and tell the page's story
assert len(W["lam_mult"]) == len(bom) and len(W["lam_mult"][0]) == A.S
lo, mid, hi = S["mttf_y"]
assert lo < mid < hi and 5 < mid < 12, S["mttf_y"]
assert S["handbook_mtbf_y"] > 10 * mid                     # headline: handbook MTBF >> real life
wp = list(S["weak_points"])
assert set(wp[:2]) == {"K1-K2", "U4-U7"} and S["top2_share"] > 0.9
sp = S["spares_500_5y"]["K1-K2"]
assert sp["stock95"] > 1.5 * sp["expected"]                # headline: stock for the range, not the mean
assert abs(sum(S["weak_points"].values()) - 1) < 1e-9

# design options move the answer the right way
mt = lambda p: np.median(A.metrics(bom, p, D)[0])
base = mt(A.PROFILE)
assert mt({**A.PROFILE, "ssr": True}) > base
assert mt({**A.PROFILE, "t_amb": 55.0}) < base
assert mt({**A.PROFILE, "relay_ops_h": 30.0}) < base
print("analysis ok: MTTF %.1f y (handbook %.0f y), top-2 weak points %.0f%%, relay stock %d vs %.0f expected"
      % (mid, S["handbook_mtbf_y"], 100 * S["top2_share"], sp["stock95"], sp["expected"]))
