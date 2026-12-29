# Quiet Condensate Peristaltic Pump — Design Document

Status: **draft v0.24** (2026-12-28) — requirements, concept, CAD v1 (`cad/`), electronics ([electronics.md](electronics.md)) and assembly instructions ([assembly/](assembly/README.md)).
This file is the single source of truth for the project and will evolve until
the working prototype. Values marked **[TBC]** are assumptions waiting for a
measurement or confirmation; see [Open questions](#11-open-questions).

---

## 1. Problem

- A 12 000 BTU/h LG split AC (Curitiba, Brazil — humid subtropical climate)
  drains condensate to an outlet that is **~40 cm higher** than the AC's drain.
- The current lift pump (Masterflow 20, 20 L/h, up to 45 000 BTU) is too loud
  to sleep with.
- Goal: replace it with a pump that runs **continuously and as slowly as
  possible**, matching the AC's actual condensate production, so it is
  effectively silent.
- The pump is installed **inside the wall recess behind the AC indoor unit**,
  in the same place as the current pump.

## 2. Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| R1 | Lift | ≥ 0.4 m head (design for 1 m) |
| R2 | Nominal flow range (normal control) | 0.1 – 2 L/h |
| R3 | Emergency flow | ≥ 10 L/h (Masterflow does 20 L/h) |
| R4 | Noise | inaudible at night in the bedroom: no on/off cycling, no gurgling, no vibration transmitted into the wall |
| R5 | Maintenance | open with 4× M3 screws; clean algae, swap hose, oil bearings |
| R6 | Fail-safe | detect pump failure / overflow risk and **notify Home Assistant**. A future HA automation turns the LG AC off (via its Wi-Fi) |
| R7 | Power | laptop power supply, **19 V 2.1 A**, 90 × 37 × 26 mm brick (no plug: screw terminal or soldered jack) |
| R8 | Envelope | must fit the wall recess behind the AC **[TBC: measure recess]**, reference is the Masterflow 20 footprint (section 4.6) |
| R9 | Use parts already bought | 608-type skateboard bearings (10 pcs), TMC2209, ESP32-C3 SuperMini, 2× non-contact level sensors, silicone hose 4 × 7 mm. The stepper on hand was unipolar: a NEMA 17 was bought instead (§3.3) |
| R10 | Firmware | **Zephyr RTOS**, MQTT, Home Assistant MQTT discovery (same pattern as the user's existing projects) |
| R11 | Reservoir | **new, 3D printed** |

## 3. Sizing

### 3.1 Condensate production

**Corrected 2026-12-28.** The first estimate (1.0–1.5 L/h at full load on a humid
day) assumed that 20–30 % of the cooling goes into condensing water. In humid
air it is 40–80 %. Calculated, not measured:

| Room air | Water at full power |
|---|---|
| 24 °C, 50 % | 1.4–1.9 L/h |
| 24 °C, 60 % | 1.9–2.6 L/h |
| 25 °C, 70 % | 2.5–3.1 L/h |
| 30 °C, 80 % | 3.1–3.8 L/h |
| 30–35 °C, 100 % | 3.9–4.8 L/h |

- Hard limit, all the cooling into water: 3.52 kW / 2430 kJ/kg = **5.2 L/h**
  (6.1 L/h if the inverter boosts to 4.1 kW).
- Assumptions: 935 m altitude (90.6 kPa), 3.52–4.1 kW, 450–650 m³/h of air, 15 %
  of it bypassing the coil.

**The peak is short.** The AC dries the room, and then only makes the water that
people and leaks bring in. Simulated room (all assumed): 50 m³, 2 people, 23 °C
setpoint, 0.5 air changes per hour:

| Start | Peak | Above 2 L/h for | After 2 h | In 8 h |
|---|---|---|---|---|
| Normal, 27 °C 65 % | 2.4 L/h | 19 min | 0.2 L/h | 2.6 L |
| Humid, 30 °C 80 % | 3.2 L/h | 49 min | 0.4 L/h | 5.5 L |
| Extreme, 32 °C 100 % | 4.0 L/h | 85 min | 0.5 L/h | 8.9 L |
| Extreme, damp walls and furniture | 4.0 L/h | 3.7 h | 2.7 L/h | 14 L |
| Extreme, 4 people, 4.1 kW | 4.7 L/h | 2.1 h | 2.4 L/h | 12 L |
| Extreme, window open | 4.0 L/h | always | 3.5 L/h | 28 L |

| Case | Flow |
|------|------|
| Normal operation, room already cool | 0.1 – 0.7 L/h |
| Start on a humid day | 3 – 4 L/h, falling within 1–2 h |
| Limit covered with a failed H sensor (`q_in_max_mlh`) | 2 L/h, **too low for a humid start**, see §6.3 |
| Emergency | ≥ 10 L/h |

The control loop measures the real value (section 6). The firmware also logs the
real production to HA. **To measure on the real AC:**
[test_procedure.md](test_procedure.md), test 9.

### 3.2 Pump displacement

Silicone hose: ID 4 mm, OD 7 mm, wall 1.5 mm → bore area A = π·2² = 12.57 mm².

**Rotor:** three 608 bearings (Ø22 × 7 mm, bore 8 mm, **confirmed**) on a
**16 mm pitch radius** → roller outer radius 27 mm. Hose centre line ≈ 27 mm.

Why 16 mm: it is reduced from the 20 mm of v0.3 to cut the torque demand for
the small motor (section 3.3). It is the practical minimum:

- roller-to-roller chord = 16·√3 = 27.7 mm against Ø22 rollers, which leaves
  5.7 mm clearance;
- the M8 axle sits 9.5 mm from the Ø5 shaft.

```
V_rev ≈ A · 2π · r_hose = 12.57 · 2π · 28.3 ≈ 2.2 mL/rev (theoretical, r at mid-gap)
V_rev ≈ 1.8 mL/rev (assumed ~80 % efficiency, to be calibrated)
```

| Flow | Rotor speed | Step rate (200 steps/rev, 16 µsteps) |
|------|-------------|------------------------------|
| 0.3 L/h | 2.9 RPM | 157 Hz |
| 1 L/h | 9.8 RPM | 523 Hz |
| 2 L/h | 19.6 RPM | 1.05 kHz |
| 20 L/h | 196 RPM | 10.5 kHz |

All of these suit **direct drive with no gearbox**. A stepper in TMC2209
StealthChop at 3–20 RPM is essentially silent, and a gearbox would only add
noise. If the TMC2209 is left at its pin-default of **8 µsteps** (MS1/MS2
low), the step rates halve. The chip interpolates to 256 µsteps either way.

### 3.3 Pressure and torque

- 0.4 m of water = 3.9 kPa, which is negligible. The load is dominated by
  **squeezing the hose**, not by the lift.
- Estimated rotor torque for 4×7 silicone hose:
  - r = 31 mm: 0.1–0.25 N·m;
  - **r = 27 mm: ≈ 0.09–0.22 N·m**.

  **This is a rough estimate. Measure it on the track test print.** Torque
  scales roughly with r_hose and very strongly with the occlusion gap.
- **Motor (2026-12-20): NEMA 17, 42HS40-1204** (HLTNC, AliExpress; datasheet,
  drawing and wiring in [`motor/README.md`](../motor/README.md)).
  - **Why it changed:** the 39 mm-class motor on hand (38 × 38 × 33 mm, hub
    Ø16.8 × 11) turned out to be **unipolar**, which the TMC2209 cannot drive.
    That also ended its thin torque margin.
  - **Data:** bipolar, 4 wires, 1.8°, **1.2 A**, 2.5 Ω, 5 mH,
    **0.45 N·m holding torque**, 42.2 × 42.2 × 40 mm, 256 g. Ø5 × 24 mm
    shaft, Ø22 × 2 mm pilot boss, 4 × M3 on the 31 mm square (4.5 mm deep).
  - **Why this one:** torque ≈ 0.45 N·m × I / 1.2 A, against an estimated
    0.09–0.22 N·m. 0.8 A RMS gives ≈ 0.30 N·m, a 1.4× margin over the
    high estimate, at 3.2 W of copper loss. A 2 A motor would exceed what a
    StepStick TMC2209 can deliver continuously, and a longer one would put
    more heat into the wall for torque we cannot use. 19 V is fine: the
    TMC2209 limits the current itself (VM up to 29 V).
  - **Current:** start at **0.8 A RMS (VREF ≈ 1.13 V on a 0.11 Ω-sense
    module)**. Find the lowest current that never skips at 196 RPM with water
    in the hose and add ~20 %. Don't go above 1.0 A without checking the
    driver's heatsink and the motor case (≤ 50 °C after 1 h, in the skirt
    inside the wall).
  - **[TBC] on arrival:** the shaft's D-flat and its length (the rotor's
    D-bore covers 15 mm from the tip, `NEMA17_FLAT_L`; 0 = round shaft →
    round bore and 2 grubs), and the coil resistance as a check of the
    variant (≈ 2.5 Ω).
- **Mitigations if the hose still needs more torque**, in order:
  1. Tune the occlusion gap: start loose (2.8 mm) and tighten only until it
     stops slipping against 0.4 m head. The lift is tiny, so full occlusion is
     not needed.
  2. Raise the run current towards 1.0 A.
  3. Last resort: a 1:2–1:3 GT2 belt reduction. This costs some noise, but
     belts are quiet.
- **Torque test** on the first print (track + rotor only):
  - put a lever arm (e.g. 100 mm) on the rotor hub;
  - push it with a kitchen or luggage scale while a hose full of water sits in
    the track;
  - T = F · L, and peak, not average, is what matters;
  - also find the minimum motor current that never skips at 196 RPM.

### 3.4 Power budget

| Load | Typical |
|------|---------|
| Stepper (NEMA 17 2.5 Ω, run current 0.6–1.0 A RMS, StealthChop, low speed) | 2–5 W (3.2 W at 0.8 A) |
| ESP32-C3 with Wi-Fi | 0.2–0.5 W |
| 2× level sensors | < 0.1 W |
| **Total** | **< 6 W** (laptop PSU is massively oversized, which is good: cool and silent) |

## 4. Mechanical concept

### 4.1 Layout

