# Electronics: board and housing (prototype v1)

Companion to [design.md](design.md) §5 (electronics concept) and §6
(control). The build steps with pictures are in
[assembly/](assembly/README.md), steps 15–18.

**Already soldered a board to the layout before 2026-12-28?** Its drawings,
tables and a checklist to save it are in
[electronics/old_board/](electronics/old_board/README.md). Hole names differ.

## 1. Overview

```
 PSU 19 V ─J1─ F1 PTC ─┬─ D1 1N5819 ─── VM ─┬─ U3 TMC2209 ── J2 motor
 (bare wires)          └─ D2 P6KE24A to GND └─ U2 buck IN ─► +5V ─┬─ JP1 ─ U1 ESP32-C3 5V pin
                                   C1 100 µF at VM                 └─ J3 sensors (5 V)
 U1 3V3 ──► U3 VDD, EN pull-up     U1 IO7 STEP · IO21 EN · IO5 TX ─1k─┬─ PDN_UART
 TMC DIR strapped to GND                                  IO10 RX ────┘
 J3 L / H ─► 10k/20k divider + 100 nF ─► U1 IO0 / IO1
```

**Schematic: [electronics/schematic.pdf](electronics/schematic.pdf)** (also
as PNG below). `cad/schematic.py` draws it from the board's netlist and
checks it against `cad/stripboard.py`, so the schematic and the board can't
drift apart.

![Schematic](electronics/schematic.png)

- **Board**: a **10 × 10 cm breadboard-style prototype board**
  ([photo](electronics/board.jpeg)), cut down to **82.8 × 55.9 mm**. Each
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
- **Cut and drill** (28 hole columns × 22 rows are kept): see page 2 of the
  soldering guide. Both outer bus pairs go. Four Ø2 mm holes take the
  **M2 × 6 self-tapping screws** into the printed studs.
- **Modules on sockets**: the ESP32-C3 SuperMini and the TMC2209 sit in
  **8-pin female headers**, so they can be swapped. The buck module is
  soldered on 4 header pins, **turned 180°**: IN on the right, + at the bottom.
- **Cables**: J1 (PSU, right edge) and J3 (sensors, left edge) are 5.08 mm
  screw terminals (KF301 / "borne KRE"), wire entry at the board edge, which
  they overhang by about 1 mm. J2 (motor, right edge) is a **4-pin 2.54 mm male
  header**: its pins land straight on the TMC2209's four motor strips.

## 2. How the layout works

**To solder the board, use
[electronics/soldering_guide.pdf](electronics/soldering_guide.pdf)** (A4,
15 pages; the same pages as pictures in `electronics/soldering/`). This section
explains the layout behind it.

Rules of the layout (2026-12-28, set by the user):
- **Nothing on the copper side but solder joints**: no wires, no bridges, no
  cut tracks. Every connection is the board's own copper or a straight jumper
  on the component side.
- **One lead per hole.**
- **No two jumpers cross**, and none runs over a hole that is used.
- What ends up under a part is soldered in an earlier step than that part.

**Hole names**: column A–AB from the left as seen from the component side
(only real holes count, the gaps get no letter), row 1–22 from the bottom
(USB) edge. Documents before 2026-12-28 numbered 18 rows: **new row = old
row + 2**. The board's size and mounting holes did not change.

```
 A B C D E | F G | H I J K L  .  M N  (6.6 mm)  O P  .  Q R S T U | V W | X Y Z AA AB
   strip     rails   strip      rails           rails     strip     rails    strip
```

| Rail | Net |
|------|-----|
| F, W | GND (left, right) |
| G, V | 3V3 (left, right) |
| M | +5 V |
| N, O, P | unused |

**Power flows one way, right to left.** The 19 V enters at J1, passes F1 and
D1, and stays on a few short strips in the right half: C1, the TMC2209 and the
buck's input are all there. The buck makes 5 V, which crosses to rail M and
feeds JP1 and J3. Nothing in the left half carries 19 V.

**JP1, the ESP32's 5 V jumper**: a 2-pin header at C2–C3, beside the USB port.
It is the only path from the board's +5 V to the SuperMini's 5V pin. Pull the
cap to debug over USB with the motor energized: the two 5 V sources never meet.
See §9.

`python3 cad/stripboard.py` holds the layout as data. It checks it (every net
one piece, no shorts, unused pins isolated, and the rules above) and then
redraws the guide, the pictures and the two tables below
(`cad/solder_guide.py`). The housing's openings follow the same data.

## 3. Layout

![Component side](electronics/board_components.png)

![Copper side, turned over left to right](electronics/board_copper.png)

### Jumpers

All on the component side, insulated solid wire.

