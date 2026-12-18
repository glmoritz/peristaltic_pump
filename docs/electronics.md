# Electronics: board and housing (prototype v1)

Companion to [design.md](design.md) §5 (electronics concept) and §6
(control). The build steps with pictures are in
[assembly/](assembly/README.md), steps 15–18.

## 1. Overview

```
 PSU 19 V ─J1─ F1 PTC ─┬─ D1 1N5819 ─── VM ─┬─ U3 TMC2209 ── J2 motor
 (bare wires)          └─ D2 P6KE24A to GND └─ U2 buck IN ─► +5V ─┬─ U1 ESP32-C3 5V pin
                                   C1 100 µF at VM                 └─ J3 sensors (5 V)
 U1 3V3 ──► U3 VDD, EN pull-up     U1 IO7 STEP · IO21 EN · IO5 TX ─1k─┬─ PDN_UART
 TMC DIR strapped to GND                                  IO10 RX ────┘
 J3 L / H ─► 10k/20k divider (+2.2k pull-up for NPN) ─► U1 IO0 / IO1
```

- **Board**: a **10 × 10 cm breadboard-style prototype board**, cut down to
  **90 × 52 mm**. Each row across the board reads:

  ```
  ||  =====  ||  =====  ||||  =====  ||  =====  ||
  AB  C...G  HI  J...N  OPQR  S...W  XY  Z..AD  AEAF
  ```

  - `||` is a pair of **bus lines**: each line is one long vertical strip
    (88 mm on the uncut board). There are 6 pairs, two of them in the middle.
  - `=====` is a **5-hole horizontal strip**, one per row.
  - In use, 32 columns (A–AF) × 18 rows.
  - **The bus lines stand vertical as installed**, the same direction as the
    pin rows of the ESP32 (USB-C down) and the TMC2209. So, as on a
    solderless breadboard, every module pin lands on a strip of its own, and
    the bus pair under each module stays free.
- **Cutting the board**:
  - keep the hole pattern centred left-right: 5.6 mm beyond the outer bus
    lines on each side;
  - keep 18 rows, with 4.4 mm of margin below row 1 and above row 18;
  - the rest is an offcut for later.

  The board's own corner holes are cut away, so **drill 4 × Ø2 mm** holes,
  2.5 mm in from each edge, for the **M2 × 6 self-tapping screws** into the
  printed studs. The corners are clear of copper and of parts.
- **Modules on sockets**: the ESP32-C3 SuperMini and the TMC2209 sit in
  **8-pin female headers**, so they can be swapped. The buck module is
  soldered on pin headers, **turned 90°**: the + pins face left and IN is at
  the top.
- **All cables on 5.08 mm screw terminals** (KF301 / "borne KRE"), wire
  entry at the board edge:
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
   - no lead sits under another part;
   - **the two lines of a bus pair never carry two different nets**.
     Thanks to this the layout is right whether the two lines of a pair are
     joined on your board or not.
2. **Draws it.**
3. **Writes the build tables** to
   [electronics/stripboard_tables.md](electronics/stripboard_tables.md).

`cad/build.sh electronics` runs it too, and the housing's openings follow the
same data.

**Bus lines** (all of them run the full height of the board):

| Columns | Net | What it feeds |
|---------|-----|---------------|
| B | GND | ESP GND, sensor network |
| H, I (under the ESP32) | +5V | ESP 5V pin, buck OUT+, sensor pull-ups, J3 5V |
| P, Q, R (middle) | GND | buck GND, carries GND across to the TMC side |
| X, Y (under the TMC2209) | GND | TMC GND, DIR, C1, J1−, D2 |
| AE | VM (≈ 18.7 V) | TMC VM, C1 +, D1, buck IN+ |
| A, O, AF | — | unused |

What keeps the wiring short:

- **Most power connections are solder bridges**: a lead offcut soldered
  across two neighbouring pads on the copper side, joining a strip's end hole
  to the bus line next to it. There are 16 of them, all listed in the tables.
