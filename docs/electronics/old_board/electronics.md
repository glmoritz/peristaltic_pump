# OLD board: electronics and housing (as of 2026-12-20, commit 307416a)

> **Old version**, kept for a board that is already soldered. Start at the
> [README](README.md). The current board is in [electronics.md](../../electronics.md).
>
> To find a fault, use the [debug guide](debug_guide.pdf). In this text holes are
> written without a dash (D1 can be a hole or the diode), and three nets have
> older names: J1+ is now 19V_IN, VPROT is 19V_FUSE, OUT_L/H are SENS_L/H.

Companion to [design.md](../../design.md) §5 (electronics concept) and §6
(control). The build steps with pictures are in
[assembly/](../../assembly/README.md), steps 15–18.

## 1. Overview

```
 PSU 19 V ─J1─ F1 PTC ─┬─ D1 1N5819 ─── VM ─┬─ U3 TMC2209 ── J2 motor
 (bare wires)          └─ D2 P6KE24A to GND └─ U2 buck IN ─► +5V ─┬─ JP1 ─ U1 ESP32-C3 5V pin
                                   C1 100 µF at VM                 └─ J3 sensors (5 V)
 U1 3V3 ──► U3 VDD, EN pull-up     U1 IO7 STEP · IO21 EN · IO5 TX ─1k─┬─ PDN_UART
 TMC DIR strapped to GND                                  IO10 RX ────┘
 J3 L / H ─► 10k/20k divider + 100 nF ─► U1 IO0 / IO1
```

**Schematic: [schematic.pdf](schematic.pdf)** (also
as PNG below). `cad/schematic.py` draws it from the board's netlist and
checks it against `cad/stripboard.py`, so the schematic and the board can't
drift apart.

![Schematic](schematic.png)

- **Board**: a **10 × 10 cm breadboard-style prototype board**
  ([photo](../board.jpeg)), cut down to **82.8 × 55.9 mm**. Each
  half of a row across the uncut board reads:

  ```
  ||  .  =====  ||  =====  .  ||   6.6 mm   ||  .  =====  ||  =====  .  ||
  outer   strip centre strip   inner        inner   strip centre strip   outer
  ```

  - `||` is a pair of **bus lines**: two **separate** vertical tracks, each
    one long strip running the full height.
  - `=====` is a **5-hole horizontal strip**, one per row.
  - `.` is a **skipped hole**: 5.08 mm between the holes on either side.
  - The two halves are **6.6 mm apart** (hole to hole, measured). That is
    not a multiple of 2.54 mm, so **no part has pins on both halves**: the
    ESP32 lives in the left half, the TMC2209 in the right one, and only
    wires and bridges cross the middle.
  - **The bus lines stand vertical as installed**, the same direction as the
    pin rows of the ESP32 (USB-C down) and the TMC2209. As on a solderless
    breadboard, each module straddles its half's centre pair, so every
    module pin lands on a strip of its own.
- **Cutting the board** (28 hole columns × 18 rows are kept):
  - **left and right**: cut along the middle of the skipped-hole gap between
    each outer bus pair and the first strip. Both outer pairs go; the edge
    is 2.54 mm from the first and last hole columns;
  - **top and bottom**: keep 18 rows, plus **2 spare rows** of strips below
    row 1 and above row 18. Cut halfway between the second and the third
    spare row (6.35 mm from row 1 and from row 18);
  - the rest is an offcut for later.

  Then **drill 4 × Ø2 mm** holes for the **M2 × 6 self-tapping screws**
  into the printed studs. They sit in the spare rows, 2.5 mm in from the
  bottom or top edge: bottom left and top left at 2.5 mm from the left
  edge, top right at 2.5 mm from the right edge, bottom right at 73.5 mm
  from the left edge (just left of J2). The spare strips carry no net.
- **Modules on sockets**: the ESP32-C3 SuperMini and the TMC2209 sit in
  **8-pin female headers**, so they can be swapped. The buck module is
  soldered on pin headers, **turned 90°**: the + pins face left and IN is at
  the top.
- **All cables on 5.08 mm screw terminals** (KF301 / "borne KRE"), wire
  entry at the board edge (the terminals overhang the edge by about 1 mm):
  - J3 sensors on the left;
  - J1 PSU and J2 motor on the right.

