# Peristaltic condensate pump — context notes

A quiet, slow, continuously running peristaltic pump that replaces a noisy
Masterflow 20 condensate lift pump. The pump serves a 12k BTU LG split AC in
Curitiba and lifts the water about 40 cm. It is installed in the wall recess
behind the AC indoor unit.

## Where things are

- `first_prompt.md`: the original brief from the user, in their own words.
  Read it for intent.
- `docs/design.md`: **the design document and single source of truth**. It
  holds the requirements, sizing, mechanical, electronics and control strategy,
  the HA entities, and the decided and open questions (section 11). Update it,
  plus its change log, whenever something is decided or measured.
- `docs/test_procedure.md`: bench tests for the finished prototype (nothing run yet).
- `sensor_dimensions.png`: drawing of the non-contact capacitive level sensor.
- `pump_dimensions.png`: drawing of the Masterflow 20 (low resolution, values
  read in design.md §4.6).

## State (2026-12-20)

- Phase: **prototype v1 fully designed. The pump head was printed before the
  NEMA 17 redesign and is reused** (cad/README.md "Reusing the pump head
  …": add 4 skirt inserts by hand, ears optional; reprint the lower rotor
  only if the old one does not fit the shaft). Firmware M1 + M2
  done**: local control, simulator, shell, and Wi-Fi portal, MQTT + HA
  discovery, Tasmota-style commands and night mode. It builds for the C3 and
  native_sim; M2 is tested on native_sim against Mosquitto and HA. **M2.2 adds
  MCUboot + OTA**, tested the same way. Design doc v0.24.
  - **2026-12-20 redesign** (design.md v0.20): NEMA 17 motor, the "brick",
    no strainer + daytime dry-out. See the bullets below.
  - CAD (`cad/`): pump head, reservoir, and the electronics housing on the
    pump's back wall.
  - Electronics: `docs/electronics.md`. Since 2026-12-18 the board is a
    **10 × 10 cm breadboard-style board cut to 82.8 × 55.9 mm**
    (`docs/electronics/board.jpeg`). Each half: outer bus pair, skipped hole,
    5-hole strip, centre pair, strip, skipped hole, inner pair. The halves are
    **6.6 mm apart (off-grid)**, so no part spans them. The two lines of a pair
    are separate tracks. Both outer pairs are cut off: 28 hole columns A–AB
    × 22 rows. The user bought it to replace the 5 × 7 cm stripboard,
    because it is easier to solder.
    - **Re-routed 2026-12-28 to the user's rules; keep them**: no wire,
      bridge or cut on the copper side; one lead per hole; jumpers easy to
      see (straight, none crossing); the user must always know which pads to
      solder. 21 jumpers. 19 V stays in the right half; rails F/W GND, G/V
      3V3, M +5 V. New row = old row + 2.
    - The user **already soldered a board to the previous layout** and may save
      it: `docs/electronics/old_board/`, with **`debug_guide.pdf`** (every
      drawing with net names). They soldered the last old version (commit
      307416a, buck IN+ in I10). Same nets, firmware and box; hole names and
      J2 order differ. Ask which board they mean before naming a hole.
      Generator: `python3 cad/old_board/debug_guide.py` (~10 s); its
      `layout.py` is frozen. There, holes have a dash (D-1), parts do not (D1).
    - It is laid out hole by hole in `cad/stripboard.py` (name kept): the
      data and the checker, which enforces those rules. Run
      `python3 cad/stripboard.py` after any change; it also redraws
      **`docs/electronics/soldering_guide.pdf`** (`cad/solder_guide.py`), the
      document the user solders from.
    - Columns have real positions (`X(c)`, the gaps included); bodies are
      in X units. The ESP32 and the TMC2209 each straddle their half's
      centre pair.
    - **JP1** (C2–C3) is the ESP32's 5 V jumper: pull it to debug over
      USB with the motor energized (USB and buck never meet).
    - J1 (PSU) and J3 (sensors) are 5.08 mm screw terminals; J2 (motor) is a
      4-pin 2.54 mm header, 1B 1A 2A 2B from the bottom.
    - Since 2026-12-20 the box is
      103.8 × 35 × 86.7 mm, part of the **brick** (design.md §4.8): PSU and
      sensor cables come up through the **floor** (zip-tie posts), the motor
      cable through aligned back-wall slots from the skirt, USB-C through the
      floor. The board sits at the top with 21.8 mm free under it.
      Lid-screw pillars at z −35 and 37.5 on both sides, so the side gaps
      stay free for wires.
  - **The brick**: `pump_skirt` (open-bottom shell, printed deck-down) hides
    the motor under the base: 4 × M3 × 10 up into base-corner inserts, vent
    slots, and the pump's drain hole continues through it. Box bolts with 4 ×
    M3 × 8 (2 pump, 2 skirt). 4 TPU feet (`foot_tpu`). It **sits loose** in
    the recess like the Masterflow (user, 2026-12-20): no ears, no motor
    damper (a damper would move the rotor against the track).
  - LEGO-style assembly instructions: `docs/assembly/`, as a PDF and PNG
    pages.
