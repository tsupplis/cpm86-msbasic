"""Pack linked code and sparse RAM initializers for the standalone ROM and SYS builds."""
from pathlib import Path
import re
import struct
import sys

exe, mapfile, output = map(Path, sys.argv[1:])
mz = exe.read_bytes()
last, pages, relocs, header = struct.unpack_from('<4H', mz, 2)
if mz[:2] != b'MZ' or relocs:
    sys.exit('ROM requires a relocation-free MZ image')
image = mz[header * 16:(pages - 1) * 512 + (last or 512)]
symbols = mapfile.read_text(encoding='ascii')
seed = int(re.search(r'^\s*0000:([0-9A-F]+)\s+ROMSEED\s*$', symbols, re.M)[1], 16)
data = int(re.search(r'^\s*([0-9A-F]+)H\s+\w+H\s+\w+H\s+DSEG\b', symbols, re.M)[1], 16)
if not seed <= data < len(image) or any(image[seed:data]):
    sys.exit('ROMSEED must follow all resident code')
if output.suffix == '.bin':
    def address(label):
        return int(re.search(rf'^\s*0000:([0-9A-F]+)\s+{label}\s*$', symbols, re.M)[1], 16)

    loader = image[address('BOOTBEG'):address('BOOTEND')]
    if not 0 < len(loader) <= 510 - 62:
        sys.exit('Boot code does not fit after the BPB')
    output.write_bytes(loader)
    sys.exit()

ram = image[data:]
if output.suffix == '.sys':
    # LINK places the separately addressed monitor after DSEG. Only DSEG
    # belongs in the sparse initializer copied to BASIC's RAM at startup.
    start, length = (int(n, 16) for n in re.search(
        r'^\s*([0-9A-F]+)H\s+\w+H\s+([0-9A-F]+)H\s+MONCODE\b', symbols, re.M).groups())
    if start <= data or start + length != len(image):
        sys.exit('MONCODE must follow DSEG and end the linked image')
    ram = image[data:start]
    monitor = image[start:]

    def sys_offset(name):
        value = re.search(rf'^\s*0000:([0-9A-F]+)\s+Abs\s+{name}\s*$', symbols, re.M)
        return (int(value[1], 16) - 0x1100) * 16

    monbase = sys_offset('MONBASE')
    monwork = sys_offset('MONWORK')

rom = bytearray(image[:seed])
for run in re.finditer(rb'[^\x00]+(?:\x00{1,4}[^\x00]+)*', ram):
    rom.extend(struct.pack('<HH', len(run[0]), run.start()))
    rom.extend(run[0])
rom.extend(b'\x00\x00')
if output.suffix == '.sys':
    if len(rom) > monbase:
        sys.exit('Disk BASIC overlaps MONCODE')
    rom.extend(bytes(monbase - len(rom)))
    rom.extend(monitor)
    # Whole 1 KiB clusters, loaded at 1100:0000, one final checksum byte.
    size = (len(rom) // 1024 + 1) * 1024
    if size > monwork:
        sys.exit('MONCODE overlaps the monitor workspace')
    if size > 60 * 1024 or rom[3:7] != b'MB86':
        sys.exit('Invalid MBASIC.SYS image or too large for 128 KiB')
    rom.extend(bytes(size - len(rom)))
    rom[-1] = -sum(rom) & 255
    output.write_bytes(rom)
    print(f'MBASIC.SYS uses {size} bytes including padding and checksum')
    sys.exit()

free = 32768 - len(rom) - 1  # the fourth bank needs its final checksum byte
if free < 0:
    sys.exit(f'IBM BASIC ROM window exceeded ({len(rom)} bytes plus final checksum)')
print(f'ROM uses {len(rom)} of 32768 bytes, {free} bytes free after checksums')
rom.extend(b'\xff' * (32768 - len(rom)))
# GLaBIOS recognizes four individually checksummed 8 KiB BASIC ROMs.
for bank in range(4):
    start = bank * 8192
    end = start + 8192
    slot = end - 1 if bank == 3 else int(re.search(
        rf'^\s*0000:([0-9A-F]+)\s+ROMCHK{bank}\s*$', symbols, re.M)[1], 16)
    if not start <= slot < end:
        sys.exit(f'Checksum slot outside ROM bank {bank}')
    rom[slot] = (rom[slot] - sum(rom[start:end])) & 255
output.write_bytes(rom)
