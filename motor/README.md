# Pump motor: NEMA 17, 42HS40-1204 (HLTNC)

Bought 2026-12-20 on AliExpress. It replaces the old 39 mm-class motor, which
turned out to be **unipolar** and so is not usable with the TMC2209.

- Listing, saved as HTML: `3D Printer Nema 17 Stepper Motor 0.45N.m 42HS40mm
  … 1.2A … - AliExpress.html`. The specs on that page load through JavaScript,
  so the saved HTML holds only the title. The data below comes from the
  listing's pictures, which are saved here:
  - `42hs40-1204_drawing.png`: dimensioned drawing and spec table;
  - `42hs40-1204_dims_3d.png`: the same dimensions on a 3D view;
  - `42hs40-1204_photo.png`: the motor and its cable.
- The user first quoted "2 A, 48 N·cm". The page and the label say
  **1.2 A, 4.5 kg·cm**, which is the variant used below. If the motor that
  arrives says 2 A on its label, redo the current section.

## Datasheet

| Item | Value |
|---|---|
| Model (label) | 42HS40-1204JA05-A24-02 |
| Type | bipolar, 2 phases, 4 wires, 1.8° ± 5 % (200 steps/rev) |
| Rated current | 1.2 A per phase |
| Phase resistance | 2.5 Ω ± 10 % |
| Phase inductance | 5.0 mH ± 20 % |
| Holding torque | 4.5 kg·cm = **0.45 N·m** (at 1.2 A) |
| Insulation | class B, 100 MΩ at 500 V DC |
| Mass | 256 g |
| Frame | 42.2 mm max, square |
| Body length | 40 mm max |
| Mounting | 4 × M3 on a 31 mm square, **4.5 mm deep** |
| Pilot boss | Ø22 × 2 mm |
| Shaft | Ø5, **24 ± 1 mm** long; single shaft |
| Connector | JST PH-6 on the motor (pins 1, 3, 4, 6 used); a 4-wire cable comes with it |

## Wiring

The diagram on the listing: coil A = **black + green**, coil B = **red + blue**
(the cable's colours). The label on the motor gives the PH-6 pins as
1 orange, 3 blue, 4 red, 6 yellow, so the colours depend on the cable:
**check the pairs with a multimeter**. About 2.5 Ω within a coil, open
between the coils.

On the board (electronics.md §5): J2 is a 4-pin 2.54 mm male header; from the
bottom it is 1B, 1A, 2A, 2B. One coil goes on the **lower two** pins, the other
on the **upper two**. Which way round each coil goes only sets the direction of
rotation.

## Driving it (TMC2209, 19 V)

Torque is roughly proportional to the phase current: ≈ 0.45 N·m × I / 1.2 A.
The pump needs an estimated 0.09–0.22 N·m (design.md §3.3).

| Run current (RMS) | VREF (0.11 Ω sense) | ≈ Torque | Copper loss (2 × I²R) |
|---|---|---|---|
| 0.6 A | 0.85 V | 0.22 N·m | 1.8 W |
| **0.8 A (start)** | **1.13 V** | **0.30 N·m** | **3.2 W** |
| 1.0 A | 1.41 V | 0.37 N·m | 5.0 W |

- Start at 0.8 A, then find the lowest current that never skips at 196 RPM
  with water in the hose, and add about 20 %.
- Don't go above 1.0 A without checking the driver's heatsink and the motor
  case (≤ 50 °C after 1 h: the unit is inside a closed wall cavity).
- 19 V is fine: the TMC2209 limits the current itself (VM is rated up to
  29 V). From the 19 V side this draws only ≈ 0.25 A at 0.8 A run current.

## Still to check when it arrives

- Is the shaft **D-cut**, and how long is the flat? The CAD assumes a 4.5 mm
  D-flat that is ≥ 15 mm long from the tip (`cad/params.py`,
  `NEMA17_SHAFT_FLAT`, `NEMA17_FLAT_L`). For a round shaft set
  `NEMA17_FLAT_L = 0`: the rotor then gets a round bore and 2 grub screws.
- Is the 24 mm shaft length measured from the face or from the top of the
  pilot boss? Either one fits.
- The phase resistance, as a check of the variant: about 2.5 Ω for the 1.2 A
  one, about 1–1.5 Ω for a 2 A one.
