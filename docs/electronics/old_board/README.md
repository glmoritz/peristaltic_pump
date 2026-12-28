# The old board (before the 2026-12-28 re-route)

For the board already soldered to the last old layout (buck IN+ in hole I-10).

**Start here: [debug_guide.pdf](debug_guide.pdf)** (15 pages, A4 landscape).
Every drawing carries the net names, and the names and colours are the same on
every page. The pages are also pictures in [debug/](debug/).

| Page | What |
|---|---|
| 1 | how to read it, the order of work, the 20 nets with their voltages |
| 2–3 | both sides of the board, by net |
| 4 | beep every bridge and wire, one joint at a time |
| 5 | what must not beep, and where the short would be |
| 6 | part values and directions |
| 7 | power on in stages, with the voltage to expect |
| 8 | firmware test results and symptoms, with what to check |
| 9–14 | one page per group of nets: only those nets drawn |
| 15 | schematic with net names and hole names |

**Holes have a dash, parts do not**: D-1 is a hole, D1 is the diode.

![Component side, by net](stripboard_components.png)

![Copper side, by net](stripboard_copper.png)

Also here: [every joint and lead by net](stripboard_tables.md), the
[schematic](schematic.pdf) and the [full old text](electronics.md).

## Old or new board?

Both connect the same pins, so the firmware is the same. Board size, mounting
holes, ESP32, J1 and J3 are in the same places, so the old board should fit the
same box. **Do not use the new soldering guide on the old board:**

| | Old board | New board |
|---|---|---|
| Rows | 1–18 | 1–22 (new row = old row + 2) |
| J2 (motor) | 5.08 mm screw terminals | 4-pin 2.54 mm header |
| J2, from the bottom | **2A, 1B, 1A, 2B** | 1B, 1A, 2A, 2B |

Drawings: `python3 cad/old_board/debug_guide.py`. The layout data in
`cad/old_board/layout.py` is frozen: it describes a board that exists.
