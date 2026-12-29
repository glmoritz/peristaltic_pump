"""Design parameters for the peristaltic condensate pump.

All dimensions in mm. This file mirrors docs/design.md: change a value here,
re-run `cad/build.sh`, and every part is regenerated.

Coordinate system of the pump head:
  z = 0  motor mounting face (= underside of the pump base plate), z up
  rotor axis = z axis
  the track is a "U" open towards -y; the hose legs leave through the -y wall
"""

# --------------------------------------------------------------------------
# Printing
# --------------------------------------------------------------------------
CLR = 0.2            # general sliding clearance per side
HOLE_M3 = 3.4        # M3 clearance hole
HOLE_M4 = 4.5        # M4 clearance hole
INSERT_M3_D = 4.0    # hole for M3 heat-set insert (check your insert's spec)
INSERT_M3_L = 6.0
INSERT_M4_D = 5.6    # hole for M4 heat-set insert
INSERT_M4_L = 5.0
NUT_M3_AF = 5.5      # M3 nut across flats
NUT_M3_T = 2.4

# --------------------------------------------------------------------------
# Hose (silicone 4 x 7)
# --------------------------------------------------------------------------
HOSE_ID = 4.0
HOSE_OD = 7.0
HOSE_WALL = (HOSE_OD - HOSE_ID) / 2

# --------------------------------------------------------------------------
# Rollers: 608 bearings, stacked 2 per roller
# (single 608 = 7 mm wide, a flattened 4x7 hose is ~9-10 mm wide)
# --------------------------------------------------------------------------
BRG_OD = 22.0
BRG_ID = 8.0
BRG_W = 7.0
BRG_INNER_RACE_D = 11.0      # spacer/boss diameter that touches only the inner race
ROLLER_STACK = 2
ROLLER_W = BRG_W * ROLLER_STACK
N_ROLLERS = 3
PITCH_R = 16.0               # roller axle radius (min practical for 3x Ø22)
ROLLER_R = PITCH_R + BRG_OD / 2          # 27.0 outer radius of rollers

# --------------------------------------------------------------------------
# Occlusion / track
# --------------------------------------------------------------------------
OCCLUSION_GAP = 2.6                      # nominal; 87 % of 2x wall
GAP_VARIANTS = (2.4, 2.6, 2.8)           # printed track inserts
TRACK_R = ROLLER_R + OCCLUSION_GAP       # 29.6 track surface radius
CAVITY_R = 34.0                          # housing cavity radius = insert outer radius
CAVITY_Y = 34.0                          # cavity extends to y = -CAVITY_Y (leg region)
HOSE_X = TRACK_R - HOSE_OD / 2           # hose centre-line x in the straight legs

# --------------------------------------------------------------------------
# Motor. Since 2026-12-20 the NEMA 17 42HS40-1204 (motor/README.md); the
# old 39 mm-class motor turned out to be unipolar. "stock" is kept for reference.
# --------------------------------------------------------------------------
MOTOR = "nema17"               # "nema17" (42HS40-1204) or "stock" (old 39 mm-class motor)
MOTOR_HOLE_SPACING = 31.0      # same on both
MOTOR_PILOT_POCKET_D = 23.0    # clears the Ø22 pilot boss
MOTOR_PILOT_POCKET_H = 2.5     # boss is 2.0 high
# old motor (measured 2026-11-25: 38x38x33, Ø16.8x11 hub)
STOCK_FRAME = 38.0
STOCK_LEN = 33.0
STOCK_HUB_D = 16.8
STOCK_HUB_H = 11.0
STOCK_HUB_Z0 = 1.0             # gap between motor face and bottom of the hub
# 42HS40-1204 datasheet (motor/42hs40-1204_drawing.png)
NEMA17_FRAME = 42.3            # 42.2 max on the drawing
NEMA17_LEN = 40.0              # body, max
NEMA17_PILOT_D = 22.0
NEMA17_PILOT_H = 2.0
NEMA17_SHAFT_D = 5.0
NEMA17_SHAFT_L = 24.0          # 24 +-1 [TBC: from the face or from the boss top]
NEMA17_SHAFT_FLAT = 4.5        # [TBC] D-flat: distance from flat to opposite side
NEMA17_FLAT_L = 15.0           # [TBC] flat length from the tip (0 = round shaft: round
                               #   bore + 2 grubs). The rotor D-bore only covers this length.
