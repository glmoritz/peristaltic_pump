<!-- old board (commit 307416a), kept for a board already soldered; not regenerated -->
## Components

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

## Cuts, bridges, wires

| # | Drill out the copper at | Separates |
|---|---|---|
| 1 | AA3 | U3.VDD ↔ J2.1B |

| # | Solder bridge (copper side) | Holes | Length | Joins |
|---|---|---|---|---|
| 1 | E2–F2 | 2 | 2.5 mm | ESP GND -> GND line |
| 2 | E9–F9 | 2 | 2.5 mm | GND row for RBL, RBH, CL |
| 3 | E15–F15 | 2 | 2.5 mm | J3 GND -> GND line |
| 4 | G17–H17 | 2 | 2.5 mm | buck OUT+ -> +5V line |
| 5 | M2–Q2 | 5 | 16.8 mm | GND across the middle + TMC DIR (tinned wire) |
| 6 | U2–V2 | 2 | 2.5 mm | TMC DIR row -> GND line |
| 7 | V5–W5 | 2 | 2.5 mm | GND lines V <-> W |
| 8 | W2–X2 | 2 | 2.5 mm | TMC GND |
| 9 | W8–X8 | 2 | 2.5 mm | TMC GND2 |
| 10 | W10–X10 | 2 | 2.5 mm | C1 - row -> GND |
| 11 | W17–X17 | 2 | 2.5 mm | J1 - -> GND |
| 12 | AB4–AB3 | 2 | 2.5 mm | motor 1B -> J2 |

| # | Wire | Side | From → to |
|---|---|---|---|
| 1 | STEP: IO7 -> TMC STEP | component | L3 → Q3 |
| 2 | PDN_UART: IO10 -> TMC PDN | component | L6 → Q6 |
| 3 | EN: IO21 -> TMC EN | component | L8 → Q9 |
| 4 | motor 2A -> J2 | component | Y6 → Y1 |
| 5 | J3 5V -> +5V line | component | E17 → G17 |
| 6 | JP1 -> ESP 5V pin | copper | I18 → E1 |
| 7 | GND: left line -> middle | copper | F5 → N5 |
| 8 | 3V3: ESP -> TMC VDD | copper | B3 → Z3 |
| 9 | VM -> buck IN+ | copper | L10 → Y9 |
| 10 | IO1 -> sensor H network | copper | C7 → E12 |

| Part | Holes | What |
|---|---|---|
| U1 | 5V D1, GND D2, 3V3 D3, IO4 D4, IO3 D5, IO2 D6, IO1 D7, IO0 D8, IO5 J1, IO6 J2, IO7 J3, IO8 J4, IO9 J5, IO10 J6, IO20 J7, IO21 J8 | ESP32-C3 SuperMini, USB-C down, chip side up |
| U3 | DIR S2, STEP S3, CLK S4, UART S5, PDN S6, MS2 S7, MS1 S8, EN S9, GND X2, VDD X3, 1B X4, 1A X5, 2A X6, 2B X7, GND2 X8, VM X9 | TMC2209 StepStick, EN/VM at the top |
| U2 | IN+ I10, IN- M10, OUT+ I17, OUT- N17 | Buck module turned 90 deg: + pins left, IN at the bottom, OUT on top |
| J1 | + AB15, - AB17 | PSU 19 V in, 2-pole 5.08 mm |
| J2 | 2A AB1, 1B AB3, 1A AB5, 2B AB7 | Motor, 4-pole 5.08 mm |
| J3 | L A11, H A13, GND A15, 5V A17 | Level sensors, 4-pole 5.08 mm |
| F1 | 1 Y15, 2 Y13 | PTC 1.1 A hold, radial 5.08 |
| D1 | A Z13, K Z9 | 1N5819 J1 -> VM, lying along column Z, band (K) down on the VM row |
| D2 | A W13, K X13 | P6KE24A TVS, standing, body on the GND line, band (K) to VPROT |
| C1 | + AB9, - AB10 | 100 uF 35 V low-ESR, 6.3 mm, 2.5 mm pitch, + on the VM row |
| R1 | 1 I1, 2 I6 | 1k, UART TX -> PDN_UART (under U1) |
| R2 | 1 E3, 2 H8 | 10k, EN pull-up to 3V3, diagonal (under U1) |
| RSL | 1 C11, 2 C8 | 10k, sensor L series |
| RSH | 1 D13, 2 D12 | 10k, sensor H series, standing |
| RBL | 1 B8, 2 B9 | 20k, sensor L to GND, standing |
| RBH | 1 A7, 2 A9 | 20k, sensor H to GND, standing |
| CL | 1 D11, 2 D9 | 100 nF, sensor L filter to GND |
| CH | 1 C13, 2 C15 | 100 nF, sensor H filter to GND |
| JP1 | +5V G18, ESP H18 | 2-pin header + jumper cap: +5V -> ESP 5V pin. Remove when USB is plugged in |
| SW1 | 1 C4, 2 C2 | optional push button, 2 wires (IO4 / GND) |
