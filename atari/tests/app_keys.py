"""Simulated Atari XL/XE keyboard input for the headless app tests.

The OS keyboard IRQ writes a raw key code into CH ($02FC / 764), not an
ATASCII character.  Bits 7 and 6 are Ctrl and Shift; bits 5..0 are the
hardware key.  The XL/XE OS keeps the three 64-byte key-code-to-ATASCII
translation tables at KEYDEF ($0079/$007A): normal, shifted, and Ctrl/arrow.
CIO's K: handler applies these tables; software polling CH directly must do
the same.  The tests install the real table and inject raw key codes into CH,
with ATACHR left at zero, so they exercise the same path as the hardware.
"""

KEYDEF_ADDR = 0xF000

# The 192-byte Atari XL/XE OS key-code-to-ATASCII table at $FB51.
TABLE = bytes.fromhex(
    "6c6a3b8a8b6b2b2a6f8070759b692d3d7680638c8d62787a348033361b353231"
    "2c202e6e806d2f81728065797f747771398030377e383c3e6668648082677361"
    "4c4a3a8a8b4b5c5e4f8050559b495f7c5680438c8d42585a248023261b252221"
    "5b205d4e804d3f81528045599f545751288029279c407d9d4648448083475341"
    "0c0a7b80800b1e1f0f8010159b091c1d168003898002181a808085801b80fd80"
    "0020600e800d8081128005199e14171180808080fe807dff0608048084071301"
)

_REVERSE = {}
for _table, _mod in ((0, 0x00), (1, 0x40), (2, 0x80)):
    for _key in range(64):
        _value = TABLE[_table * 64 + _key]
        if _value == 0x80:
            continue
        _REVERSE.setdefault(_value, []).append(_mod | _key)


def raw_key(code):
    """Return the raw CH key code that the Atari OS translates to ATASCII."""
    matches = _REVERSE.get(code)
    if not matches:
        raise ValueError(f"no Atari key produces ATASCII {code}")
    return matches[0]


def install(cpu):
    """Install the OS translation tables and the empty-keyboard CH state."""
    cpu.mem[KEYDEF_ADDR:KEYDEF_ADDR + len(TABLE)] = TABLE
    cpu.mem[0x79] = KEYDEF_ADDR & 0xFF
    cpu.mem[0x7A] = KEYDEF_ADDR >> 8
    cpu.mem[764] = 0xFF
    cpu.mem[763] = 0
    cpu.mem[702] = 0