```
        AC drain hose (gravity)
                │
                ▼
   ┌─────────────────────────┐      ┌──────────────────────────────┐
   │  RESERVOIR (printed,    │      │  PUMP HEAD                   │
   │  dark/opaque)           │      │   ┌───────────────┐          │
   │  [H sensor] ── high ────┤      │   │  rotor 3×608  │ ← lid,   │
   │                         │      │   │  in U-track   │   4× M3  │
   │  [L sensor] ── low ─────┤      │   └───────────────┘          │
   │                         │      │   NEMA 17 below, in the     │
   │   ┌─ pickup (sump)      │─────▶│   skirt; box at the back     │──▶ elevated drain (+40 cm)
   └───┴─────────────────────┘ hose └──────────────────────────────┘
                         one continuous 4×7 silicone hose ──────────────────────▶
```

- The **pickup is at the bottom of the reservoir**: the hose end, cut at 45°,
  stands in a small sump at the lowest point of a conical floor. **No
  strainer** (decided 2026-12-20): it would clog with algae. Instead the
  reservoir is **emptied and left to dry** whenever the AC has been off for a
  while in daytime (§6.3, dry-out), so algae do not get standing water.
- **Decided:** the 4×7 silicone hose is **one continuous piece** from the
  pickup, through the pump track, all the way to the elevated drain. It has no
  joints that can leak inside the wall, and replacing the hose is one job.
- Peristaltic pumps always keep at least one roller occluding the hose, so
  **nothing can siphon back** and no check valve is needed.
- The sensors are **non-contact capacitive** and read *through* the reservoir
  wall. Nothing gets wet, algae cannot foul them, and they mount with 2× M3 on
  the outside.
- **Two blocks joined by the hose and the sensor cable**: the reservoir, and
  the pump **brick** (pump head, motor skirt and electronics box, §4.8). Both
  **sit loose** in the recess, the way the Masterflow does today: nothing is
  screwed to the wall.

### 4.2 Pump head

- **Rotor** (as modelled in `cad/pump.py`):
  - two printed discs, Ø57, whose rims act as flanges that keep the hose
    centred;
  - **3 rollers of 2 stacked 608 bearings each (14 mm wide)**, because a single
    608 is 7 mm wide and a flattened 4×7 hose is ~9–10 mm wide. This uses
    **6 of the 10 bearings**;
  - rollers at a **16 mm pitch radius**, each riding on a **printed Ø8 sleeve
    over an M4 countersunk bolt**. The bolt goes through the upper disc into an
    M4 heat-set insert in the lower disc;
  - a sleeve flange at the bottom and a boss under the upper disc clamp only
    the bearings' inner races;
  - three rollers keep at least one roller occluding at all times.
- **Rotor-to-motor interface**: the hub is part of the **lower rotor disc**,
  with two variants generated from the same script. Changing the motor means
  reprinting only this one part (~20 g).
  - **`rotor_lower_nema17`** (in use): a Ø5.2 bore, **D-shaped over the
    shaft's flat** (15 mm from the tip, [TBC]) and round below it, so a
    shorter flat still slides in. The D takes the torque; **1 M3 × 12 grub
    screw** with a captive nut presses on the flat and sets the height. With
    a round shaft (`NEMA17_FLAT_L = 0`) the bore is round, with 2 grubs.
  - `rotor_lower_stock` (unused): a Ø17.1 bore over the old motor's
    Ø16.8 × 11 hub, 2 grubs.
  - The grub screw is reached through a Ø4 access hole in the -y wall: turn
    the shaft's flat towards it.
- **Track**: a U-shaped track printed into the base, with about 180° plus
  2× 30° of wrap.
  - Track inner radius = roller outer radius + occlusion gap.
  - **Occlusion gap: 2.6 mm nominal** (≈ 87 % of 2× wall thickness = 3.0 mm).
    Because of the motor's torque margin (section 3.3), print test inserts at
    2.4 / 2.6 / 2.8 mm and pick the loosest one that doesn't slip.
  - Make the gap **adjustable** with a replaceable track insert or shims, since
    under-occlusion means slip and over-occlusion wears the hose fast and needs
    more torque.
- **Hose retention**: clamps or "saddles" at the track entry and exit stop the
  hose from creeping along the track (a classic peristaltic failure).
- **Lid**: holds the hose in the track and carries one 608 as a top bearing for
  the rotor, so the motor shaft is not cantilevered. **Decided: 4× M3 screws
  into heat-set inserts.**