NEMA17_MOUNT_DEPTH = 4.5       # M3 thread depth in the motor face (M3x8 through the 5 mm plate)
MOTOR_FRAME = NEMA17_FRAME if MOTOR == "nema17" else STOCK_FRAME
MOTOR_LEN = NEMA17_LEN if MOTOR == "nema17" else STOCK_LEN

# --------------------------------------------------------------------------
# Pump head housing
# --------------------------------------------------------------------------
PLATE_T = 5.0                  # base plate thickness (motor face to floor)
HOUSING_HALF = 43.0            # outer half-width (86 x 86 square)
HOUSING_CORNER_R = 6.0
LID_T = 4.0
LID_SCREW_XY = 38.5            # 4x M3 at (+-38.5, +-38.5)
HOSE_SADDLE_W = 6.6            # U-slot in the -y wall that holds the hose legs
HOSE_SQUEEZE = 0.4             # lid tab presses the hose this much (anti-creep)

# --------------------------------------------------------------------------
# Rotor
# --------------------------------------------------------------------------
DISC_R = ROLLER_R + 1.5        # discs are flanges that keep the hose centred
DISC_LOWER_T = 6.0
DISC_UPPER_T = 5.0             # holds M4 countersunk heads
CLAMP_OD = 30.0                # hub clamp below the lower disc
CLAMP_BORE = STOCK_HUB_D + 0.3
FLOOR_GAP = 0.8                # rotor clamp to floor
SPACER_T = 0.8                 # inner-race spacer (sleeve flange / disc boss)
AXLE_SLEEVE_OD = 7.95          # printed sleeve over the M4 bolt, inside the 608 bore
LID_GAP = 0.8                  # rotor top to lid underside
LID_BEARING = False            # optional 608 in the lid supporting the rotor top

# --------------------------------------------------------------------------
# Derived z stack (z = 0 at motor face)
# --------------------------------------------------------------------------
Z_FLOOR = PLATE_T
Z_HUB_TOP = STOCK_HUB_Z0 + STOCK_HUB_H                # 12.0 (kept for the NEMA 17 too:
                                                      #   the clamp collar then grips the shaft)
Z_CLAMP_BOT = Z_FLOOR + FLOOR_GAP                     # 5.8
Z_DISC1_BOT = Z_HUB_TOP + 0.3                         # 12.3
Z_DISC1_TOP = Z_DISC1_BOT + DISC_LOWER_T              # 18.3
Z_ROLLER_BOT = Z_DISC1_TOP + SPACER_T                 # 19.1
Z_ROLLER_TOP = Z_ROLLER_BOT + ROLLER_W                # 33.1
Z_DISC2_BOT = Z_ROLLER_TOP + SPACER_T                 # 33.9
Z_DISC2_TOP = Z_DISC2_BOT + DISC_UPPER_T              # 38.9
Z_HOSE = (Z_DISC1_TOP + Z_DISC2_BOT) / 2              # 26.1 hose centre height
Z_LID = Z_DISC2_TOP + LID_GAP                         # 39.7 lid underside = wall top
Z_TOP = Z_LID + LID_T

# --------------------------------------------------------------------------
# Brick (2026-12-20): a printed skirt under the pump base hides the motor, and
# the electronics box grows down to the same floor. The unit sits loose in the
# recess (like the Masterflow) on 4 TPU feet: no screws into the wall.
# --------------------------------------------------------------------------
SKIRT_MOTOR_CLR = 3.0          # motor bottom to the floor line
SKIRT_Z_BOT = -(MOTOR_LEN + SKIRT_MOTOR_CLR)   # -43: bottom of the skirt and of the box
SKIRT_WALL = 2.5
SKIRT_DECK_T = 3.0             # deck under the base plate (skirt prints deck-down)
SKIRT_DECK_HOLE = 48.0         # square opening for the motor body (42.3)
SKIRT_SCREW_XY = 37.0          # 4x M3 x 10 up through the deck into inserts in the base corners
SKIRT_CORNER = 8.0             # corner columns (stiffness, feet)
SKIRT_VENT_W = 2.5             # vertical vent slots high on the +-x walls; the bottom is open
SKIRT_VENT_Z = (-18.0, -5.0)
SKIRT_VENT_N = 6
SKIRT_VENT_PITCH = 7.0
MOTOR_CABLE_SLOT = (30.0, -30.0, 16.0, 7.0)   # x, z centre, width, height: skirt back wall ->
                                              #   box back wall; passes a PH-6 plug