## 2. How the layout works

The layout is hole-accurate data in `cad/stripboard.py`. Running
`python3 cad/stripboard.py` does three things:
1. **Checks it.** It rebuilds every connection from the strips, the bus
   lines, the cut, the solder bridges and the wires, and checks that:
   - every net is one piece;
   - no two nets touch;
   - every unused module pin is isolated;
   - no lead sits under another part, and no hole holds two leads.

   It also names the bus pairs whose two lines carry different nets
   (only F/G: GND and +5V). **Those two lines must not beep together.**
2. **Draws it**, with the real column spacing (the gaps show).
3. **Writes the build tables** to
   [stripboard_tables.md](stripboard_tables.md).

`cad/build.sh electronics` runs it too, and the housing's openings follow the
same data.

**Hole columns** after the cut, left to right as seen from the component
side:

```
 A B C D E | F G | H I J K L  .  M N  (6.6 mm)  O P  .  Q R S T U | V W | X Y Z AA AB
   strip     pair    strip      pair            pair      strip     pair     strip
```

**Bus lines** (all of them run the full height of the board):

| Line | Net | What it feeds |
|------|-----|---------------|
| F (under the ESP32) | GND | ESP GND, sensor network, J3 GND |
| G (under the ESP32) | +5V | buck OUT+, JP1 (→ ESP 5V pin), J3 5V |
| M, N, O, P (middle) | GND | buck GND, carries GND across the 6.6 mm gap |
| V, W (under the TMC2209) | GND | TMC GND, DIR, C1 −, J1 −, D2 |

What keeps the wiring short:

- **Most power connections are solder bridges**: a lead offcut soldered
  across two neighbouring pads on the copper side, joining a strip's end hole
  to the bus line next to it. There are 12, all listed in the tables. One of
  them, **M2–Q2**, is a 17 mm piece of tinned wire across the middle gap.
- **The ESP32 and the TMC2209 each straddle their half's centre pair**,
  facing each other across the middle. Three insulated links on the
  component side join STEP, PDN_UART and EN over the middle bus lines.
- **DIR is strapped to GND** by the M2–Q2 bridge. The pump turns one way
  only. To reverse it, swap the two wires of one coil (or, in phase 2, set
  `GCONF.shaft` over UART).
- **The buck is fed from VM** (after D1), so one diode protects both the
  motor and the buck.
- **VM has no bus line**: it is strip row 9 on the right (TMC VM, C1 +,
  D1 K), and a copper-side wire takes it to the buck's IN+.
- **What still needs wire**:
  - 5 insulated links on the component side: STEP, PDN_UART, EN, the
    motor's 2A pole (a 5.08 mm terminal lands on every other row, while the
    TMC's motor pins are on consecutive rows), and J3's 5 V over the GND
    line;
  - 5 insulated wires on the copper side: JP1 down to the ESP's 5V pin,
    GND from line F to the middle, 3V3 to the TMC VDD, VM to the
    buck's IN+, and IO1 up to the sensor H network;
  - **1 drilled hole** (AA3), which splits the TMC VDD strip from the J2 1B
    pole.
- **JP1, the ESP32's 5 V jumper**: a 2-pin header at G18–H18 with a jumper
  cap. It is the only path from the board's +5 V to the SuperMini's 5V pin.
  Pull the cap to debug over USB with the motor energized: the ESP32 then
  runs from USB alone, while the buck keeps feeding the sensors, and the
  two 5 V sources never meet. See §9.

## 3. Layout

Hole names: **column A–AB from the left as seen from the component side
(spreadsheet style), counting only real holes (the gaps get no letter);
row 1–18 from the bottom edge.** The copper-side drawing is mirrored, so
column A is on the right there.

![Component side](stripboard_components.png)

![Copper side](stripboard_copper.png)

**Parts standing on end** are drawn as circles: RSH, RBL, RBH and D2. The
body stands upright over the hole under the circle, and its other lead is
bent back down over the top into the neighbouring hole:

```
      ┌┐  ← lead bent over the top
      ││
     ┌┴┴┐ │
     │  │ │   body upright
     └┬─┘ │
  ════╪═══╪═══  board
```

