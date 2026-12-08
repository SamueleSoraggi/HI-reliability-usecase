"""Reliability of an industrial I/O board: expected time to failure, weak points,
what-if scenarios, Bayesian field-data update and spare-part forecast.

Each component fails in two ways:
  random   constant hazard from a handbook-style FIT prior, Arrhenius-corrected to its temperature;
  wear-out Weibull ageing from the datasheet (e-cap endurance, relay electrical endurance,
           optocoupler LED/CTR degradation).
The board is a series system. Uncertainty: S Monte Carlo draws of every rate and life
(lognormal), stored in results/web.json so the page recomputes every what-if in the browser
with exactly the same draws.

Run: python analysis.py   (a few seconds)
"""
import csv, json, math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).parent
K_B = 8.617e-5            # eV/K
T_REF = 40.0              # C, reference temperature of the FIT priors
YEAR = 8760.0             # h, 24/7 operation
S = 200                   # Monte Carlo draws shipped to the page
SEED = 7

# Operating profile and design assumptions: meant to be changed by the client.
PROFILE = dict(
    t_amb=40.0,           # C, air inside the cabinet
    relay_ops_h=6.0,      # switching operations per hour, per relay
    relay_load_mult=3.0,  # light load vs rated 10 A: electrical endurance x3 (Omron load curves)
    opto_if_ma=10.0,      # optocoupler LED current
    opto_eta_ref=400_000, # h, Weibull scale of CTR failure at 10 mA / 40 C (assumption)
    opto_n=1.5,           # current exponent of LED degradation (assumption)
    wo_sigma=0.3,         # lognormal spread on wear-out lives
    ssr=False,            # design option: relays -> MOSFET solid-state outputs (15 FIT, no wear-out)
    big_caps=False,       # design option: input caps -> 10 mm case, 10,000 h
)
FLEET, FIELD_COST = 500, 400.0   # boards in the field; cost of one field failure (EUR)


def load_bom(path=ROOT / "data" / "components.csv"):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("qty", "fit_ref", "ef", "ea_ev", "dt_self_k"):
            r[k] = float(r[k])
        for k in ("life_param", "t_rated_c", "beta"):
            r[k] = float(r[k]) if r[k] else None
    return rows


def arrhenius(ea, t_c):
    return math.exp(ea / K_B * (1 / (T_REF + 273.15) - 1 / (t_c + 273.15)))


def apply_design(r, p):
    r = dict(r)
    if p["ssr"] and r["wearout"] == "relay":
        r.update(part="MOSFET solid-state output", fit_ref=15.0, wearout="none")
    if p["big_caps"] and r["ref"] == "C1-C2":
        r.update(life_param=10000.0)
    return r


def eta(r, p):
    """Weibull scale (h) of one part's wear-out, or None. Datasheet lives are treated as B10."""
    t = p["t_amb"] + r["dt_self_k"]
    b10 = lambda l10: l10 / (-math.log(0.9)) ** (1 / r["beta"])
    if r["wearout"] == "ecap":
        return b10(r["life_param"] * 2 ** ((r["t_rated_c"] - t) / 10))  # 10-degree rule
    if r["wearout"] == "relay":
        return b10(r["life_param"] * p["relay_load_mult"] / p["relay_ops_h"])
    if r["wearout"] == "opto":
        return p["opto_eta_ref"] * (10.0 / p["opto_if_ma"]) ** p["opto_n"] / arrhenius(r["ea_ev"], t)
    return None


def draws(bom, p, rng):
    """Per-component lognormal multipliers on random rate and wear-out life, shape (n_comp, S)."""
    lam = np.array([rng.lognormal(0, math.log(r["ef"]) / 1.645, S) for r in bom])  # EF = P95/P50
    lif = rng.lognormal(0, p["wo_sigma"], (len(bom), S))
    return lam, lif


def cum_hazard(bom, p, D, t):
    """Cumulative hazard, shape (n_comp, S, len(t))."""
    t = np.asarray(t, float)
    out = []
    for i, r0 in enumerate(bom):
        r = apply_design(r0, p)
        lam = r["qty"] * r["fit_ref"] * 1e-9 * arrhenius(r["ea_ev"], p["t_amb"] + r["dt_self_k"])
        h = lam * D[0][i][:, None] * t[None, :]
        e = eta(r, p)
        if e:
            h = h + r["qty"] * (t[None, :] / (e * D[1][i][:, None])) ** r["beta"]
        out.append(h)
    return np.array(out)