BOX_MOUNT_LOW_X = 12.0         # 2 more M3 x 8 from the box into inserts in skirt bosses
BOX_MOUNT_LOW_Z = -30.0
FOOT_D = 12.0                  # TPU feet: pad + press-fit peg
FOOT_H = 3.0
FOOT_PEG_D = 5.0
FOOT_PEG_L = 3.5
FOOT_HOLE_D = 4.8              # 0.2 mm squeeze on the TPU peg
FOOT_INSET = 6.0               # foot centre from the outer edges

# --------------------------------------------------------------------------
# Reservoir (baseline: Masterflow square reservoir ~87 x 78 x 42)
# --------------------------------------------------------------------------
RES_X = 87.0                   # outer, along x
RES_Y = 78.0                   # outer, along y
RES_H = 40.0                   # body height (floor bottom to rim)
RES_WALL = 2.0                 # sensors read through this wall: keep it thin and flat
RES_FLOOR = 2.4
RES_CORNER_R = 5.0
RES_LID_T = 3.0
RES_LID_LIP_H = 0.0            # 0 = no lip (the 4 screws locate the lid; a lip would make it unprintable flat)
RES_SCREW_BOSS_D = 9.0         # inside corner bosses for 4x M3 lid screws
PICKUP_XY = (RES_X / 2 - 16.0, -(RES_Y / 2 - 16.0))  # pickup corner, nearest the pump
# No strainer (2026-12-20): it would clog with algae. The hose end (cut at 45°)
# stands in a sump, the lowest point of a conical floor, so the dry-out
# (design.md §6.3) can empty the box and let it dry.
SUMP_D = 11.0                  # sump around the hose end (hose OD 7)
SUMP_DEPTH = 1.5               # sump bottom = the inside floor F; the cone starts above it
FLOOR_SLOPE = 0.035            # cone rise per mm of distance from the sump (2°)
AC_INLET_D = 20.0              # AC drain hose drops in here (loose fit) [TBC Q14]
AC_INLET_COLLAR_H = 8.0
AC_INLET_XY = (-18.0, 8.0)
VENT_D = 3.0

# Level sensors (non-contact, from sensor_dimensions.png)
# Measured by the user 2026-12-20: body 13.8 x 22.1 x 7.1, ears on the SENSING face,
# 1.4 thick, holes Ø3.5 at 21 mm. The ears screw straight onto the wall (no clip):
# M3 x 6 into heat-set inserts in blind bosses inside the wall.
SENSOR_W = 13.8                # body width
SENSOR_H = 22.1                # body height (cable out of the bottom)
SENSOR_T = 7.1                 # thickness, ears included
SENSOR_EAR_T = 1.4             # ears, flush with the sensing face
SENSOR_HOLE_PITCH = 21.0       # hole centres
SENSOR_HOLE_D = 3.5
SENSOR_HOLE_Z = 12.0           # [TBC] hole centres above the body's bottom edge (read off sensor_dimensions.png)
SENSOR_EAR_W = SENSOR_HOLE_PITCH + SENSOR_HOLE_D + 3.0   # [TBC] width over the ears
SENSOR_EAR_H = 9.0             # [TBC] height of the ears (drawing)
SENSOR_SCREW_L = 6.0           # M3 x 6: 1.4 ear + 4.6 in the insert
SENSOR_BOSS_D = 8.0            # inside bosses: 2 mm of plastic round the Ø4 insert
SENSOR_BOSS_DEPTH = 6.5        # inward from the wall's inner face: 2 mm skin behind the insert hole
SENSOR_SENSE_FROM_BOTTOM = 12.0    # [TBC: cup test] trip line above the body's bottom edge
SENSOR_L_TRIP_Z = 13.0             # above the INSIDE floor
SENSOR_H_TRIP_Z = 24.0             # 11 mm above L -> ~68 mL between sensors
SENSOR_L_FACE = ("-y", -15.0)      # L sensor on the -y wall, centred at x = -15
SENSOR_H_FACE = ("+x", 12.0)       # H sensor on the +x wall, centred at y = +12

