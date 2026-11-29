"""Offline checks of the CompX encoders. Needs no mouse:   py -3 tests/test_encoding.py

Expected values were read from a real M817 PRO with factory DPI stages 1000/2000/4000/8000/16000/24000.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import compx  # noqa: E402

ok = True


def check(name, got, want):
    global ok
    good = got == want
    ok &= good
    print(f"{'OK  ' if good else 'FAIL'} {name}: {got.hex() if isinstance(got, bytes) else got}")


# DPI fields as stored at 0x0C + 4*stage on the factory mouse
check("dpi 1000", compx.dpi_field(1000), bytes.fromhex("171700") + bytes([compx.csum(b"\x17\x17\x00")]))
check("dpi 4000", compx.dpi_field(4000), bytes.fromhex("5e5e00") + bytes([compx.csum(b"\x5e\x5e\x00")]))
check("dpi 16000", compx.dpi_field(16000), bytes.fromhex("8d8d22") + bytes([compx.csum(b"\x8d\x8d\x22")]))
check("dpi 24000", compx.dpi_field(24000), bytes.fromhex("8d8d33") + bytes([compx.csum(b"\x8d\x8d\x33")]))
for d in (1000, 2000, 4000, 8000, 16000, 24000):
    check(f"round trip {d}", compx.raw_to_dpi(compx.dpi_to_raw(d)), d)

# single-byte fields
check("polling 1000 Hz", compx.field([compx.POLLING[1000]]), bytes([0x01, 0x54]))
check("lighting", compx.field([1, 0xFF, 0, 0xFF, 7, 9]),
      bytes([1, 0xFF, 0, 0xFF, 7, 9, compx.csum([1, 0xFF, 0, 0xFF, 7, 9])]))

# unsupported DPI values must be refused, never written
for bad in (10, 11000, 20000):
    try:
        compx.dpi_to_raw(bad)
        ok = False
        print(f"FAIL accepted {bad}")
    except ValueError:
        print(f"OK   rejected {bad}")

print("ALL PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