Their holes are only 2.54 or 5.08 mm apart, too close for a resistor lying
flat.

### Components

| Ref | Value | Type | Fitting | Holes | What it does |
|---|---|---|---|---|---|
| U1 | ESP32-C3 SuperMini | module | 2 × 8-pin female headers, USB-C down | columns D and J, rows 1–8 | controller |
| U2 | buck module, set to 5.0 V | module, 21 × 16.7 mm | 4 male header pins, turned 90° | I10, M10, I17, N17 | 19 V → 5 V |
| U3 | TMC2209 StepStick + heatsink | module | 2 × 8-pin female headers, EN/VM at the top | columns S and X, rows 2–9 | stepper motor driver |
| J1 | 2-pole | screw terminal 5.08 mm (KF301) | wire entry to the right edge | AB15, AB17 | PSU 19 V in |
| J2 | 4-pole (or 2 × 2-pole) | screw terminal 5.08 mm (KF301) | wire entry to the right edge | AB1, AB3, AB5, AB7 | motor |
| J3 | 4-pole (or 2 × 2-pole) | screw terminal 5.08 mm (KF301) | wire entry to the left edge | A11, A13, A15, A17 | level sensors |
| F1 | MF-R110 (1.1 A hold, ≥ 30 V) | PTC resettable fuse, radial, 5.08 mm | upright | Y15, Y13 | overcurrent fuse |
| D1 | 1N5819 | Schottky diode 1 A 40 V, axial | flat along column Z, band (K) on Z9 | Z13, Z9 | reverse-polarity protection |
| D2 | P6KE24A | TVS diode, axial | standing, body on W13, band (K) on X13 | W13, X13 | surge clamp; trips F1 if the PSU is reversed |
| C1 | 100 µF 35 V | electrolytic, low-ESR, Ø6.3 mm, 2.5 mm pitch | upright, + (long lead) on AB9 | AB9, AB10 | motor supply buffer at the TMC2209 |
| R1 | 1 kΩ | ¼ W resistor | flat, under the ESP32 | I1, I6 | ESP32 TX → TMC PDN_UART |
| R2 | 10 kΩ | ¼ W resistor | flat on a diagonal, under the ESP32 | E3, H8 | holds TMC EN high (motor off) while the ESP32 boots |
| RSL | 10 kΩ | ¼ W resistor | flat | C11, C8 | sensor L series resistor (protects IO0) |
| RSH | 10 kΩ | ¼ W resistor | standing | D13, D12 | sensor H series resistor (protects IO1) |
| RBL | 20 kΩ (22 kΩ is fine) | ¼ W resistor | standing | B8, B9 | sensor L to GND: divider, IO0 ≤ 3.3 V |
| RBH | 20 kΩ (22 kΩ is fine) | ¼ W resistor | standing | A7, A9 | sensor H to GND: divider, IO1 ≤ 3.3 V |
| CL | 100 nF (code 104) | ceramic capacitor, 5.08 mm, ≥ 16 V | upright | D11, D9 | sensor L noise filter |
| CH | 100 nF (code 104) | ceramic capacitor, 5.08 mm, ≥ 16 V | upright | C13, C15 | sensor H noise filter |
| JP1 | — | 2-pin male header 2.54 mm + jumper cap | upright | G18, H18 | ESP32 5 V jumper: pull it when USB is plugged in |
| SW1 | optional | panel push button (normally open) on 2 wires | wires soldered into the pads | C4, C2 | short press: silence the alarm; hold 5 s: Wi-Fi setup portal |

"Flat" = lying on the board; "standing" = as sketched above; "upright" =
straight up on its own leads.

The full list of the cut, the bridges, the wires and the part holes is in
**[stripboard_tables.md](stripboard_tables.md)**
(generated; print it and tick the rows off).

**Check before soldering** (all [TBC]):
- **The board** (layout and the 6.6 mm gap confirmed from the photo on
  2026-12-18):
  - with the multimeter: a strip beeps along its 5 holes only, and a bus
    line beeps from end to end;
  - **the two lines of each pair do NOT beep together.** This matters for
    F/G (GND and +5V). The photo shows a gap between them; if they turn out
    to be joined, stop and re-plan before soldering.