- Build everything with `cad/build.sh` (headless FreeCAD, ~2 min). It
  regenerates the STL/STEP/FCStd files and previews, runs the interference
  checks, makes the perfboard drawing, re-renders the instructions and rebuilds
  the PDF.
  - Edit dimensions only in `cad/params.py`, except the board layout, which
    lives in `cad/stripboard.py`. `params.PCB_PARTS` is derived from it, and
    the housing openings follow it.
- GUI-only work (colours, saved camera, instruction renders) needs a **desktop
  session**: the AppImage forces the xcb platform, and Qt's `offscreen` one has
  no OpenGL. `build.sh instructions` stops with an error without one. In GUI mode `print()` is
  invisible, so those scripts log to `cad/out/.*.log`.
- Camera direction: set it through `guiutil.set_view` (Coin orientation).
  `setViewDirection` does not work there because of the view animation.
- CAD facts that are easy to forget:
  - each roller = **2 stacked 608** (14 mm), because the hose is wider than
    one bearing;
  - the motor interface is part of the lower rotor disc, with `stock` and
    `nema17` variants;
  - there are 3 track inserts (gaps 2.4 / 2.6 / 2.8);
  - the reservoir has a dip-tube pickup through the lid, **no strainer**
    (user: it clogs with algae), a **2° conical floor to a Ø11 × 1.5 sump**
    under the 45°-cut hose end (below L 60 mL), sensors at 13 / 24 mm, and
    **~3 min overflow margin**.
  - **Optional overflow float** (2026-12-22, `cad/overflow.py`, design.md
    §4.9): the lid has a pad + hole, closed by `overflow_blank`. Styrofoam
    float, magnet, Hall switch (a reed cannot work with 6.5 mm of travel). The user
    has not decided to fit it: board not wired; in the firmware it is
    optional and off (`float_fitted`).
  - **Sensors are screwed on by their own ears** (2026-12-20, Q18): body
    13.8 × 22.1 × 7.1, ears on the sensing face, 1.4 thick, Ø3.5 at 21 mm.
    M3 × 6 into inserts pressed from outside into blind teardrop bosses.
    No clip, no height adjustment: the cup-test trip height (Q15,
    `SENSOR_SENSE_FROM_BOTTOM`, 12 assumed) is needed before printing.
- CAD assumptions to verify on the bench: the NEMA 17 shaft flat (4.5 mm,
  ≥ 15 mm long, `NEMA17_FLAT_L`; 0 = round), the heat-set insert hole sizes,
  and the sensor trip line.
- Measured so far: **bearings 608 confirmed**; **driver: 16-pin StepStick
  with micropot**.
- **Motor (2026-12-20): NEMA 17 42HS40-1204** (`motor/README.md`, listing
  pictures saved there): 1.2 A, 2.5 Ω, 5 mH, 0.45 N·m, 40 mm body, Ø5 × 24
  shaft. The old 39 mm motor was **unipolar** (unusable). Run 0.8 A RMS
  (VREF 1.13 V), ≤ 1.0 A. The user first quoted a "2 A, 48 N·cm" listing;
  the saved page is the 1.2 A variant. `MOTOR = "nema17"`, rotor
  `pump_rotor_lower_nema17` (D-bore over the flat only, 1 × M3 × 12 grub).
