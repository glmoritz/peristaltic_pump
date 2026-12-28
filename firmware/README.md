# Pump firmware

Zephyr v4.5.0 application for the ESP32-C3 SuperMini on the pump perfboard
([../docs/electronics.md](../docs/electronics.md)). The control strategy is
[design.md §6](../docs/design.md#6-control-strategy), and the network side is
[design.md §6.5](../docs/design.md#mqtt--home-assistant-discovery-m2-2026-11-28).

- M1: local control loop, simulator, shell.
- M2: Wi-Fi provisioning, MQTT + Home Assistant discovery,
  Tasmota-style commands, NTP night mode, calibration.
- M2.1: restructured to the workspace firmware guidelines: init-only
  main, a deterministic control thread, fixed point (libfixmath) instead of
  float, every constant in Kconfig, ztest.
- M2.2: MCUboot and over-the-air updates, announced over MQTT and
  downloaded over HTTP.
- M3, started: TMC2209 registers over UART, for diagnostics (`tmc`, below).
  Next: current setting, StallGuard, driver faults to HA.

## Layout

Follows [`workspace/docs/firmware-guidelines.md`](../../../docs/firmware-guidelines.md):
- `main()` only initialises;
- the control thread runs a `k_timer`-paced read → compute → actuate →
  publish cycle;
- **no float anywhere**: integers in units, plus libfixmath `fix16_t`;
- every constant is in Kconfig (`Kconfig.pump`, `west build -t menuconfig`).

| File | Role |
|------|------|
| `src/main.c` | Start-up only: configuration, storage queue, control init + thread, network thread |
| `src/ctl_task.c` | **Control thread**: the 100 ms cycle, 0 wait, 1 inputs, 2 compute, 3 actuate, 4 publish; requests from other threads; watchdog |
| `src/control.[ch]` | Level controller (pure function): FILL/DRAIN saw-tooth, inflow estimate q̂ in `fix16_t`, escalation, alarms |
| `src/pump.[ch]` | Flow (mL/h) ↔ motor microsteps: `pump_read()` (input), `pump_actuate()` (ramp + step interval) |
| `src/level.[ch]` | Sensor debounce |
| `src/hw.h` | Hardware backends: `motor_stepper.c` + `level_gpio.c` on the device, `sim.c` on native_sim |
| `src/params.[ch]` | Runtime tunables (defaults from Kconfig) and saved state, in settings/NVS |
| `src/persist.[ch]` | Storage work queue: flash writes and reboots, off the control thread |
| `src/app.h` | The only interface between the control thread and everything else |
| `src/pumpnet.[ch]` | Network thread: Wi-Fi, NTP, MQTT session, HA discovery, telemetry |
| `src/cmnd.[ch]` | Tasmota-style command table, shared by MQTT and the shell |
| `src/ota.[ch]` | Firmware update state machine, on the storage queue |
| `src/ota_manifest.[ch]` | Its decisions (pure): release manifest, version order, when the pump may stop |
| `src/report.[ch]` | JSON reports (SENSOR, STATE, PARAMS), integer formatting |
| `src/netcfg.[ch]` | MQTT / topic / NTP settings |
| `src/timesync.[ch]` | SNTP, local time, night window |
| `src/fxutil.h` | Glue between integers and libfixmath |
| `src/app_shell.c` | `pump status/params/set`, `cmnd …`, `sim …` |
| `Kconfig.pump` | All build-time constants, also used by the test |
| `cmake/check_no_float.cmake` | Fails the C3 build if our code or libfixmath uses floating point |
| `modules/wifi_prov` | Station + captive portal, adapted from hello_eink; its own Kconfig |
| `modules/wifi_prov_sim` | Its native_sim stub (the host's network) |
| `boards/esp32c3_supermini.*` | Pins (design.md §5.2), TMC2209 + step/dir on timer0, Wi-Fi, telnet |
| `sysbuild.conf`, `sysbuild/` | MCUboot: swap mode, signing key, console |
| `keys/` | The signing key (not in git) and its README |
| `scripts/release.sh` | Build, sign and publish a release |
| `tests/ota` | ztest: `ota_manifest.c` |
| `tests/control` | ztest: closed-loop test of `control.c` against a simulated reservoir (native_sim) |

The shared library `workspace/modules/libfixmath` is found through
`WORKSPACE_MODULES` (default `../../../modules` from this directory).

### Threads

| Thread | Priority (Kconfig) | Can block on |
|--------|--------------------|--------------|
| control (`ctl_task.c`) | `PUMP_CONTROL_PRIO` = 2 | nothing: spinlock copies, queue puts without waiting |
| net (`pumpnet.c`) | `PUMP_NET_PRIO` = 10 | sockets, DNS |
| store work queue (`persist.c`, `ota.c`) | `PUMP_STORE_PRIO` = 13 | flash (q̂, counters), reboot, update steps |
| image download (Zephyr `fota_http`) | `FOTA_HTTP_THREAD_PRIORITY` = 13 | sockets, flash |
| shell (serial, telnet) | lowest | anything |

The order is checked at build time.
- A broker or Wi-Fi outage stalls `net` and nothing else.
- Level edges queued while MQTT is down are dropped (and counted); the full
  state is republished on reconnect.
- A cycle that starts late is counted (`cycle_overruns` in STATE).
- The task watchdog resets the chip if a cycle does not finish within 3 s.

### Numbers

| Quantity | Type, unit |
|----------|-----------|
| flows | `int32_t` mL/h (`_mlh`); q̂ and its math in `fix16_t` mL/h |
| volumes | `int64_t` µL (`_ul`) accumulators, `int32_t` mL (`_ml`) tunables |
| gains (k_lo, ema_alpha ...) | `fix16_t`, Kconfig defaults in per-mille |
| times | `int64_t` ms (`_ms`), `int32_t` s (`_s`) |
| motor | `int64_t` microsteps, step interval in ns |
| hours (night window, UTC offset) | `int32_t` hundredths of an hour (`_ch`), shown as `22.50` |

## How the controller works

The code is `src/control.c`, and the same explanation is at the top of that
file. Default values are in brackets; all of them are runtime tunables
(`pump set`, MQTT), with defaults in menuconfig.

### The problem

The pump should run all the time, quietly, at the same flow as the condensate
coming in. That inflow `q_in` is unknown and follows the AC load (about
0.2–2 L/h). The reservoir has only two on/off sensors, **L** (low) and
**H** (high), with no level reading in between.

### q̂ and the saw-tooth

**q̂** is the controller's estimate of `q_in`, in mL/h. It is the only real
memory of the controller and is saved to flash. The pump flow is always a
multiple of q̂:

| State | Pump flow | Level |
|-------|-----------|-------|
| FILL | `k_lo` · q̂ [0.80] | rises slowly towards H |
| DRAIN, H dry | `k_hi` · q̂ [1.25] | falls slowly towards L |
| DRAIN, H wet | `k_hwet` · q̂ [2.0] | gets off H quickly |

```
          FILL k_lo·q̂           DRAIN k_hi·q̂               FILL
   H . . . . . . . . . . . /\ . . . . . . . . . . . . . . . . . . .
                         /    \
                       /         \
                     /              \
   L . . . . . . . / . . . . . . . . . \ . . . . . . . . . . . . . .
                 ^ L wet      ^ H wet ^ H dry    ^ L dry
                 |<-- rise -->|       |<-- fall ->|
```

With a correct q̂ the level drifts up and down between the sensors forever.
The motor only moves between two close speeds and never starts or stops.

### Every crossing measures the inflow

The water in the reservoir changes by what comes in minus what is pumped,
`dV/dt = q_in − q_pump`. Between the sensors there is a known volume
`V_LH` [65 mL, from the CAD]. Integrating over a crossing of duration `t`:

| Crossing | Balance | Inflow |
|----------|---------|--------|
| rise, L wet → H wet | `+V_LH = q_in·t − V_pumped` | `q_in = (V_pumped + V_LH) / t` |
| fall, H dry → L dry | `−V_LH = q_in·t − V_pumped` | `q_in = (V_pumped − V_LH) / t` |

- `V_pumped` is what the motor actually moved (microsteps → µL), not
  speed × time. Ramps and night caps during the crossing therefore don't
  matter.
- A rise is timed wet edge to wet edge and a fall dry edge to dry edge, so
  the sensor hysteresis and the 2 s debounce shift both ends equally and
  cancel.
- Crossings shorter than 20 s (`PUMP_MIN_MEAS_S`) are ignored as chatter.

Each measurement is blended into q̂ with an exponential moving average:

```
q̂ := q̂ + ema_alpha · (q_meas − q̂)        ema_alpha [0.3]
```

Each crossing removes 30 % of the error: q̂ is within ~12 % of a new inflow
after 6 crossings, and one odd crossing moves q̂ by only 30 % of its error.
q̂ is kept within `[q_min_mlh, q_hat_max_mlh]` [100, 3000 mL/h].

### Worked example

The AC now produces 1000 mL/h, but q̂ is still 800 mL/h.

1. **FILL** at 0.8 × 800 = 640 mL/h. The level rises at 360 mL/h and
   takes 65 / 360 h = **650 s** from L to H. The motor moved 115.6 mL.
   Measurement: (115.6 + 65) mL / 650 s = **1000 mL/h**.
   q̂ := 800 + 0.3 × 200 = **860**.
2. **DRAIN** at 1.25 × 860 = 1075 mL/h. The level falls at 75 mL/h and
   takes **52 min** from H to L. Measurement: again 1000 mL/h.
   q̂ := 860 + 0.3 × 140 = **902**.
3. The following crossings give 931, 952, 966, 977 … → 1000.

In steady state at 1 L/h, the level takes 19.5 min to rise and 15.6 min to
fall, so the speed swings between 800 and 1250 mL/h about every 35 min.
`k_lo` and `k_hi` closer to 1 mean smaller speed swings, but slower cycles
and fewer measurements.

### When a crossing fails

If the inflow changes a lot, the level turns around before it reaches the
other sensor. That is no measurement, but it is an inequality, and q̂ is
corrected at once:

| What happened | What it proves | Action |
|---------------|----------------|--------|
| FILL: L dries again after it had been wet | `q_in < k_lo·q̂` | q̂ := k_lo·q̂, keep filling, slower |
| DRAIN: H gets wet again after it had dried | `q_in > k_hi·q̂` | q̂ := k_hi·q̂, keep draining, faster |

### Too much water: escalation

There are only ~81 mL above H before the overflow (about 3 min at
1.5 L/h), so a wet H is handled quickly:

1. While H is wet, DRAIN pumps `k_hwet`·q̂ [2×], at least `q_safe_mlh` [3 L/h],
   with the fast ramp.
2. H still wet after `t_drain_s` [60 s]: q̂ ×= `boost_factor` [1.5], at
   most `max_boosts` [0] times.
3. Still wet: **EMERGENCY**, full speed
   (`q_emerg_mlh` [12 L/h], fast ramp) until L is dry. The fall measured
   there is blended into q̂ as usual.
4. Still wet `t_fail_s` [45 s] at full speed: the pump cannot move water
   (hose, motor, clog), so **problem** turns on in Home Assistant, and the
   buzzer sounds.

### No water: IDLE

In FILL with L dry, the motor stops (**IDLE**) after `v_below_l_ml`
[35 of the 60 mL below L] has been pumped, or after `t_idle_s` [10 min],
whichever comes first. That means the AC is off. Stopping avoids drawing air
and gurgling. q̂ ×= `idle_factor` [0.7], and the pump restarts in FILL when
L is wet again.

### Then dry it out: DRY

Water left standing grows algae, and there is no strainer (it would clog).
So once IDLE has lasted `t_dry_delay_s` [1 h] **outside the night window**,
the pump runs **DRY**: `v_dry_ml` [60 mL, more than is left, so the end is
air] at `q_dry_mlh` [1.5 L/h], about 2.5 min. The conical floor brings
everything to the pickup's sump, and the box stays empty and dries until the
AC runs again.

- The last millilitres gurgle, so DRY waits for the night window (night
  schedule or `quiet`) to end, and stops if it starts. **Set the night
  schedule**, or a dry-out can run at any hour.
- Once per dry spell: L wet again re-arms it.
- If L gets wet during DRY, the AC is back: FILL as usual. q̂ is not touched.
- `v_dry_ml 0` turns it off.

### A stuck sensor: the guard

Either sensor may stick in either state without an overflow, as long as the
pump works and the inflow stays below `q_in_max_mlh` [2 L/h]. While L is wet, the
controller tracks the **highest level the water could have**: the largest inflow
coming in, and a pump that moves only `k_guard` [0.8] of what it believes. H is
not needed for it.

- FILL ends when that bound reaches `v_fill_max_ml` [15 mL], so **H is seldom
  reached** and the level moves in a narrow band above L.
- In DRAIN the flow rises smoothly as the bound approaches the lid. It also
  rises when DRAIN lasts longer than 2 min, because gulps can fool the bound.
- q̂ is measured over whole cycles, L wet edge to L wet edge: the level is the
  same at both ends, so `q_in = V_pumped / t`.
- `q_in_max_mlh 0` turns the guard off (the old saw-tooth between L and H).

| `fault` | How it is found | Then |
|---------|-----------------|------|
| `mismatch` | L dry + H wet | `q_safe_mlh` until it is known which one lies |
| `low_stuck_dry` | H dried, L never got wet | runs on H alone, stops when surely empty |
| `low_stuck_wet` | L wet after a full reservoir was pumped at full speed | same |
| `high_stuck_wet` | H wet after pumping below it, L dry and not flickering | H ignored, runs on L alone |
| `high_stuck_dry` | four H checks in a row failed, or the float rose and H saw nothing | the guard already covers it |
| `float_stuck_wet` | float up after a full reservoir was pumped | float ignored |

**H check**: once per `t_h_check_s` [24 h], by day, one FILL runs with the pump
stopped so the water must reach H. It obeys the guard, so it only finishes with
q̂ above ~1.5 L/h. In dry weather a dead H can stay unreported (it is
still safe). After repairing H, send `SensorCheck`.

**Not covered**: L and H broken together (except both wet or both flickering)
needs the float; both dry does not even raise an alarm. A dead pump can only be
reported. Large random gulps can overflow the box: 20 mL each is too much at
1.5 L/h, 10 mL if H is dead. The tested limits are in
[design.md §6.3](../docs/design.md#63-exceptions).

**A flickering sensor** (loose wire) is safe, but `Sensor fault` turns on and off
with it, hundreds of times a day if it is L. Give the notification in Home
Assistant a rate limit.

**Overflow float** (`float_fitted` [off], GPIO3, design.md §4.9): full speed and
`OVERFLOW` at once, whatever L and H say.

**AC hint** (`AcState`): cooling with no water seen for `t_ac_dry_s` [30 min]
turns `ACDRY` on and pumps gently (`blind`, `q_blind_mlh`). Off shortens the
dry-out delay to `t_dry_ac_off_s` [10 min]. It never stops the pump, and it is
forgotten after 10 min without news.

The other cases (an impossible sensor pair, the night cap) are in
[design.md §6.3](../docs/design.md#63-exceptions).

### Why q̂ is fixed point

The C3 has no FPU, so there is no float. q̂ and the gains are libfixmath
`fix16_t` (Q16.16, saturating operations), and the pump gets whole mL/h.
q̂ keeps a fraction of a mL/h on purpose. In whole mL/h,
`0.3 · (q_meas − q̂)` rounds to 0 once the error is below ~2 mL/h, and the
average would stop short of the measurement; the ztest caught this.

## Build

In the dev container (`zephyr_container`, image with Zephyr v4.5.0):

```sh
cd /workspace/projects/peristaltic_pump/firmware
west build --sysbuild -b esp32c3_supermini -d build-esp32c3_supermini .   # the pump: MCUboot + app
west build -b native_sim        -d build-native_sim .          # simulator
west build -d build-esp32c3_supermini -t menuconfig            # every constant
west flash -d build-esp32c3_supermini
```

or with the workspace helper, which also flashes and debugs MCUboot projects:
`zephyr-project.sh set /workspace/projects/peristaltic_pump/firmware`, then
`build` and `flash`. Both need the signing key in `keys/` (keys/README.md).
**Never write an image at 0x0 by hand**: that is where MCUboot lives.

If the build stops at *"Blob … missing. Update with: west blobs fetch
hal_espressif"*, the image was built with a blob download dropped (pcut's
network). Rebuild the image (the Dockerfile now fails on that), or fetch the
blob once in the container.

Controller test (ztest, simulated time: 31 tests): every stuck or flickering
sensor under many loads, in every state, at night, and with water in even and
random (Poisson) gulps. Builds, then runs 8 tests at a time, ~90 s:

```sh
sh tests/control/run.sh
```

One alone: `./build-test/zephyr/zephyr.exe -test=control::test_steady`. The random
gulps are pseudo-random with fixed seeds, so every run is the same.

`tests/ota`: `west build -p always -b native_sim -d build-test-ota tests/ota`, then
run its `zephyr.exe`.

## TMC2209 diagnostics

Shell only, on the device. Nothing here changes how the motor runs.

| Command | What |
|---------|------|
| `tmc status` | chip version, error flags, pin levels, position in the sine table |
| `tmc write-test` | one harmless register write, and checks that the driver counted it |
| `tmc scan` | looks for the driver at all four addresses (MS1/MS2 not low) |

`scripts/board_check.py [/dev/ttyACM0]` uses them to check the whole soldered board
over USB, without a motor: see
[electronics.md §9](../docs/electronics.md#9-bring-up-do-it-in-this-order).

## First setup of the pump

1. Power it up. With no Wi-Fi stored it opens an open AP **`Condpump-XXXXXX`**.
   Join it; the setup page opens by itself, or go to http://192.168.4.1.
2. Enter the Wi-Fi network, and the MQTT broker (host or IP, e.g. Home
   Assistant's Mosquitto add-on), port, user, password, and optionally the
   topic. Save.
3. The pump appears in Home Assistant as **Condensate pump**
   (Settings → Devices → MQTT).

To change things later:
- reopen the portal by holding the button 5 s, or with `WifiConfig 2`;
- or use the MQTT commands or the shell (USB, or `telnet <ip>`).

If the stored network is unreachable at boot (the router is still starting
after a power cut), the portal opens for 5 minutes, then the pump retries the
network, and so on forever.

## MQTT

Tasmota layout; `<t>` is the topic, by default `condpump_<last 3 MAC bytes>`.

| Topic | Content |
|-------|---------|
| `tele/<t>/LWT` | `Online` / `Offline` (retained, last will) |
| `tele/<t>/SENSOR` | pump telemetry JSON. Sent on change (at most 1/s), and every `TelePeriod` s |
| `tele/<t>/STATE` | uptime, RSSI, IP, version, time, every `TelePeriod` s |
| `stat/<t>/LOW` `HIGH` `PROBLEM` `SFAULT` `HOSE` `MANUAL` `NIGHT` | `ON` / `OFF`, retained, every edge, in order |
| `stat/<t>/OVERFLOW` `ACDRY` | the same: float up / AC cooling without water |
| `stat/<t>/STATE` | `idle` / `fill` / `drain` / `emergency` / `sensor_fault` / `dry` / `blind` |
| `stat/<t>/PARAMS` | all tunables, retained |
| `stat/<t>/OTA` | firmware versions and update progress, retained |
| `condpump/firmware` | the release on offer, retained; the pump subscribes |
| `cmnd/<t>/<Command>` | a command; the answer goes to `stat/<t>/RESULT` |

### Home Assistant automations

Replace the entity ids and the topic. The second one is what really stops the
water when the pump dies; `unavailable` covers a dead ESP32 or Wi-Fi.

```yaml
- alias: Tell the pump what the AC does
  triggers:
    - trigger: state
      entity_id: climate.lg_ac
    - trigger: time_pattern
      minutes: "/2"
  actions:
    - action: mqtt.publish
      data:
        topic: cmnd/condpump_a1b2c3/AcState
        payload: "{{ states('climate.lg_ac') }}"

- alias: Pump alarm turns the AC off
  triggers:
    - trigger: state
      entity_id:
        - binary_sensor.condensate_pump_problem
        - binary_sensor.condensate_pump_overflow_float
      to: "on"
    - trigger: state
      entity_id: binary_sensor.condensate_pump_problem
      to: unavailable
      for: "00:05:00"
  actions:
    - action: climate.turn_off
      target: {entity_id: climate.lg_ac}
```

`Sensor fault` and `Cooling without water` deserve a notification, not a stop.

### Commands

Same set over MQTT and in the shell, case-insensitive; no payload = query:

```
mosquitto_pub -t cmnd/condpump_a1b2c3/k_lo -m 0.85
uart:~$ cmnd k_lo 0.85
{"k_lo":0.850}
```

| Command | Payload | |
|---------|---------|---|
| `Status` | | everything (SENSOR + STATE) |
| `Params` | | all tunables |
| *any tunable* | value | e.g. `k_lo 0.85`, `night_cap_mlh 500`, `quiet on` (`pump params` lists them) |
| `TelePeriod` / `Timezone` | s / h | aliases of `tele_period_s` / `tz_h` |
| `Manual` | `<mL/h> [s]` | fixed flow, default 600 s (an emergency still overrides it) |
| `Auto` | | back to automatic (also aborts a calibration) |
| `Purge` | `[s]` | 3 L/h for 60 s |
| `Calibrate` | `[rev]` | turn 20 revolutions into a measuring cup, then stop |
| `CalibrateMl` | `<mL>` | sets `v_rev_ml` from what the cup collected |
| `HoseReplaced` | | reset the hose revolution counter |
| `AcState` | `cool` `dry` `off` `heat` `fan_only` `auto` | the AC mode, repeated by HA (below) |
| `SensorCheck` | | check the high sensor again, after a repair |
| `TestAlarm` | `[s]` | beep |
| `Save` | | store q̂ and the counters now |
| `MqttHost` `MqttPort` `MqttUser` `MqttPassword` `Topic` | value | MQTT reconnects by itself |
| `Discovery` | `0`/`1` | HA discovery on / off (off removes the entities) |
| `DiscoveryPrefix` | | default `homeassistant` |
| `NtpServer` | host | default `192.168.100.1`, the IoT network's gateway (it has no internet) |
| `SSId` / `Password` | value | Wi-Fi, applied at the next restart; `Password -` = open network |
| `WifiConfig` | `2` | reboot into the setup portal |
| `Upgrade` | | firmware versions and update state |
| | `1` / `2` / `0` | install the release on offer / install without waiting for low water / cancel |
| `Restart` | `1` | reboot |
| `Time` | | local time |
| `Backlog` | `cmd pl; cmd pl; …` | several at once, e.g. `Backlog SSId home; Password x; Restart 1` |

### Home Assistant

64 entities on one device (61 before the 3 dry-out tunables):

- **Graphs**: pump flow, commanded flow, rotor speed, condensate inflow (q̂),
  last measured inflow. All have state class `measurement`, so HA keeps
  long-term statistics too.
- **Level low / Level high**: moisture binary sensors fed by the edge topics,
  so the history bar shows every wet/dry transition.
- **Water pumped** (L, `total_increasing`): can feed HA's water dashboard.
- **Alarms**: problem, sensor fault, hose worn. *Problem* is the trigger for
  the AC shutdown automation.
- **State and modes**: controller state, manual override, night cap active,
  hose revolutions and wear.
- **Buttons**: purge, calibrate, hose replaced, automatic mode, test alarm,
  restart.
- **Configuration**: every tunable (as numbers), and switches for night
  schedule and quiet now.
- **Firmware**: an update entity with progress and an Install button.
- **Diagnostics**: RSSI (with the STATE JSON as attributes), uptime, IP,
  boosts, emergencies, and raw sensor inputs (disabled by default).

Night mode: set `night_cap_mlh`, then either turn on *Night schedule* (with
*Night start* / *Night end* local hours, `tz_h` = −3) or toggle *Quiet now*
from an HA automation. The emergency speed is never capped.

### Security

There is no authentication beyond the broker's own: anyone on the LAN can use
the telnet shell and the `cmnd` topics, just as with Tasmota. Give the broker a
user and password, and keep the pump off untrusted networks. MQTT is plain TCP.

Firmware images are the exception: whoever controls the broker can offer one,
but MCUboot only boots images signed with our key, and the pump refuses
versions older than the running one.

## Firmware updates

MQTT announces the release and starts the update; the image itself comes over
plain HTTP, with Zephyr's `fota_http` library, into MCUboot's spare slot. (Not
over MQTT: nothing standard exists for that in Zephyr, and it would need a
server of our own to cut the file up. Tasmota's `OtaUrl` + `Upgrade` work the
same way.)

```
scripts/release.sh   build, sign, copy to Home Assistant's www folder,
                     publish {version, url, sha256, summary} (retained)
Home Assistant       "Update available" -> Install = cmnd/<t>/Upgrade 1
pump                 download into slot1, check SHA-256 and version
                     wait until L is dry (after 1 h, H dry is enough)
                     mark slot1 for a test boot, reboot
MCUboot              check the signature, swap slot1 <-> slot0
new firmware         2 min up + MQTT connected -> confirmed
                     any reset before that -> MCUboot swaps back, and
                     HA shows "Update to x.y.z was rolled back"
```

- The reservoir keeps filling while MCUboot swaps the images with the pump
  stopped. Hence the wait for its lowest point. No reboot during a fault, an
  emergency or a manual run either.
- `Upgrade 2` skips that wait. Use it if a wrong sensor setting keeps the pump
  in a fault, which would otherwise block the very update that fixes it. Watch
  the water.
- A broker or Wi-Fi outage never causes a rollback by itself; the image just
  stays unconfirmed. A power cut in that state does.

### Once, before the first release

1. The signing key must be in `keys/`. Its backup is in KeePass, entry
   "Key Firmware Peristaltic Pump" (keys/README.md).
2. Home Assistant needs a `www` folder in its configuration folder (ours has
   one). If you create it, restart Home Assistant. It serves that folder at
   `/local/`, without a login.
3. `cp scripts/release.env.example scripts/release.env` and fill it in. The
   pump only speaks plain HTTP, so use Home Assistant's LAN address
   (`http://172.30.0.22:8123/local` here), not `https://hass.tutu.eng.br`,
   whose TLS is added by Cloudflare and Traefik on the way in from outside.
4. Put the broker's login in `~/.config/mosquitto_pub` (mode 600):
   `-u <user>` and `-P <password>`, one per line.
5. Let the pump's network reach Home Assistant. pfSense, Firewall -> Rules ->
   LAN_IOT: pass, TCP, from the pump's address, to 172.30.0.22 port 8123. To
   see whether it is needed: from a phone on that Wi-Fi, open
   http://172.30.0.22:8123. `release.sh` cannot check this; it downloads the
   image from the machine it runs on.
6. Flash the pump once over USB. The flash layout is frozen from then on; the
   build fails if a Zephyr upgrade moves it (`src/ota.c`).

### Each release

1. Bump `VERSION` (`PATCHLEVEL` or `VERSION_MINOR`, never `VERSION_TWEAK`).
2. `scripts/release.sh "What changed"` on the host.
3. Press Install in Home Assistant.

A bad release: `scripts/release.sh --withdraw`. Pumps already running it need a
fixed release with a **higher** version, since older ones are refused.

### Tested, and not

On native_sim with Mosquitto and Home Assistant 2025.10 in containers: install
from Home Assistant, waiting for low water, progress, cancel, forced install,
wrong SHA-256, wrong version in the image, 404, invalid manifest, rollback
report, confirmation. **MCUboot itself has not run on the C3 yet.** On the
bench, check:

- an update end to end, and a reset during the test boot (must roll back);
- how long the swap keeps the pump stopped (about 3 min of margin at
  1.5 L/h with H dry);
- the motor during a download: flash erases stall the C3's only core for tens
  of ms at a time, so steps may be uneven.

## Simulator

```sh
./build-native_sim/zephyr/zephyr.exe -uart_stdinout --flash=sim-flash.bin
```

The reservoir has the CAD volumes (60 mL below L, 65 mL L→H, 81 mL above H)
and the simulated pump moves 85 % of what the firmware believes, as an
uncalibrated V_rev would. Try:

```
pump status
sim inflow 1500        # condensate inflow, mL/h
sim volume 150         # put the level above H
sim dead 1             # hose slipped: motor turns, no water moves
pump params
pump set k_lo 0.85
cmnd Manual 3000 60    # 3 L/h for 60 s, then back to automatic
```

The network is the host's (offloaded sockets), so MQTT works against any
reachable broker: `cmnd MqttHost <broker>`. How M2 was tested on pcut:

- `eclipse-mosquitto:2` and `home-assistant:stable` ran on a private docker
  network, with the MQTT config entry pre-seeded in `.storage`;
- HA registered all 60 entities;
- its recorder had the level edges, the state transitions and the flow ramps.

## Before the first run on the pump

- **Sensor polarity [TBC Q2]**: the overlay assumes NPN normally-open
  sensors (wet = low, `GPIO_ACTIVE_LOW`). Check `pump status` with a sensor in
  and out of water; flip the flag in `boards/esp32c3_supermini.overlay` if it
  reads backwards.
- **Direction**: if the rotor turns the wrong way, add `invert-direction;`
  to `pump-motion` in the overlay (or swap one coil pair).
- **V_rev**: `Calibrate 20` (HA button) into a measuring cup, then
  `CalibrateMl <mL>` (HA number *Calibration volume*).
- **Current**: set the TMC2209 VREF pot first (electronics.md §7).
- **Reset what the bare-board test learned**: the first run (below) had the
  level inputs floating, so q̂, the pumped total and the hose counter in flash
  are fiction. Erase the settings or reflash with the storage partition wiped
  before the pump goes into service.
- **Still untested on the C3**: the hardware watchdog as a deliberate test, an
  update end to end ("Tested, and not" above), and everything with the TMC2209
  and the sensors attached. The DRAM use was 85 % with Wi-Fi and updates,
  before the socket budget below was raised; not re-measured.

### First run on a bare C3 SuperMini (2026-12-18)

USB only, nothing attached. Flashed with `zephyr-project.sh build` / `flash`.

- **Worked**: MCUboot boots and chain-loads slot0 (image confirmed); NVS
  settings; the control loop (it ran on the floating level inputs); the
  portal; Wi-Fi STA on the house network; NTP; MQTT to the house broker; HA
  discovery (61 entities) with `LWT Online`, `stat` and `tele` on the broker.
- **Fixed in `boards/esp32c3_supermini.conf`**:
  - `CONFIG_ESP32_PHY_MAX_TX_POWER=10`. At the default 20 dBm the portal AP
    was invisible to a phone: a known SuperMini weakness (chip antenna, small
    LDO). If the signal is weak in the wall, this is the first knob.
  - `CONFIG_ZVFS_POLL_MAX=8`, `NET_MAX_CONTEXTS=12`, `NET_MAX_CONN=14`. With
    the default poll array of 4, Zephyr's socket-service thread refuses to
    start: the portal's DHCP server never answers (phones stay at "obtaining
    IP address") and telnet fails at boot with `Failed to register socket
    service, -5`. Zephyr's own error says so, but `NET_LOG` is off in this
    build. native_sim offloads sockets and cannot show it.
- **Open: `Restart 1` crashes** (see below).

### Known bug: `Restart 1` crashes instead of rebooting

Seen twice on the C3 (serial shell, `cmnd Restart 1`), not on native_sim:

```
<err> os:  mcause: 2, Illegal instruction
<err> os:   mtval: 0      mepc: 00000000      ra: 4038bc3a
<err> os: >>> ZEPHYR FATAL ERROR 0: CPU exception on CPU 0
<err> os: Current thread: 0x3fcc1210 (logging)
<err> os: Halting system
rst:0x7 (TG0WDT_SYS_RST) ... PRO CPU has been reset by WDT.
```

- About 1 s after the command, the **logging thread** jumps to address 0.
  The return address resolves (`addr2line` on that build's `zephyr.elf`) to
  `spi_flash_chip_generic_write()` in hal_espressif
  (`components/spi_flash/spi_flash_chip_generic.c:347`). So the crash
  happens **during a flash write**, not in `sys_reboot()`.
  `restart_handler()` in `src/persist.c` starts with `save_now()`, which
  writes q̂ and the counters to NVS from the `store` work queue.
- Leading hypothesis, unverified: while the flash is being written, the C3's
  cache is off, and another thread, here `logging`, runs code or reads data
  that lives in flash. The crash register dump also reads like a context that
  is half valid.
- Against it: the `SSId` and `Password` commands just before each crash wrote
  NVS from the shell thread without trouble.
- If the hypothesis is right, **any `Save`, and the periodic save, can hit
  it**, not only `Restart`. That makes it a pump bug, not a reboot cosmetic.
- The device still comes back, through the timer-group watchdog after
  `Halting system`. The settings written by the earlier commands survived. The
  reset reason is a WDT reset, not a software reset, so the `Restart` reboot
  counts as a crash in anything that tallies them.
- It also affects every path through `app_restart()`, such as `WifiConfig 2`,
  and likely the reboot after an update. Untested.
- **To do**: reproduce with `cmnd Save` (flash write without the reboot),
  then with logging deferred or disabled around the write, and check which
  of the app's code and rodata the log path touches with the cache off.
