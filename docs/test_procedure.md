# Test procedure: is the pump ready for the wall?

For the finished prototype: pump head, reservoir, soldered board. Do the tests
in order. Each one says what to do, what must happen, and what to write down.
**Test 9 (how much water the AC makes) can be done now**, with the Masterflow.

The numbers come from simulation ([design.md §3.1](design.md#31-condensate-production)
and [§6.3](design.md#63-exceptions)). Nothing here has run on real hardware yet.

| # | Test | Blocks the installation? |
|---|------|---|
| 1 | Board, motor current, direction | yes |
| 2 | Calibration | yes |
| 3 | **Full speed, 12 L/h** | **yes: the overload behaviour depends on it** |
| 4 | Long run and temperature | yes |
| 5 | Reservoir volumes | yes |
| 6 | Normal, humid and extreme day | yes |
| 7 | One failed sensor | yes |
| 8 | **Dead pump, and the AC really stops** | **yes** |
| 9 | Water from the real AC | no, but it decides `q_in_max_mlh` |
| 10 | First days in place | – |

## What you need

- Two buckets, a tub, a measuring jug (1 L or more), a kitchen scale (1 g = 1 mL).
- A stopwatch, and a thermometer for the motor case.
- The real hose, with its outlet **40 cm above** the water in the reservoir.
- For tests 6 to 8, the printed **flow tester** ([cad/README.md](../cad/README.md#flow-tester-bench-tool)):
  M6 printer nozzles, or drilled jets, in a funnel that stands in the lid's AC
  inlet. Put the bucket so that its water is **30 cm above the tips** (about 38 cm
  above the reservoir's bottom), and let the pump return the water to the same
  bucket: the level, and so the flow, then stays the same.

Weigh one minute of each nozzle, and of each pair you use, before test 6: the
estimates are only calculated. All too low or too high: raise or lower the bucket.

| Hole | 0.2 | 0.3 | 0.4 | 0.5 | 0.6 | 0.8 | 1.0 mm |
|---|---|---|---|---|---|---|---|
| **Nozzle**, estimated | 0.22 | 0.49 | 0.88 | 1.4 | 2.0 | 3.5 | 5.5 L/h |
| in one minute | 4 | 8 | 15 | 23 | 33 | 59 | 91 mL |
| **Drilled jet**, estimated | – | 0.43 | 0.77 | 1.2 | 1.7 | 3.1 | – L/h |
| in one minute | – | 7 | 13 | 20 | 29 | 51 | – mL |
| **Measured** (mL) | | | | | | | |

| Inflow wanted (L/h) | 0.2 | 0.4 to 0.6 | 1.3 | 1.5 | 2 | 2.4 | 3 | 3.5 | 4 |
|---|---|---|---|---|---|---|---|---|---|
| in one minute | 3 mL | 7 to 10 mL | 22 mL | 25 mL | 33 mL | 40 mL | 50 mL | 58 mL | 67 mL |
| Nozzles | 0.2 | 0.3 | 0.5 | 0.5 + 0.2 | 0.6 | 0.6 + 0.3 | 0.6 + 0.4 | 0.8 | 0.8 + 0.3 |
| Drilled jets | 0.3 (gives 0.4) | 0.3 | 0.5 | 0.5 + 0.3 | 0.5 + 0.4 | 0.6 + 0.4 | 0.8 | 0.8 + 0.3 | 0.8 + 0.4 |

Within 10 % is good enough. Weigh again if a stream looks weak: the small holes clog.

**Safety**

- Reservoir and pump head stand in the tub. The PSU, the board and the mains stay
  outside it and higher than the water.
- Never plug or unplug the motor (J2) with the power on.
- Keep both sensors connected. An unplugged sensor reads **wet**, and the pump
  then runs by itself.
- USB together with the 19 V supply: pull JP1 first.

**Commands** go to the shell (`cmnd Manual 3000 60`) or to MQTT
(`cmnd/<topic>/Manual`). `pump status` shows the state, both sensors, the flow
and the RPM. `Auto` ends a manual run.

---

## 1. Board, motor current, direction

1. Follow the bring-up in [electronics.md §9](electronics.md#9-bring-up-do-it-in-this-order)
   and the list in [firmware/README.md](../firmware/README.md#before-the-first-run-on-the-pump).
2. VREF 1.13 V (0.8 A RMS).
3. Dip each sensor's cup: `pump status` must follow it, dry and wet.
4. `Manual 1000 60`: water must move from the reservoir side to the drain side.
5. Choose the track insert with the torque test in
   [cad/README.md](../cad/README.md): the loosest gap that does not slip.

Record: VREF ____ V, insert 2.4 / 2.6 / 2.8 mm, torque ____ N·m

## 2. Calibration

Pickup hose in a bucket, both sensors dry, outlet at 40 cm.

1. `Purge 60`, until there are no bubbles.
2. `Calibrate 100` into an empty jug (about 170 mL). Weigh it, then
   `CalibrateMl <mL>`.
3. Repeat twice.
4. **Low flows.** `Calibrate` only runs at 3 L/h, but the pump mostly runs below
   that, and a slipping hose loses the largest share there. For each line, wait
   until `pump status` shows the flow, then collect. Use the scale, not the jug.

| Command | Collect for | Expected | Pass (85 %) | Measured |
|---|---|---|---|---|
| `Manual 300 720` | 10 min | 50 mL | 43 mL | |
| `Manual 1000 420` | 5 min | 83 mL | 71 mL | |
| `Manual 2000 300` | 3 min | 100 mL | 85 mL | |

Test 3 continues the curve from 4 to 15 L/h.

**Pass:** the three calibrations are within 5 % of each other, and every low flow
gives 85 % or more. The pump does not have to be perfectly linear: the controller
estimates the inflow in the pump's own units, so moderate errors mostly cancel.
But the overflow guard assumes at least 80 % of what `v_rev` says (`k_guard`).

**If a point fails**, here or in test 3:

- **Low flows short:** the hose slips. Try the next tighter insert, then repeat
  the torque test (test 1) and this calibration.
- **High flows short:** see "If it skips" in test 3. Without skipping, the hose
  does not reopen in time.
- **Still uneven:** set `v_rev_ml` by hand to the worst point (`v_rev_ml` ×
  measured / expected). The pump then runs a little faster than needed at the
  other flows, which is the safe direction. Repeat test 3: 12 L/h now needs more
  RPM.

Record: v_rev ____ / ____ / ____ mL (1.7 assumed), final ____ mL

## 3. Full speed

Same setup. The ramp to 12 L/h takes **2 minutes** in a manual run, so do not
collect water before it is over.

1. Climb: `Manual 4000 300`, then 6000, 8000, 10000 and 12000. At each step wait
   for the flow in `pump status` to arrive, then collect for 1 minute.
2. `Manual 12000 900`. When the flow shows 12000, collect for **10 minutes**.
3. Margin: `Manual 15000 300`, collect for 1 minute. This one may fail.

| Commanded | Expected in 1 min | Pass (85 %) | Measured |
|---|---|---|---|
| 4 L/h | 67 mL | 57 mL | |
| 6 L/h | 100 mL | 85 mL | |
| 8 L/h | 133 mL | 113 mL | |
| 10 L/h | 167 mL | 142 mL | |
| 12 L/h | 200 mL | 170 mL | |
| **12 L/h, 10 min** | 2.0 L | **1.7 L** | |
| 15 L/h (margin) | 250 mL | – | |

**Pass:** 1.7 L or more in 10 minutes, no skipping (knocking, a rotor that
stops or jerks).

**If it skips:** try a looser insert, then up to 1.0 A (VREF 1.41 V). If it
still skips, set `q_emerg_mlh` 20 % below the highest flow that works, and
do not install before the overload has been simulated again. A motor that
stalls at full speed is worse than a slow one: every emergency ends in
that stall.

## 4. Long run

Skirt and lid on, as in the wall.

1. `Manual 4000 3600`, and the same again after an hour (3600 s is the limit).
2. Motor case and driver temperature after 1 h and 2 h.
3. At the end repeat the 12 L/h minute of test 3.

**Pass:** motor case at most 50 °C, no skipping, 170 mL or more in the last test.

Record: 1 h ____ °C, 2 h ____ °C, room ____ °C, 12 L/h ____ mL/min

## 5. Reservoir volumes

Pickup hose lifted out of the water, so the pump cannot empty the box (it may
run). Pour in water from the jug, 5 mL at a time, waiting 3 s, and write
down the total when each thing happens.

Watch the sensors over MQTT, in a second terminal (`ON` = wet, `OFF` = dry):

```bash
mosquitto_sub -h <broker> -u <user> -P <password> -F '@H:@M:@S  %t  %p' \
  -t 'tele/+/LWT' -t 'stat/+/LOW' -t 'stat/+/HIGH' -t 'stat/+/STATE'
```

The present state appears at once (the messages are retained), then one line per
change. `LWT` must say `Online`, otherwise the values are old. A change shows up
about 2 s after the water reaches the sensor (debounce). `LOW` is L, `HIGH` is H.

| | Designed | Measured |
|---|---|---|
| L gets wet | 60 mL | |
| H gets wet | 125 mL | |
| Water at the lid | 206 mL | |

**Pass:** within 10 mL, and no leak after 1 hour with the box full to H.
Otherwise correct `v_lh_ml` and `v_above_h_ml`: the controller's safety
depends on them.

## 6. Normal, humid and extreme day

Everything assembled, automatic mode (`Auto`), reservoir empty at the start.
The steps copy the simulated room (design.md §3.1).

| Day | Inflow steps |
|---|---|
| Normal | 2 L/h for 20 min, 0.6 for 15 min, 0.2 for 1 h |
| Humid | 3 L/h for 20 min, 2.4 for 20 min, 1.3 for 20 min, 0.4 for 1 h |
| Extreme | 4 L/h for 10 min, 3.5 for 15 min, 3 for 20 min, 2.4 for 30 min, 0.5 for 1 h |

**Pass, on all three:** no overflow and `problem` stays off. Bursts at full
speed are normal in the first half hour or so on the humid and extreme days.
In the last step the pump must be slow and quiet again.

Record for each day: highest water level, number of bursts (*Emergencies* in
Home Assistant), and is the last step quiet enough to sleep next to? ____

## 7. One failed sensor

Inflow **1.5 L/h**, inside the 2 L/h the present setting covers. Let it run
normally for 30 minutes before each fault, then watch for 30 minutes.

| Fault | How | Must happen |
|---|---|---|
| H always dry | unscrew H, hang it in the air | no overflow; there may be **no** alarm |
| H always wet | H on a cup of water | no overflow; sensor fault within minutes |
| L always dry | unscrew L, hang it in the air | no overflow; sensor fault within ~20 min |
| L always wet | L on a cup of water | no overflow; sensor fault within ~20 min |

After each one put the sensor back, send `SensorCheck` and check that the fault
clears.

**Known limit:** with `q_in_max_mlh` = 2000, a failed H overflows above about
2 L/h. Do not expect this test to pass at 3 L/h unless that value was raised.

## 8. Dead pump, and the AC really stops

The pump does **not** stop in an emergency: it runs at full speed and raises
`problem`. The AC has to stop, and only Home Assistant can do that.

1. Install the automation *Pump alarm turns the AC off* from
   [firmware/README.md](../firmware/README.md#home-assistant-automations), with
   the real entity names.
2. **Without water:** AC on. In Home Assistant's developer tools set the
   *problem* entity to `on`. The AC must turn off. (`TestAlarm` only beeps, it
   does not test this.)
3. **Pump without power:** AC on, unplug the pump. The AC must turn off after
   about 5 minutes.
4. **The real thing**, in the tub: AC on, inflow 1.5 L/h, automatic mode, 30
   minutes. Then clamp the hose on the **suction side**, between the reservoir
   and the pump. Never clamp the outlet: pressure builds up and the hose can
   come off.

**Pass:** alarm at most ~280 s after clamping and before the water reaches the
lid (from ~330 s on), and the AC turns off. Unclamp: the pump empties the box
and the alarm clears.

Record: alarm after ____ s, AC off after ____ s, water at the lid after ____ s

If the float is fitted (`float_fitted` on): lift it by hand. Full speed and
`OVERFLOW` must come at once, and the AC must turn off.

## 9. Water from the real AC (can be done now)

On a hot, humid day, starting with a hot room, windows closed, AC at full power:

1. Put the Masterflow's outlet in a jug. Write down room temperature and humidity.
2. Weigh the water every 15 minutes in the first 2 hours. The Masterflow
   pumps in batches, so shorter times mean nothing.
3. Once more for an hour, when the room has been cold for some hours.

Date ______ Room ____ m² × ____ m, start ____ °C ____ %, windows closed / open

| Minutes | 15 | 30 | 45 | 60 | 75 | 90 | 105 | 120 | later, 1 h |
|---|---|---|---|---|---|---|---|---|---|
| mL | | | | | | | | | |
| L/h (mL × 4 / 1000) | | | | | | | | | (mL / 1000) |

| Highest value | Then |
|---|---|
| below 2 L/h | the present setting covers a failed sensor too |
| 2 to 4.5 L/h | raise `q_in_max_mlh` (4500 was simulated) and repeat tests 6 and 7 |
| above 5 L/h | the estimate is wrong again: simulate before installing |

## 10. First days in place

1. Erase what the bench taught it (q̂, counters): firmware/README.md, "Before
   the first run on the pump". Then set the calibration again.
2. Keep the Masterflow at hand for a week, and look under the unit every day.
3. After a week look at the history in Home Assistant: inflow, emergencies,
   `problem`, sensor fault.

**Good:** no emergencies in normal weather, inflow 0.1 to 0.7 L/h some hours
after switching on, no water outside the box.

## Result

Date ______ Firmware ______ Passed: 1 ☐ 2 ☐ 3 ☐ 4 ☐ 5 ☐ 6 ☐ 7 ☐ 8 ☐ 9 ☐

Copy the measured values to design.md (v_rev, torque, volumes, real inflow).