# Optional overflow float (overflow.py, design.md §4.9): a styrofoam float on a square
# stem, a magnet in the stem's head, a Hall switch outside the cap. At rest the magnet
# faces the switch; the float lifts it away. The lid always has the pad and the hole:
# without the float, `overflow_blank` closes it.
OVF_XY = (16.0, 10.0)          # between the AC inlet, the pickup hose and H's bosses
OVF_PAD = (16.0, 32.0, 4.0)    # raised pad on the lid: x, y, height (room for the inserts)
OVF_SCREW_Y = 11.0             # 2x M3 at +-11 from the stem
OVF_HOLE_D = 10.0              # hole through lid and pad
OVF_FOAM = (25.0, 25.0, 8.0)   # styrofoam block, cut by hand
OVF_FOAM_RHO = 0.025           # g/cm3
OVF_FOAM_Z = 22.0              # foam bottom at rest, above the INSIDE floor (H trips at 24)
OVF_FOAM_SQUEEZE = 0.5         # the two clips press the foam this much
OVF_STEM = 4.0                 # square stem: it cannot turn the magnet away
OVF_STEM_HOLE = 5.0            # 0.5 mm play per side, so slime does not jam it
OVF_CLIP_D = 14.0
OVF_CLIP_T = 1.6
OVF_NECK = 2.4                 # stem width left in the clip notches
OVF_FLANGE_T = 2.5             # guide flange and cap flange
OVF_MAGNET_D = 5.0             # neodymium 5 x 3, epoxied in
OVF_MAGNET_T = 3.0
OVF_MAGNET_BR = 1.2            # T, N35
OVF_REST_UP = 1.0              # magnet centre above the Hall element at rest
OVF_HALL_OPERATE_MT = 35.0     # A3144, worst case at 25 °C: must be exceeded at rest
OVF_HALL_RELEASE_MT = (33.0, 5.0)  # A3144 release field, highest and lowest [TBC datasheet]

# --------------------------------------------------------------------------
# Electronics: perfboard + housing bolted to the pump head's +y (back) wall
# --------------------------------------------------------------------------
import stripboard as _sb  # noqa: E402
PERF_W = _sb.BOARD_W           # 10 x 10 cm breadboard-style board cut to 82.8 x 55.9 (cad/stripboard.py),
PERF_H = _sb.BOARD_H           #   landscape: u along x, v along z
PERF_T = 1.6
PERF_HOLES = _sb.MOUNT_HOLES   # M2 mounting holes (u, v), drilled after cutting the board
PERF_HOLE_D = 2.0              # M2
PERF_COMP_MAX_H = 20.0         # tallest part above the board (TMC2209 + heatsink on sockets)
STUD_D = 6.0
STUD_H = 6.0                   # leaves room for screw heads + solder joints behind the board
STUD_PILOT = 1.8               # M2 self-tapping screw
BOX_WALL = 2.5
BOX_BACK = 3.0
BOX_CLR = 2.0                  # board to inner wall
BOX_LID_T = 2.5
BOX_BOSS_D = 8.0               # lid screw bosses (hang from the lid side, clear of the board)
BOX_MOUNT_X = 20.0             # 2x M3 into heat-set inserts in the pump's +y wall at x = +-20
BOX_MOUNT_Z = 20.0             #   ... and z = 20 (pump coordinates)

