"""Schematic of the example 24 V industrial I/O board (refs match components.csv).
Usage: python schematic.py [outdir]  -> board_schematic.svg
One input channel (of 4) and one relay output (of 2) are drawn; the weak points
found by etbf_model.py are drawn in red.
"""
import sys
from pathlib import Path
import schemdraw
import schemdraw.elements as elm

schemdraw.use("matplotlib")
WEAK = "#dc3c3d"
out = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
out.mkdir(exist_ok=True)

with schemdraw.Drawing(show=False) as d:
    d.config(unit=2.5, fontsize=11)

    # ---- power path: 24 V in -> protection -> buck 5 V -> LDO 3.3 V
    elm.Dot(open=True).label("J1\n+24 V in", "left")
    elm.Fuse().right().label("F1\n2 A")
    elm.Schottky().right().label("D2\nSS34")
    n1 = elm.Dot()
    elm.DiodeTVS().down().reverse().at(n1.center).label("D1\nSMBJ33A", "bot")
    elm.Ground()
    elm.Line().right().at(n1.center).length(2)
    n2 = elm.Dot()
    elm.Capacitor(polar=True).down().at(n2.center).label("C1-C2\n100 µF\n35 V", "bot")
    elm.Ground()
    elm.Line().right().at(n2.center).length(2.5)
    u1 = elm.Ic(pins=[elm.IcPin("VIN", side="left"), elm.IcPin("SW", side="right"),
                      elm.IcPin("GND", side="bottom")],
                size=(2.5, 2), pinspacing=1, edgepadW=0.5).anchor("VIN").label("U1\nLMR33630", "top")
    elm.Ground().at(u1.GND)
    elm.Inductor2(loops=3).right().at(u1.SW).label("L1 10 µH")
    n3 = elm.Dot().label("+5 V", "top")
    elm.Capacitor(polar=True).down().at(n3.center).label("C3-C4\n470 µF\n16 V", "bot")
    elm.Ground()
    elm.Line().right().at(n3.center).length(2.5)
    u2 = elm.Ic(pins=[elm.IcPin("IN", side="left"), elm.IcPin("OUT", side="right"),
                      elm.IcPin("GND", side="bottom")],
                size=(2.2, 2), edgepadW=0.5).anchor("IN").label("U2\nTLV1117-33", "top")
    elm.Ground().at(u2.GND)
    elm.Line().right().at(u2.OUT).length(2)
    n4 = elm.Dot().label("+3.3 V", "top")
    elm.Line().right().length(2.5)

    # ---- MCU
    u3 = elm.Ic(pins=[elm.IcPin("PA0", side="left"), elm.IcPin("VDD", side="left"),
                      elm.IcPin("PB0", side="right"), elm.IcPin("GND", side="bottom")],
                size=(3, 5), pinspacing=3.5, edgepadH=0.75).anchor("VDD").label("U3\nSTM32F4", "top")
    elm.Ground().at(u3.GND)

    # ---- digital input (x4): field 24 V -> R -> PC817 -> pull-up -> PA0
    opto = elm.Optocoupler(color=WEAK).at((5, -8)).anchor("anode").label("U4-U7  PC817  (×4)", "top")
    elm.Resistor().left().at(opto.anode).label("R  2.2 kΩ")
    elm.Dot(open=True).label("J2\nIN1", "left")
    elm.Line().down().at(opto.cathode).length(0.5)
    elm.Ground().label("0 V field", "right")
    elm.Line().down().at(opto.emitter).length(0.5)
    elm.Ground().label("GND", "right")
    elm.Line().right().at(opto.collector).length(1.5)
    nc = elm.Dot()
    elm.Resistor().up().at(nc.center).label("R  10 kΩ", "bot")
    elm.Vdd().label("+3.3 V")
    elm.Wire("-|").at(nc.center).to(u3.PA0)

    # ---- relay output (x2): PB0 -> R -> Q1 -> K1 coil, flyback diode, contacts to J3
    elm.Resistor().right().at(u3.PB0).label("R  1 kΩ")
    q1 = elm.BjtNpn(circle=True).anchor("base").label("Q1\nBC817", "right")
    elm.Ground().at(q1.emitter)
    elm.Line().up().at(q1.collector).length(1)
    nk = elm.Dot()
    k1 = elm.Relay(switch="spdt", color=WEAK).right().anchor("in2").at(nk.center)
    elm.Label(color=WEAK, halign="left").at((k1.in1[0] + 3.6, k1.in1[1] - 0.9)).label("K1-K2\nG5LE (×2)")
    elm.Line().up().at(k1.in1).length(0.75)
    elm.Vdd().label("+5 V")
    # flyback diode across the coil
    elm.Line().left().at(nk.center).length(1.2)
    elm.Diode().up().reverse().toy(k1.in1).label("D3", "left")
    elm.Line().right().tox(k1.in1)
    # contacts to the field terminal block
    elm.Line().up().at(k1.a).length(1)
    elm.Line().right().length(1.5)
    elm.Dot(open=True).label("J3 COM", "right")
    elm.Line().down().at(k1.b).length(1)
    elm.Line().right().length(1.1)
    elm.Dot(open=True).label("J3 NO", "right")

    d.save(str(out / "board_schematic.svg"))