- **The ESP32 and the TMC2209 each straddle a bus pair**, facing each other
  across the middle. Three insulated links on the component side join STEP,
  PDN_UART and EN over the middle bus lines.
- **DIR is strapped to GND** by a bridge. The pump turns one way only. To
  reverse it, swap the two wires of one coil (or, in phase 2, set
  `GCONF.shaft` over UART).
- **The buck is fed from VM** (after D1), so one diode protects both the
  motor and the buck. The old layout's D4 is gone.
- **What still needs wire**:
  - 4 insulated links on the component side: STEP, PDN_UART, EN, and the
    motor's 2A pole. A 5.08 mm terminal lands on every other row, while the
    TMC's motor pins are on consecutive rows;
  - 4 insulated wires on the copper side: 3V3 to the TMC VDD, GND from the
    sensor side to the middle, VM to the buck's IN+, and IO1 up to the
    sensor H network;
  - **1 drilled hole** (AC3), which splits the TMC VDD strip from the J2 1B
    pole.

## 3. Layout

Hole names: **column A–AF from the left as seen from the component side
(spreadsheet style: …, Z, AA, AB, …), row 1–18 from the bottom edge.** The
copper-side drawing is mirrored, so column A is on the right there.

![Component side](electronics/stripboard_components.png)

![Copper side](electronics/stripboard_copper.png)

The full list of the cut, the bridges, the wires and the part holes is in
**[electronics/stripboard_tables.md](electronics/stripboard_tables.md)**
(generated; print it and tick the rows off).

**Check before soldering** (all [TBC]):
- **The board** (2026-12-18, from the user's description; check before the
  first cut):
  - every hole is on the 2.54 mm grid, including between a strip's end and
    the bus line next to it (32 holes across in a row);
  - the strips and the bus lines have holes on the same rows;
  - with the multimeter: a strip beeps along its 5 holes only, and a bus
    line beeps from end to end.
- **ESP32-C3 SuperMini**:
  - row spacing assumed 15.24 mm (6 holes);
  - USB-C face about 3 mm below the first pin row;
  - with the chip facing you and USB-C **down**, the **left** column must read
    5V, GND, 3V3, 4, 3, 2, 1, 0 from the bottom (confirmed 2026-12-01 with
    USB up: 5V row on the right).
- **TMC2209 ("V985" on the board)**:
  - with EN and VM at the **top**, EN, MS1, MS2, PDN, UART, CLK, STEP, DIR
    run down the **left** column (EN top-left, confirmed 2026-12-01) and VM,
    GND, 2B, 2A, 1A, 1B, VDD, GND down the right;
  - **Q11**: check with a multimeter that the PDN pin (U6) is the
    PDN_UART line. This only matters for phase 2.
- **Buck module**: 8 × 7 holes, OUT −/+ on the left (bottom/top), IN −/+ on
  the right (confirmed 2026-12-01). On this board it is **turned 90°
  anticlockwise**, so the + pins are on the left (OUT+ J10, IN+ J17) and the
  − pins on the right (OUT− P10, IN− P17).
  - **Check its maximum input voltage:** it must be ≥ 25 V for a 19 V
    supply. Read the regulator IC marking.
- **Screw terminals**: if a pin doesn't fit the 1 mm holes, open the hole
  with a 1.2 mm drill without removing the copper ring.

## 4. Soldering order

Work from the flattest part to the tallest, so the board always lies flat on
the bench.

1. **Cut the board** to 90 × 52 mm (§1) and drill the 4 corner holes.
2. **The cut**: twist a 3–4 mm drill bit by hand in **AC3** until the copper
   ring is gone. Check with the continuity beeper that Z3 (TMC VDD) and AD3
   (J2 1B) are now apart.
3. **Low parts under the ESP32 footprint**:
   - R1 (K1–K6) lying flat, and R2 (G3–J8), lying flat on a diagonal;
   - these are hidden once the module is in, so check their values first.