# Component placement: the hole-accurate stripboard layout in cad/stripboard.py
# (data + design-rule check). The housing's openings follow it.
# name: (u0, v0, width_u, height_v, height_above_board, label), board mm,
# v = 0 is the bottom edge (facing down), u = 0 the left edge seen from the front.
from stripboard import housing_parts as _housing_parts, terminal_centre as _terminal_centre  # noqa: E402
PCB_PARTS = _housing_parts()
PCB_TERMINAL_CENTRE = {j: _terminal_centre(j) for j in ("J1", "J2", "J3")}
# Cable holes through the side walls: (terminal, wall side, hole diameter, z offset from the
# terminal centre).
BOX_SIDE_GAP = 8.0             # board edge to side wall: the wires run up here to the terminals
BOX_FLOOR_T = 4.5              # the box floor takes the feet pegs
# USB-C opening in the floor: (width, from, to), the last two measured from the board's
# component face. The port's centre is ~13.8 on standard sockets (8.5 socket + 2.5 pin
# spacer + 1.2 board + half the connector), ~9.5 on low-profile ones: both fit.
BOX_USB_SLOT = (14.0, 5.0, 19.0)
BOX_XO = PERF_W / 2 + BOX_SIDE_GAP + BOX_WALL  # outer half-width; the skirt matches it
# External cables come in through the FLOOR (drip-proof), with a zip-tie anchor each:
# (label, side, hole diameter, x inset from the inner side wall). The motor cable
# stays inside (MOTOR_CABLE_SLOT). USB-C also opens in the floor, under the ESP32.
BOX_CABLE_HOLES = (("J3 sensors", -1, 6.5, 13.0), ("J1 PSU", +1, 6.5, 13.0))
# Lid screws on side pillars, per side, pump z: one above the terminals, one in the
# space under the board, so the side gaps stay free for the wires.
BOX_LID_SCREW_Z = {-1: (-35.0, 37.5), +1: (-35.0, 37.5)}

# --------------------------------------------------------------------------
# Flow tester (flow_tester.py): bench tool for docs/test_procedure.md, tests 6-8.
# A bar with printer nozzles or drilled jets, fed by a bucket, in a funnel that stands in the lid's
# AC inlet. Not part of the pump.
# --------------------------------------------------------------------------
FT_JETS = (0.3, 0.4, 0.5, 0.6, 0.8)   # drill sizes, one jet each
FT_HEAD = 300.0                # bucket water surface above the jets' tips
FT_CD = 0.70                   # [TBC: weigh] discharge coefficient of a hole drilled in 1 mm PETG
FT_PITCH = 15.0
FT_BAR = (90.0, 16.0, 16.0)    # x, y, z
FT_CHANNEL_D = 6.0
FT_CHANNEL_Z = 1.5             # channel centre above the bar's centre
FT_PLUG_D = (8.6, 8.0)         # jet's push-fit taper: at the bar's face, at its inner end
FT_PLUG_L = 7.0
FT_FLANGE_D = 11.0
FT_NOSE_D = 6.0
FT_NOSE_L = 6.0
FT_FACE_T = 1.0                # plastic to drill through
FT_NOZZLES = (0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0)  # brass 3D-printer nozzles, M6 x 1
FT_NOZZLE_CD = 0.80            # [TBC: weigh] smooth converging bore
FT_NOZZLE_HOLE_D = 5.5         # the brass thread forms its own in the plastic
FT_NOZZLE_HOLE_L = 8.0         # E3D V6 thread 7.5 with its relief, MK8 shorter
FT_NOZZLE_BODY = (7.0, 3.0, 5.0)   # below the thread: hex across flats, hex height, cone (largest of V6 and MK8)
FT_CAP_SQUEEZE = 0.2           # TPU cap bore smaller than the nose
FT_BARB_D = (4.2, 5.0)         # hose barb: core, ridges (hose ID 4)
FT_WALL = 2.0
FT_FUNNEL_R = 15.0             # inner half-width at the top
FT_FUNNEL_S = 26.0             # half-length of the straight sides
FT_FUNNEL_CONE_H = 33.0        # 45 degrees: prints rim down without support
FT_FUNNEL_RIM_H = 24.0         # straight part above the cone
FT_SEAT_DEPTH = 12.0           # the bar sits this deep in the rim's notches
FT_LEDGE = 1.5                 # the bar rests on this much of the notch, each side
FT_SPOUT_CLR = 0.6             # on the inlet's diameter

# Bucket fitting for the flow tester's supply hose (flow_supply.py)
FS_HOLE_D = 10.0               # hole to drill in the bucket
FS_WALL_MAX = 6.0              # thickest bucket wall it clamps
FS_THREAD_D = 9.6              # printed thread: outer diameter, pitch, depth, crest (45 degree flanks)
FS_THREAD_P = 2.5
FS_THREAD_H = 0.95
FS_THREAD_CREST = 0.4
FS_THREAD_CLR = 0.35           # nut: radial clearance
FS_FLANGE = (26.0, 3.0)        # diameter, thickness
FS_NUT = (24.0, 9.0)           # across flats, height: tightened by hand
FS_WASHER_T = 1.5              # TPU, one inside and one outside
FS_BORE_D = 3.0