- **ESP32-C3 SuperMini**:
  - row spacing assumed 15.24 mm (6 holes: D to J);
  - USB-C face about 3 mm below the first pin row;
  - with the chip facing you and USB-C **down**, the **left** column must read
    5V, GND, 3V3, 4, 3, 2, 1, 0 from the bottom (confirmed 2026-12-01 with
    USB up: 5V row on the right).
- **TMC2209 ("V985" on the board)**:
  - row spacing 12.7 mm (5 holes: S to X);
  - with EN and VM at the **top**, EN, MS1, MS2, PDN, UART, CLK, STEP, DIR
    run down the **left** column (EN top-left, confirmed 2026-12-01) and VM,
    GND, 2B, 2A, 1A, 1B, VDD, GND down the right;
  - **Q11**: check with a multimeter that the PDN pin (S6) is the
    PDN_UART line. This only matters for phase 2.
- **Buck module**: 21 × 16.7 mm. Top view, long side horizontal: IN on
  the left (IN+ top, IN− bottom), OUT on the right (OUT+ top, OUT−
  bottom), IN+ level with OUT+. Pin steps of 2.54 mm (from the user's
  description on 2026-12-18):
  - IN+ to OUT+: 7 steps (6 empty holes between), 17.78 mm;
  - IN+ to IN−: 5 steps (4 empty holes between), 12.7 mm;
  - OUT+ to OUT−: 6 steps, 15.24 mm.

  On this board it is **turned 90° anticlockwise**: the + pins are on
  column I (IN+ I10, OUT+ I17), IN− on the GND line M (M10) and OUT− on
  the GND line N (N17). Across the board the pins span I–L, the skipped
  hole and M/N: hold the module over the board and check that they line
  up.
  - **Check its maximum input voltage:** it must be ≥ 25 V for a 19 V
    supply. Read the regulator IC marking.
- **Screw terminals**: if a pin doesn't fit the 1 mm holes, open the hole
  with a 1.2 mm drill without removing the copper ring.

## 4. Soldering order

Work from the flattest part to the tallest, so the board always lies flat on
the bench.

1. **Cut the board** to 82.8 × 55.9 mm (§1), drill the 4 mounting holes,
   and beep F against G (they must be apart).
2. **The cut**: twist a 3–4 mm drill bit by hand in **AA3** until the copper
   ring is gone. Check with the continuity beeper that X3 (TMC VDD) and AB3
   (J2 1B) are now apart.
3. **Low parts under the ESP32 footprint**:
   - R1 (I1–I6) lying flat, and R2 (E3–H8), lying flat on a diagonal;
   - these are hidden once the module is in, so check their values first.
4. **Sensor network**:
   - lying flat: RSL (C8–C11);
   - standing: RBL (B8/B9), RBH (A7/A9), RSH (D12/D13).
   - no pull-ups: the sensors drive their output both ways (§6);
   - then CL (D9–D11) and CH (C13–C15).
5. **Power parts**:
   - **D1** lying along column Z, A on Z13, band (K) on Z9 (the VM row);
   - **D2** standing, body on W13 (GND line), band (K) on X13;
   - **F1** (PTC, Y13–Y15);
   - **C1** (+ on AB9, the long lead; − on AB10).
   - Check every band against the drawing: a reversed D1 means no power, a
     reversed D2 shorts the PSU through F1.
6. **Female headers**: 2 × 8 for the ESP32 (columns D and J, rows 1–8)
   and 2 × 8 for the TMC2209 (columns S and X, rows 2–9).
   - Plug the modules in while soldering, so the headers end up straight
     and at the right spacing.
   - Then pull the modules out again.
7. **Buck module** on pin headers (I10, M10, I17, N17), turned 90° as
   above, then **JP1**: a 2-pin male header at G18–H18, with its jumper cap.
8. **Screw terminals** J3, J1, J2, wire entries facing the board edge.
9. **Insulated links on the component side** (5, solid-core insulated
   wire, flat on the board): L3→Q3 (STEP), L6→Q6 (PDN_UART), L8→Q9 (EN),
   Y6→Y1 (motor 2A), E17→G17 (J3 5V).
