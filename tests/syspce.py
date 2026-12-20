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


class ShiftXT(XT):
    booting = True

    def ready(self):
        if not self.booting:
            return super().ready()
        # Hold Shift from the loader's handoff until BASIC requests input.
        state = self.command('gb 1100:0000')
        assert b'1100:0000' in state.splitlines()[1], state
        self.command('key +shift')
        super().ready()
        self.command('key -shift')
        self.booting = False


def test_autoexec(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        check_banner(xt)
        assert [s for s in xt.screen() if s][-2].endswith(' Bytes free')
        xt.line('10 print 8675')
        xt.enter('save "autoexec.bas"')
    saved = disk.read_bytes()
    assert files(saved)[b'AUTOEXECBAS'][0] == 255
    with XT(work) as xt:
        check_banner(xt)
        rows = [s for s in xt.screen() if s]
        assert rows[-2:] == [' 8675', 'Ok'] and rows.count('Ok') == 1, rows
        xt.enter('print 5', ' 5')
        xt.enter('system')
        xt.enter('list')
    with ShiftXT(work) as xt:
        check_banner(xt)
        assert ' 8675' not in xt.screen()
        xt.enter('list')
        xt.enter('run "autoexec"', ' 8675')
    assert disk.read_bytes() == saved
    print('PASS optional AUTOEXEC.BAS, cold boot, Shift bypass and SYSTEM', flush=True)

    # The same floppy falls back to ROM when RAM is too small for Disk BASIC.
    configure(work, rom=True, ram=64)
    with XT(work) as xt:
        check_banner(xt, disk=False)
        assert ' 8675' not in xt.screen()
        xt.enter('run "autoexec"', ' 8675')
    configure(work)
    print('PASS ROM fallback ignores AUTOEXEC.BAS until explicitly run', flush=True)


def test_startfiles(work, disk):
    source = work/'hello.bas'
    source.write_bytes(b'10 PRINT ASC("\x0c")\n20 ERROR 5\r\n\x1a')
    image = work/'nosys.img'
    result = subprocess.run([sys.executable, ROOT/'tools/mkfat.py', image,
                             '--boot', BOOT, '--autoexec', source], capture_output=True, text=True)
    assert result.returncode == 2 and '--autoexec requires --system' in result.stderr, result
    assert not image.exists()
    print('PASS floppy builder requires MBASIC.SYS for --autoexec', flush=True)

    # A Disk BASIC build has its own boot sector, even without make rom.
    builder = work/'tools/mkfat.py'
    builder.parent.mkdir()
    shutil.copyfile(ROOT/'tools/mkfat.py', builder)
    loader = work/'build/sys/boot.bin'
    loader.parent.mkdir(parents=True)
    shutil.copyfile(BOOT, loader)
    for mode in ('ASCII', 'protected'):
        image = work/f'{mode}.img'
        subprocess.run([sys.executable, builder, image, '--size', '320',
                        '--system', SYSTEM, '--autoexec', source], check=True, timeout=10)
        disk.write_bytes(image.read_bytes())
        if mode == 'ASCII':
            assert files(disk.read_bytes())[b'AUTOEXECBAS'] == b'10 PRINT ASC("\x0c")\r\n20 ERROR 5\r\n\x1a'
        with XT(work) as xt:
            check_banner(xt)
            rows = [s for s in xt.screen() if s]
            assert rows[-3:] == [' 12', 'Illegal function call in 20', 'Ok'], rows
            xt.enter('print 5', ' 5')
            if mode == 'ASCII':
                xt.enter('save "autoexec",p')
        saved = files(disk.read_bytes())[b'AUTOEXECBAS']
        assert saved[0] == 254
        if mode == 'ASCII':
            source.write_bytes(saved)
        else:
            assert saved == source.read_bytes()
    print('PASS ASCII and protected startup programs return to Ok after a BASIC error', flush=True)

    # Damage just the startup file, leaving the system loader and both FATs consistent.
    damaged = bytearray(disk.read_bytes())
    entry = 3*SIZE+32
    assert damaged[entry:entry+11] == b'AUTOEXECBAS'
    cluster, = struct.unpack_from('<H', damaged, entry+26)
    set_link(damaged, cluster, cluster)
    disk.write_bytes(damaged)
    with XT(work) as xt:
        check_banner(xt)
        rows = [s for s in xt.screen() if s]
        assert rows[-2:] == ['Device I/O Error', 'Ok'], rows
        xt.enter('print 7*9', ' 63')
    assert disk.read_bytes() == damaged
    print('PASS unreadable AUTOEXEC.BAS reports an error without rebooting', flush=True)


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
            xt.enter('system')
            xt.enter('print 12', ' 12')
        blank = work/f'blank{size}.img'
        subprocess.run([sys.executable, ROOT/'tools/mkfat.py', blank,
                        '--boot', BOOT, '--size', str(size)], check=True)
        formatted = disk.read_bytes()
        assert formatted[:sectors*SIZE] == blank.read_bytes()[:sectors*SIZE]
        assert not files(formatted)
    print('PASS INIT on both sizes and SYSTEM without MBASIC.SYS', flush=True)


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


def test_reset(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.line('10 print 77')
        xt.enter('v=123')
        xt.enter('date$="02/29/2000"')
        xt.enter('open "o",1,"reset.txt"')
        xt.enter('write #1,17')
        xt.enter('system')
        xt.enter('list')
        xt.enter('print v', ' 0')
        xt.enter('print date$', '02-29-2000')
    assert files(disk.read_bytes())[b'RESET   TXT'] == b'17\r\n\x1a'
    print('PASS SYSTEM closes output and clears programs and variables', flush=True)


def test_monitor(work, disk):
    def vectors(xt):
        xt.command('save vectors.bin bin 0:4 c')
        return (work/'vectors.bin').read_bytes()

    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        check_banner(xt)
        xt.line('10 mon=777')
        xt.enter('run')
        xt.enter('mon 9', 'Syntax error')
        xt.enter('def seg=&h1c00')
        before = vectors(xt)
        xt.line(' mon  ')
        xt.expect('MON  1C00:0000   ? for help   Q for BASIC')
        xt.line('?')
        xt.expect('Q                   Return to BASIC')
        # MOV AX,1234 / INC AX / MOV CS:[0010],AL / RETF
        xt.line('e 0 b8 34 12 40 2e a2 10 00 cb')
        xt.line('e 10 00')
        xt.line('u 0 l 9')
        xt.expect('1C00:0000 B83412        MOV AX,1234')
        xt.line('g =0 3')
        rows = [s for s in xt.screen() if s]
        assert 'AX=1234' in rows[-4] and 'SP=4000' in rows[-4], rows
        assert rows[-3].startswith('DS=1C00  ES=1C00  SS=1C00  CS=1C00  IP=0003'), rows
        assert vectors(xt) != before
        # Rejected execution addresses must leave the next T at INC AX.
        for command in ('d 0 l 0', 'd 10 f', 'u 0 l 0', 't 0', 't =0 0', 'g =0 xyz'):
            xt.line(command)
            rows = [s for s in xt.screen() if s]
            assert rows[-2].strip() == '^ Error' and rows[-1] == '-', rows
        xt.line('t')
        rows = [s for s in xt.screen() if s]
        assert 'AX=1235' in rows[-5] and rows[-2].endswith('CS:0010=00'), rows
        xt.line('v')
        xt.expect('MON code    1A00:0000')
        xt.expect('Target CS:IP 1C00:0004')
        xt.line('q')
        assert vectors(xt) == before
        xt.enter('list', '10 MON=777')
        xt.enter('print mon', ' 777')
        xt.enter('bsave "inc.bin",0,9')
        xt.enter('poke 0,0')
        xt.enter('bload "inc.bin",0')
        xt.enter('p=0:call p')
        xt.enter('print peek(16)', ' 53')
        xt.line('mon')
        xt.line('d 0 l 9')
        assert any('1C00:0000  B8 34 12 40 2E A2 10 00-CB' in s for s in xt.screen())
        xt.line('q')
        xt.enter('save "lock",p')
        xt.enter('load "lock"')
        xt.enter('mon', 'Illegal function call')
    print('PASS MON edit, disassembly, breakpoint, trace, Q, BSAVE/BLOAD and CALL', flush=True)

    configure(work, ram=640)
    with XT(work) as xt:
        xt.line('mon')
        xt.line('e 0 90 cb')
        xt.line('t')
        rows = [s for s in xt.screen() if s]
        assert 'SP=0000' in rows[-4] and 'CS=1C00  IP=0001' in rows[-3], rows
        xt.line('q')
        xt.enter('print 5', ' 5')
        xt.line('mon')
        xt.line('e fffe 90 40')
        xt.line('u fffe ffff')
        rows = [s for s in xt.screen() if s]
        assert rows[-2].startswith('1C00:FFFF 40') and rows[-1] == '-', rows
        # A full segment used to wrap the byte count to zero and stop
        # after one instruction. Check progress without printing 32K lines.
        xt.line('e 0 90 48')
        xt.type_line('u 0 ffff')
        for _ in range(10):
            xt.command('c 100000')
            if any(s.startswith('1C00:0001 48') for s in xt.screen()):
                break
        else:
            raise AssertionError(xt.screen())
    configure(work)
    print('PASS MON full 64 KiB user segment on a 640 KiB PC', flush=True)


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


def test_video(work, disk):
    disk.write_bytes(MASTER.read_bytes())
    with XT(work) as xt:
        xt.line('10 color 14,1:cls:locate 3,5:print "hello"')
        xt.line('20 color ,2:locate 7,6*2:print pos(0)')
        xt.enter('save "screen"')
        xt.enter('new')
        xt.line('run "screen"')
        rows = xt.screen()
        assert rows[2] == '    hello' and rows[6] == '            12' and rows[7] == 'Ok', rows
        cells = (work/'screen.bin').read_bytes()
        assert cells[:2] == b' \x1e' and cells[2*(2*80+4):][:2] == b'h\x1e'
        assert cells[2*(6*80+12):][:2] == b'1\x2e'
        xt.line('list')
        xt.expect('10 COLOR 14,1:CLS:LOCATE 3,5:PRINT "hello"')
        for command in ('locate 0,1', 'locate 26,1', 'locate 1,81', 'locate ,,2',
                        'color 32', 'color ,8', 'color ,,16'):
            xt.enter(command, 'Illegal function call')
        # A full row must advance exactly once, with or without a trailing CR/LF.
        for command in ('print "a";"b";', 'print "a":print "b"'):
            xt.line('cls:locate 3,80:' + command)
            rows = xt.screen()
            assert rows[2:5] == [' '*79 + 'a', 'b', 'Ok'], rows
        xt.line('width 40:cls:locate 3,40:print "a";"b";')
        rows = xt.screen()
        assert rows[2:5] == [' '*39 + 'a', 'b', 'Ok'], rows
        xt.enter('width 80')
        xt.enter('color 7,0')
    print('PASS CLS, COLOR and LOCATE, margins, attributes, POS and tokenized round trip', flush=True)


def test_hamurs(work):
    with XT(work) as xt:
        def answer(text, prompt):
            xt.line(text)
            rows = [row for row in xt.screen() if row]
            assert rows[-1] == prompt, rows

        abdicate = 'DO YOU WISH TO ABDICATE?'
        answer('run "hamurs"', abdicate)
        answer('maybe', abdicate)
        answer('no', 'BUY?')
        answer('-1', 'BUY?')
        answer('0', 'SELL?')
        answer('0', 'BUSHELS FOR FOOD?')
        answer('2800', 'ACRES TO PLANT?')
        answer('999', 'ACRES TO PLANT?')
        answer('1', 'ACRES TO PLANT?')
        answer('0', abdicate)
        xt.expect('RATS DESTROYED  0  BUSHELS,  0  BUSHELS IN STORE')
        answer('yes', 'Ok')
    print('PASS HAMURS retries invalid answers and checks seed before planting', flush=True)


def test_examples(work, disk):
    # Rebuild an isolated floppy. The writable demo may hold a user startup file.
    samples = [ROOT/'pce'/f'{name}.bas' for name in ('bios', 'window', 'notes', 'mandel', 'maze', 'hamurs')]
    extensions = [ROOT/'build/sys/bios.bin', ROOT/'build/sys/window.bin']
    image = work/'samples.img'
    subprocess.run([sys.executable, ROOT/'tools/mkfat.py', image, '--size', '720',
                    '--system', SYSTEM, '--demo', ROOT/'pce/diskdemo.bas',
                    '--examples', *extensions, *samples], check=True, timeout=10)
    original = files(image.read_bytes())
    built = files((ROOT/'build/sys/diskbasic.img').read_bytes())
    for name, data in original.items():
        assert built.get(name) == data, name
    disk.write_bytes(image.read_bytes())
    test_hamurs(work)
    with XT(work) as xt:
        xt.line('run "bios"')
        assert xt.screen()[3] == '           Press one key'
        xt.command('key z')
        xt.ready()
        assert xt.screen()[5] == '           Your name'
        xt.command('key x')
        xt.command('c 100000')
        xt.command('key backspace')
        xt.ready()
        xt.line('ada')
        xt.expect('           Press one key z')
        xt.expect('Hello, ada')
    print('PASS BIOS.BIN character and line input, backspace, clear and positioning', flush=True)

    # Exercise the documented edit on a copy, then use it from BASIC.
    with XT(work) as xt:
        xt.enter('def seg=&h1c00')
        xt.line('mon')
        xt.line('l bios.bin')
        xt.line('u 81 82')
        xt.expect('1C00:0081 B707          MOV BH,07')
        xt.line('e 82 1f')
        xt.line('e 100 9a 06 00 00 1c 90')
        xt.line('g =100 105')
        rows = [s for s in xt.screen() if s]
        assert 'CS=1C00  IP=0105' in rows[-3] and rows[-1] == '-', rows
        assert (work/'screen.bin').read_bytes()[-2:] == b' \x1f'
        xt.line('w blue.bin 0 l c0')
        xt.line('e 82 07')
        xt.line('q')
        xt.enter('bload "blue.bin",0')
        xt.enter('print peek(130)', ' 31')
        xt.line('wipe%=6:call wipe%')
        assert xt.screen()[0] == 'Ok' and (work/'screen.bin').read_bytes()[-2:] == b' \x1f'
        xt.enter('bsave "test.bin",0,192')
        xt.line('mon')
        xt.line('l test.bin 200')
        xt.line('w copy.bin 200 2bf')
        xt.line('l demo.bas')
        xt.expect('Bad BSAVE file')
        for command in ('l test.bin 3fff', 'w blue.bin 3fff l 2'):
            xt.line(command)
            assert [s for s in xt.screen() if s][-2:] == ['Outside user RAM', '-']
        xt.line('l missing.bin')
        xt.expect('File not found')
        xt.enter('print 5', ' 5')
    saved = files(disk.read_bytes())
    blue = bytearray(original[b'BIOS    BIN'])
    blue[7+0x82] = 0x1f
    assert saved[b'BLUE    BIN'] == saved[b'TEST    BIN'] == blue
    struct.pack_into('<H', blue, 3, 0x200)
    assert saved[b'COPY    BIN'] == blue
    assert all(saved[name] == data for name, data in original.items())
    print('PASS MON L/W, BIOS edit, far call, BLOAD/BSAVE, relocation and bounds', flush=True)

    def wait_text(xt, text):
        for _ in range(80):
            xt.command('c 200000')
            rows = xt.screen()
            if any(text in row for row in rows):
                return rows
        raise AssertionError(rows)

    with XT(work) as xt:
        xt.type_line('run "window"')
        wait_text(xt, '[Q] Quit')
        menu = (work/'screen.bin').read_bytes()
        xt.command('key h')
        rows = wait_text(xt, 'restore the screen.')
        assert rows[5] == ' '*16 + '╔' + '═'*46 + '╗', rows
        xt.command('key space')
        for _ in range(80):
            xt.command('c 200000')
            rows = xt.screen()
            if (work/'screen.bin').read_bytes() == menu:
                break
        else:
            raise AssertionError(rows)
        xt.command('key 1')
        wait_text(xt, 'FLOPPY NOTEPAD')
        wait_text(xt, '[Q] Quit')
        xt.command('key q')
        xt.ready()
        xt.expect('Ok')
    print('PASS WINDOW popup restores every character and attribute, then launches NOTES', flush=True)

    for visit in range(2):
        with XT(work) as xt:
            xt.type_line('run "notes"')
            rows = wait_text(xt, '[Q] Quit')
            assert rows[4] == ' '*7 + '╔' + '═'*62 + '╗', rows
            if not visit:
                xt.command('key e')
                wait_text(xt, '[Esc] Cancel')
                xt.type_line('hello')
                rows = wait_text(xt, '[Q] Quit')
            assert rows[8][9:14] == 'hello', rows
            xt.command('key q')
            xt.ready()
            assert xt.screen()[0] == 'Ok'
    assert files(disk.read_bytes())[b'NOTES   DAT'] == b'hello'.ljust(60) + bytes(68)
    print('PASS NOTES CP437 frame, INKEY$, save and read after reboot', flush=True)

    with XT(work) as xt:
        xt.type_line('run "mandel"')
        for _ in range(80):
            xt.command('c 1000000')
            rows = xt.screen()
            if rows[23] == 'Ok':
                break
        else:
            raise AssertionError(rows)
        cells = (work/'screen.bin').read_bytes()
        for row in range(2, 23):
            assert rows[row] == ' ' + '█'*78, rows
            assert cells[160*row:160*(row+1)] == cells[160*(24-row):160*(25-row)]
        assert len(set(cells[160*2+1:160*23:2])) >= 10
    print('PASS MANDEL completes with 21 mirrored color rows', flush=True)


class DemoXT(XT):
    def ready(self):
        self.wait_prompt('Ok')

    def wait_prompt(self, prompt):
        # GLaBIOS uses a different keyboard loop from the IBM XT BIOS.
        for _ in range(120):
            self.command('c 100000')
            rows = [s for s in self.screen() if s]
            # XT checks the banner at boot. Later commands can scroll it off.
            if rows and rows[-1] == prompt:
                return
        raise AssertionError(rows)


def test_demos(work):
    # Exercise both launchers with GLaBIOS. Only the ROM demo has a BASIC ROM.
    for target, launcher in (('rom', 'rombasic'), ('sys', 'diskbasic')):
        folder = work/target/'pce'
        folder.mkdir(parents=True)
        for filename in (launcher, f'{launcher}.cfg'):
            shutil.copy2(ROOT/'pce'/filename, folder)
        shutil.copytree(ROOT/'pce/rom', folder/'rom')
        is_sys = target == 'sys'
        disk = folder/f'{launcher}.img'
        if is_sys:
            # A stale floppy beside the launcher must not shadow the build.
            shutil.copyfile(MASTER, disk)
            disk = folder.parent/'build/sys/diskbasic.img'
            disk.parent.mkdir(parents=True)
            # Use a fresh demo counter without running a user's AUTOEXEC.BAS.
            assert files((ROOT/'build/sys/diskbasic.img').read_bytes())[SYSNAME] == SYSTEM.read_bytes()
            subprocess.run([sys.executable, ROOT/'tools/mkfat.py', disk, '--size', '720',
                            '--boot', BOOT, '--system', SYSTEM, '--demo', ROOT/'pce/diskdemo.bas'],
                           check=True)
        else:
            shutil.copyfile(ROOT/'build/rom/rombasic.img', disk)
            shutil.copyfile(ROM, folder.parent/'mbasic.rom')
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
        print(f'PASS {launcher} boots the expected floppy and persists the counter', flush=True)
        if is_sys:
            with DemoXT(folder, [f'./{launcher}', '-t', 'null']) as xt:
                xt.type_line('mon')
                xt.wait_prompt('-')
                xt.expect('MON  1C00:0000   ? for help   Q for BASIC')
                xt.line('q')
                xt.enter('load "demo"')
                xt.enter('save "autoexec.bas"')
                xt.enter('system')
            assert files(disk.read_bytes())[b'DEMO    DAT'] == record
            with DemoXT(folder, [f'./{launcher}', '-t', 'null']) as xt:
                xt.expect('  Visit number 3')
            assert files(disk.read_bytes())[b'DEMO    DAT'] == struct.pack(
                '<h14s', 3, b'DISK BASIC    ') + bytes(112)
            print('PASS GLaBIOS MON, Q, SYSTEM and boot-only AUTOEXEC.BAS', flush=True)


def run(work):
    configure(work)
    disk = work/'a.img'
    (work/'b.img').write_bytes((ROOT/'build/rom/rombasic.img').read_bytes())
    test_directory(work, disk, MASTER.read_bytes())
    for test in (test_append, test_files, test_names, test_random, test_gap, test_large, test_programs,
                 test_autoexec, test_startfiles, test_boot, test_init, test_errors, test_reset,
                 test_monitor, test_memory, test_video, test_examples):
        test(work, disk)
    test_demos(work)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        run(Path(tmp))