4. **Sensor network**:
   - lying flat: RSL (E8–E11);
   - standing: RBL, RBH, RSH, then RPL, RPH **only for NPN sensors**;
   - then CL (F9–F11) and CH (E13–E15).
5. **Power parts**:
   - **D1** (band, K, on AE18, the VM line);
   - **D2** standing, body on Y18 (GND line), band (K) on Z18;
   - **F1** (PTC, AA16–AA18);
   - **C1** (+ on AE11, the long lead).
   - Check every band against the drawing: a reversed D1 means no power, a
     reversed D2 shorts the PSU through F1.
6. **Female headers**: 2 × 8 for the ESP32 (columns F and L, rows 1–8)
   and 2 × 8 for the TMC2209 (columns U and Z, rows 2–9).
   - Plug the modules in while soldering, so the headers end up straight
     and at the right spacing.
   - Then pull the modules out again.
7. **Buck module** on pin headers (J10, P10, J17, P17), turned 90° as
   above.
8. **Screw terminals** J3, J1, J2, wire entries facing the board edge.
9. **Insulated links on the component side** (4, solid-core insulated
   wire, flat on the board): N3→S3 (STEP), N6→S6 (PDN_UART), N8→S9 (EN),
   AA6→AA1 (motor 2A).
10. **Solder bridges on the copper side** (16): bend a lead offcut across the
    named pads and solder both ends. Where a bridge shares a pad with a
    module pin, solder it to that pin's joint. **P2–S2** runs across 4 pads.
11. **Insulated wires on the copper side** (4, 0.25 mm² hook-up wire).
    Solder each end into the named hole from the copper side, and trim the
    end flush on the component side (N17 is under the buck):
    - D3→AB3 (3V3 → TMC VDD);
    - G9→P9 (GND, sensor side → middle);
    - N17→AE17 (VM → buck IN+);
    - D7→G12 (IO1 → sensor H network).

    Lay them flat and away from the corner holes.
12. **Continuity check against the tables** before any power is applied:
    - GND vs +5V, GND vs VM, +5V vs 3V3: no beep;
    - J1− (AD14) to ESP GND (F2) and to TMC GND (Z2): beep;
    - each J2 pole to its TMC pin: beep.

## 5. Connections

| Net | Where | Notes |
|-----|-------|-------|
| J1+ → F1 → D1 | AD16 → AA16/AA18 → AB18 | F1 = PTC resettable fuse, 1.1 A hold, ≥ 30 V (MF-R110) |
| VM (≈ 18.7 V) | D1 K on the AE line, AE9 bridge to TMC VM, C1 +, wire to buck IN+ | D1 = reverse-polarity protection (Schottky, 0.3 V) for the motor and the buck |
| TVS | D2 from the F1/D1 node (Z18) to the GND line (Y18) | a reversed PSU drives D2 forward and trips F1 |
| GND | lines B, P–R, X–Y; wire G9→P9 joins the sensor side; P2–S2 bridges the middle to TMC DIR | the buck's IN− and OUT− are one net inside the module too |
| +5V | buck OUT+ (J10) → I10 bridge → lines H, I → G1 bridge → ESP 5V | **set the buck to 5.0 V before fitting anything** |
| 3V3 | ESP 3V3 (row 3, left strip) → copper wire → TMC VDD; R2 | |
| STEP | IO7 (L3) → link N3→S3 → TMC STEP (U3) | |
| DIR | TMC DIR (U2) → bridge W2–X2 → GND | fixed direction. The firmware's `dir-gpios` points at unwired IO20 |
| EN | IO21 (L8) → link N8→S9 → TMC EN (U9); **R2 10k to 3V3** | active low. The pull-up keeps the motor off while the ESP32 boots |
| UART TX | IO5 (L1) → **R1 1k** → PDN_UART | phase 2. Wired now |
| UART RX | IO10 (L6) → link N6→S6 → PDN_UART (U6) | phase 2 |
| MS1, MS2, CLK, UART pin | open, each on its own strip | internal pull-downs → 8 µsteps, 256 interpolated (design.md §5.1) |
| Motor | TMC 1B/1A/2A/2B → J2 | **J2 from the bottom: 2A, 1B, 1A, 2B**. Coil A (1A/1B) goes on the **middle two** poles, coil B on the **outer two**. Find the pairs with a multimeter (≈ low Ω within a coil) |
| Sensor L / H | J3 L / H → network → IO0 / IO1 | §6 |
| Button (opt.) | IO4 (E4) / GND (E2) | flying leads to a panel button: mute alarm, hold 5 s → Wi-Fi portal |