10. **Solder bridges on the copper side** (12): bend a lead offcut across the
    named pads and solder both ends. Where a bridge shares a pad with a
    module pin, solder it to that pin's joint. **M2–Q2** is a piece of
    tinned wire across 5 pads and the middle gap.
11. **Insulated wires on the copper side** (5, 0.25 mm² hook-up wire).
    Solder each end onto the named pad from the copper side. They cross
    other pads, so keep the insulation on all the way:
    - I18→E1 (JP1 → ESP 5V pin);
    - F5→N5 (GND, line F → middle);
    - B3→Z3 (3V3 → TMC VDD);
    - L10→Y9 (VM → buck IN+);
    - C7→E12 (IO1 → sensor H network).

    Lay them flat and away from the mounting holes.
12. **Continuity check against the tables** before any power is applied:
    - GND vs +5V, GND vs VM, +5V vs 3V3: no beep;
    - J1− (AB17) to ESP GND (D2) and to TMC GND (X2): beep;
    - each J2 pole to its TMC pin: beep.

## 5. Connections

| Net | Where | Notes |
|-----|-------|-------|
| J1+ → F1 → D1 | AB15 → Y15/Y13 → Z13 | F1 = PTC resettable fuse, 1.1 A hold, ≥ 30 V (MF-R110) |
| VM (≈ 18.7 V) | strip row 9 on the right: D1 K (Z9), TMC VM (X9), C1 + (AB9); wire Y9→L10 to buck IN+ (I10) | D1 = reverse-polarity protection (Schottky, 0.3 V) for the motor and the buck |
| TVS | D2 from the F1/D1 node (X13) to the GND line (W13) | a reversed PSU drives D2 forward and trips F1 |
| GND | lines F, M–P, V–W; wire F5→N5 joins line F to the middle; M2–Q2 bridges the middle to TMC DIR | the buck's IN− and OUT− are one net inside the module too |
| +5V | buck OUT+ (I17) → G17–H17 bridge → line G → **JP1** (G18–H18) → copper wire I18→E1 → ESP 5V (D1) | **set the buck to 5.0 V before fitting anything**. JP1 out = ESP32 off the board's 5 V |
| 3V3 | ESP 3V3 (row 3, left strip) → copper wire → TMC VDD; R2 | |
| STEP | IO7 (J3) → link L3→Q3 → TMC STEP (S3) | |
| DIR | TMC DIR (S2) → bridge M2–Q2 → GND | fixed direction. The firmware's `dir-gpios` points at unwired IO20 |
| EN | IO21 (J8) → link L8→Q9 → TMC EN (S9); **R2 10k to 3V3** | active low. The pull-up keeps the motor off while the ESP32 boots |
| UART TX | IO5 (J1) → **R1 1k** (I1–I6) → PDN_UART | phase 2. Wired now |
| UART RX | IO10 (J6) → link L6→Q6 → PDN_UART (S6) | phase 2 |
| MS1, MS2, CLK, UART pin | open, each on its own strip | internal pull-downs → 8 µsteps, 256 interpolated (design.md §5.1) |
| Motor | TMC 1B/1A/2A/2B → J2 | **J2 from the bottom: 2A, 1B, 1A, 2B**. Coil A (1A/1B) goes on the **middle two** poles, coil B on the **outer two**. Find the pairs with a multimeter (≈ low Ω within a coil). With the 42HS40's cable: coil A = black + green (middle poles), coil B = red + blue (outer poles); ≈ 2.5 Ω within a coil, open between coils |
| Sensor L / H | J3 L / H → network → IO0 / IO1 | §6 |
| Button (opt.) | IO4 (C4) / GND (C2) | flying leads to a panel button: mute alarm, hold 5 s → Wi-Fi portal |

Unused on purpose:
- GPIO2, 8 and 9 are boot-strapping pins, and IO8 also drives the on-board
  LED;
- GPIO3, GPIO6 and GPIO20 are spare and unwired. GPIO6 now sits on a strip
  of its own (the old stripboard tied it to GND);
- there is no buzzer on this board: the alarm goes to Home Assistant.

## 6. Sensor input network