<!-- jumpers:begin (generated by cad/stripboard.py) -->
| | From → to | Net | Hole to hole | What it does |
|---|---|---|---|---|
| W1 | X3 → W2 | GND | 3.6 mm | TMC GND (lower pin) |
| W2 | U3 → W3 | GND | 5.1 mm | TMC DIR to GND: fixed direction |
| W3 | V4 → X4 | 3V3 | 5.1 mm | 3V3 rail to TMC VDD |
| W4 | W9 → X9 | GND | 2.5 mm | TMC GND (motor return) |
| W5 | W11 → X11 | GND | 2.5 mm | GND for C1 |
| W6 | W19 → X19 | GND | 2.5 mm | PSU − to the GND rail (under the buck) |
| W7 | U20 → W20 | GND | 5.1 mm | buck OUT− to the GND rail (under the buck) |
| W8 | Z10 → Z14 | VM | 10.2 mm | 19 V: diode to TMC VM |
| W9 | Z15 → Z17 | J1+ | 5.1 mm | PSU + to the fuse |
| W10 | E4 → F4 | GND | 2.5 mm | ESP32 GND |
| W11 | E5 → G5 | 3V3 | 5.1 mm | ESP32 3V3 to the 3V3 rail |
| W12 | A9 → A11 | LVL_H | 5.1 mm | sensor H to IO1 |
| W13 | E17 → F17 | GND | 2.5 mm | sensor GND |
| W14 | E2 → M2 | +5V | 22.9 mm | 5V rail to JP1 |
| W15 | L5 → Q4 | STEP | 22.0 mm | ESP32 IO7 to TMC STEP |
| W16 | L8 → Q7 | PDN | 22.0 mm | ESP32 IO10 to TMC PDN_UART |
| W17 | L10 → Q10 | EN | 21.8 mm | ESP32 IO21 to TMC EN |
| W18 | G11 → V11 | 3V3 | 47.2 mm | 3V3 rail, left to right |
| W19 | M14 → Q14 | +5V | 16.8 mm | buck OUT+ to the 5V rail |
| W20 | E19 → M19 | +5V | 22.9 mm | 5V rail to the sensors |
| W21 | F20 → Q20 | GND | 37.1 mm | GND, right to left |
<!-- jumpers:end -->

### Components

<!-- components:begin (generated by cad/stripboard.py) -->
| Ref | Value | Type | Fitting | Holes | What it does |
|---|---|---|---|---|---|
| U1 | ESP32-C3 SuperMini | module | 2 × 8-pin female headers, USB-C down | D3…D10, J3…J10 | controller |
| U2 | buck module, set to 5.0 V | module, 21 × 16.7 mm | 4 male header pins, turned 180°: IN on the right, + at the bottom | IN+: Y14, IN-: Y19, OUT+: R14, OUT-: R20 | 19 V → 5 V |
| U3 | TMC2209 StepStick + heatsink | module | 2 × 8-pin female headers, EN/VM at the top | T3…T10, Y3…Y10 | stepper motor driver |
| J1 | 2-pole | screw terminal 5.08 mm (KF301) | wire entry to the right edge | +: AB17, -: AB19 | PSU 19 V in |
| J2 | 4-pin | male header 2.54 mm | upright; the motor cable's plug goes on it | 1B: AB5, 1A: AB6, 2A: AB7, 2B: AB8 | motor |
| J3 | 4-pole (or 2 × 2-pole) | screw terminal 5.08 mm (KF301) | wire entry to the left edge | L: A13, H: A15, GND: A17, 5V: A19 | level sensors |
| F1 | MF-R110 (1.1 A hold, ≥ 30 V) | PTC resettable fuse, radial, 5.08 mm | upright, leaning a little outwards | AB15, AB13 | overcurrent fuse |
| D1 | 1N5819 | Schottky diode 1 A 40 V, axial | standing on AA13, band end over to AA14 | A: AA13, K: AA14 | reverse-polarity protection |
| D2 | P6KE24A | TVS diode, axial | standing on W12, band end over to X13 | A: W12, K: X13 | surge clamp; trips F1 if the PSU is reversed |
| C1 | 100 µF 35 V | electrolytic, low-ESR, Ø6.3 mm, 2.5 mm pitch | upright, + (long lead) in AB10 | +: AB10, -: AB11 | motor supply buffer at the TMC2209 |
| R1 | 1 kΩ | ¼ W resistor | flat, under the ESP32 | I3, I8 | ESP32 TX → TMC PDN_UART |
| R2 | 10 kΩ | ¼ W resistor | flat, under the ESP32 | G6, H10 | holds TMC EN high (motor off) while the ESP32 boots |
| RSL | 10 kΩ | ¼ W resistor | flat | C13, C10 | sensor L series resistor (protects IO0) |
| RSH | 10 kΩ | ¼ W resistor | flat | D15, D11 | sensor H series resistor (protects IO1) |
| RBL | 20 kΩ (22 kΩ is fine) | ¼ W resistor | flat, under the ESP32 | E10, F6 | sensor L to GND: divider, IO0 ≤ 3.3 V |
| RBH | 20 kΩ (22 kΩ is fine) | ¼ W resistor | standing on E11, over to F11 | E11, F11 | sensor H to GND: divider, IO1 ≤ 3.3 V |
| CL | 100 nF (code 104) | ceramic capacitor, ≥ 16 V | upright, leads bent to 2.54 mm | E13, F13 | sensor L noise filter |
| CH | 100 nF (code 104) | ceramic capacitor, ≥ 16 V | upright, leads bent to 2.54 mm | E15, F15 | sensor H noise filter |
| JP1 | — | 2-pin male header 2.54 mm + jumper cap | upright, beside the USB port | +5V: C2, 5V pin: C3 | ESP32 5 V jumper: pull it when USB is plugged in |
| SW1 | optional | panel push button (normally open) on 2 wires | wires soldered into the holes | 1: C6, 2: C4 | short press: silence the alarm; hold 5 s: Wi-Fi setup portal |
<!-- components:end -->

