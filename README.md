# Reliability case: how long will the board last?

A Human Intelligence use case. Bayesian reliability analysis of an industrial I/O board, from its schematic and the datasheets of its parts, ending in concrete **"what if"** questions for the hardware designer, the service manager and the warehouse.

## The decision

A board maker must tell customers **how long the board lasts**, decide **which parts to upgrade**, and size the **spare-part stock** for the fleet in the field, usually before a single board has come back. The handbook MTBF answers none of this, because it ignores parts that wear out.

## The board and its data

An example **24 V industrial I/O board** designed for this page from real parts: input protection, buck converter, LDO, microcontroller, four optocoupler inputs, two relay outputs (`data/components.csv`, schematic drawn by `schematic.py` with [schemdraw](https://schemdraw.readthedocs.io)).

| Wear-out input | Datasheet figure |
|---|---|
| Panasonic EEU-FR electrolytic capacitors | 5,000–10,000 h at 105 °C by case size (6,000 h for the 8 mm case) |
| Omron G5LE relay | 100,000 electrical operations min., 10,000,000 mechanical |
| Sharp PC817 optocoupler | LED ageing (method: Würth Elektronik ANO006, Renesas CTR notes); reference life is an assumption |

Random failure rates are handbook-style values (SN 29500 / IEC 61709 order of magnitude), not certified data. **There is no field data**: the page shows how the first returns would update the model.

## Human knowledge in the model

Set in `PROFILE` at the top of `analysis.py` and in `data/components.csv`, meant to be changed by the client:

| Assumption | Value |
|---|---|
| Air in the cabinet | 40 °C |
| Relay switching rate / load | 6 per hour, light load (endurance ×3) |
| Optocoupler LED current | 10 mA |
| Random failure rates | handbook value, factor 3 margin (95%) |
| Wear-out lives | datasheet value as B10 life, ±30% (lognormal) |
| Fleet / cost of one field failure | 500 boards / €400 |

## Model

- Each component: constant random hazard (Arrhenius in temperature) + Weibull wear-out from the datasheet (10-degree rule for capacitors, switching cycles for relays, current and temperature for optocouplers).
- Board = series system; 200 Monte Carlo draws of every rate and life carry the uncertainty.
- Fleet failures and spare parts: renewal equation (failed part replaced in place), Poisson around it, mixed over the draws.
- Field-data demo: conjugate Gamma–Poisson update of the board's random failure rate.

## The interactive page

`report.qmd` renders to a single interactive web page (Quarto + Observable JS). It shows the schematic, explains the model in plain language, has a live "engineer meets field data" demo, ranks the weak points, and answers four what-if questions with sliders, recomputed in the browser from the same 200 draws (`results/web.json`):

1. **What if the cabinet runs hotter?**
2. **What if the relays work harder?** Switching rate and load.
3. **Which design change is worth it?** Solid-state outputs, bigger capacitors, lower LED current; the most each may cost per board.
4. **How many spares should the warehouse hold?** Stock per part for a service period and service level.

## Run it

```bash
pip install -r requirements.txt
python analysis.py        # a few seconds; writes results/web.json and results/summary.json
python schematic.py       # redraws results/board_schematic.svg
python test_analysis.py   # sanity checks on the model and saved results
quarto preview report.qmd # the interactive page (needs internet for the chart libraries)
python test_page.py       # optional headless check (pip install playwright; playwright install chromium)
```

The HI homepage imports `report.qmd`, `styles.css`, `results/*.json` **and `results/board_schematic.svg`** from this repo on every publish (see `scripts/import-usecases.sh` there). The "Let's talk" link points to `../about.qmd`, which exists in the homepage repo.

## Caveats

- **Example board, no field data.** The ranges are wide because they should be; the field-data section shows how they narrow.
- **Optocoupler ageing** is the least certain input; a short accelerated test would pin it down.
- **Capacitors:** the 10-degree rule is applied without an upper cap.
- **Spare parts** assume failed parts are replaced in place; the Poisson spread around the renewal count is an approximation.
