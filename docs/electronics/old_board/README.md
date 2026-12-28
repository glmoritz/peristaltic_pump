# The old board (before the 2026-12-28 re-route)

Everything needed to finish, check or repair a board soldered to the previous
layout. For a new board, use the [soldering guide](../soldering_guide.pdf).

| File | What it is |
|---|---|
| [stripboard_components.png](stripboard_components.png) | component side |
| [stripboard_copper.png](stripboard_copper.png) | copper side, mirrored |
| [stripboard_tables.md](stripboard_tables.md) | every cut, bridge, wire and part hole |
| [electronics.md](electronics.md) | the full old text: soldering order §4, connections §5, bring-up §9 |
| [schematic.pdf](schematic.pdf) | schematic with the old J2 pin order |

## Can it be saved?

**On paper, yes, without moving anything.** Both layouts connect the same
pins together (all 20 nets compared), so the firmware is the same. The board
size, the mounting holes, and the positions of the ESP32, J1 and J3 are the same
too, so it goes in the same box. What changed is how easy it is to solder.

Is yours this version? The buck's **IN+ is on I10** and its OUT+ on I17. An
earlier layout from 2026-12-18 had them the other way round.

**Don't mix the two documents**: the same hole has another name in each.
New row = old row + 2 (old D1 = new D3).

| | Old board | New board |
|---|---|---|
| Rows | 1–18 | 1–22 |
| J2 (motor) | 5.08 mm screw terminals | 4-pin 2.54 mm header |
| J2, from the bottom | **2A, 1B, 1A, 2B** | 1B, 1A, 2A, 2B |
| Motor coils on J2 | A (black + green) in the middle, B (red + blue) outside | A on the lower two, B on the upper two |
| JP1 | G18–H18 | C2–C3 |

## Check it, in this order

Power off, modules out of their sockets, motor and PSU unplugged. Hole names
are the old ones.

1. **Must not beep**
   - [ ] line F to line G (GND, +5V)
   - [ ] AB17 to Z9 (GND, 19 V after the diode)
   - [ ] G17 to Z9 (+5V, 19 V)
   - [ ] G17 to D3 (+5V, 3V3)
   - [ ] X3 to AB3 (3V3, motor 1B): this is the drilled hole AA3
2. **Must beep**
   - [ ] AB17 to D2, X2, X8, S2, M10, A15 (GND everywhere, DIR included)
   - [ ] G17 to I17, A17 (+5V)
   - [ ] H18 to D1 (JP1 to the ESP 5V pin)
   - [ ] D3 to X3 (3V3 to the TMC2209)
   - [ ] Z9 to X9, AB9, I10 (19 V to the TMC2209, C1 +, buck IN+)
   - [ ] J3 to S3 (STEP), J6 to S6 (UART), J8 to S9 (EN)
   - [ ] X4 to AB3, X5 to AB5, X6 to AB1, X7 to AB7 (motor 1B, 1A, 2A, 2B)
3. **Look at** the bands of D1 (on Z9) and D2 (on X13), C1 + on AB9, and the
   insulation of the five copper-side wires where they cross other pads.
4. **Power up** following [electronics.md](electronics.md) §9: set the buck
   to 5.0 V before the ESP32 goes in.

A meter can beep for a moment while a capacitor charges: hold the probes until
it settles. In the lists, J3, J6 and J8 with STEP, UART and EN are **holes**
(column J), not the connector J3.

The old layout's source and box: `git show 307416a:cad/stripboard.py`.