T_INT = np.arange(0, 150.01, 0.5) * YEAR   # integration grid for MTTF


def renew(bom, p, D, T, n):
    """Expected failures per BOM line over T hours, failed parts replaced in place: discrete renewal
    equation on n steps for wear-out lines (exact cumulative hazard for random-only lines). (n_comp, S)"""
    t = np.linspace(0, T, n + 1)
    H = cum_hazard(bom, p, D, t)
    out = []
    for i, r in enumerate(bom):
        if eta(apply_design(r, p), p) is None:
            out.append(H[i, :, -1])
            continue
        F = 1 - np.exp(-H[i] / r["qty"])                  # one part, (S, n+1)
        dF = np.diff(F, axis=1)
        M = np.zeros_like(F)
        for m in range(1, n + 1):
            M[:, m] = F[:, m] + (M[:, m - 1::-1][:, :m] * dF[:, :m]).sum(1)
        out.append(r["qty"] * M[:, -1])
    return np.array(out)


def metrics(bom, p, D):
    H = cum_hazard(bom, p, D, T_INT)
    R = np.exp(-H.sum(0))                                   # (S, t)
    mttf = np.trapezoid(R, T_INT, axis=1) / YEAR
    r10 = R[:, 20]                                          # 10 y
    b10 = np.array([np.interp(0.1, 1 - row, T_INT) for row in R]) / YEAR
    m10 = renew(bom, p, D, 10 * YEAR, 120).mean(1)         # expected failures in 10 y, by part
    return mttf, r10, b10, m10 / m10.sum(), m10.sum()


def spares(bom, p, D, fleet, years, level=0.95):
    """Stock per part for the service level: Poisson around the renewal count, mixed over the draws."""
    mu = fleet * renew(bom, p, D, years * YEAR, 12 * years)     # (n_comp, S)
    out = []
    for m in mu:
        k, pmf = 0, np.exp(-m)
        cdf = pmf.copy()
        while cdf.mean() < level:
            k += 1
            pmf = pmf * m / k
            cdf += pmf
        out.append((float(m.mean()), k))
    return out


def ci(a):
    return [float(np.percentile(a, 5)), float(np.median(a)), float(np.percentile(a, 95))]


def main():
    bom = load_bom()
    rng = np.random.default_rng(SEED)
    D = draws(bom, PROFILE, rng)
    mttf, r10, b10, share, fail10 = metrics(bom, PROFILE, D)

    lam_rand = np.array([sum(r["qty"] * r["fit_ref"] * 1e-9 * arrhenius(r["ea_ev"], PROFILE["t_amb"] + r["dt_self_k"]) * D[0][i][j]
                             for i, r in enumerate(bom)) for j in range(S)])
    sp = spares(bom, PROFILE, D, FLEET, 5)
    names = [r["ref"] for r in bom]
    top2 = sorted(zip(names, share), key=lambda x: -x[1])[:2]

    summary = dict(
        handbook_mtbf_y=float(1 / lam_rand.mean() / YEAR),
        mttf_y=ci(mttf), b10_y=ci(b10), r10=ci(r10),
        weak_points={n: float(s) for n, s in sorted(zip(names, share), key=lambda x: -x[1])},
        top2_share=float(sum(s for _, s in top2)),
        fleet_failures_per_year=float(FLEET * fail10 / 10),
        spares_500_5y={n: dict(expected=m, stock95=k) for n, (m, k) in zip(names, sp)},
        random_rate_prior_fit=[float(lam_rand.mean() * 1e9), float(lam_rand.std() / lam_rand.mean())],
    )
    web = dict(
        profile=PROFILE, fleet=FLEET, field_cost=FIELD_COST, year=YEAR, t_ref=T_REF, k_b=K_B,
        bom=bom, lam_mult=np.round(D[0], 5).tolist(), life_mult=np.round(D[1], 5).tolist(),
        summary=summary,
    )
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "web.json").write_text(json.dumps(web, separators=(",", ":")))
    (ROOT / "results" / "summary.json").write_text(json.dumps(dict(assumptions=PROFILE, **summary), indent=2))
    print(json.dumps({k: summary[k] for k in ("handbook_mtbf_y", "mttf_y", "b10_y", "r10", "top2_share")}, indent=1))
    print("weak points:", {k: round(v, 3) for k, v in list(summary["weak_points"].items())[:4]})
    print("spares relays/optos:", summary["spares_500_5y"]["K1-K2"], summary["spares_500_5y"]["U4-U7"])


if __name__ == "__main__":
    main()