"Flat" = lying on the board; "standing" = on end over the first hole, the
other lead bent back down over the top; "upright" = straight up on its leads.

**Check before soldering** (all [TBC]):
- **The board**: with the multimeter, a strip beeps along its 5 holes only, a
  rail beeps from end to end, and **the two rails of a pair do NOT beep
  together** (F/G and V/W carry GND and 3V3; M carries 5 V).
- **ESP32-C3 SuperMini**:
  - row spacing assumed 15.24 mm (6 holes: D to J);
  - USB-C face about 3 mm below the first pin row;
  - with the chip facing you and USB-C **down**, the **left** column must read
    5V, GND, 3V3, 4, 3, 2, 1, 0 from the bottom (confirmed 2026-12-01 with
    USB up: 5V row on the right).
- **TMC2209 ("V985" on the board)**:
  - row spacing 12.7 mm (5 holes: T to Y);
  - with EN and VM at the **top**, EN, MS1, MS2, PDN, UART, CLK, STEP, DIR
    run down the **left** column (EN top-left, confirmed 2026-12-01) and VM,
    GND, 2B, 2A, 1A, 1B, VDD, GND down the right;
  - **Q11**: check with a multimeter that the PDN pin (T7) is the
    PDN_UART line. This only matters for phase 2.
- **Buck module**: 21 × 16.7 mm. Top view, long side horizontal: IN on
  the left (IN+ top, IN− bottom), OUT on the right (OUT+ top, OUT−
  bottom), IN+ level with OUT+. Pin steps of 2.54 mm (from the user's
  description on 2026-12-18):
  - IN+ to OUT+: 7 steps (6 empty holes between), 17.78 mm;
  - IN+ to IN−: 5 steps (4 empty holes between), 12.7 mm;
  - OUT+ to OUT−: 6 steps, 15.24 mm.

  On this board it is **turned 180°**: IN+ Y14, IN− Y19, OUT+ R14, OUT− R20.
  Hold the module over the board and check that the four pins line up.
  - **Check its maximum input voltage:** it must be ≥ 25 V for a 19 V
    supply. Read the regulator IC marking.
- **Screw terminals**: if a pin doesn't fit the 1 mm holes, open the hole
  with a 1.2 mm drill without removing the copper ring.

## 4. Soldering order

Follow the [soldering guide](electronics/soldering_guide.pdf). Each step has one
page: what to put in, which pads to solder (by name, on both sides of the
board), wire lengths and a meter test per item.

| Step | What |
|---|---|
| — | cut and drill the board, cut the 21 jumpers, print the paper template |
| 1–3 | jumpers: right half, left half, then the long ones |
| 4 | flat resistors |
| 5 | sockets for the ESP32 and the TMC2209 |
| 6 | small upright parts, left half (RBH, CL, CH, JP1) |
| 7 | power parts, right half (D2, D1, C1, F1) |
| 8 | connectors J2, J1, J3 |
| 9 | buck module (W6 and W7 are under it) |
| — | no-beep check, then power up one thing at a time (§9) |

## 5. Connections