**The sensor variant is decided** (design.md Q2, bench test on the bare C3
on 2026-12-18): the output **drives high when dry and low when wet**, at a
5 V supply. It is push-pull or PNP-NC, not NPN open collector (the 20k
would have held an open collector low). So the network has **no pull-up**:

```
 J3 OUT ──┬── Rs 10k ──┬────► IO0 / IO1
          │            └── Rb 20k ── GND
          └── C 100 nF ── GND
```

- High (dry) level at the GPIO: 5 V × 20k / 30k ≈ 3.3 V. Rs + Rb also
  protect the ESP32: it is not 5 V tolerant.
- If the output were ever left floating, Rb pulls the input low (= wet),
  which errs on the side of pumping.
- C forms a filter of about 1 ms with Rs. Both C and Rb go to GND.
- Add a ~2 s software debounce against ripples on the water surface
  (design.md §5.3). The overlay's `GPIO_ACTIVE_LOW` (low = wet) matches the
  test.
- Still open: the sensor's wire colours against the drawing (red / yellow /
  black), the model number and the supply range (Q2).

## 7. Housing

- **Size and placement** (2026-12-20, the brick, design.md §4.8):
  103.8 × 35 × 86.7 mm (W × D × H). Its top is flush with the pump lid, its
  bottom with the bottom of the motor skirt, and it is as wide as the skirt,
  so pump + skirt + box are one block on 4 TPU feet (2 of them in this box's
  floor).
  - It bolts to the pump with **4 × M3 × 8** from inside the box: 2 into
    heat-set inserts in the pump's back wall (z = 20, behind the board) and
    2 into inserts in bosses on the skirt's back wall (z = −30, under the
    board).
  - The board sits at the top. **21.8 mm under it** are for the cables.
- **Openings point down, never up or sideways**:
  - **motor cable**: through a 16 × 7 mm slot in the back wall, in line with
    the skirt's (a PH-6 plug passes). It goes up the right side gap to J2
    and never leaves the brick;
  - **PSU (right) and sensors (left)**: Ø6.5 holes in the **floor**, each
    with a **zip-tie post** beside it. The tie goes through the post's tunnel
    and round the cable, then the cable runs up the side gap to J1 / J3;
  - the side gaps stay free for the wires: the lid-screw pillars are at
    z = −35 (under the board) and 37.5 (above the terminals) on both sides
    (`BOX_LID_SCREW_Z`);
  - **USB-C through the floor**, under the ESP32 (14 × 10 mm);
  - **vent slots** in the front lid, in front of the TMC2209.

  Leave a drip loop in the PSU and sensor cables, below the brick.
- **Lid**: 4× M3 × 10 into heat-set inserts in two side pillars. The pillars
  are outside the board's footprint, so the board slides in from the front.
- CAD: `cad/electronics.py`, which produces `electronics_box`,
  `electronics_lid` and `electronics_assembly.FCStd`.
  - The part boxes and the cable/USB openings come from `cad/stripboard.py`
    (via `params.PCB_PARTS`).
  - All interference checks pass, including against the skirt, the motor
    cable path through both slots, and the feet (press fit, reported as
    info).

## 8. Bill of materials