Unused on purpose:
- GPIO2, 8 and 9 are boot-strapping pins, and IO8 also drives the on-board
  LED;
- GPIO3, GPIO6 and GPIO20 are spare and unwired. GPIO6 now sits on a strip
  of its own (the old stripboard tied it to GND);
- there is no buzzer on this board: the alarm goes to Home Assistant.

## 6. Sensor input network

The same parts suit every sensor output type. Only the pull-up changes
(design.md Q2 is still open):

```
 J3 OUT ──┬── Rs 10k ──┬────► IO0 / IO1
          │            └── Rb 20k ── GND
          ├── C 100 nF ── GND
          └── Rpu 2.2k ── +5V      (NPN sensors only)
```

| Sensor output | Rpu | GPIO high level |
|---------------|-----|-----------------|
| **NPN / open collector** (wet = low) | **fit** | 5 V × 20k / 32.2k ≈ 3.1 V |
| **Push-pull "V" output, 5 V** | omit | 5 V × 20k / 30k ≈ 3.3 V |
| **PNP** (switches to 5 V) | omit | ≈ 3.3 V. Rb pulls the input low when the output is off |

- Rs + Rb also protect the ESP32: it is not 5 V tolerant.
- C forms a filter of about 0.2–3 ms with the source resistance, depending
  on the sensor type. Both go to GND.
- Add a ~2 s software debounce against ripples on the water surface
  (design.md §5.3). The overlay's `GPIO_ACTIVE_LOW` assumes an NPN sensor.

## 7. Housing

- **Size and placement**: 111 × 35 × 61 mm (W × D × H); it was 91 × 59 for
  the 5 × 7 cm stripboard. It is now 25 mm wider than the 86 mm pump head,
  so it overhangs by 12.5 mm on each side: check this against the recess
  (Q10).
  - It bolts to the **back (+y) wall of the pump head** with 2× M3 × 8 from inside
    the box into heat-set inserts.
  - Its top is flush with the pump lid, and its bottom is above the motor's
    bottom face.
- **Openings point down or sideways, never up**:
  - **cable holes in the side walls**, level with each terminal's wire
    entries:
    - J3 Ø6 in the left (−x) wall;
    - J1 Ø6.5 and J2 Ø6 in the right (+x) wall;
    - J2's hole is 3.5 mm higher than its terminal, to clear the lower
      lid-screw pillar, and the upper pillars sit at z = 35 to clear J1;
  - **USB-C through the bottom wall**, under the ESP32 (14 × 10 mm);
  - **vent slots** in the front lid, in front of the TMC2209.

  Leave a drip loop in every cable, below its hole.
- **Lid**: 4× M3 × 10 into heat-set inserts in two side pillars. The pillars
  are outside the board's footprint, so the board slides in from the front.
- **Mounting elsewhere**: the same 2 back holes (40 mm apart) can be screwed
  to a wall, or to any bracket with M3 inserts 40 mm apart.
- CAD: `cad/electronics.py`, which produces `electronics_box`,
  `electronics_lid` and `electronics_assembly.FCStd`.
  - The part boxes and the cable/USB openings come from `cad/stripboard.py`
    (via `params.PCB_PARTS`).
  - All 10 interference checks pass.

## 8. Bill of materials

