"""Boot the FAT12 disk build on an IBM XT in PCE. Run after make sys rom."""
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

from rompce import ROOT, SIZE, XT, configuration, files, test_directory

SYSTEM = ROOT/'build/sys/mbasic.sys'
BOOT = ROOT/'build/sys/boot.bin'
MASTER = ROOT/'build/sys/mbasic.img'
ROM = ROOT/'build/rom/mbasic.rom'
SYSNAME = b'MBASIC  SYS'


def configure(work, rom=False, ram=128):
    cfg = configuration(ROOT/'tests/xt.cfg', ROM)
    if not rom:
        cfg = re.sub(r'load\s*\{[^{}]*mbasic\.rom[^{}]*\}', '', cfg)
        assert 'mbasic.rom' not in cfg
    cfg = cfg.replace('640K', f'{ram}K')
    cfg += '\ndisk { drive=0 type="auto" file="a.img" }\n'
    cfg += 'disk { drive=1 type="auto" file="b.img" }\n'
    (work/'test.cfg').write_text(cfg)


def check_banner(xt, disk=True):
    rows = [s for s in xt.screen() if s]
    label = '[Disk BASIC]' if disk else '[ROM BASIC]'
    assert rows[-1] == 'Ok' and f'Microsoft BASIC Version 5.50B  {label}' in rows, rows


def set_link(image, cluster, link):
    spf = image[22]
    for base in (SIZE, (spf+1)*SIZE):
        pos = base + cluster + cluster//2
        value, = struct.unpack_from('<H', image, pos)
        shift = 4 * (cluster & 1)
        value = (value & ~(0xfff << shift)) | (link << shift)
        struct.pack_into('<H', image, pos, value)


def test_append(work, disk):
    # A host text file can end anywhere in its last physical record.
    image = bytearray(MASTER.read_bytes())
    cluster = 2 + len(SYSTEM.read_bytes())//1024
    set_link(image, cluster, 0xfff)
    struct.pack_into('<11s15xHI', image, 7*SIZE+32, b'HOST    TXT', cluster, 5)
    pos = 14*SIZE+(cluster-2)*1024
    image[pos:pos+5] = b'one\r\n'
    disk.write_bytes(image)
    with XT(work) as xt:
        check_banner(xt)
        xt.enter('open "a",1,"host.txt"')
        xt.enter('print #1,"three"')
        xt.enter('close')
        xt.enter('open "i",1,"host.txt"')
        xt.enter('print lof(1)', ' 13')
        xt.enter('close')
    assert files(disk.read_bytes())[b'HOST    TXT'] == b'one\r\nthree\r\n\x1a'
    print('PASS 128 KiB without BASIC ROM and append to short host text', flush=True)