| Net | Where | Notes |
|-----|-------|-------|
| J1+ → F1 → D1 | AB17 → W9 → F1 (AB15–AB13) → D1 (AA13–AA14) | F1 = PTC resettable fuse, 1.1 A hold, ≥ 30 V (MF-R110) |
| VM (≈ 18.7 V) | strip X–AB row 14: D1 K, buck IN+; W8 to row 10: C1 +, TMC VM | D1 = reverse-polarity protection (Schottky, 0.3 V) for the motor and the buck |
| TVS | D2 from the F1/D1 node (X13) to the GND rail (W12) | a reversed PSU drives D2 forward and trips F1 |
| GND | rail W on the right, rail F on the left, joined by W7 and W21 | the buck's IN− and OUT− are one net inside the module too |
| +5V | buck OUT+ (R14) → W19 → rail M → W14 → **JP1** (C2–C3) → ESP 5V (D3); W20 → J3 5V | **set the buck to 5.0 V before fitting anything**. JP1 out = ESP32 off the board's 5 V |
| 3V3 | ESP 3V3 (D5) → W11 → rail G → W18 → rail V → W3 → TMC VDD (Y4); R2 | |
| STEP | IO7 (J5) → W15 → TMC STEP (T4) | |
| DIR | TMC DIR (T3) → W2 → GND | fixed direction. The firmware's `dir-gpios` points at unwired IO20 |
| EN | IO21 (J10) → W17 → TMC EN (T10); **R2 10k to 3V3** | active low. The pull-up keeps the motor off while the ESP32 boots |
| UART TX | IO5 (J3) → **R1 1k** (I3–I8) → PDN_UART | phase 2. Wired now |
| UART RX | IO10 (J8) → W16 → PDN_UART (T7) | phase 2 |
| MS1, MS2, CLK, UART pin | open, each on its own strip | internal pull-downs → 8 µsteps, 256 interpolated (design.md §5.1) |
| Motor | TMC 1B/1A/2A/2B → J2 | **J2 from the bottom: 1B, 1A, 2A, 2B**. One coil on the **lower two** pins, the other on the **upper two**. Find the pairs with a multimeter: ≈ 2.5 Ω within a coil, open between coils. With the 42HS40's cable: black + green on the lower two, red + blue on the upper two |
| Sensor L / H | J3 L / H → network → IO0 / IO1 | §6 |
| Button (opt.) | IO4 (C6) / GND (C4) | flying leads to a panel button: mute alarm, hold 5 s → Wi-Fi portal |

Unused on purpose:
- GPIO2, 8 and 9 are boot-strapping pins, and IO8 also drives the on-board
  LED;
- GPIO3, GPIO6 and GPIO20 are spare and unwired;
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
    the skirt's (a PH-6 plug passes). It goes up the right side gap, plugs
    onto J2 and never leaves the brick;
  - **PSU (right) and sensors (left)**: Ø6.5 holes in the **floor**, each
    with a **zip-tie post** beside it. The tie goes through the post's tunnel
    and round the cable, then the cable runs up the side gap to J1 / J3;
  - the side gaps stay free for the wires: the lid-screw pillars are at
    z = −35 (under the board) and 37.5 (above the terminals) on both sides
    (`BOX_LID_SCREW_Z`);
  - **USB-C through the floor**, under the ESP32 (14 × 14 mm, so the port
    fits on standard and on low-profile sockets);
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
| CL, CH | 100 nF ceramic | 2 | leads bent to 2.54 mm |
| J1 | screw terminal 2-pole 5.08 mm (KF301) | 1 | PSU |
| J2 | 4-pin male header 2.54 mm | 1 | motor; the cable needs a 4-pin 2.54 mm female plug |
| J3 | screw terminal 4-pole 5.08 mm (or 2 × 2-pole) | 1 | sensors. The two sensors share the 5 V and GND screws (2 wires per screw, or a twin ferrule) |
| — | 10 × 10 cm breadboard-style board (cut to 82.8 × 55.9), 2× 8-pin female header ×2, 4 single male header pins (buck) | 1 | |
| — | solid-core insulated wire, about 0.6 mm (AWG 22–24), ~60 cm | | the 21 jumpers |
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
   - VM (the bent-over lead of D1, or C1 +) should be about 18.7 V.
2. **Set the buck to 5.0 V** with its trimpot, measured at JP1's
   lower pin (C2), with the cap off.
   The buck is powered as soon as VM is, so do this first.
   - Brand-new modules can come set to anything up to the input voltage,
     which would kill the ESP32.
   - JP1's upper pin (C3, the ESP 5V pin) must read 0 V with the cap off and
     5 V with it on.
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
5. Power off, then plug in the motor (**never plug or unplug it while the
   driver is powered**).
   - If the rotor turns the wrong way, swap the two wires of one coil (for
     example the 1A/1B poles).
6. Sensors: wire J3. Check IO0/IO1 with a finger or a glass of water
   against the wall: about 3.3 V when dry, about 0 V when wet.
7. Close the lid. Keep the cables low, with drip loops.
