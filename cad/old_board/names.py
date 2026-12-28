"""Names used in every drawing and table of the old board."""
import layout as L

# layout net -> the name printed everywhere
NET = {"GND": "GND", "J1+": "19V_IN", "VPROT": "19V_FUSE", "VM": "VM", "+5V": "+5V", "5V_ESP": "5V_ESP", "3V3": "3V3",
       "STEP": "STEP", "EN": "EN", "TX": "UART_TX", "PDN": "PDN_UART", "M1A": "M1A", "M1B": "M1B", "M2A": "M2A",
       "M2B": "M2B", "OUT_L": "SENS_L", "OUT_H": "SENS_H", "LVL_L": "LVL_L", "LVL_H": "LVL_H", "BTN": "BTN"}
# and its colour, the same on every page
COL = {"GND": "#222222", "J1+": "#ff5a5a", "VPROT": "#b03060", "VM": "#d01010", "+5V": "#e87800", "5V_ESP": "#b06a2c",
       "3V3": "#a89000", "STEP": "#1565d8", "EN": "#00868b", "TX": "#c050c0", "PDN": "#7030a0", "M1A": "#2e8b2e",
       "M1B": "#6aa84f", "M2A": "#0f6b4f", "M2B": "#38a08a", "OUT_L": "#3d85c6", "OUT_H": "#5b5bd6",
       "LVL_L": "#0b5394", "LVL_H": "#27278c", "BTN": "#a0522d"}
assert set(NET) == set(L.NETS) == set(COL)


def hole(h):
    """Holes carry a dash (D-1), so they never look like a part (diode D1)."""
    return f"{L.col_name(h[0])}-{h[1] + 1}"