- **Motor mount**:
  - **31 mm square hole pattern**, 4 × M3 × 8 from inside the pump (3 mm into
    the motor's 4.5 mm threads: not longer);
  - a centring pocket of **Ø23 × 2.5 mm**, which is generous: it clears the
    usual Ø22 pilot boss without needing its exact size;
  - the motor body pocket is sized for 42.3 mm.

  The motor is bolted **rigidly** to the base. A rubber NEMA damper between
  them (the earlier plan) would let the rotor move against the track with
  every step and change the occlusion gap. Vibration is stopped one level
  out instead: the whole brick stands on **TPU feet** (§4.8). That matters
  because the unit lives *inside the wall*, and the wall cavity acts as a
  sounding board.

### 4.3 Reservoir (new, printed)

- **Dark / opaque PETG**, because light causes algae (the recess is dark
  anyway).
- The lid is removable for cleaning (M3 screws or a snap fit). It has the AC
  drain hose inlet and a vent hole.
- Sensor faces need **flat walls about 2 mm thick**.
  - Mount L and H on **different faces**, or **offset sideways**. Each sensor is
    24 mm tall, so they cannot be stacked closer than that on the same line.
- **The floor drains to the pickup**: a 2° cone rises from a Ø11 × 1.5 mm sump under the hose end, so the dry-out (§6.3) can empty the box. It costs no overflow height: the cone only fills the zone below L (77 → 60 mL), and H and the rim are unchanged (section 4.7).
- **Overflow margin is critical.** There is no hardware AC cut-off for now, only
  an HA notification plus a future HA automation, and an overflow would spill
  *inside the wall*. Keep as much volume as possible **above H**. The lid has
  a place for an optional, independent overflow float (§4.9, Q12).

### 4.4 Level sensor geometry (from `sensor_dimensions.png`)

| Dimension | Value |
|-----------|-------|
| Body width / width over ears | 13.2 / 21 mm |
| Height | 24.1 mm (22.2 mm to the ear line — **verify with a caliper**) |
| Thickness | 7 mm (5.5 mm body) |
| Mounting | 2× Ø3 holes |
| Sensing face | the flat face against the wall |
| Cable | exits at the bottom |

### 4.5 Volume between sensors

The volume between L and H (V_LH) is the "measuring cup" for the flow
estimate:

- **Too small** and the timing resolution is poor and the sensor hysteresis
  dominates.
- **Too big** and water stagnates longer, and the control reacts slowly.

**Target V_LH ≈ 50 mL.** At a ±20 % speed offset around 1 L/h, the net flow is
0.2 L/h, so each half cycle takes ≈ 15 min. Example reservoir: 70 × 50 mm
inside → 35 cm² → **14 mm** vertical spacing between L and H. Place L at least
**15 mm above the pickup** so the inlet stays submerged and the pump never
draws air. Air in the line causes the gurgling at the drain end.

### 4.6 Reference: current Masterflow 20 (from `pump_dimensions.png`)

The drawing is low resolution. The values below were read from it and **must
be confirmed with a caliper**.

| View | Value read |
|------|-----------|
| Top view: body length (barb to barb) | 162 mm |
| Top view: body width | 28 mm |
| Front view: body height | 29 mm |
| End view: overall width | 87 mm |
| End view: height | 42 mm |
| Side view: overall height | 48.5 mm |
| Hose barbs | Ø7 mm |

**Interpretation (confirmed by the user, 2026-11-25).** The drawing shows two
parts:

- the slim in-line **pump body**: 162 × 28 × 29 mm, with Ø7 mm barbs;
- the **square reservoir**: about **87 mm wide × 42 mm tall (48.5 mm including
  the inlet spigot)**. The user's installed reservoir looks like this one.

The drawing is **not to scale** (horizontal and vertical pixel scales differ),
so the depth is not given. Using the horizontal scale of the 87 mm dimension,
the depth comes out at **≈ 75–80 mm**, which matches "square" in plan.

**Decision:** use this square reservoir as the **envelope baseline for our
printed reservoir**, about 87 × 78 × 42–48 mm, until the real recess can be
measured. The user is not opening the wall for now (Q10 deferred).

What this means for the design:

- **Interior footprint** with 2 mm walls: about 83 × 74 mm = **61 cm²**.
  - V_LH = 50 mL → **8 mm** between L and H.
  - Alternatively, keep 14 mm spacing → V_LH ≈ 85 mL. Both are OK for the
    flow estimate.
- **Height budget is tight** (42 mm):
  - floor and pickup: 0–5 mm;
  - L trip point: ≥ 15 mm;
  - H trip point: ~23–29 mm;
  - only **~10–15 mm of headroom above H**, which is ≈ 60–90 mL. With the pump
    dead at 1.5 L/h inflow, that is **≈ 2.5–3.5 min to overflow**. So the
    failure alarm must be fast (shorten `T_fail` accordingly). If the recess
    allows, make the printed reservoir **taller** than the Masterflow one,
    since height is the cheapest overflow margin.
- **Sensor placement**: each sensor is 24 mm tall, so L and H go on
  **different faces**, with their trip lines offset vertically.
- **Pump head**: with the 38 mm motor and a Ø54 mm rotor (track outer
  Ø ≈ 70 mm), the pump head is roughly **70 × 70 × 65 mm**. That is still much
  bulkier than the slim Masterflow pump body (162 × 28 × 29 mm). Until the recess is measured, design the pump head as a **separate
  block joined only by the hose**. It can then go wherever there is room: in
  the recess next to the reservoir, or outside behind the AC cover.

If the space is tight, the options are:

1. Place the reservoir in the recess and the pump head somewhere else, joined
   only by hose.
2. Use a smaller rotor (r ≈ 20 mm) or a NEMA 14 with a belt reduction.
3. Use a pancake NEMA 17 (≈ 20–25 mm long), if the torque is enough.

### 4.7 Reservoir as modelled (v1, `cad/reservoir.py`)

- **Box**: 87 × 78 × 40 mm with 2 mm walls and a 2.4 mm floor. The lid is a
  flat 3 mm plate with no lip, so it prints flat with its collars up. It is
  located and held by 4× M3 into heat-set inserts in the inside corner
  columns.
- **Outside size**: the sensors add 7.1 mm on the -y and +x faces, so the
  overall size is about 94 × 85 × 53 mm including the lid collars.
- **Pickup**: the silicone hose comes **down through a grip collar in the
  lid** (Ø6.8 on a 7 mm hose). Its end is **cut at 45°** and stands in a
  **sump** (Ø11 × 1.5 mm) in the (+x, -y) corner, nearest the pump. The
  45° cut keeps it from sealing on the sump bottom.
  - **Floor**: a cone, **3.5 % (2°)** up from the sump, ~3 mm high at the far
    corner, printed as part of the body. Everything drains to the sump; the
    sump itself holds 0.14 mL.
  - **No strainer** (removed 2026-12-20): it would clog with algae.
  - There is **no fitting below the water line, so there is no leak path**.
- **AC inlet**: a Ø20 hole with an 8 mm collar in the lid. The AC drain hose
  just drops in (Q14).
- **Vent**: Ø3 in the lid.
- **Sensors**:
  - **L on the -y wall, H on the +x wall**, screwed on by **their own ears**
    (Q18, 2026-12-20). The sensor is 13.8 × 22.1 × 7.1 mm; its ears (1.4 mm,
    Ø3.5 holes at 21 mm) are flush with the **sensing face**, so screwing
    them to the wall also holds the sensing face flat on it. No clip.
  - 2× M3 × 6 per sensor into heat-set inserts pressed in **from outside**,
    in blind teardrop bosses inside the wall: 2 mm of plastic between each
    insert and the water, so the wall is not pierced. The bosses print
    without support and stay above the floor.
  - **No height adjustment**: the trip lines, **13 mm (L)** and **24 mm (H)**
    above the inside floor, are fixed by `SENSOR_SENSE_FROM_BOTTOM`. **Do
    the cup test before printing the reservoir** and set it (Q15).
- **Volumes**, computed from the model:

| Zone | Volume | Meaning |
|------|--------|---------|
| floor → L | **60 mL** (77 with the old flat floor) | wet while the AC runs. IDLE leaves ~25 mL of it at night (no gurgle); the **dry-out** pumps it out in daytime (§6.3) |
| L → H | **65 mL** | the measuring cup: a half cycle takes 13 min at 1.5 L/h, 20 min at 1 L/h, 39 min at 0.5 L/h (±20 % offset) |
| H → lid | **81 mL** | **overflow margin ≈ 3.2 min at 1.5 L/h with a dead pump** → `T_fail` must be short, and a taller box helps if the recess allows |

### 4.8 The brick: skirt, feet and cables (2026-12-20)

The pump head, motor and electronics box form **one block, 104 × 121 × 87 mm
plus 3 mm feet**, with a flat bottom. It **sits loose** in the recess, the way
the Masterflow does today.

- **Skirt** (`pump_skirt`, printed deck-down, no supports): an open-bottom
  shell under the base, as wide as the electronics box (103.8 × 86 mm) and
  down to z = −43 (motor bottom −40).
  - Its **deck** lies under the base plate. A 48 mm square opening lets the
    motor through; **4 × M3 × 10 go up through the deck into heat-set
    inserts in the base's corners**, driven from below through the open
    bottom with a long 2.5 mm hex key.
  - **Cooling:** the motor dissipates ~3 W. The open bottom plus 6 vent slots
    high on each ±x wall make a chimney.
  - **Leaks:** the pump floor's drain hole continues through the deck, so a
    burst hose drains to the floor beside the motor, away from the
    electronics.
- **Electronics box**: same width, from the pump lid down to the same floor
  (86.7 mm). The board stays at the top; **21.8 mm under it** are for
  cables.
  - It is fixed by **4 × M3 × 8**: 2 into the pump's back wall (as before) and
    2 into bosses on the skirt's back wall.
  - **Motor cable:** it never leaves the brick. It goes from the motor's PH-6
    connector (facing +y) through **aligned slots in the skirt's and the
    box's back walls** (16 × 7 mm, a PH-6 plug passes) and up the right side
    to J2.
  - **PSU and sensor cables** come up **through the floor** (Ø6.5 holes,
    right and left). Each is held by a zip tie to a post beside its hole and
    runs up the side gap to J1 / J3. USB-C also opens in the floor, under the
    ESP32.
  - Nothing opens upwards or sideways. The lid-screw pillars moved to the top
    and to the space under the board, so the side gaps stay free for the
    wires.
- **Feet**: **4 TPU feet** (Ø12 × 3 mm pad, press-fit peg), 2 under the
  skirt's front corners and 2 under the box's lid-side corners. They are the
  vibration break between the brick and the wall.
- **Mounting ears** on the base were removed. With the brick sitting loose,
  nothing is screwed into the recess.

### 4.9 Optional overflow float (2026-12-22, `cad/overflow.py`)

An independent third level input. The lid always has a raised pad with a
Ø10 hole and 2 M3 inserts. **Without the float, `overflow_blank` covers it**;
the float can be added later without reprinting the lid.

- **Float**: a styrofoam block, 25 × 25 × 8 mm, cut by hand (it cannot
  flood), held between two printed clips on a 4 mm square stem. No solvent
  glue: it melts styrofoam.
- **Guide**: the stem slides in a 5 mm square hole, 9 mm long. Square, so the
  magnet cannot turn away from the switch.
- **Sensor**: a 5 × 3 mm neodymium magnet in the stem's head and a **Hall
  switch** (A3144 type, open collector) in a pocket outside the cap, away from
  the water. At rest the magnet faces it and the output is low. High water
  lifts the magnet away and the output opens.
- **Fail-safe**: a cut wire, a lost magnet or a missing supply reads as
  high water. **Not detected**: a jammed float or a switch stuck on. Test it by
  hand now and then (push the foam up).
- **Why not a reed switch**: it closes at only 1–3 mT, so this magnet would hold
  it out to roughly 12–18 mm; the float has 6.5 mm of travel.
- **Computed, not measured** (dipole model, A3144 limits from memory
  **[TBC datasheet]**): 85 mT at rest against the 35 mT needed; releases after
  2.1–3.8 mm of rise. The float weighs 2 g and has 2.5× the lift it needs. It
  starts to lift 1.2 mm above H and trips **3.3–5.0 mm above H**, which
  leaves **52–61 mL, 2.1–2.5 min at 1.5 L/h**.
- **Magnet polarity matters**: an A3144 answers to one pole only. Find the side
  that switches it before the epoxy.
- **Height**: the cap is about 19 mm above the lid.
- **Wiring (not on the board yet)**: 5 V, GND, and the output to GPIO3 with a
  10 k pull-up to 3.3 V (never to 5 V).

## 5. Electronics

> **Build details:** the perfboard layout, connections, BOM, housing and bring-up are
> in **[electronics.md](electronics.md)**. The perfboard uses through-hole parts:
> a **P6KE24A** TVS instead of the SMBJ22A, a **PTC 1.1 A** resettable fuse,
> one **1N5819** Schottky for reverse polarity (it feeds VM, and the buck runs
> from VM), and an R2 10 k pull-up on EN. The board is a **10 × 10 cm
> breadboard-style board cut to 82.8 × 55.9 mm** (5-hole strips between vertical
> bus lines, two halves 6.6 mm apart), laid out hole by hole in `cad/stripboard.py`. It is soldered
> by following the **[soldering guide](electronics/soldering_guide.pdf)**. Screw terminals for the PSU
> and the sensors, a 4-pin header for the motor.

### 5.1 Block diagram

```
Laptop PSU (19 V 2.1 A, bare wires) ─► screw terminal ─► fuse 1 A ─► reverse-polarity
                                                                  protection (P-MOSFET or SS34)
                                                                  + TVS (SMBJ22A)
                     ┌────────────────────────────────────────────────┘
                     ├──► TMC2209 VM (+100 µF/35 V electrolytic at the module)
                     └──► buck 5 V (MP1584) ──► ESP32-C3 SuperMini 5V pin
                                                     └──► level sensors V+ (if 5 V-capable)
ESP32-C3 3V3 ──► TMC2209 VIO
```

- **PSU input**: the PSU has no plug. Use a screw terminal, or optionally solder
  a DC jack later. Because bare wires can be swapped by mistake, the input has
  **reverse-polarity protection, a fuse and a TVS**.
- **PSU (measured 2026-11-25): 19 V, 2.1 A (40 W), brick 90 × 37 × 26 mm.**
  - 19 V is well inside the TMC2209 VM range (4.75–29 V).
  - The load is < 6 W, so the brick runs at about 15 % load: cool and silent.
  - **Buck**: use an **MP1584** (28 V max input). Avoid the mini-360: its
    23 V max input leaves too little margin above 19 V.
  - **TVS**: **SMBJ22A** (22 V standoff, 24.4 V breakdown). It sits above
    19 V and below the TMC2209's 29 V absolute maximum for normal transients.
  - **Fuse**: 1 A, slow-blow.
  - **Brick placement**: it needs a spot in or near the recess. Its 90 × 37 ×
    26 mm and its mains cord are part of the envelope (Q10). Keep it apart
    from the reservoir, and **above** any possible water.
- **TMC2209 mode, in two phases** (see section 6.5 for why):
  - **Phase 1, standalone.** The upstream Zephyr driver is step/dir +
    enable + microstep GPIOs only.
    - Set the current with the module's VREF **micropot**. On a typical
      0.11 Ω-sense module, I_RMS ≈ 0.71 × VREF, measured between the pot wiper
      and GND. Set it to ≈ 70–90 % of the motor's rated current.
    - MS1/MS2 have internal pull-downs, so if left open → **8 µsteps** (256
      interpolated), which is fine. Strap MS2 high, MS1 high for 16.
    - StealthChop is the standalone default when SPREAD is low **[TBC on the
      module, Q11]**.
  - **Phase 2, UART.** Our own small register module adds software current
    control, StealthChop tuning and diagnostics: overtemperature, open load,
    and StallGuard (only works at higher speed). Wire PDN_UART to GPIO5/10 from
    the start so phase 2 needs no rework.
- The electronics are **inside a wall recess next to water**:
  - put the electronics box **above** the reservoir, never below it;
  - route cables with drip loops;
  - conformal coat the boards (optional).

### 5.2 ESP32-C3 SuperMini pin plan (2026-12-01, board changed 2026-12-18)

The pin plan avoids the strapping pins GPIO2, 8 and 9, the onboard LED on
GPIO8, and the USB pins GPIO18/19. It was derived from the first stripboard
layout (2026-12-01) and kept unchanged for the breadboard-style board
(electronics.md §2), so the firmware is unaffected.

| GPIO | Function |
|------|----------|
| 0 | Level sensor LOW (input, divider + RC) |
| 1 | Level sensor HIGH (input, divider + RC) |
| 4 | Push button, optional (mute alarm, hold 5 s → Wi-Fi portal) |
| 5 | TMC2209 UART TX → 1 kΩ → PDN_UART (used from phase 2) |
| 6 | Spare, unwired |
| 7 | TMC2209 STEP |
| 10 | TMC2209 UART RX ← PDN_UART (used from phase 2) |
| 20 | Unwired. Only satisfies the step/dir driver's mandatory `dir-gpios` |
| 21 | TMC2209 EN (active low, 10 k pull-up) |
| 3 | Optional overflow float (§4.9, Q12), internal pull-up, open = high water. Ignored unless `float_fitted` is on; not on the board yet |

- **TMC DIR is strapped to GND**: the pump only turns one way. Reverse it
  by swapping one coil's wires, or in phase 2 with `GCONF.shaft` over UART.
- No DIAG: the 16-pin StepStick header doesn't carry it.
- No buzzer on this board: the alarm goes to Home Assistant.

### 5.3 Sensor interface

**Decided (bench test on the bare C3, 2026-12-18):** the sensor's output
**drives high when dry and low when wet**, and it works from a 5 V supply.
It is push-pull or PNP-NC, not NPN open collector: with no pull-up, the 20 k
to GND would have held an open collector low, and the pin went high when dry.

- Power the sensors at 5 V and bring the output to 3.3 V logic with a
  10 k series + 20 k to GND divider. **No pull-up.**
- 100 nF to GND at the input for RC filtering, plus a software debounce of
  about 2 s, because ripples on the water surface cause chatter.
- The firmware's `GPIO_ACTIVE_LOW` (low = wet) matches.

## 6. Control strategy

### 6.1 Signals and states

L and H each read *wet* or *dry*.

| L | H | Meaning |
|---|---|---------|
| dry | dry | below low level |
| wet | dry | normal band |
| wet | wet | high level |
| dry | wet | **impossible: sensor fault** → alarm, run at a safe fixed speed |

`q̂_in` is the estimated inflow, a running average saved to flash (Zephyr
settings/NVS). `q_p` is the commanded pump flow, which is RPM × `V_rev`,
calibrated.

### 6.2 Normal loop: "slow saw-tooth" between L and H

The pump **never stops while there is water**. It only switches between two
speeds a little below and a little above the estimated inflow. The level drifts
slowly up and down between the two sensors, and **every crossing produces a new
measurement of the inflow**.

```
FILL   : q_p = k_lo · q̂_in   (k_lo ≈ 0.8)   level rises  L→H in t_up
         ⇒ q_in = V_LH / t_up + q_p
DRAIN  : q_p = k_hi · q̂_in   (k_hi ≈ 1.25)  level falls  H→L in t_down
         ⇒ q_in = q_p − V_LH / t_down
```

- Update `q̂_in` with an exponential moving average after every crossing.
- Change speed with a gentle ramp over 10–30 s, so the motor sound never
  changes abruptly.
- `k_lo` and `k_hi` trade off how often the level cycles against how far the
  speed swings. ±20 % is a starting point, and both are exposed to HA as
  `number` entities for tuning.

### 6.3 Exceptions

| Situation | Detection | Action |
|-----------|-----------|--------|
| Inflow rose (pump too slow) | in DRAIN, **H wet again** after it had dried (so q_in > k_hi·q̂) | q̂ := k_hi·q̂ at once, stay in DRAIN |
| Inflow rose a lot | in DRAIN, H **continuously** wet for `t_drain_s` (60 s). While H is wet, DRAIN already runs at `k_hwet`·q̂ (2×), at least `q_safe_mlh` (3 L/h), with the fast ramp | straight to EMERGENCY. `max_boosts` > 0 first tries q̂ ×1.5 (`boost_factor`) that many times |
| **Emergency** | H continuously wet for `t_drain_s`, or DRAIN for 15 min without L drying | **full speed** (`q_emerg_mlh`, 12 L/h, fast ramp) until L dry, then FILL. The fall measurement is blended into q̂ like any other, and the fast ramp is held 30 s so the speed drops at once; HA event `emergency` |
| **Pump failure** (hose burst or slipped, motor stall, clog) | still H wet `t_fail_s` (45 s) **at full speed** | **ALARM → HA `problem` binary sensor ON** (+ local buzzer). Cleared when H dries. Future: HA automation turns the LG AC off |
| Inflow dropped | in FILL, **L dries again** after it had been wet (so q_in < k_lo·q̂) | q̂ := k_lo·q̂ |
| AC switched off | in FILL with L dry: **35 mL pumped** (`v_below_l_ml`, of the 60 mL below L) or `t_idle_s` (10 min), whichever first | **stop the motor** (IDLE, avoids drawing air and gurgling); q̂ ×0.7 (`idle_factor`); restart at k_lo·q̂ when L is wet again |
| **AC off for a while: dry-out** (2026-12-20) | IDLE for `t_dry_delay_s` (1 h) **outside the night window** | **DRY**: pump `v_dry_ml` (60 mL, more than is left, so the end is air) at `q_dry_mlh` (1.5 L/h), ~2.5 min, then IDLE. The reservoir is left **empty to dry**, so algae get no standing water. Once per dry spell (until L is wet again). The air gurgles at the end, so DRY waits for the night window to end and gives up if it starts. If L gets wet during DRY, the AC is back → FILL. q̂ untouched. `v_dry_ml` = 0 turns it off |
| Sensor fault | L dry + H wet for `t_sensor_fault_s` (30 s) | alarm. **Latched** until L is seen wet again (a stuck-dry L would otherwise clear it every time H dries). Meanwhile only H is trusted: `q_safe_mlh` (3 L/h) while H is wet, else q̂ |
| Driver fault | TMC2209 UART reports overtemperature, short or open load | alarm |
| Lost Wi-Fi / MQTT | — | the control loop is **fully local** and never depends on the network; it reconnects in the background |

**Stuck sensors (2026-12-22).** The user's requirement: either sensor may stick
in either state and it must stay safe. Implemented as a **guard** that bounds
the highest possible level without using H (firmware/README.md "A stuck
sensor"). FILL now ends 15 mL (worst case) above L, so the level stays in a narrow
band and H is seldom reached; q̂ is measured on whole L cycles. Simulated with 9
loads × 8 onsets per fault, including a jump to 2 L/h together with the fault:

| Stuck | Highest level (lid = 206 mL) | Noticed within |
|-------|------|------|
| H dry | 165 mL | next H check: 24 h, and only with q̂ above ~1.5 L/h; may be never |
| H wet | 167 mL | 2 min |
| L dry | 152 mL | 21 min |
| L wet | 135 mL | 18 min |
| both dry, float fitted | 158 mL | 27 min |

- Both dry **without** the float still overflows. The AC hint only warns.
- A dead pump still overflows: at 1.5 L/h the alarm comes ~80 s before.
- The bound holds up to 2 L/h (`q_in_max_mlh`) and a pump that moves at least 80 %
  of what `v_rev` says: **calibrate**.
- Steady 1 L/h: ~300 short cycles a day instead of ~40, at 0.75–1.5 × q̂.

**Gulps, flicker and other bad moments (2026-12-28).** Condensate may come in
gulps (a sag in the drain hose), and the guard assumes a steady inflow. A gulp
runs in with a 5 s time constant. 8 random days per case, the sensor breaking on
the way; no overflow:

| | Evenly spaced gulps, up to 40 mL, up to 2 L/h | Random (Poisson) gulps, up to 1.5 L/h on average |
|---|---|---|
| Healthy | holds | up to **10 mL** each (20 mL up to 1 L/h) |
| H stuck, dry or wet | holds | up to **5 mL** (10 mL up to 1 L/h, 202 of 206 mL: no margin) |
| L stuck, dry or wet | holds | up to **10 mL** |
| H flickers | holds | up to **10 mL** |
| L flickers | holds | up to **5 mL** |

- **Beyond these sizes water spills**: the box has only 146 mL above L, 81 mL above H.
  Only a bigger box (Q10) or an AC drain hose without sags fixes that.
- Whatever happened, the pump recovers once the inflow is calm (tested after
  every case). The first run found cases where it **stopped for good**: a gulp made
  a good sensor look stuck, and the pump then trusted the broken one. So:
  - L is called stuck wet only after a full box was pumped at full speed;
  - H is not called stuck wet while L chatters;
  - DRAIN speeds up after 2 min, by its own flow every 5 min;
  - H wet: at least 3 L/h at once, EMERGENCY after 60 s;
  - the H check waits for more water and needs 4 failures (gulps gave false
    alarms with 2).
- **A fault in each state** (boot, idle, fill, drain, emergency, dry, H check), by
  day and at night with a 0.8 L/h cap, then 0.2, 1 or 2 L/h, with a pump at 80, 85
  or 100 % of `v_rev`: at most 170 mL.
- **Two broken at once** (outside the requirement), at 1.5 L/h, no float:

| L | H | |
|---|---|---|
| wet | wet | holds, 145 mL |
| flickers | flickers | holds, 145 mL |
| dry | wet | overflows after 10 min or more, with an alarm |
| wet | dry | overflows after 13 min or more, with an alarm |
| dry | dry | overflows after 3 min or more, **no alarm** |

  With the float, all of them hold.
- **Still not simulated**: a sensor that drifts or reacts late, and a pump that
  weakens slowly. None of this has run on hardware.

**Overload: more water than expected (2026-12-28).** `control.c` as it is, with the
default settings. Inflow jumps from 0.5 L/h, 8 onsets, 12 h each:

| Inflow | Both sensors good, pump at 70–100 % of `v_rev` |
|---|---|
| up to ~2 L/h | normal |
| 2–4 L/h | holds (≤ 162 mL), louder, bursts at 12 L/h |
| 4–6 L/h | holds (≤ 197 mL), but may raise a false `problem` or sensor fault |
| 8 L/h | overflows from ~80 s at 85 %; holds only at 100 % |
| 9 L/h and up | overflows |

The AC cannot make more than ~5–6 L/h (§3.1). The room days of §3.1, with good
sensors, never overflowed: at most 173 mL, pump at 70, 85 or 100 %.

What still overflows:

- **The motor stalls at full speed.** If it only works up to 8 L/h, it can
  overflow from 2 L/h, because EMERGENCY asks for 12. Untested on the bench:
  [test_procedure.md](test_procedure.md), test 3.
- **H failed and more than 2 L/h.** At 2.5 L/h after ~6 min, at 4 L/h after
  ~2.5 min (pump at 85 %). On the simulated humid day it overflows 3–4 min after
  the start, and H stuck dry may give no alarm. L failed holds up to 5 L/h
  (203 of 206 mL, no margin).
- **Dead pump.** At 3 L/h it can overflow after 95 s, and the alarm can take
  200 s. The remedies are the float and HA turning the AC off.

**Raising `q_in_max_mlh`** (a setting, no new firmware; **not changed yet**, waiting
for the measurements). Room days with H failed, dry or wet:

| `q_in_max_mlh` | Pump at ≥ 85 % | Pump at 70 % |
|---|---|---|
| 2000 (now) | the normal day can overflow with H stuck wet, all others do | overflows |
| 3500 | normal and humid hold, the extreme days can overflow | normal and humid hold, the extreme days overflow |
| **4500** | **all hold** (≤ 177 mL) | only "4 people, 4.1 kW" overflows |

Cost of 4500, in minutes per day at each flow:

| Inflow | Setting | below 1 L/h | 1–2 | 2–3 | above 3 |
|---|---|---|---|---|---|
| 0.5 L/h | 2000 | 1378 | 61 | 0 | 0 |
| | 4500 | 1244 | 98 | 96 | 0 |
| 1 L/h | 2000 | 780 | 659 | 0 | 0 |
| | 4500 | 855 | 322 | 176 | 85 |

Not simulated: gulps on top of these inflows, and the ztests with 4500. The overload
and room simulations were one-off programs around `control.c` and the test's
reservoir model; they are not in the repo.

**The pump never stops in an emergency**: it runs at full speed and alarms. What
must stop is the AC, through the HA automation in firmware/README.md. It is written,
not installed or tested (test 8).

**Why the timeouts are short (firmware v1, 2026-11-27).** The reservoir has
only **81 mL above H** (§4.7): with a dead pump that is ~194 s at 1.5 L/h and
~146 s at 2 L/h. The original 5–10 min timeouts would raise the alarm only
after the overflow. Since 2026-12-28 a dead pump at 1.5 L/h gives: H wet →
emergency at 60 s → **problem at ~105 s**, ~80 s before the overflow. At 2 L/h
the margin is smaller. The alarm
only notifies, so a **taller reservoir (Q10)** remains the real fix.

These rules were tuned against a closed-loop simulation
(`firmware/tests/control`, a ztest on native_sim: reservoir volumes from the CAD, sensor hysteresis, 2 s
debounce, the speed ramp, and a pump that moves 15 % less than V_rev says).
It runs steady inflow, steps with the AC off, a 0.4–1.6 L/h inverter
sinusoid (0 emergencies in 48 h), a dead pump, a stuck sensor and a night cap
below the inflow. Night mode caps FILL and H-dry DRAIN only, never below
1.1·q̂ in DRAIN, and never while H is wet.

### 6.4 Extras

- **Night mode**: cap the normal speed (not the emergency speed) during sleep
  hours. The schedule is set from HA.
- **Hose wear counter**: count rotor revolutions × 3 rollers and warn when it is
  time to replace the hose. The interval is learned from the first hose.
- **Calibration routine**: an HA button runs N revolutions into a measuring cup,
  then you enter the mL to correct `V_rev`.
- **Periodic exercise**: if the pump has been stopped for more than 24 h, turn
  it a quarter turn now and then so the hose doesn't take a permanent set under
  a roller.

### 6.5 Firmware: Zephyr + MQTT + Home Assistant discovery

#### Toolchain and workspace

The firmware reuses the user's Zephyr environment: the course container repo
at `~/00_tmp/zephyr/introduction-to-zephyr`, which was surveyed on 2026-11-25.

**Decision (2026-11-27):** the container is upgraded to the **Zephyr v4.5.0
release** (`41d10b59`, 2026-10-28; SDK 1.0.1 unchanged), before any firmware
is written. The previous pin was 4.5.0-dev @ `fbfc5f19`. The image is built on
the lab workstation (pcut) as `zephyr-moritz:4.5.0`, because the home machine's
disk is full.

- **Dev container**: `.devcontainer` builds `Dockerfile.moritz`. The v4.5.0
  tree was checked on 2026-11-27 and has:
  - the in-tree board **`esp32c3_supermini`** (`boards/others/`);
  - the **`adi,tmc2209`** driver (`drivers/stepper/adi_tmc/tmc22xx`), still
    **GPIO-only, no UART** → the two-phase plan below stands. It uses the
    split stepper API (`stepper.h` + `stepper_ctrl.h`);
  - the **MQTT** client library (`subsys/net/lib/mqtt`);
  - the **`riscv64-zephyr-elf`** toolchain comes from SDK 1.0.1, as before.
- **Effect on `hello_eink`** (it shares the image): 4 of its 6 Zephyr patches
  still apply. The other 2 are obsolete and were removed:
  `ipv6_nbr_ns_pending_leak` is fixed upstream (v4.5.0 has the same
  `net_pkt_unref`), and `tls_session_export` had already been replaced by the
  upstream `CONFIG_NET_SOCKETS_TLS_SESSION_CACHE_PERSISTENT`.
- **Workspace convention** (from the repo's `workspace/AGENTS.md`):
  - product apps live in `/workspace/projects/<name>`, each its own git repo;
  - shared manifest `/workspace/west.yml`;
  - the helper `/workspace/scripts/zephyr-project.sh set|build|flash|openocd`;
  - a per-project `.board` file and optional `debug.conf`;
  - app-owned `boards/`, `modules/` and `patches/`.
- On `main`, `zephyr-project.sh` **hardcodes the Xtensa ESP32-S3 gdb/gcc
  symlinks**. The `esp32c6-support` branch of `zephyr_container` (checked out
  on pcut) already generalises it for RISC-V (ESP32-C6). Merge that branch
  into `main` and reuse it for the C3.
- **Where the firmware lives (decided 2026-11-27, Q13):** in **this repo**,
  under `firmware/`. The repo is the inner project at
  `zephyr_container/workspace/projects/peristaltic_pump`, gitignored by the
  outer repo the same way as `hello_eink`.
  - On the home machine the repo was moved there, and
    `~/00_tmp/peristaltic_pump` is a symlink to it. The container only mounts
    `workspace/`, so a symlink in the other direction would not work.
  - On pcut it is a clone in `~/00_tmp/zephyr_container/workspace/projects/`.

#### Firmware v1 (milestone 1, 2026-11-27)

`firmware/` (see its README) builds without warnings for **`esp32c3_supermini`**
(215 KB, 5 % of flash) and **`native_sim`**. It contains:

- the control loop of §6, in plain C (`control.c`), with the timeouts in §6.3;
- the TMC2209 on Zephyr's CPU step/dir controller, timed by timer group 0
  (1 µs resolution);
- the two sensors with the 2 s debounce;
- tunables, q̂ and counters in settings/NVS;
- a `pump` / `sim` shell;
- a simulated reservoir on native_sim.

On native_sim, a dead pump at 1.5 L/h went H wet → boost (+60 s) →
EMERGENCY (+120 s) → PROBLEM (+165 s), as in the host test.

- **v4.5.0 detail**: the ESP32 counter device is the `counter` *child* of
  `timer0` (`espressif,esp32-counter`), and the prescaler sits on the parent.
- **Logging**: console log backends only (UART / host stdout), with the
  shell's log backend off. Otherwise every line prints twice or the boot log
  is lost.
- **Next**: M2 (Wi-Fi, MQTT + HA discovery, night mode) is done, see below.
  M3 (TMC2209 UART) has started: registers can be read (`tmc` shell command,
  electronics.md §9); current, StallGuard and HA reporting are still to do.
- **To check on the bench**:
  - sensor polarity: **done** (2026-12-18, high = dry, low = wet; the
    overlay's `GPIO_ACTIVE_LOW` is right);
  - rotor direction;
  - V_rev calibration (`Calibrate`, then `CalibrateMl`, into a cup).

#### Reuse from `hello_eink`

`hello_eink` (`workspace/projects/hello_eink`, repo
`glmoritz/zephyr_eink_waveshare`) is the reference app:

- **`modules/wifi_prov`**: Wi-Fi provisioning by captive portal, with
  credentials in NVS. API: `wifi_prov_init(cb)` / `start()` / `get_state()`.
  Reuse it as-is.
- `net_watchdog` (escalating self-heal for connectivity) and `sys_watchdog`.
  Use the same pattern for MQTT connectivity.
- Settings on NVS, the telnet shell backend (debugging without a USB cable),
  and NTP sync (needed for night mode).
- **Dual target `native_sim`**: the same `src/` builds for Linux. For the
  pump this is ideal: a simulated tank (inflow profile + pump + two
  thresholds) can exercise the whole control state machine on the host before
  any hardware exists.
- **Long-uptime network fixes**: the pump runs 24/7 on MQTT, so it carries
  `hello_eink`'s still-needed Zephyr patches. On v4.5.0 these are the
  sockets recvq close-race leak, the Ethernet mcast NULL guard, and the telnet
  stale-client fix; the mbedTLS session-tickets one is only needed for TLS.
  The IPv6 NS leak is fixed upstream in v4.5.0. Copy the patches into
  `firmware/patches/`. Note that `zephyr-project.sh` applies them to the shared
  `/opt/toolchains/zephyr` for the container's lifetime.
- **No MQTT / HA-discovery code exists there.** `hello_eink` talks HTTP to
  LLSS. The MQTT + HA discovery layer is new work, unless the user points to
  another project (Q13).

#### Firmware structure (M2.1, 2026-11-30)

Restructured to the workspace rules
(`zephyr_container/workspace/docs/firmware-guidelines.md`):

- **`main()` only initialises.** The control law runs in its own thread
  (`ctl_task.c`, priority 2), released by a 100 ms `k_timer`. Each cycle
  reads inputs, computes, actuates and publishes, in that order, on the cycle
  clock. Late starts are counted.
- **No floating point at all.**
  - Flows are in mL/h, volumes in µL, times in ms.
  - q̂ and the gains are libfixmath `fix16_t`. libfixmath is vendored as a
    shared Zephyr module in `workspace/modules`.
  - JSON and the shell format from integers, and float printf is off.
  - The C3 build fails if our code or libfixmath references a soft-float
    routine.
  - The controller compiles with `-mgeneral-regs-only` in its test.
- **Every constant is in Kconfig** (`Kconfig.pump`, and `wifi_prov`'s own
  Kconfig), including the defaults of the runtime tunables.
- **Test**: the gcc host test became a ztest suite on native_sim, with an
  integer plant model.
  - Results match the float version: q̂ 1188 mL/h at 1 L/h, 0 emergencies on
    the wavy inflow.
  - Dead pump at 1.5 L/h: problem at +182 s, overflow at +202 s. The margin
    depends on where in the saw-tooth the pump dies; it was 63 s in the M1
    run. The thin 81 mL headroom is the known limit (Q12).

#### Stepper

The upstream `adi,tmc2209` driver is **GPIO-only**: enable, step, dir, and
m0/m1 microstep pins. It has **no UART register access**. Hence the two-phase
plan in section 5.1:

- **Phase 1**: VREF pot + strapped microsteps.
- **Phase 2**: a small app-owned module that sends TMC2209 UART datagrams
  (single-wire, 8-byte write / 4+8-byte read, CRC8) for IRUN/IHOLD, CHOPCONF,
  PWMCONF, DRV_STATUS, SG_RESULT.

**Step timing**: use the step_dir **counter-based timing source** (ESP32-C3
timer group) rather than work-queue timing. Speeds are < 10 kHz, but jitter at
2–20 RPM is audible.

#### MQTT + Home Assistant discovery (M2, 2026-11-28)

Built and tested; details and the command list in `firmware/README.md`.

**Isolation from the control loop.** The control loop (`main`, priority 0)
never waits on the network:

- it publishes a status snapshot under a spinlock (a struct copy);
- it posts edges (level sensors, state, alarms) to a queue without waiting;
  when MQTT is down the queue fills and further edges are dropped and counted.
  On reconnect everything is republished from a fresh snapshot;
- flash writes (q̂, counters) and reboots go to a low-priority work queue.
  In M1 the control loop wrote to flash itself;
- requests from the shell/MQTT are flags it reads on its next tick;
- a 3 s task watchdog (hardware fallback on the C3) resets the chip if the
  loop ever stalls.

The network thread (priority 10) owns Wi-Fi, NTP and the MQTT session.

**Topics: Tasmota layout.** `<t>` defaults to `condpump_<last 3 MAC bytes>`.

| Topic | Content |
|-------|---------|
| `tele/<t>/LWT` | `Online` / `Offline`, retained, last will |
| `tele/<t>/SENSOR` | pump JSON. Sent on change, at most 1/s (any flow change ≥ 10 mL/h or 2 %), plus every `tele_period_s` (60 s) |
| `tele/<t>/STATE` | diagnostics: uptime, RSSI, IP, version, time |
| `stat/<t>/LOW`, `HIGH`, `PROBLEM`, `SFAULT`, `HOSE`, `MANUAL`, `NIGHT` | `ON`/`OFF`, retained, one message per edge, in order |
| `stat/<t>/STATE` | controller state name, retained, per edge |
| `stat/<t>/PARAMS` | all tunables, retained, on change |
| `cmnd/<t>/<Command>` → `stat/<t>/RESULT` | Tasmota-style commands, JSON result |

Commands are case-insensitive, and an empty payload queries the value. The same
table serves the shell (`cmnd <Command> [payload]`). It covers:

- every tunable by name;
- network settings: `MqttHost`, `MqttPort`, `MqttUser`, `MqttPassword`,
  `Topic`, `Discovery`, `DiscoveryPrefix`, `NtpServer`. The session reconnects
  by itself after a change;
- Wi-Fi: `SSId` / `Password` (applied at the restart), and `WifiConfig 2`
  (reboot into the portal);
- actions: `Manual`, `Auto`, `Purge`, `Calibrate`, `CalibrateMl`,
  `HoseReplaced`, `TestAlarm`, `Save`, `Restart 1`;
- `Status`, `Params`, `Time`, `Backlog`;
- the Tasmota aliases `TelePeriod` and `Timezone`.

**HA entities (61, with the firmware update entity)**, all accepted by HA 2026.11 in a test:

- **Sensors**:
  - pump flow, commanded flow, rotor RPM, inflow estimate q̂, last measured
    inflow (all `measurement`, so HA graphs them);
  - water pumped (`water`, `total_increasing`, so it can feed HA's water
    dashboard);
  - hose revolutions, hose wear %, controller state (`enum`);
  - diagnostics: boosts, emergencies, measurements, Wi-Fi RSSI (with STATE as
    attributes), uptime, IP.
- **Binary sensors**:
  - level low/high (`moisture`), from the edge topics. HA's history shows
    every wet/dry transition;
  - problem, sensor fault, hose worn (`problem`);
  - manual override, night cap active;
  - raw (undebounced) low/high, disabled by default.
- **Buttons**: hose replaced, purge 1 min, calibrate (20 rev), automatic
  mode, test alarm, restart.
- **Numbers**: the 26 numeric tunables, manual flow, calibration volume.
- **Switches**: night schedule, quiet now.

`homeassistant/status` = `online` (HA restarted) triggers a full republish.
`Discovery 0` removes the entities.

**Network configuration without a cable** (all three end up in the same
settings):

1. **Captive portal**. AP `Condpump-XXXXXX`, http://192.168.4.1. It sets the
   Wi-Fi network plus the MQTT broker, port, user, password and topic. It opens:
   - on first boot;
   - after `WifiConfig 2`;
   - after holding the button for 5 s.

   If the stored network fails (for example, the router is still booting after
   a power cut), it opens for 5 min and then the station is retried, forever.
   `hello_eink`'s version stayed in AP mode for good.
2. **MQTT**: the `cmnd` topics above.
3. **Shell**: USB, and telnet (port 23) on the C3.

**Night mode.** It uses the NTP time (`NtpServer`) and the `tz_h` tunable
(−3, Curitiba, no DST). The night cap applies when `quiet` is set, or when
`night_sched` is set and the local time is in [`night_start_h`,
`night_end_h`). The emergency speed is never capped.

**Calibration** (§6.4): `Calibrate <rev>` turns that many revolutions at
3 L/h, measured from the motor position, then stops. `CalibrateMl <mL>` sets
`v_rev_ml` = mL / revolutions turned.

**Button**: a short press silences the alarm buzzer for 1 h; holding it 5 s
opens the portal.

**Firmware updates** (M2.2, 2026-12-16; `firmware/README.md`): MCUboot with
two slots and automatic rollback. MQTT announces a release and starts the
update; the image comes over plain HTTP from Home Assistant's `www` folder,
through Zephyr's `fota_http`. Decisions:

- **HTTP for the image, not chunked MQTT**: `fota_http` is in Zephyr, while
  MQTT would need our own protocol and a server to cut the file up;
- **its own signing key**, not hello_eink's. The signature is what protects
  the pump, so plain HTTP and an open `www` folder are acceptable;
- **reboot only with the reservoir low** (L dry), because the pump is stopped
  during the image swap and there are only ~81 mL above H.

**Security**: no authentication beyond the broker's. Anyone on the LAN can use
the telnet shell and the `cmnd` topics, as with Tasmota. MQTT runs without TLS.

**Not done yet**:
- periodic exercise (§6.4);
- TMC2209 status (M3, UART);
- the AC shutdown automation (on the HA side, triggered by `Problem`).

## 7. Noise checklist

1. TMC2209 **StealthChop**, 256 µstep interpolation, and the lowest run current
   that still reliably occludes the hose (tune this).
2. The motor is rigid on the pump (the occlusion gap needs that), and the
   whole brick stands on soft **TPU feet**. Nothing rigid touches the wall,
   because the recess acts as a resonator.
3. No speed jumps: use ramps, and step timing without jitter.
4. **No air in the line**, because air is what gurgles. The pickup stays
   submerged in normal operation, and the pump stops (IDLE) with water still
   below L. The only exception is the **daytime dry-out**, which pumps air on
   purpose for a minute or two and never runs in the night window.
5. At the drain end, terminate the hose **below the water line** of the drain
   trap or pipe, or let it run down the pipe wall, so it doesn't drip audibly.
6. Smooth rollers: 608 bearings, lightly oiled, and a track surface printed
   without seams where the rollers run.

## 8. Maintenance

- **Pump head**: remove the 4× M3 screws and lift off the lid. Hose, rollers
  and track are exposed, and the rotor pulls off after loosening the hub
  insert's pinch bolt.
- **Reservoir**: remove the lid, then clean or brush. The sensors stay on the
  outside, so there is nothing to disconnect.
- **Access**: the unit sits in the wall behind the AC. How we get to it (remove
  the AC unit? a cover?) decides whether it needs to slide out as one block on
  its hoses and cables → Q10.
- **Algae**: the daytime dry-out (§6.3) leaves the reservoir empty whenever
  the AC is off, which is the main defence. Without a strainer, nothing
  clogs. Optional: a periodic dose of a chlorine tablet or vinegar in the AC
  drain pan.
- Spares to keep: 4×7 silicone hose (enough length for the full run to the
  drain), 608 bearings (we have 6 spare).

## 9. Materials and fabrication

- Printer: Bambu Lab (Bambu Studio found on this PC) **[TBC]**.
- Material: **PETG** (or ASA). Avoid PLA, because a warm, humid spot creeps it
  and it would deform the track. Print the reservoir in **black or dark** for
  algae, and **TPU** for the 4 feet.
- Hardware: M3 heat-set inserts, M3 screws, M8 or M4 roller axles, M3 grub
  screw.

## 10. CAD plan (FreeCAD)

- FreeCAD 1.1.1 AppImage at `~/bin/FreeCAD_1.1.1-Linux-x86_64-py311.AppImage`
  runs headless:
  ```
  ~/bin/FreeCAD_1.1.1-Linux-x86_64-py311.AppImage freecadcmd script.py
  ```
- The models will be built from a **parametric Python script** (`cad/*.py`,
  with one `params.py`) that generates the `.FCStd` files plus STEP and STL
  exports. Every dimension in this document becomes a named parameter, so
  changing the hose, motor, bearing or occlusion gap is a one-line edit.
- Parts and print/assembly instructions: see **`cad/README.md`**.
- Order of work:
  1. Pump head, **done (v1, 2026-11-25)**. First print: base, rotor, and the
     3 track inserts, to tune occlusion and torque.
  2. Reservoir, **done (v1, 2026-11-25)**.
  3. Electronics enclosure, **done (v1, 2026-11-25)**.
- **Electronics housing (v1, 2026-11-25)**: `cad/electronics.py`.
  - A 104 × 35 × 65 mm box bolted to the pump head's **+y (back) wall** with
    2× M3 into heat-set inserts (added to `pump_base`). It overhangs the
    86 mm pump head by about 9 mm per side (it was 91 × 59 for the 5 × 7 cm
    stripboard).
  - It holds the 82.8 × 55.9 mm board on 4 printed M2 studs.
  - Cable holes are in the bottom, USB-C is on the side, and the vents are in
    the front lid. There are no openings on top.
- **Assembly instructions (LEGO style)**: `cad/instructions.py` renders every
  step in FreeCAD from the same models, and `cad/compose_instructions.py`
  lays out the pages. The result is
  **[assembly/assembly_instructions.pdf](assembly/assembly_instructions.pdf)**:
  a cover, a parts inventory and 18 steps.
- **Board layout**: `cad/stripboard.py` holds the hole-by-hole layout,
  checks its connectivity (nets, shorts, isolated pins, parts under bodies),
  and the wiring rules, and `cad/solder_guide.py` draws the soldering guide and both sides from it in `docs/electronics/`. The
  housing's openings come from the same data.
- **CAD assumptions to verify on the bench** (all are parameters in
  `cad/params.py`):
  - `STOCK_HUB_Z0` = 1.0: gap between the motor face and the bottom of the
    Ø16.8 hub. **Measure motor face → top of hub**; the model assumes 12.0.
  - Heat-set insert hole sizes (M3 Ø4.0 × 6, M4 Ø5.6 × 5): check the brand of
    the inserts.
  - `SENSOR_SENSE_FROM_BOTTOM` = 12: where the sensor's trip line actually is.
    **Must be measured before the reservoir is printed** (no adjustment since
    the clips went). Also `SENSOR_HOLE_Z` = 12 (ear holes above the body's
    bottom edge, read off the drawing).

## 11. Open questions

### Decided

| # | Question | Decision (2026-11-25) |
|---|----------|----------------------|
| Q4 | Reservoir | **New, printed** |
| Q5 | Hose | 4×7 silicone hose runs **continuously to the drain** |
| Q7 | Failure action | **Notify Home Assistant**. Later: HA automation turns the LG AC off via its Wi-Fi |
| Q8 | Lid fixing | **4× M3 screws** into heat-set inserts |
| Q9 | Firmware | **Zephyr + MQTT + HA MQTT discovery**, built in the existing `zephyr_container` dev container, **upgraded to Zephyr v4.5.0** (2026-11-27) |
| Q13 | Firmware location | **`firmware/` in this repo**. The repo is the inner project at `zephyr_container/workspace/projects/peristaltic_pump` (2026-11-27) |
| Q13a | MQTT/HA code | **Written new** for this project (no existing code to reuse). Deferred, not now |
| Q3 | PSU | **19 V, 2.1 A**, brick 90 × 37 × 26 mm → MP1584 buck, SMBJ22A TVS, 1 A fuse |
| Q6 | Bearings | **608 confirmed** (22 × 7 × 8 mm), 10 pcs |
| Q1 | Motor | **NEMA 17 42HS40-1204** (1.2 A, 0.45 N·m, 40 mm), bought 2026-12-20; the old one was unipolar. Data in `motor/README.md`. On arrival: shaft flat length, coil resistance |
| Q16 | Strainer | **None** (2026-12-20): it would clog with algae. Conical floor to a sump, and a daytime dry-out instead |
| Q17 | Fixing in the recess | **Sits loose**, like the Masterflow, on 4 TPU feet (2026-12-20) |
| Q18 | Sensor mounting | **By the sensor's own ears** (user's measurements, 2026-12-20): ears on the sensing face, 1.4 mm, Ø3.5 at 21 mm, body 13.8 × 22.1 × 7.1. M3 × 6 into blind inserts; the clip is gone (§4.7) |
| Q10a | Reservoir envelope | Baseline = the Masterflow **square reservoir**, ≈ 87 × ~78 × 42 (48.5 with spigot) mm. The wall stays closed for now |

### Still open (needs measuring — parts are not at hand yet)

| # | Question | Why it matters |
|---|----------|----------------|
| Q15 | **Sensor trip height**: in the cup test, at what height above the sensor body's bottom edge does it switch? And the ear holes' height above that edge (12 mm assumed from the drawing) | Sets `SENSOR_SENSE_FROM_BOTTOM` / `SENSOR_HOLE_Z`. Needed **before printing the reservoir**: the ear mounting has no height adjustment |
| Q2 | **Sensor**: ~~output variant~~ **answered 2026-12-18: output high = dry, low = wet (push-pull or PNP-NC), works at 5 V; no pull-up needed**. Still open: supply range, model number on the label, wire colours (red / yellow / black) against the drawing, caliper check of the drawing | Wall thickness |
| Q10 | **Wall recess** (deferred, the wall is not being opened now): W × H × D, where the AC drain hose enters, where the drain outlet is, how it is accessed for maintenance, and whether a **taller reservoir** fits | Final envelope, overflow margin, pump head placement |
| Q11 | **TMC2209 module** (16-pin StepStick with micropot, known). Still needed: the pin labels printed on it (is it `PDN`/`UART` or `RX`/`TX`?), any extra pins on top (DIAG/INDEX), the brand/version printed on it, and the sense resistor marking (R100/R110) | VREF formula, phase 2 UART wiring, DIAG availability |
| Q12 | Fit the overflow float? **The reservoir lid is ready for it (§4.9)**; not decided. The firmware supports it, off by default (`float_fitted`) | Only the float covers both sensors stuck dry (§6.3) |
| Q19 | **Does the pump really move 12 L/h** without skipping, against 0.4 m? (test 3) | The whole overload behaviour (§6.3) depends on it |
| Q20 | **How much water the AC really makes** at a humid start (test 9; possible now, with the Masterflow), and the room's size | Raise `q_in_max_mlh` from 2000 to 4500? (§6.3) The user decided to wait (2026-12-28) |
| Q14 | AC drain hose: ID/OD where it enters the reservoir lid | Inlet fitting |
| — | Masterflow 20: caliper-confirm the values in section 4.6 | Reference envelope |

## 12. Change log

| Date | Version | Change |
|------|---------|--------|
| 2026-11-25 | 0.1 | First draft: requirements, sizing, concept, control strategy, open questions |
| 2026-11-25 | 0.2 | User decisions recorded (printed reservoir, continuous hose, HA notification, M3 lid, Zephyr/MQTT/HA). Unit mounts in the wall recess behind the AC → envelope and overflow concerns. PSU input protection. Masterflow dimensions read from `pump_dimensions.png`. HA entity list |
| 2026-11-25 | 0.3 | Surveyed the user's Zephyr environment (`introduction-to-zephyr`, `hello_eink`). Verified the C3 toolchain, board and TMC2209 driver in the dev container image. The TMC2209 driver is GPIO-only → two-phase plan (standalone, then own UART module). Reuse list (wifi_prov, watchdogs, native_sim tank simulation, leak patches) |
| 2026-11-25 | 0.4 | Masterflow square reservoir (≈ 87 × ~78 × 42 mm) adopted as the envelope baseline. Wall recess deferred. Height/overflow budget computed. Pump head becomes a separate block. Zephyr to be upgraded. MQTT/HA layer to be written new, deferred |
| 2026-11-25 | 0.5 | Measured: motor 38 × 38 × 33 mm (39 mm class, thin torque margin), bearings 608 confirmed, driver is a 16-pin StepStick with micropot. Rotor pitch radius reduced 20 → 16 mm (V_rev ≈ 1.7 mL/rev). Torque mitigations and test procedure. VREF/microstep notes for standalone mode. Pump head ≈ 70 × 70 × 65 mm |
| 2026-11-25 | 0.6 | Motor: 31 mm hole pattern (NEMA 17-compatible), Ø16.8 × 11 mm hub on the shaft, no rating (estimate from coil resistance plus bench tuning). Interchangeable clamp hub insert; mount and base sized so a NEMA 17 can drop in if needed (user decision). CAD unblocked |
| 2026-11-25 | 0.7 | PSU: 19 V 2.1 A, 90 × 37 × 26 mm brick. Buck fixed to MP1584, TVS changed to SMBJ22A, brick added to the envelope |
| 2026-11-25 | 0.8 | **CAD v1**: parametric FreeCAD scripts for the pump head and reservoir (`cad/`). Rollers = 2 stacked 608 each (hose wider than one bearing). Motor interface integrated into the lower rotor disc (stock / NEMA 17 variants). Reservoir: flat floor + strainer cage, dip-tube pickup through the lid, clip-mounted sensors at 13 / 24 mm, volumes computed |
| 2026-11-25 | 0.9 | Electronics: 5 × 7 cm perfboard layout and connections, through-hole protection parts, sensor input network for NPN/push-pull/PNP, bring-up procedure (`electronics.md`). Printed housing on the pump's back wall (`cad/electronics.py`). LEGO-style assembly instructions rendered from the CAD (`docs/assembly/`) |
| 2026-11-27 | 0.10 | Firmware bootstrap prep. The repo becomes the inner project in `zephyr_container/workspace/projects/` (Q13 decided: `firmware/` here). The container is upgraded to Zephyr **v4.5.0** (`41d10b59`) and the image is built on pcut. C3 board, `adi,tmc2209` (still GPIO-only) and MQTT re-verified on v4.5.0. 2 of `hello_eink`'s patches are obsolete (one fixed upstream, one replaced by an upstream feature) |
| 2026-11-27 | 0.11 | **Firmware v1 (M1)** in `firmware/`: control loop, TMC2209 step/dir on a hardware timer, debounced sensors, settings/NVS, shell, native_sim reservoir simulator, gcc-only closed-loop tests. §6.3 rewritten from the tests: shorter escalation (81 mL above H), H-rewet/L-redry bounds on q̂, a 50 mL volume budget below L, a latched sensor fault, and a night cap that never blocks draining. Dev image: SDK fetched with curl or from a local `sdk-cache/`, because the lab network resets GitHub release downloads |
| 2026-11-28 | 0.12 | **Firmware M2**: MQTT + Home Assistant discovery (60 entities, Tasmota topic layout) in a network thread that never blocks the control loop, with edge topics for the level sensors. Tasmota-style commands shared by MQTT and the shell (tunables, network, Wi-Fi, calibration, purge, restart). The captive portal also takes the MQTT settings and times out, so a power cut cannot strand the pump in AP mode. Also: telnet shell, NTP night schedule, calibration routine, buzzer mute button, task watchdog; flash writes moved off the control loop. Tested on native_sim against Mosquitto and Home Assistant 2026.11 |
| 2026-11-30 | 0.13 | **Firmware M2.1**: restructured to the new workspace firmware guidelines. main() only initialises; a k_timer-paced control thread runs read → compute → actuate → publish. Fixed point everywhere (vendored libfixmath, integers in units) with a build check against float. Every constant in Kconfig. The controller test is now a ztest on native_sim |
| 2026-12-01 | 0.14 | **Stripboard layout**: the 5 × 7 cm board is a 24 × 18 stripboard (strips along 7 cm). Hole-accurate layout with a connectivity/design-rule check and drawings in `cad/stripboard.py` (replaces `pcb_layout.py`): 25 cuts, 3 short links on top, 3 insulated wires underneath. Screw terminals (5.08 mm) for PSU, motor and sensors, entering through the side walls; USB-C through the bottom wall. Pin plan re-derived from the strips (§5.2): STEP 7, EN 21, UART 5/10, DIR strapped low, button 4, no buzzer. Sensor network unified (10 k / 20 k divider + 2.2 k pull-up for NPN). Two 1N5819 instead of one 1N5822. Confirmed: SuperMini 5V row on the right (USB up), TMC2209 "V985" EN top-left, buck module 8 × 7 holes with OUT left / IN right, + on top |
| 2026-12-16 | 0.15 | **Firmware M2.2**: MCUboot and over-the-air updates (announced over MQTT, downloaded over HTTP with Zephyr's `fota_http`), Home Assistant update entity, release script, own signing key. Tested on native_sim; MCUboot not yet run on the C3 |
| 2026-12-18 | 0.16 | **Board changed to a 10 × 10 cm breadboard-style board** (the user's new board: 6 pairs of vertical bus lines, two of them in the middle, with 5-hole horizontal strips between them), cut to 90 × 52 mm (32 × 18 holes). `cad/stripboard.py` rewritten for it: the ESP32 and the TMC2209 each straddle a bus pair, power goes through 16 copper-side solder bridges, 4 insulated links on top, 4 insulated wires underneath, 1 drilled hole (was 25 cuts). The checker also proves no bus pair carries two nets, so the layout holds whether the pair's two lines are joined or not. The buck now runs from VM (D4 removed). GPIO6 is no longer tied to GND. Housing 111 × 35 × 61 mm (was 91 × 59), upper lid-screw pillars moved to z = 35 to clear J1's cable hole. Pin plan and firmware unchanged |
| 2026-12-18 | 0.17 | **Board layout redone for the real geometry** (photo `docs/electronics/board.jpeg`): each half has a skipped hole between the outer pair and the first strip and between the last strip and the inner pair, and the two halves are **6.6 mm apart**, which is off the 2.54 mm grid. No part may span the halves. The two lines of a pair are separate tracks. Board cut through the outer gaps (both outer pairs removed) to **82.8 × 55.9 mm** (28 hole columns × 18 rows, plus 2 spare rows top and bottom for the mounting holes). Left centre pair split into GND (F) and +5V (G); VM is a strip row, not a bus line. 12 solder bridges (one a 17 mm tinned wire across the middle), 5 top links, 5 copper-side wires, 1 drilled hole. Mounting holes now listed in `stripboard.MOUNT_HOLES`. Housing **104 × 35 × 65 mm**; lid-screw pillars set per side to clear the terminals. Pin plan and firmware unchanged |
| 2026-12-18 | 0.17 | **JP1, a 5 V jumper for the ESP32** (G18–H18): the only path from the board +5V to the SuperMini 5V pin (copper wire I18→E1 replaces E1→G1). Pull it to debug over USB with the motor energized; never run with it out and USB unplugged |
| 2026-12-18 | 0.17 | **Buck module corrected**: 21 × 16.7 mm, top view IN on the left and OUT on the right (+ on top), IN+ level with OUT+, IN+ to OUT+ 7 steps, IN+ to IN− 5 steps, OUT+ to OUT− 6 steps (was modelled as 8 × 7 holes with OUT left). Turned 90° anticlockwise: + pins on column I (IN+ I10, OUT+ I17), IN− on GND line M, OUT− on GND line N; OUT+ bridged to line G at G17–H17. VM wire now L10→Y9, GND wire F5→N5 |
| 2026-12-18 | 0.18 | **Firmware first run on a bare C3 SuperMini** (USB only): MCUboot boots and chain-loads the signed app; settings, portal, Wi-Fi, NTP, MQTT and HA discovery (61 entities) work against the house broker. Two C3-only fixes in the board config: Wi-Fi TX power 20 → 10 dBm (the SuperMini's portal AP was invisible at 20) and a larger socket budget (`ZVFS_POLL_MAX` 4 → 8, contexts 6 → 12), without which the portal's DHCP server and telnet never started. Open bug: `Restart 1` crashes during the NVS write in `save_now()`, and the watchdog recovers it (firmware/README.md, "Known bug") |
| 2026-12-18 | 0.19 | **Sensor output decided (Q2, partly)**: bench test on the bare C3 (sensor at 5 V, 10 k series, 20 k to GND, no pull-up, taped to a cup) reads high when dry and low when wet, cleanly both ways. Push-pull or PNP-NC, not NPN. The NPN pull-ups RPL and RPH (2.2 k) are removed from the board and the BOM; §5.3 and electronics.md §6 updated. Firmware unchanged (`GPIO_ACTIVE_LOW` is right) |
| 2026-12-22 | 0.21 | **Place for an optional overflow float** on the reservoir lid (§4.9, `cad/overflow.py`): pad, hole and 2 inserts, closed by a cover plate. Float = styrofoam block, magnet and Hall switch. Board not touched |
| 2026-12-22 | 0.21 | **Firmware: safe with any one sensor stuck** (§6.3): worst-case level guard, inflow measured on L cycles, H check, fault diagnosis, optional float input, `AcState` hint from HA. 18 ztests. Before it, H stuck dry overflowed without an alarm |
| 2026-12-28 | 0.22 | **Firmware: gulps, flickering sensors, faults in every state** (§6.3) simulated; 31 ztests. Fixed: the pump could stop for good after a wrong verdict on a sensor. Dead-pump alarm ~80 s before the overflow (was ~20 s). `max_boosts` 1 → 0. TMC2209 register access documented (electronics.md §9) |
| 2026-12-28 | 0.23 | **Board re-routed, and a soldering guide** (user: the old one was a mess to solder). Nothing on the copper side but solder joints, one lead per hole, no crossing jumpers: 21 straight jumpers on the component side replace 12 bridges + 10 wires + 1 cut. The 19 V stays in the right half; rails: GND, 3V3, 5 V. Same board size, mounting holes, nets and pin plan; rows renumbered (new = old + 2). **J2 is now a 4-pin 2.54 mm header**, 1B 1A 2A 2B from the bottom. Box floor: USB-C opening 14 × 10 → 14 × 14 mm (the port sits ~13.8 mm above the board on standard sockets). Guide: `docs/electronics/soldering_guide.pdf` |
| 2026-12-20 | 0.20 | **Motor: NEMA 17 42HS40-1204** (the old one was unipolar). 1.2 A, 0.45 N·m, Ø5 × 24 shaft; start at 0.8 A RMS (VREF 1.13 V). CAD switched to the `nema17` rotor: the D-bore covers only the flat's length (15 mm, TBC), 1 M3 × 12 grub; new checks that the shaft clears the upper disc and the axles. Datasheet in `motor/` |
| 2026-12-20 | 0.20 | **The brick** (§4.8): an open-bottom skirt under the pump base hides the motor (4 × M3 × 10 into the base, vent slots), the electronics box grows down to the same floor and gets 2 more screws into the skirt, the motor cable goes inside through aligned back-wall slots, PSU and sensor cables come in through the floor with zip-tie posts, 4 TPU feet. Mounting ears and the motor damper dropped: the brick sits loose like the Masterflow |
| 2026-12-20 | 0.20 | **No strainer; a daytime dry-out instead.** Conical floor (2°) to a Ø11 × 1.5 sump under the 45°-cut hose end: below L 77 → 60 mL, L→H and H→lid unchanged. Firmware: new state `dry` (§6.3) with `v_dry_ml`, `q_dry_mlh`, `t_dry_delay_s`; `v_below_l_ml` 50 → 35 to keep the night IDLE clear of air. 3 new ztests (dries by day, waits for the day, AC back mid-dry); dead pump still alarms 20 s before the overflow at 1.5 L/h |
| 2026-12-20 | 0.20 | **Sensors screwed on by their own ears** (Q18): the ears are on the sensing face, so they hold it flat on the wall. Clip removed; 2 blind inserts per sensor from outside, in teardrop bosses inside the wall. No height adjustment left: the trip height (Q15) is needed before printing the reservoir |
| 2026-12-20 | 0.20 | **The pump head printed before the redesign is reused** (cad/README.md): track inserts, upper rotor, sleeves and lid are unchanged; the base gets the 4 skirt inserts drilled by hand (the skirt is the drill guide), ears optional; the lower rotor is reprinted only if the old one does not fit the NEMA 17 shaft |
| 2026-12-18 | 0.19 | **Schematic** (`cad/schematic.py` → `docs/electronics/schematic.pdf`/`.png`), drawn from the board netlist and checked against it: same parts, same nets, every wire on its own net, each net one piece. Built by `cad/build.sh electronics` |
| 2026-12-28 | 0.24 | **Condensate estimate corrected** (§3.1): 3–4 L/h at a humid start, 5.2 L/h at most; the old 1.0–1.5 L/h was too low. Overload simulated (§6.3): holds up to 6 L/h with good sensors, but a failed H is only covered up to 2 L/h. New [test_procedure.md](test_procedure.md). Firmware and settings unchanged |
| 2026-12-29 | 0.24 | **Calibration checked at low flows too** ([test_procedure.md](test_procedure.md), test 2): 0.3, 1 and 2 L/h, pass at 85 %, with rules for a pump that is not linear. `Calibrate` runs only at 3 L/h. Still one `v_rev`; firmware unchanged |
| 2026-12-29 | 0.24 | **Flow tester** (`cad/flow_tester.py`, bench tool): M6 printer nozzles (or drilled jets) fed by a bucket, in a funnel on the lid's AC inlet, make the inflows of tests 6 to 8. A printed fitting (`cad/flow_supply.py`) takes the hose through the bucket. Flows are estimates until weighed |