| Ref | Part | Qty | Notes |
|-----|------|-----|-------|
| U1 | ESP32-C3 SuperMini | 1 | on 2× 8-pin female headers |
| U2 | Buck module on hand, 21 × 16.7 mm (IN to OUT 7 steps, IN± 5, OUT± 6) | 1 | input must take ≥ 25 V (check the IC). Set to 5.0 V |
| U3 | TMC2209 StepStick module + heatsink | 1 | on 2× 8-pin female headers |
| F1 | PTC fuse 1.1 A hold, 30 V, radial (MF-R110) | 1 | |
| D1 | 1N5819 Schottky 1 A 40 V | 1 | load < 0.5 A (motor + buck). A 1N5822's 1.3 mm leads don't fit 1 mm holes |
| D2 | P6KE24A TVS, through-hole | 1 | |
| C1 | 100 µF 35 V electrolytic, low-ESR, Ø6.3, 2.5 mm pitch | 1 | at TMC VM |
| R1 | 1 k | 1 | UART |
| R2 | 10 k | 1 | EN pull-up |
| RSL, RSH | 10 k | 2 | sensor series |
| RBL, RBH | 20 k (or 22 k) | 2 | sensor divider |
| CL, CH | 100 nF ceramic, 5.08 mm | 2 | stand vertically between two rows |
| J1 | screw terminal 2-pole 5.08 mm (KF301) | 1 | PSU |
| J2 | screw terminal 4-pole 5.08 mm (or 2 × 2-pole) | 1 | motor |
| J3 | screw terminal 4-pole 5.08 mm (or 2 × 2-pole) | 1 | sensors. The two sensors share the 5 V and GND screws (2 wires per screw, or a twin ferrule) |
| — | 10 × 10 cm breadboard-style board (cut to 82.8 × 55.9), 2× 8-pin female header ×2, 4 single male header pins (buck) | 1 | |
| — | lead offcuts and ~2 cm tinned wire (bridges), solid-core insulated wire (component-side links), 0.25 mm² insulated wire (copper side) | | |
| JP1 | 2-pin male header 2.54 mm + jumper cap | 1 | ESP32 5 V jumper |
| SW1 | panel push button + 2 wires | opt. | |
| — | M2 × 6 self-tapping | 4 | board → studs |
| — | M3 × 8 + M3 × 10, M3 heat-set inserts | 4 + 4, 4 (+2 in the skirt) | box → pump and skirt, lid → box |
| — | 2 small zip ties | 2 | PSU and sensor cables to the floor posts |

## 9. Bring-up (do it in this order)

1. **Before the modules go in**, power J1 from the PSU and check the polarity
   and voltages:
   - D1 blocks if the wires are swapped (no voltage on VM). D2 conducts
     and F1 warms up and trips, which is expected;
   - VM (C1 +, AB9) should be about 18.7 V.
2. **Set the buck to 5.0 V** with its trimpot, measured at I17 (OUT+).
   The buck is powered as soon as VM is, so do this first.
   - Brand-new modules can come set to anything up to the input voltage,
     which would kill the ESP32.
   - With JP1 fitted, check 5 V at D1 (the ESP 5V pin) too: that proves the
     bridge G17–H17, JP1 and the copper wire I18→E1. With JP1 pulled, D1
     must read 0 V.
3. Fit the ESP32. With JP1 fitted, the 19 V supply powers it through the
   5 V pin.
   - **USB and the 19 V supply together: pull JP1 first.** The SuperMini
     may have no diode between VBUS and its 5V pin, and then the USB port
     and the buck would drive the same rail. With JP1 out, the ESP32 runs
     from USB and the motor side from the PSU; GND stays common, which is
     what the signals need.
   - **Never run with JP1 out and USB unplugged.** The ESP32, and with it
     the TMC's 3V3 logic supply (VDD), would be off while VM is live.
4. **Set the TMC2209 current** (design.md §3.3), with the motor *disconnected*
   and VM and VDD powered:
   - measure VREF between the pot wiper and GND;
   - on a 0.11 Ω-sense module, I_RMS ≈ 0.71 × VREF;
   - the motor is a **NEMA 17 42HS40-1204, 1.2 A** (`motor/README.md`):
     start at **0.8 A → VREF ≈ 1.13 V**. Tune on the bench, and don't go
     above 1.0 A (VREF 1.41 V) without checking the heatsink.
   - **Then check the board, still without the motor** (~45 s): JP1 pulled, USB
     plugged in, 19 V on, both modules fitted, then
     `python3 firmware/scripts/board_check.py /dev/ttyACM0` (needs pyserial).
     It resets the pump, reads the TMC2209 over UART, and checks EN, DIR,
     MS1/MS2, the STEP pulses and the driver's error flags. Without the 19 V
     only the UART echo is checked.
5. Power off, plug in the motor (**never plug or unplug the motor while the
   driver is powered**), then fit the TMC2209.
   - If the rotor turns the wrong way, swap the two wires of one coil (for
     example the 1A/1B poles).
6. Sensors: wire J3. Check IO0/IO1 with a finger or a glass of water
   against the wall: about 3.3 V when dry, about 0 V when wet.
7. Close the lid. Keep the cables low, with drip loops.
