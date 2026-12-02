# Electronics: stripboard and housing (prototype v1)

Companion to [design.md](design.md) §5 (electronics concept) and §6
(control). The build steps with pictures are in
[assembly/](assembly/README.md), steps 15–18.

## 1. Overview

```
 PSU 19 V ─J1─ F1 PTC ─┬─ D1 1N5819 ─── VM ── U3 TMC2209 ── J2 motor
 (bare wires)          ├─ D4 1N5819 ─── U2 buck IN ─► +5V ─┬─ U1 ESP32-C3 5V pin
                       └─ D2 P6KE24A to GND                └─ J3 sensors (5 V)
                                   C1 100 µF at VM
 U1 3V3 ──► U3 VDD, EN pull-up     U1 IO7 STEP · IO21 EN · IO5 TX ─1k─┬─ PDN_UART
 TMC DIR strapped to GND                                  IO10 RX ────┘
 J3 L / H ─► 10k/20k divider (+2.2k pull-up for NPN) ─► U1 IO0 / IO1
```

- **Board**: a **5 × 7 cm stripboard**, 24 × 18 holes, with the copper
  strips along the 7 cm side (horizontal as installed).
  - The 4 corner holes take **M2 × 6 self-tapping screws** into printed
    studs.
  - Measure your board's corner-hole inset and diameter
    (`PERF_HOLE_INSET` / `PERF_HOLE_D` in `cad/params.py`; 2.5 mm / Ø2
    assumed).
- **Modules on sockets**: the ESP32-C3 SuperMini and the TMC2209 sit in
  **8-pin female headers**, so they can be swapped. The buck module is
  soldered on pin headers.
- **All cables on 5.08 mm screw terminals** (KF301 / "borne KRE"), wire
  entry at the board edge:
  - J3 sensors on the left;
  - J1 PSU and J2 motor on the right.

## 2. How the layout works (why so few wires)

The layout is hole-accurate data in `cad/stripboard.py`. Running
`python3 cad/stripboard.py` does three things:
1. **Checks it.** It rebuilds every connection from the strips, the cuts and
   the links, and checks that:
   - every net is one piece;
   - no two nets touch;
   - every unused module pin is isolated;
   - no lead sits under another part.
2. **Draws it.**
3. **Writes the build tables** to
   [electronics/stripboard_tables.md](electronics/stripboard_tables.md).

`cad/build.sh electronics` runs it too, and the housing's openings follow the
same data.

The tricks that keep the wiring down to **3 short links on the component side
and 3 insulated wires on the copper side**:

- **Both modules stand across the strips** (ESP32 USB-C down). The TMC2209's
  logic column faces the ESP32's GPIO column on the same strips, so STEP
  (IO7) and PDN_UART (IO10) are joined by the strip itself.
- **One strip is GND end to end** (row 2). It runs through ESP GND, IO6, TMC
  DIR and TMC GND. As a result:
  - **DIR is strapped to GND** (the pump turns one way only; to reverse it,
    swap the two wires of one coil);
  - **IO6 is reserved**: the firmware must never drive it.
- **The buck's GND row and +5 V row feed the sensor terminal directly.** J3's
  poles land on the buck's two pin rows.
- **Parts double as bridges between strips**, so no link is needed for:
  - R1 (UART TX), R2 (EN pull-up);
  - the sensor series resistors;
  - D1/D4 (one diode to the motor supply, one to the buck).