| Ref | Part | Qty | Notes |
|-----|------|-----|-------|
| U1 | ESP32-C3 SuperMini | 1 | on 2× 8-pin female headers |
| U2 | Buck module on hand ("CR4030L"), 8 × 7 holes | 1 | input must take ≥ 25 V (check the IC). Set to 5.0 V |
| U3 | TMC2209 StepStick module + heatsink | 1 | on 2× 8-pin female headers |
| F1 | PTC fuse 1.1 A hold, 30 V, radial (MF-R110) | 1 | |
| D1 | 1N5819 Schottky 1 A 40 V | 1 | load < 0.5 A (motor + buck). A 1N5822's 1.3 mm leads don't fit 1 mm holes |
| D2 | P6KE24A TVS, through-hole | 1 | |
| C1 | 100 µF 35 V electrolytic, low-ESR, Ø6.3, 2.5 mm pitch | 1 | at TMC VM |
| R1 | 1 k | 1 | UART |
| R2 | 10 k | 1 | EN pull-up |
| RSL, RSH | 10 k | 2 | sensor series |
| RBL, RBH | 20 k (or 22 k) | 2 | sensor divider |
| RPL, RPH | 2.2 k | 2 | **NPN sensors only** |
| CL, CH | 100 nF ceramic, 5.08 mm | 2 | stand vertically between two rows |
| J1 | screw terminal 2-pole 5.08 mm (KF301) | 1 | PSU |
| J2 | screw terminal 4-pole 5.08 mm (or 2 × 2-pole) | 1 | motor |
| J3 | screw terminal 4-pole 5.08 mm (or 2 × 2-pole) | 1 | sensors. The two sensors share the 5 V and GND screws (2 wires per screw, or a twin ferrule) |
| — | 10 × 10 cm breadboard-style board (cut to 90 × 52), 2× 8-pin female header ×2, 4 single male header pins (buck) | 1 | |
| — | lead offcuts (bridges), solid-core insulated wire (component-side links), 0.25 mm² insulated wire (copper side) | | |
| SW1 | panel push button + 2 wires | opt. | |
| — | M2 × 6 self-tapping | 4 | board → studs |
| — | M3 × 8 + M3 × 10, M3 heat-set inserts | 2 + 4, 4 | box → pump, lid → box |

## 9. Bring-up (do it in this order)

1. **Before the modules go in**, power J1 from the PSU and check the polarity
   and voltages:
   - D1 blocks if the wires are swapped (no voltage on VM). D2 conducts
     and F1 warms up and trips, which is expected;
   - VM (C1 +, AE11) should be about 18.7 V.
2. **Set the buck to 5.0 V** with its trimpot, measured at J10 (OUT+).
   The buck is powered as soon as VM is, so do this first.
   - Brand-new modules can come set to anything up to the input voltage,
     which would kill the ESP32.
   - Check 5 V at F1 (the ESP 5V pin) too: that proves the bridges I10–J10,
     H4–I4 and G1–H1.
3. Fit the ESP32. The 19 V supply now powers it through the 5 V pin.
   - **Don't connect USB and the 19 V supply at the same time** until you've
     checked whether your SuperMini has a diode between VBUS and its 5V pin.
     Without one, the USB port and the buck drive the same rail.
4. **Set the TMC2209 current** (design.md §3.3), with the motor *disconnected*
   and VM and VDD powered:
   - measure VREF between the pot wiper and GND;
   - on a 0.11 Ω-sense module, I_RMS ≈ 0.71 × VREF;
   - start at **0.4 A → VREF ≈ 0.56 V**.
5. Power off, plug in the motor (**never plug or unplug the motor while the
   driver is powered**), then fit the TMC2209.
   - If the rotor turns the wrong way, swap the two wires of one coil (for
     example the 1A/1B poles).
6. Sensors: wire J3. Check IO0/IO1 with a finger or a glass of water
   against the wall.
7. Close the lid. Keep the cables low, with drip loops.