- Nice to have: the rest of Q2 (supply range, model, wire colours), driver
  pin labels (Q11). **Q15 (sensor trip height) blocks printing the
  reservoir.**
- **Sensor output measured (Q2, 2026-12-18)**: high = dry, low = wet at a
  5 V supply (PNP-NC or push-pull, not NPN). Interface: 10k series, 20k to
  GND, 100 nF, **no pull-up** (RPL/RPH removed). Firmware `GPIO_ACTIVE_LOW`
  is correct.
- **The wall stays closed for now** (Q10 deferred). The envelope baseline is
  the Masterflow **square reservoir**, about 87 × ~78 × 42 mm (48.5 mm with
  the spigot); see design.md §4.6. The pump head is a separate block joined
  only by the hose.
- Firmware (`firmware/`, README there), on **Zephyr v4.5.0**:
  - **DRY state (2026-12-20)**: after IDLE lasts `t_dry_delay_s` (1 h)
    outside the night window, pump `v_dry_ml` (60) at `q_dry_mlh` (1500) so
    the reservoir dries (algae). Once per dry spell; L wet → FILL; night →
    abort. `v_below_l_ml` default 50 → 35 (below L is now 60 mL). 3 dry-out
    ztests. HA state enum has `dry`.
  - Follows `workspace/docs/firmware-guidelines.md` (outer repo):
    - init-only `main.c`;
    - the control thread `ctl_task.c` runs a 100 ms `k_timer` cycle: inputs →
      compute → actuate → publish;
    - **no float**: integers in units plus libfixmath `fix16_t`, from the
      shared `workspace/modules/libfixmath`. The C3 build fails on any float;
    - every constant in `Kconfig.pump`.
  - `control.c` is a pure function. Its closed-loop test is a ztest:
    `west build -p always -b native_sim -d build-test tests/control &&
    ./build-test/zephyr/zephyr.exe`. Run it after any control change; faster, in
    parallel: `sh tests/control/run.sh` (31 tests, ~90 s).
  - Build in the container: `west build -b native_sim`, or for the pump
    `west build --sysbuild -b esp32c3_supermini` (MCUboot; a plain C3 build is
    refused on purpose).
    The simulator runs with `zephyr.exe -uart_stdinout` and the `sim …`
    commands.
  - Pin plan (design.md §5.2): STEP 7, EN 21, UART TX 5 / RX 10, level 0/1,
    button 4. **TMC DIR is strapped to GND** on the board. GPIO6 is spare. `dir-gpios` points at unwired
    GPIO20 only because the driver requires it.
  - M2 is done (design.md §6.5, firmware/README.md). Rule: the control loop
    (`main`) never blocks. Observers only get `app.h` (spinlock snapshot,
    event queue without waiting), and flash writes and reboots go to the `store`
    work queue. Keep it that way.
  - OTA (M2.2, firmware/README.md "Firmware updates"): MQTT announces, HTTP
    downloads (Zephyr `fota_http`, HA's `www` folder), `scripts/release.sh`
    publishes. State machine in `ota.c`, decisions in `ota_manifest.c`
    (`tests/ota`).
    - The signing key `firmware/keys/*.pem` is gitignored and is **not**
      hello_eink's. Backup: the user's KeePass, entry "Key Firmware Peristaltic
      Pump". Restore it from there, never regenerate it.
    - The flash layout is frozen by a `BUILD_ASSERT` in `ota.c`.
    - HA's update schema rejects unknown JSON keys: status text goes in
      `release_summary`.
    - The house (`ssh pfsense`, `/mnt/nvmepool/docker/ARCHITECTURE.md`): HA is
      172.30.0.22 (plain http on 8123 inside the LAN), Mosquitto 172.30.0.43
      (login needed). The IoT Wi-Fi, 192.168.100.0/24, has no internet: NTP is
      its gateway, 192.168.100.1. The HA container on pccasa is **not** the
      real one. `scripts/release.env` (not in git) holds these values.
    - MCUboot boots on the real C3 (2026-12-18); an update end to end is still
      untested. Bench checks are listed in the README.
  - First run on a bare C3 (2026-12-18): portal, Wi-Fi, NTP, MQTT and HA
    discovery work. The C3 needs TX power 10 dBm and `ZVFS_POLL_MAX=8` (board
    conf); native_sim cannot show either. **Open bug: `Restart 1` crashes in
    a flash write** (firmware/README.md "Known bug"); the watchdog recovers.
    The bench unit is on the `tutu` Wi-Fi for now; production goes to
    `tutu_iotezia`. Its flash holds fake q̂ and counters from floating level
    inputs. M3 (TMC2209 UART) is next.
  - Testing MQTT on pcut (containers removed after the test, easy to recreate):
    - put the dev image (with `sleep infinity`), `eclipse-mosquitto:2` (named
      `pumpmqtt`, run with `-c /mosquitto-no-auth.conf`) and
      `home-assistant:stable` on one docker network;
    - HA's config, with the MQTT entry pre-seeded, is in `~/pumptest/ha`;
    - native_sim uses offloaded sockets, so `cmnd MqttHost pumpmqtt` just
      works. Check the result in HA's `.storage/core.entity_registry` and the
      `states` table of `home-assistant_v2.db`.
- **Stuck sensors (2026-12-22, design.md §6.3, firmware/README.md)**: the user
  requires either sensor to be safe stuck in either state. `control.c` has a
  worst-case level guard (`v_max_ul`, `q_in_max_mlh`, `k_guard`) that never relies on
  H. Keep it that way: every change must pass `test_stuck_*`, `test_slugs_*` and
  `test_fault_*`. The H check obeys the guard too. 2026-12-28: gulps (even, Poisson),
  flicker and faults in every state simulated; a wrong "stuck" verdict must never
  stop the pump for good. Limits: design.md §6.3. Optional float (`float_fitted`, GPIO3) and `AcState` hint are in. Not tested on
  hardware or against a real HA yet.
- **Overload (2026-12-28, design.md §3.1, §6.3)**: the first condensate estimate was
  too low; a humid start gives 3–4 L/h for about an hour, 5.2 L/h at most.
  Good sensors hold up to 6 L/h, a failed H only up to `q_in_max_mlh` (2 L/h).
  Simulation says 4500; the user wants **no firmware or setting changes** until
  they have tested the pump.
- Next steps:
  1. The user prints the skirt and feet, tests the pump head (torque test,
     choose the gap insert), does the sensor cup test (Q15), then prints
     the reservoir (watertightness). Feed the results back into
     `params.py` and design.md.
  2. The user cuts and solders the board (docs/electronics/soldering_guide.pdf).
     Still [TBC]: rails F/G and V/W must not beep together, does the motor
     cable have a 2.54 mm plug for J2, the SuperMini row
     spacing (15.24 assumed)
     and USB offset, the buck's max input voltage. Confirmed on
     2026-12-01: SuperMini 5V row on the right (USB up), TMC2209 "V985" EN
     top-left. Buck (from the user, 2026-12-18): 21 × 16.7 mm, top view IN
     left, OUT right, + on top, IN+ level with OUT+; steps IN+→OUT+ 7,
     IN+→IN− 5, OUT+→OUT− 6. The user counts "N holes apart" as N empty
     holes between; "OUT± 6 holes" was taken as 6 steps (7 can't fit 16.7 mm).
  3. Firmware M3: TMC2209 UART (current, StallGuard, DRV_STATUS → HA).
  4. On the bench: rotor direction, V_rev calibration
     (firmware/README.md).

## Decisions already made by the user (don't re-ask)

- Reservoir: new, 3D printed.
- Hose: the 4×7 silicone hose runs continuously from the pickup to the drain.
- Failure action: notify Home Assistant. Later, HA turns the LG AC off over
  Wi-Fi. No relay.
- Lid: 4× M3 screws into heat-set inserts.
- Firmware: **Zephyr RTOS + MQTT + Home Assistant MQTT discovery**.

## Firmware environment (updated 2026-11-27; details in design.md §6.5)

- **This repo is the inner project** of `zephyr_container`
  (`glmoritz/zephyr_container`), at
  `zephyr_container/workspace/projects/peristaltic_pump`. The outer repo
  gitignores it. The firmware goes in `firmware/` (Q13 decided).
  - On pccasa (this desktop) the repo physically lives in
    `~/00_tmp/zephyr/introduction-to-zephyr/workspace/projects/peristaltic_pump`,
    and `~/00_tmp/peristaltic_pump` is a symlink to it. The container mounts
    only `workspace/`.
  - **Heavy builds run on pcut** (`ssh moritz@10.99.0.3`, fast VLAN;
    pccasa's disk is full). There the outer repo is
    `~/00_tmp/zephyr_container` (branch `esp32c6-support`, which has the
    RISC-V helper/OpenOCD work that `main` lacks), with a clone of this repo in
    `workspace/projects/`.
- Container: `Dockerfile.moritz` is pinned to **Zephyr v4.5.0 @ `41d10b59`**,
  SDK 1.0.1, built on pcut as `zephyr-moritz:4.5.0` (15.9 GB). The old
  4.5.0-dev (`fbfc5f19`) images on pccasa were deleted.
  - The SDK is fetched with curl and only these toolchains are installed:
    arm, riscv64, xtensa esp32/s2/s3 (ARG `ZEPHYR_SDK_TOOLCHAINS`).
  - **The lab network (pcut) resets many GitHub downloads.** The current
    image lost `hal_espressif` blob `esp32s3/libphy.a`; it was fetched on
    pccasa and committed into `zephyr-moritz:4.5.0` (2026-11-28). The
    Dockerfile now fails the build when a blob is missing.
    Download the SDK files on pccasa and put them in `sdk-cache/` in the
    build context; the Dockerfile uses them and checks sha256.
  - Building by hand on pcut:
    `docker run --rm -v ~/00_tmp/zephyr_container/workspace:/workspace --entrypoint bash zephyr-moritz:4.5.0`,
    then `source /opt/venv/bin/activate; source /opt/toolchains/zephyr/zephyr-env.sh`.
- Verified in the v4.5.0 tree:
  - the in-tree `esp32c3_supermini` board;
  - the `adi,tmc2209` driver, still **GPIO-only, no UART** → phase 1
    standalone, phase 2 our own UART register module. It uses the split
    stepper API (`stepper.h` + `stepper_ctrl.h`);
  - the MQTT library.
- The reference app is `workspace/projects/hello_eink`
  (repo `glmoritz/zephyr_eink_waveshare`, on pccasa only). Reuse from it:
  - `modules/wifi_prov` (captive-portal provisioning);
  - net/sys watchdogs, settings on NVS, the telnet shell and NTP;
  - the `native_sim` dual target;
  - its Zephyr patches. On v4.5.0, 4 still apply. `ipv6_nbr_ns_pending_leak`
    is fixed upstream and `tls_session_export` is superseded; both were
    deleted from hello_eink.

  It has **no MQTT/HA code**.
- `zephyr-project.sh` patches the shared `/opt/toolchains/zephyr` in place
  for the container's lifetime, so one project's patches leak into the next
  build in the same container.
- PSU: a laptop PSU, **19 V 2.1 A, brick 90 × 37 × 26 mm**, with no plug. Use
  a screw terminal or a soldered jack, with reverse-polarity protection, a 1 A
  fuse, an SMBJ22A TVS, and an MP1584 buck to 5 V.
- Parts on hand: ESP32-C3 SuperMini, TMC2209 (MakerHero), NEMA stepper (size
  TBC), 10 skateboard bearings (608 TBC), 2 non-contact level sensors
  (AliExpress), 4×7 mm silicone hose.

## Tools and environment

- FreeCAD 1.1.1 AppImage. It runs headless, which has been verified:
  `~/bin/FreeCAD_1.1.1-Linux-x86_64-py311.AppImage freecadcmd script.py`
- KiCad 10 AppImage is also in `~/bin` (for a carrier PCB or schematic later).
- Bambu Studio is installed, so the printer is presumably a Bambu Lab
  (unconfirmed). Material: PETG, plus TPU for the dampers.
- The vendor pages for the Masterflow (eos.com.br), the TMC2209 (makerhero.com)
  and the sensor (AliExpress) block automated fetches. Ask the user for specs
  instead of retrying them.

## Conventions

- CAD is parametric Python. All dimensions live in one params file that
  mirrors design.md, and the scripts export FCStd, STEP and STL.
- The user writes casually in English and Portuguese. Document in English.
