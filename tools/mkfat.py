"""Create a 320/720 KiB FAT12 floppy, optionally carrying MBASIC.SYS."""
import argparse
from pathlib import Path
import struct


def create(path, size=320, boot=None, system=None, demo=None, autoexec=None):
    if autoexec is not None and system is None:
        raise ValueError('--autoexec requires --system')
    media, spf, spt = {320: (0xff, 1, 8), 720: (0xf9, 3, 9)}[size]
    image = bytearray(size * 1024)
    image[:3] = bytes.fromhex('EB 3C 90')
    image[3:11] = b'MBASIC86'
    struct.pack_into('<HBHBHHBHHH', image, 11, 512, 2, 1, 2, 112,
                     size * 2, media, spf, spt, 2)
    if boot is None:
        build = Path(__file__).resolve().parents[1] / 'build'
        boot = build/'rom/boot.bin'
        if system is not None and (build/'sys/boot.bin').is_file():
            boot = build/'sys/boot.bin'
    code = Path(boot).read_bytes()
    if not 0 < len(code) <= 448:
        raise ValueError('Invalid boot sector code length')
    image[62:62+len(code)] = code
    image[510:512] = b'\x55\xaa'
    fat = bytearray(spf * 512)
    fat[:3] = bytes((media, 0xff, 0xff))
    entries = []
    if system is not None:
        data = Path(system).read_bytes()
        if (len(data) % 1024 or len(data) > 60 * 1024 or
                data[:1] != b'\xe9' or data[3:7] != b'MB86' or sum(data) & 255):
            raise ValueError('Invalid MBASIC.SYS')
        entries.append((b'MBASIC  SYS', 7, data))
    for name, program in ((b'DEMO    BAS', demo), (b'AUTOEXECBAS', autoexec)):
        if program is None:
            continue
        data = Path(program).read_bytes()
        if not data.startswith((b'\xff', b'\xfe')):
            # Only CR and LF end BASIC lines. Preserve literal control
            # characters and any record padding after the DOS EOF marker.
            text, _, padding = data.partition(b'\x1a')
            data = b'\r\n'.join(text.splitlines()) + b'\r\n\x1a' + padding
        entries.append((name, 0x20, data))

    root = 512 + 2 * len(fat)
    first = 2
    for index, (name, attr, data) in enumerate(entries):
        last = first + (len(data) - 1) // 1024
        start = root + 7 * 512 + (first - 2) * 1024
        if start + len(data) > len(image):
            raise ValueError('Files do not fit on disk')
        for cluster in range(first, last + 1):
            link = cluster + 1 if cluster < last else 0xfff
            pos = cluster + cluster // 2
            word, = struct.unpack_from('<H', fat, pos)
            struct.pack_into('<H', fat, pos, word | (link << (4 * (cluster & 1))))
        struct.pack_into('<11sB12xHHI', image, root + 32*index,
                         name, attr, 0x21, first, len(data))
        image[start:start+len(data)] = data
        first = last + 1
    image[512:512+len(fat)] = fat
    image[512+len(fat):512+2*len(fat)] = fat
    with open(path, 'xb') as disk:
        disk.write(image)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path')
    parser.add_argument('--size', type=int, choices=(320, 720), default=320)
    parser.add_argument('--boot', type=Path, help='boot sector code (prefer the SYS build with --system)')
    parser.add_argument('--system', type=Path, help='install MBASIC.SYS in the root directory')
    parser.add_argument('--demo', type=Path, help='include a tokenized or ASCII demo as DEMO.BAS')
    parser.add_argument('--autoexec', type=Path, help='install AUTOEXEC.BAS for Disk BASIC (requires --system)')
    args = parser.parse_args()
    try:
        create(args.path, args.size, args.boot, args.system, args.demo, args.autoexec)
    except ValueError as error:
        parser.error(str(error))
