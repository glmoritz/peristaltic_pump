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
- `sensor_dimensions.png`: drawing of the non-contact capacitive level sensor.
- `pump_dimensions.png`: drawing of the Masterflow 20 (low resolution, values
  read in design.md §4.6).

## State (2026-12-18)

- Phase: **prototype v1 fully designed, nothing printed yet. Firmware M1 + M2
  done**: local control, simulator, shell, and Wi-Fi portal, MQTT + HA
  discovery, Tasmota-style commands and night mode. It builds for the C3 and
  native_sim; M2 is tested on native_sim against Mosquitto and HA. **M2.2 adds
  MCUboot + OTA**, tested the same way. Design doc v0.19.
  - CAD (`cad/`): pump head, reservoir, and the electronics housing on the
    pump's back wall.
  - Electronics: `docs/electronics.md`. Since 2026-12-18 the board is a
    **10 × 10 cm breadboard-style board cut to 82.8 × 55.9 mm**
    (`docs/electronics/board.jpeg`). Each half: outer bus pair, skipped hole,
    5-hole strip, centre pair, strip, skipped hole, inner pair. The halves are
    **6.6 mm apart (off-grid)**, so no part spans them. The two lines of a pair
    are separate tracks. Both outer pairs are cut off: 28 hole columns A–AB
    × 18 rows. The user bought it to replace the 5 × 7 cm stripboard,
    because it is easier to solder.
    - It is laid out hole by hole in `cad/stripboard.py` (name kept), which
      holds the data, a connectivity/DRC check and the drawings. Run
      `python3 cad/stripboard.py` after any change.
    - Columns have real positions (`X(c)`, the gaps included); bodies are
      in X units. 12 copper-side solder bridges, 5 insulated top links,
      5 insulated wires underneath, 1 drilled hole. The ESP32 and the TMC2209
      each straddle their half's centre pair.
    - **JP1** (G18–H18) is the ESP32's 5 V jumper: pull it to debug over
      USB with the motor energized (USB and buck never meet).
    - Pair F/G carries GND and +5V on its two lines: the builder must beep
      them apart before soldering (the checker prints this note).
    - All cables go to 5.08 mm screw terminals through the side walls; USB-C
      exits the bottom. Housing 104 × 35 × 65 mm, which overhangs the 86 mm
      pump head. Lid-screw pillars are per side (`BOX_LID_SCREW_Z`), placed
      clear of the terminals, which overhang the board edge.
  - LEGO-style assembly instructions: `docs/assembly/`, as a PDF and PNG
    pages.
- Build everything with `cad/build.sh` (headless FreeCAD, ~2 min). It
  regenerates the STL/STEP/FCStd files and previews, runs the interference
  checks, makes the perfboard drawing, re-renders the instructions and rebuilds
  the PDF.
  - Edit dimensions only in `cad/params.py`, except the board layout, which
    lives in `cad/stripboard.py`. `params.PCB_PARTS` is derived from it, and
    the housing openings follow it.
- GUI-only work (colours, saved camera, instruction renders) runs the FreeCAD
  GUI off-screen with `QT_QPA_PLATFORM=offscreen`. In GUI mode `print()` is
  invisible, so those scripts log to `cad/out/.*.log`.
- Camera direction: set it through `guiutil.set_view` (Coin orientation).
  `setViewDirection` does not work there because of the view animation.
- CAD facts that are easy to forget:
  - each roller = **2 stacked 608** (14 mm), because the hose is wider than
    one bearing;
  - the motor interface is part of the lower rotor disc, with `stock` and
    `nema17` variants;
  - there are 3 track inserts (gaps 2.4 / 2.6 / 2.8);
  - the reservoir has a dip-tube pickup through the lid, a strainer cage,
    clip-mounted sensors at 13 / 24 mm, and **~3 min overflow margin**.
- CAD assumptions to verify on the bench: `STOCK_HUB_Z0` (measure motor face
  → top of hub; 12.0 is assumed), the heat-set insert hole sizes, and the
  sensor trip line.
- Measured so far:
  - **motor 38 × 38 × 33 mm**: 39 mm class, so the torque margin is thin
    → the rotor pitch radius was reduced to 16 mm; see design.md §3.3;
  - **bearings 608 confirmed**;
  - **driver: 16-pin StepStick with micropot**.
- Motor details:
  - **31 mm square hole pattern** (43.5 mm diagonal), which is
    NEMA 17-compatible;
  - a **Ø16.8 × 11 mm hub with a set screw** on the shaft → the rotor uses an
    interchangeable clamp hub insert;
  - **no current rating** → estimate it from the coil resistance and tune on
    the bench.
- If the motor is too weak, **the user will buy a NEMA 17**. Keep the mount,
  the base pocket (42.3 mm) and the hub insert swappable.
- **The CAD is unblocked.** Nice to have: coil resistance (Q1), the rest of
  Q2 (supply range, model, wire colours), driver pin labels (Q11).
- **Sensor output measured (Q2, 2026-12-18)**: high = dry, low = wet at a
  5 V supply (PNP-NC or push-pull, not NPN). Interface: 10k series, 20k to
  GND, 100 nF, **no pull-up** (RPL/RPH removed). Firmware `GPIO_ACTIVE_LOW`
  is correct.
- **The wall stays closed for now** (Q10 deferred). The envelope baseline is
  the Masterflow **square reservoir**, about 87 × ~78 × 42 mm (48.5 mm with
  the spigot); see design.md §4.6. The pump head is a separate block joined
  only by the hose.
- Firmware (`firmware/`, README there), on **Zephyr v4.5.0**:
  - Follows `workspace/docs/firmware-guidelines.md` (outer repo):
    - init-only `main.c`;
    - the control thread `ctl_task.c` runs a 100 ms `k_timer` cycle: inputs →
      compute → actuate → publish;
    - **no float**: integers in units plus libfixmath `fix16_t`, from the
      shared `workspace/modules/libfixmath`. The C3 build fails on any float;
    - every constant in `Kconfig.pump`.
  - `control.c` is a pure function. Its closed-loop test is a ztest:
    `west build -p always -b native_sim -d build-test tests/control &&
    ./build-test/zephyr/zephyr.exe`. Run it after any control change.
  - Build in the container: `west build -b native_sim`, or for the pump
    `west build --sysbuild -b esp32c3_supermini` (MCUboot; a plain C3 build is
    refused on purpose).
    The simulator runs with `zephyr.exe -uart_stdinout` and the `sim …`
    commands.
  - Pin plan (design.md §5.2): STEP 7, EN 21, UART TX 5 / RX 10, level 0/1,
    button 4. **TMC DIR is strapped to GND** on the board. GPIO6 is spare
    (the old stripboard tied it to GND). `dir-gpios` points at unwired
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
- Next steps:
  1. The user prints and tests the pump head (torque test, choose the gap
     insert) and the reservoir (watertightness). Feed the results back into
     `params.py` and design.md.
  2. The user cuts and solders the board (docs/electronics.md §1, §4).
     Still [TBC]: lines F and G must not beep together, the SuperMini row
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
