"""Wrap a single-segment, relocation-free 8086 example for BLOAD at 1C00:0000."""
from pathlib import Path
import struct
import sys

source, output = map(Path, sys.argv[1:])
mz = source.read_bytes()
last, pages, relocations, paragraphs = struct.unpack_from('<4H', mz, 2)
start = paragraphs * 16
end = (pages - 1) * 512 + (last or 512)
if (mz[:2] != b'MZ' or relocations or any(mz[20:24]) or
        not 28 <= start < end <= len(mz)):
    sys.exit('Expected a relocation-free EXE starting at 0000:0000')
code = mz[start:end]
if len(code) > 16384:
    sys.exit('Extension exceeds the user segment on a 128 KiB PC')
image = struct.pack('<BHHH', 0xfd, 0x1c00, 0, len(code)) + code + b'\x1a'
output.write_bytes(image + bytes(-len(image) % 128))