- **What still needs a wire**:
  - EN (1 hole);
  - two motor poles (a 5.08 mm terminal lands on every other strip, the
    TMC's motor pins on consecutive ones);
  - 3V3→TMC VDD, +5 V→ESP and GND top↔bottom, as insulated wires under the
    board.

## 3. Layout

Hole names: **column letter A–X from the left as seen from the component
side, row 1–18 from the bottom edge.** The copper-side drawing is mirrored,
so column A is on the right there.

![Component side](electronics/stripboard_components.png)

![Copper side](electronics/stripboard_copper.png)

The full list of cuts, links and part holes is in
**[electronics/stripboard_tables.md](electronics/stripboard_tables.md)**
(generated; print it and tick the rows off).

**Check before soldering** (all [TBC]):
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
  - **Q11**: check with a multimeter that the PDN pin (M6) is the
    PDN_UART line. This only matters for phase 2.
- **Buck module**: 8 × 7 holes, OUT −/+ on the left (bottom/top), IN −/+
  on the right (confirmed 2026-12-01).
  - **Check its maximum input voltage:** it must be ≥ 25 V for a 19 V
    supply. Read the regulator IC marking.
- **Screw terminals**: if a pin doesn't fit the 1 mm holes, open the hole
  with a 1.2 mm drill. The strip around it stays intact.

## 4. Soldering order

Work from the flattest part to the tallest, so the board always lies flat on
the bench.

1. **Cuts** (25, red X on the copper-side drawing).
   - Twist a 3–4 mm drill bit by hand in the named hole until the copper
     ring is gone.
   - Check each one with the multimeter's continuity beeper across the two
     neighbouring holes.
   - Several cuts sit under the buck module (J16, G12) and under the ESP32
     and TMC2209. Make them all now.
2. **Links on the component side** (3, bare tinned wire, flat on the board):
   - J8→J9 (EN);
   - T4→T3 (motor 1B);
   - S6→S1 (motor 2A).
3. **Low parts under the ESP32 footprint**:
   - R1 (I1–I6) and R2 (G3–G9), lying flat;
   - these are hidden once the module is in, so check their values first.
4. **Sensor network**, lying flat:
   - RBH, RBL, RSH, RSL;
   - then CL, CH;
   - then RPL, RPH **only for NPN sensors** (RPH stands up).
5. **Diodes**:
   - **D2** (TVS, band at R14);
   - **D1** (band at V9);
   - **D4** standing (band at W16).
   - Check every band against the drawing: a reversed D1/D4 means no power,
     a reversed D2 shorts the PSU through F1.
6. **F1** (PTC), **C1** (+ at T9, the long lead).
7. **Female headers**: 2 × 8 for the ESP32 (columns E and K, rows 1–8)
   and 2 × 8 for the TMC2209 (columns M and R, rows 2–9).
   - Plug the modules in while soldering, so the headers end up straight
     and at the right spacing.
   - Then pull the modules out again.
8. **Buck module** on pin headers (G10, G16, N10, N16).
9. **Screw terminals** J3, J1, J2, wire entries facing the board edge.
10. **Insulated wires on the copper side** (3, 0.25 mm² hook-up wire).
    Solder each end into the named hole, from the copper side, beside the
    existing joints:
    - H3→P3 (3V3 → TMC VDD);
    - F1→H16 (+5 V → ESP 5V);
    - C2→B10 (GND).

    Lay them flat and away from the corner studs.
11. **Continuity check against the tables** before any power is applied:
    - GND vs +5V, GND vs VM, +5V vs 3V3: no beep;
    - J1− to ESP GND (E2), J1− to TMC GND (R2): beep;
    - each J2 pole to its TMC pin: beep.

## 5. Connections

| Net | Where | Notes |
|-----|-------|-------|
| J1+ → F1 → D1 / D4 | X12 → T12/T14 → V14, W14 | F1 = PTC resettable fuse, 1.1 A hold, ≥ 30 V (MF-R110) |
| VM (≈ 18.7 V) | D1 K, C1 +, TMC VM | D1/D4 = reverse-polarity protection (Schottky, 0.3 V) |
| VIN_B | D4 K → buck IN+ | separate diode, so the buck needs no link |
| TVS | D2 from the F1/D1 node to GND | a reversed PSU drives D2 forward and trips F1 |
| GND | row 2 (ESP, TMC), row 10 (buck, J1−, J3), copper wire C2→B10 | |
| +5V | buck OUT+ → row 16 → J3 5V; copper wire to ESP 5V (F1) | **set the buck to 5.0 V before fitting anything** |
| 3V3 | ESP 3V3 → copper wire → TMC VDD; R2 | |
| STEP | IO7 → TMC STEP (row 3) | |
| DIR | TMC DIR → GND (row 2) | fixed direction. The firmware's `dir-gpios` points at unwired IO20 |
| EN | IO21 → link → TMC EN; **R2 10k to 3V3** | active-low. The pull-up keeps the motor off while the ESP32 boots |
| UART TX | IO5 → **R1 1k** → PDN_UART | phase 2. Wired now |
| UART RX | IO10 → PDN_UART (row 6) | phase 2 |
| MS1, MS2, CLK, UART pin | open (isolated by cuts) | internal pull-downs → 8 µsteps, 256 interpolated (design.md §5.1) |
| Motor | TMC 1B/1A/2A/2B → J2 | **J2 from the bottom: 2A, 1B, 1A, 2B**. Coil A (1A/1B) goes on the **middle two** poles, coil B on the **outer two**. Find the pairs with a multimeter (≈ low Ω within a coil) |
| Sensor L / H | J3 L / H → network → IO0 / IO1 | §6 |
| Button (opt.) | IO4 (D4) / GND (D2) | flying leads to a panel button: mute alarm, hold 5 s → Wi-Fi portal |

Unused on purpose:
- GPIO2, 8 and 9 are boot-strapping pins, and IO8 also drives the on-board
  LED;
- GPIO3 and GPIO20 are spare and unwired;
- **IO6 shares the GND strip and must never be driven.**
- There is no buzzer on this board: the alarm goes to Home Assistant.

## 6. Sensor input network

The same parts suit every sensor output type. Only the pull-up changes
(design.md Q2 is still open):

```
 J3 OUT ──┬── Rs 10k ──┬────► IO0 / IO1
          │            └── Rb 20k ── GND
          ├── C 100 nF ── GND (L) / +5V (H)
          └── Rpu 2.2k ── +5V      (NPN sensors only)
```

| Sensor output | Rpu | GPIO high level |
|---------------|-----|-----------------|
| **NPN / open collector** (wet = low) | **fit** | 5 V × 20k / 32.2k ≈ 3.1 V |
| **Push-pull "V" output, 5 V** | omit | 5 V × 20k / 30k ≈ 3.3 V |
| **PNP** (switches to 5 V) | omit | ≈ 3.3 V. Rb pulls the input low when the output is off |

- Rs + Rb also protect the ESP32: it is not 5 V tolerant.
- C forms a filter of about 0.2–3 ms with the source resistance, depending
  on the sensor type. It goes to GND
  on L and to +5 V on H, which is the same thing for AC; this is only so it
  fits the strips.
- Add a ~2 s software debounce against ripples on the water surface
  (design.md §5.3). The overlay's `GPIO_ACTIVE_LOW` assumes an NPN sensor.

## 7. Housing

- **Size and placement**: 91 × 35 × 59 mm (W × D × H). It bolts to the
  **back (+y) wall of the pump head** with 2× M3 × 8 from inside the box into
  heat-set inserts. Its top is flush with the pump lid, and its bottom is above
  the motor's bottom face.
- **Openings point down or sideways, never up**:
  - **cable holes in the side walls**, level with each terminal's wire
    entries:
    - J3 Ø6 in the left (−x) wall;
    - J1 Ø6.5 and J2 Ø6 in the right (+x) wall;
    - J2's hole is 3.5 mm higher than its terminal, to clear the lower
      lid-screw pillar;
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
| D1, D4 | 1N5819 Schottky 1 A 40 V | 2 | load < 0.5 A. A 1N5822's 1.3 mm leads don't fit 1 mm holes |
| D2 | P6KE24A TVS, through-hole | 1 | |
| C1 | 100 µF 35 V electrolytic, low-ESR, Ø6.3, 2.5 mm pitch | 1 | at TMC VM |
| R1 | 1 k | 1 | UART |
| R2 | 10 k | 1 | EN pull-up |
| RSL, RSH | 10 k | 2 | sensor series |
| RBL, RBH | 20 k (or 22 k) | 2 | sensor divider |
| RPL, RPH | 2.2 k | 2 | **NPN sensors only** |
| CL, CH | 100 nF ceramic, 5.08 mm | 2 | |
| J1 | screw terminal 2-pole 5.08 mm (KF301) | 1 | PSU |
| J2 | screw terminal 4-pole 5.08 mm (or 2 × 2-pole) | 1 | motor |
| J3 | screw terminal 4-pole 5.08 mm (or 2 × 2-pole) | 1 | sensors. The two sensors share the 5 V and GND screws (2 wires per screw, or a twin ferrule) |
| — | 5 × 7 cm stripboard 24 × 18, 2× 8-pin female header ×2, 4-pin male header ×2 (buck) | 1 | |
| — | tinned wire (links), 0.25 mm² insulated wire (copper side) | | |
| SW1 | panel push button + 2 wires | opt. | |
| — | M2 × 6 self-tapping | 4 | board → studs |
| — | M3 × 8 + M3 × 10, M3 heat-set inserts | 2 + 4, 4 | box → pump, lid → box |

## 9. Bring-up (do it in this order)

1. **Before the modules go in**, power J1 from the PSU and check the polarity
   and voltages:
   - D1/D4 block if the wires are swapped (no voltage on VM). D2 conducts
     and F1 warms up and trips, which is expected;
   - VM (T9) should be about 18.7 V.
2. **Set the buck to 5.0 V** with its trimpot, measured at G16 (OUT+).
   - Brand-new modules can come set to anything up to the input voltage,
     which would kill the ESP32.
   - Check 5 V at E1 (the ESP 5V pin) too: that proves the copper-side
     wire.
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