def test_files(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.enter('open "o",1,"t1.dat"')
        xt.enter('open "o",2,"t2.dat"')
        xt.enter('print #1,"one"')
        xt.enter('write #2,"amy",42')
        xt.enter('close')
        xt.enter('open "a",1,"t1.dat"')
        xt.enter('print #1,"three"')
        xt.enter('close')
        xt.enter('files "t*.dat"', 'T1      .DAT T2      .DAT')
        xt.enter('open "i",1,"t1.dat"')
        xt.enter('open "i",2,"t2.dat"')
        xt.enter('input #2,n$,s')
        xt.enter('print n$,s', 'amy            42')
        xt.enter('line input #1,l$')
        xt.enter('print l$', 'one')
        xt.enter('print input$(5,#1)', 'three')
        xt.enter('print eof(2)', '-1')
        xt.enter('close')
        xt.enter('name "t1.dat" as "copy.dat"')
        xt.enter('kill "t2.dat"')
        xt.enter('files', 'COPY    .DAT')
    assert files(disk.read_bytes()) == {
        SYSNAME: SYSTEM.read_bytes(), b'COPY    DAT': b'one\r\nthree\r\n\x1a'}
    print('PASS simultaneous streams, append, input, FILES, NAME and KILL', flush=True)


def test_names(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        # @: is BASIC's default-drive alias. A backtick must not fold to it.
        xt.enter('open "o",1,chr$(64)+":t.dat"')
        xt.enter('write #1,17')
        xt.enter('close')
        xt.enter('files "a:t*.dat"', 'T       .DAT')
    saved = disk.read_bytes()
    with XT(work) as xt:
        for command in ('kill "t.dat"+chr$(0)+"extra"', 'kill "t .dat"',
                        'kill "t.dat*"', 'kill chr$(96)+":t.dat"',
                        'name "t.dat*" as "other.dat"',
                        'name "t.dat" as "new.dat"+chr$(0)+"more"',
                        'name "t.dat" as "new.dat*"'):
            xt.enter(command, 'Bad file name')
        xt.enter('files "t.dat*"', 'T       .DAT')
    assert disk.read_bytes() == saved
    print('PASS invalid KILL and NAME leave the disk untouched, FILES accepts wildcards', flush=True)


def test_random(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.enter('open "r",1,"rnd.dat",20')
        xt.enter('field #1,10 as n$,10 as v$')
        xt.enter('lset n$="middle"')
        xt.enter('rset v$="end"')
        xt.enter('put #1,52')
        xt.enter('print loc(1)', ' 52')
        xt.enter('close')
    # Record 52 starts at byte 1020 and straddles the cluster boundary.
    data = files(disk.read_bytes())[b'RND     DAT']
    assert data == bytes(1020) + b'middle           end' + bytes(112), data[1000:]
    with XT(work) as xt:
        xt.enter('open "r",1,"rnd.dat",20')
        xt.enter('field #1,20 as n$')
        xt.enter('get #1,52')
        xt.enter('print n$', 'middle           end')
        xt.enter('print lof(1)', ' 1152')
        xt.enter('close')
    print('PASS FIELD, LSET, RSET, LOC, LOF, PUT and GET across clusters and reboot', flush=True)


def test_gap(work, disk):
    # The first cluster of a host file can have nonzero bytes past EOF.
    # Extend it within the cluster, then beyond it, without exposing them.
    image = bytearray(MASTER.read_bytes())
    cluster = 2 + SYSTEM.stat().st_size//1024
    set_link(image, cluster, 0xfff)
    struct.pack_into('<11s15xHI', image, 7*SIZE+32, b'HOST    DAT', cluster, 5)
    pos = 14*SIZE+(cluster-2)*1024
    image[pos:pos+1024] = b'hello' + b'Z'*1019
    disk.write_bytes(image)
    with XT(work) as xt:
        xt.enter('open "r",1,"host.dat",128')
        xt.enter('field 1,128 as x$')
        xt.enter('lset x$="six"')
        xt.enter('put 1,6')
        xt.enter('lset x$="ten"')
        xt.enter('put 1,10')
        xt.enter('close')
    expected = b'hello'.ljust(640, bytes(1)) + b'six'.ljust(128)
    expected += bytes(384) + b'ten'.ljust(128)
    assert files(disk.read_bytes())[b'HOST    DAT'] == expected
    print('PASS random PUT clears skipped bytes in an existing partial cluster', flush=True)


def test_large(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.enter('open "r",1,"hole.dat",128')
        xt.enter('field 1,128 as x$')
        xt.enter('lset x$="hello"')
        xt.enter('put 1,514')
        xt.enter('print lof(1)', ' 65792')
        xt.enter('close')
    data = files(disk.read_bytes())[b'HOLE    DAT']
    assert data == bytes(513*128) + b'hello'.ljust(128)
    with XT(work) as xt:
        xt.enter('open "r",1,"hole.dat",128')
        xt.enter('field 1,128 as x$')
        xt.enter('get 1,514')
        xt.enter('print left$(x$,5)', 'hello')
        xt.enter('close')
    print('PASS zero-filled random file and cold read beyond 64 KiB', flush=True)


def test_programs(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.line('10 print 42')
        xt.enter('save "plain",a')
        xt.enter('save "secret",p')
        xt.enter('save "native"')
        xt.enter('new')
        xt.enter('run "secret"', ' 42')
        xt.enter('new')
        xt.enter('load "plain"')
        xt.enter('run', ' 42')
        xt.enter('new')
        xt.line('20 print 13')
        xt.enter('merge "plain"')
        xt.enter('run', ' 42', ' 13')
        xt.enter('chain merge "plain"', ' 42', ' 13')
        xt.enter('new')
        xt.enter('run "native.bas"', ' 42')
    saved = files(disk.read_bytes())
    assert saved[b'PLAIN   BAS'].startswith(b'10 PRINT 42\r\n')
    assert saved[b'SECRET  BAS'][0] == 254 and saved[b'NATIVE  BAS'][0] == 255
    print('PASS native, ASCII and protected .BAS, MERGE and CHAIN MERGE', flush=True)
    # This disk has no system file. Open it with ROM and then as SYS drive B:.
    demo = work/'b.img'
    disk.write_bytes(demo.read_bytes())
    configure(work, rom=True)
    with XT(work) as xt:
        check_banner(xt, disk=False)
        xt.line('10 print 73')
        xt.enter('save "round.bas"')
    demo.write_bytes(disk.read_bytes())
    disk.write_bytes(MASTER.read_bytes())
    configure(work)
    with XT(work) as xt:
        xt.enter('run "b:round"', ' 73')
        xt.line('10 print 74')
        xt.enter('save "b:edited.bas"')
    disk.write_bytes(demo.read_bytes())
    configure(work, rom=True)
    with XT(work) as xt:
        check_banner(xt, disk=False)
        xt.enter('run "edited"', ' 74')
    configure(work)
    print('PASS tokenized .BAS round trip between ROM and SYS', flush=True)


def test_boot(work, disk):
    assert BOOT.read_bytes() == (ROOT/'build/rom/boot.bin').read_bytes()
    system = SYSTEM.read_bytes()
    assert files(MASTER.read_bytes()) == {SYSNAME: system}
    # Move the first cluster to the end of the disk, and the directory
    # entry to the second sector. Do not rely on a contiguous SYS file.
    image = bytearray(MASTER.read_bytes())
    root = 7*SIZE
    image[root+SIZE:root+SIZE+32] = image[root:root+32]
    image[root:root+SIZE:32] = bytes([0xe5])*16
    struct.pack_into('<H', image, root+SIZE+26, 714)
    image[-1024:] = image[14*SIZE:16*SIZE]
    image[14*SIZE:16*SIZE] = bytes(1024)
    set_link(image, 714, 3)
    set_link(image, 2, 0)
    assert files(image) == {SYSNAME: system}
    configure(work, rom=True)
    disk.write_bytes(image)
    with XT(work) as xt:
        check_banner(xt)
        xt.enter('print 7*9', ' 63')
    print('PASS fragmented MBASIC.SYS takes priority over ROM', flush=True)

    for offset in (-1, root+SIZE, SIZE+1000, 24, 13, SIZE, None):
        damaged = image.copy()
        if offset is None:
            set_link(damaged, 3, 3)  # cyclic, identical FATs
        elif offset == SIZE:
            damaged[SIZE] = damaged[4*SIZE] = 0  # both headers invalid
        else:
            damaged[offset] ^= 1
        disk.write_bytes(damaged)
        with XT(work) as xt:
            check_banner(xt, disk=False)
            xt.enter('print 7*9', ' 63')
        assert disk.read_bytes() == damaged
    print('PASS ROM fallback for bad checksum, absent file, invalid FATs, loop and bad BPBs', flush=True)

    disk.write_bytes(MASTER.read_bytes())
    configure(work, rom=True, ram=64)
    with XT(work) as xt:
        check_banner(xt, disk=False)
        xt.enter('print 3*5', ' 15')
    # Even the BIOS sector buffer at 7C00h needs 32 KiB. Check the
    # minimum ROM memory independently with no floppy inserted.
    (work/'test.cfg').write_text(configuration(ROOT/'tests/xt.cfg', ROM).replace('640K', '16K'))
    with XT(work) as xt:
        check_banner(xt, disk=False)
        xt.enter('print 3*5', ' 15')
    print('PASS 64 KiB floppy fallback and 16 KiB diskless ROM', flush=True)
    configure(work)


def test_init(work, disk):
    for size, sectors in ((320, 10), (720, 14)):
        image = work/f'system{size}.img'
        subprocess.run([sys.executable, ROOT/'tools/mkfat.py', image,
                        '--boot', BOOT, '--system', SYSTEM, '--size', str(size)], check=True)
        assert files(image.read_bytes()) == {SYSNAME: SYSTEM.read_bytes()}
        disk.write_bytes(image.read_bytes())
        with XT(work) as xt:
            check_banner(xt)
            xt.line(f'init {size}')
            xt.expect('Erase all files on A:? Type YES:')
            xt.line('yes')
            xt.enter('print 11', ' 11')
        blank = work/f'blank{size}.img'
        subprocess.run([sys.executable, ROOT/'tools/mkfat.py', blank,
                        '--boot', BOOT, '--size', str(size)], check=True)
        formatted = disk.read_bytes()
        assert formatted[:sectors*SIZE] == blank.read_bytes()[:sectors*SIZE]
        assert not files(formatted)
    print('PASS SYS boots and INIT writes the shared loader on both sizes', flush=True)


def test_errors(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.enter('open "o",1,"t.dat"')
        xt.enter('open "i",2,"a:t.dat"', 'File already open')
        xt.enter('close')
        xt.enter('open "i",1,"t.dat"')
        xt.enter('init', 'File already open')
        xt.enter('close')
        xt.enter('kill "mbasic.sys"', 'Device I/O Error')
        xt.enter('open "o",1,"abcdefghi.dat"', 'Bad file name')
        xt.enter('open "i",1,"gone.dat"', 'File not found')
        xt.line('10 print 733')
        xt.enter('save "orig"')
    image = bytearray(disk.read_bytes())
    assert files(image)[SYSNAME] == SYSTEM.read_bytes()
    for cl in range(2, 715):
        value, = struct.unpack_from('<H', image, SIZE + cl + cl//2)
        if not (value >> (4 * (cl & 1))) & 0xfff:
            set_link(image, cl, 0xff7)
    disk.write_bytes(image)
    with XT(work) as xt:
        xt.line('10 print 17')
        xt.enter('save "orig"', 'Disk full')
        xt.enter('open "o",1,"full.dat"', 'Disk full')
        xt.enter('run "orig"', ' 733')
    assert disk.read_bytes() == image
    print('PASS duplicate opens, INIT guard, SYS protection and full disk preservation', flush=True)


def test_reboot(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.enter('open "o",1,"reboot.txt"')
        xt.enter('write #1,17')
        xt.line('system')
        rows = [s for s in xt.screen() if s]
        assert '[Disk BASIC]' in rows[-5] and rows[-1] == 'Ok', rows
        xt.enter('print 5', ' 5')
    assert files(disk.read_bytes())[b'REBOOT  TXT'] == b'17\r\n\x1a'
    print('PASS SYSTEM closes output before rebooting', flush=True)


def test_memory(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.enter('date$="02/29/2000"')
        xt.enter('print date$', '02-29-2000')
        xt.enter('date$="02/29/2001"', 'Illegal function call')
        xt.enter('time$="23:59:59"')
        # Wait one second of guest time, independent of host speed.
        def ticks():
            xt.command('save ticks.bin bin 0040:006c 4')
            return int.from_bytes((work/'ticks.bin').read_bytes(), 'little')

        start = ticks()
        for _ in range(20):
            xt.command('c 1000000')
            if (ticks()-start) % 0x1800b0 >= 19:
                break
        else:
            raise TimeoutError('BIOS clock did not advance one second')
        xt.enter('print date$', '03-01-2000')
        xt.enter('def seg=8000')
        xt.enter('poke 0,77')
        xt.enter('bsave "mem.bin",0,1')
        xt.enter('poke 0,33')
        xt.enter('bload "mem.bin",0')
        xt.enter('print peek(0)', ' 77')
    print('PASS leap date, midnight rollover and BSAVE/BLOAD', flush=True)


class DemoXT(XT):
    def ready(self):
        # GLaBIOS uses a different keyboard loop from the IBM XT BIOS.
        for _ in range(120):
            self.command('c 100000')
            rows = [s for s in self.screen() if s]
            if rows and rows[-1] == 'Ok' and any('Microsoft BASIC' in s for s in rows):
                return
        raise AssertionError(rows)


def test_demos(work):
    # Exercise the two launchers independently. Only the selected floppy
    # and, for the ROM demo, the BASIC ROM are installed alongside GLaBIOS.
    for target, launcher in (('rom', 'rombasic'), ('sys', 'diskbasic')):
        folder = work/target/'pce'
        folder.mkdir(parents=True)
        for filename in (launcher, f'{launcher}.cfg'):
            shutil.copy2(ROOT/'pce'/filename, folder)
        shutil.copytree(ROOT/'pce/rom', folder/'rom')
        is_sys = target == 'sys'
        if is_sys:
            image = ROOT/'build/sys/diskbasic.img'
        else:
            image = ROOT/'build/rom/rombasic.img'
            shutil.copyfile(ROM, folder.parent/'mbasic.rom')
        disk = folder/f'{launcher}.img'
        shutil.copyfile(image, disk)
        original = files(disk.read_bytes())
        assert (SYSNAME in original) == is_sys
        assert b'DEMO    BAS' in original
        for count in (1, 2):
            with DemoXT(folder, [f'./{launcher}', '-t', 'null']) as xt:
                check_banner(xt, disk=is_sys)
                xt.line('run "demo"')
                xt.expect(f'  Visit number {count}')
            if is_sys:
                record = struct.pack('<h14s', count, b'DISK BASIC    ') + bytes(112)
            else:
                record = f'{count}\r\n\x1a'.encode()
            assert files(disk.read_bytes()) == {**original, b'DEMO    DAT': record}
        print(f'PASS {launcher} with only {launcher}.img and a persistent counter', flush=True)


def run(work):
    configure(work)
    disk = work/'a.img'
    (work/'b.img').write_bytes((ROOT/'build/rom/rombasic.img').read_bytes())
    test_directory(work, disk, MASTER.read_bytes())
    for test in (test_append, test_files, test_names, test_random, test_gap, test_large, test_programs,
                 test_boot, test_init, test_errors, test_reboot, test_memory):
        test(work, disk)
    test_demos(work)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        run(Path(tmp))
