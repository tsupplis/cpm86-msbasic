"""Exercise the ROM with the 1982 IBM XT BIOS in PCE. See README for usage."""
import argparse
import os
from pathlib import Path
import pty
import re
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SIZE = 512


class XT:
    def __init__(self, work, command=None):
        self.work = work
        self.monitor, child = pty.openpty()
        self.process = subprocess.Popen(
            command or ['pce-ibmpc', '-c', 'test.cfg', '-t', 'null', '-g', 'vga'],
            cwd=work, stdin=child, stdout=child, stderr=child)
        os.close(child)

    def __enter__(self):
        try:
            self.prompt()
            self.ready()
            assert any('Microsoft BASIC' in line for line in self.screen())
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        try:
            os.write(self.monitor, b'q\n')
            deadline = time.monotonic() + 5
            while self.process.poll() is None and time.monotonic() < deadline:
                if select.select([self.monitor], [], [], 0.05)[0]:
                    try:
                        os.read(self.monitor, 16384)
                    except OSError:
                        break
            self.process.wait(timeout=2)
        finally:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            os.close(self.monitor)

    def prompt(self):
        output = bytearray()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if select.select([self.monitor], [], [], 0.01)[0]:
                output.extend(os.read(self.monitor, 16384))
            elif output.endswith(b'\n-'):
                return output
        raise TimeoutError('PCE monitor did not return')

    def command(self, command):
        os.write(self.monitor, command.encode('ascii') + b'\n')
        return self.prompt()

    def ready(self):
        # IBM XT BIOS 11/08/82 INT 16h loop waiting for the next keystroke.
        # A pending IRQ 1 can leave the BIOS at this address before it
        # consumes Return. Require a stable wait over two monitor samples.
        waiting = False
        for _ in range(120):
            state = self.command('c 100000')
            idle = b'INT=09*' not in state and re.search(rb'F000:E84[0249D] ', state)
            if idle and waiting:
                return
            waiting = bool(idle)
        raise AssertionError(self.screen())

    def screen(self):
        self.command('save screen.bin bin b800:0 fa0')
        data = (self.work / 'screen.bin').read_bytes()[::2]
        return [data[i:i+80].decode('cp437').rstrip() for i in range(0, 2000, 80)]

    def type_line(self, command):
        keys = {'"': '+shift apostrophe -shift', ' ': 'space', '*': '+shift 8 -shift',
                '.': 'period', ',': 'comma', '=': 'equal', '$': '+shift 4 -shift',
                '#': '+shift 3 -shift', ':': '+shift semicolon -shift',
                '+': '+shift equal -shift', ';': 'semicolon', '-': 'minus', '%': '+shift 5 -shift',
                '/': 'slash', '&': '+shift 7 -shift', '?': '+shift slash -shift',
                '(': '+shift 9 -shift', ')': '+shift 0 -shift', '\n': 'return'}
        for char in command + '\n':
            result = self.command('key ' + keys.get(char, char))
            assert b'unknown key' not in result, result
            self.command('c 10000')

    def line(self, command):
        self.type_line(command)
        self.ready()

    def enter(self, command, *output):
        self.line(command)
        rows = [line for line in self.screen() if line]
        assert rows[-len(output)-2:] == [command, *output, 'Ok'], rows

    def expect(self, line):
        screen = self.screen()
        assert line in screen, '\n'.join(screen)


def test_chain(xt):
    xt.line('10 print n')
    xt.line('20 print s$')
    xt.line('30 print a(2)')
    xt.line('40 print z')
    xt.line('save "target"')
    xt.line('new')
    xt.line('10 n=71')
    xt.line('20 s$="carried"')
    xt.line('30 a(2)=38')
    xt.line('40 z=92')
    xt.line('50 common n,s$,a()')
    xt.line('60 f$="target"')
    xt.line('70 chain f$')
    xt.line('run')
    result = '\n'.join(xt.screen())
    assert ' 71\ncarried\n 38\n 0\nOk' in result, result
    xt.line('z=812')
    xt.line('chain "target",40,all')
    xt.expect(' 812')
    xt.line('chain "target",999')
    xt.expect('Undefined line number')
    xt.line('chain "absent"')
    xt.expect('File not found')
    xt.line('chain merge "target"')
    xt.expect('Illegal function call')


def configuration(config, rom):
    romdir = config.parent / 'rom'
    cfg = config.read_text().replace('path = "rom"', f'path = "{romdir}"')
    cfg = cfg.replace('ibm-basic-1.10.rom', str(rom))
    cfg = re.sub(r'patch_bios_int19\s*=\s*1', 'patch_bios_int19 = 0', cfg)
    cfg = re.sub(r'disk \{[^{}]*\}', '', cfg)
    cfg = re.sub(r'"sdl[^"]*"', '"null"', cfg)
    return cfg


def files(image):
    """Read our test floppies independently and account for every cluster."""
    spf, = struct.unpack_from('<H', image, 22)
    root = SIZE * (1 + 2 * spf)
    data = root + 7 * SIZE
    fat = image[SIZE:SIZE*(1+spf)]
    assert fat == image[SIZE*(1+spf):root]
    assert fat[:3] == bytes([image[21], 255, 255])
    links = {}
    for cluster in range(2, 2 + (len(image)-data)//1024):
        word, = struct.unpack_from('<H', fat, cluster + cluster//2)
        link = (word >> 4) if cluster & 1 else (word & 0xfff)
        if link:
            links[cluster] = link
    result = {}
    for pos in range(root, data, 32):
        if not image[pos]:
            break
        if image[pos] == 0xe5:
            continue
        name = bytes(image[pos:pos+11])
        assert name not in result, name
        cluster, length = struct.unpack_from('<HI', image, pos+26)
        contents = bytearray()
        for _ in range((length+1023)//1024):
            start = data + (cluster-2)*1024
            contents.extend(image[start:start+1024])
            cluster = links.pop(cluster)
        assert cluster >= 0xff8 if length else cluster == 0
        result[name] = bytes(contents[:length])
    assert not links, links
    return result


def blank(work, size):
    path = work / f'{size}.img'
    subprocess.run([sys.executable, ROOT/'tools/mkfat.py', path, '--size', str(size)],
                   check=True)
    image = path.read_bytes()
    assert len(image) == size * 1024
    geometry = {320: (640, 0xff, 1, 8), 720: (1440, 0xf9, 3, 9)}
    assert struct.unpack_from('<HBHBHHBHHH', image, 11) == (
        512, 2, 1, 2, 112, *geometry[size], 2)
    assert image[:3] == b'\xeb\x3c\x90'
    loader = (ROOT/'build/rom/boot.bin').read_bytes()
    assert 0 < len(loader) <= 448 and image[62:510] == loader.ljust(448, b'\0')
    assert image[510:512] == b'\x55\xaa'
    assert not files(image)
    return image


def test_directory(work, disk, master):
    # A zero name marks the end of the entire root, including later sectors.
    # A deleted slot (E5h) inside the directory must leave its successor live.
    root = (1 + 2*master[22])*SIZE
    for index in (1, 15, 111):
        image = bytearray(master)
        for i in range(1, index):
            pos = root + 32*i
            image[pos:pos+11] = f'F{i:07}DAT'.encode()
        pos = root + 32*index
        if index < 111:
            image[pos+32:pos+43] = b'STALE   BAS'
        else:
            image[root+32] = 0xe5
        before = files(image)
        disk.write_bytes(image)
        with XT(work) as xt:
            xt.enter('open "o",1,"new.dat"')
            xt.enter('close')
            if index == 111:
                xt.enter('open "o",1,"last.dat"')
                xt.enter('close')
                before[b'LAST    DAT'] = b'\x1a'
        assert files(disk.read_bytes()) == {**before, b'NEW     DAT': b'\x1a'}, index
    print('PASS root end marker within and across sectors, deleted and final slots', flush=True)


def test_demo(work, disk):
    # Exercise a disposable copy. The template must never collect user data.
    image = (ROOT/'build/rom/rombasic.img').read_bytes()
    programs = files(image)
    assert list(programs) == [b'DEMO    BAS']
    disk.write_bytes(image)
    for count in (1, 2):
        with XT(work) as xt:
            xt.enter('files', 'DEMO')
            xt.line('run "demo"')
            rows = [s for s in xt.screen() if s]
            assert rows[-1] == 'Ok' and f'  Visit number {count}' in rows, rows
        assert files(disk.read_bytes()) == {
            **programs, b'DEMO    DAT': f'{count}\r\n\x1a'.encode()}
    print('PASS demo program and persistent count across two boots', flush=True)


def test(config, rom, work):
    cfg = configuration(config, rom)
    configfile = work / 'test.cfg'
    configfile.write_text(cfg)
    with XT(work) as xt:
        xt.expect('Microsoft BASIC Version 5.50B  [ROM BASIC]')
        xt.line('print 7*9')
        xt.expect(' 63')
    print('PASS diskless boot and arithmetic', flush=True)

    disk = work / 'rombasic.img'
    small = blank(work, 320)
    configfile.write_text(cfg + '\ndisk { drive=0 type="auto" file="rombasic.img" }\n')
    test_demo(work, disk)
    test_directory(work, disk, (ROOT/'build/rom/rombasic.img').read_bytes())
    disk.write_bytes(small)
    with XT(work) as xt:
        xt.line('10 print 13')
        xt.enter('save "demo"')
        xt.line('10 print 1234')
        for n in range(20, 100, 10):
            xt.line(str(n) + ' rem ' + 'x'*65)
        xt.enter('save "demo.bas"')
        xt.enter('new')
        xt.enter('files', 'DEMO')
        xt.enter('load "demo"')
        xt.enter('run', ' 1234')
    saved = files(disk.read_bytes())
    assert list(saved) == [b'DEMO    BAS']
    demo = saved[b'DEMO    BAS']
    assert len(demo) > SIZE and len(demo) % 128 == 0
    assert demo[0] == 255 and demo.rstrip(b'\0').endswith(b'\0\0\0\x1a')
    print('PASS multi-sector SAVE, replacement, FILES, LOAD and RUN', flush=True)

    with XT(work) as xt:
        xt.line('run "demo"')
        xt.expect(' 1234')
        xt.line('load "absent"')
        xt.expect('File not found')
    print('PASS cold reload and missing name', flush=True)

    with XT(work) as xt:
        test_chain(xt)
    print('PASS CHAIN, COMMON, start line, ALL and errors', flush=True)

    good = disk.read_bytes()
    damaged = bytearray(good)
    # Native files have no CRC. Break the second line link after PRINT 1234.
    second = demo.index(b'\x1c\xd2\x04\x00') + 4
    damaged[good.index(demo) + second] ^= 1
    disk.write_bytes(damaged)
    with XT(work) as xt:
        xt.line('10 print 37')
        for verb in ('chain', 'load'):
            xt.enter(f'{verb} "demo"', 'Device I/O Error')
        xt.enter('run', ' 37')
    print('PASS damaged link detected before replacing RAM program', flush=True)

    for offset in (SIZE, 2*SIZE):
        damaged[offset] = 0
        disk.write_bytes(damaged)
        with XT(work) as xt:
            xt.enter('save "x"', 'Device I/O Error')
        assert disk.read_bytes() == damaged
    print('PASS mismatched FATs and bad media descriptors refused', flush=True)

    # Mark all unused clusters unavailable on this disposable disk.
    full = bytearray(good)
    full[SIZE+3:2*SIZE] = b'\xff'*(SIZE-3)
    full[2*SIZE:3*SIZE] = full[SIZE:2*SIZE]
    disk.write_bytes(full)
    with XT(work) as xt:
        xt.line('10 print 37')
        xt.enter('save "demo"', 'Disk full')
        xt.enter('run "demo.bas"', ' 1234')
        xt.enter('open "o",1,"full.dat"')
        xt.enter('write #1,17')
        xt.enter('close', 'Disk full')
    assert disk.read_bytes() == full
    print('PASS full disk preserves old program and refuses output', flush=True)

    test_init(work, disk, small)
    test_sequential(work, disk, small)
    test_large(work, disk)


def test_init(work, disk, small):
    damaged = bytearray(disk.read_bytes())
    damaged[13] = 0
    disk.write_bytes(damaged)
    with XT(work) as xt:
        xt.line('10 print 37')
        for verb in ('save', 'load', 'run', 'chain'):
            xt.enter(f'{verb} "foreign"', 'Device Unavailable')
        xt.enter('init=21')
        xt.enter('print init', ' 21')
        xt.line('20 init')
        xt.line('run')
        rows = [s for s in xt.screen() if s]
        assert rows[-5:] == ['run', ' 37', 'Syntax error in 20', 'Ok', '20'], rows
        xt.line('')  # accept the offered edit and return to direct mode
        xt.line('init 320')
        xt.expect('Erase all files on A:? Type YES:')
        xt.line('no')
    assert disk.read_bytes() == damaged
    print('PASS foreign disk protection, INIT variable, numbered line and cancellation', flush=True)

    with XT(work) as xt:
        xt.line('init')
        xt.expect('Erase all files on A:? Type YES:')
        xt.line('yes')
        xt.enter('files')
    assert disk.read_bytes()[:10*SIZE] == small[:10*SIZE]
    with XT(work) as xt:
        xt.line('10 print 91')
        xt.enter('save "fresh"')
        xt.enter('new')
        xt.enter('run "fresh"', ' 91')
    print('PASS default initialization, boot and reuse', flush=True)



def test_sequential(work, disk, small):
    # Simulate a host-created empty file. Its first cluster must be zero.
    empty = bytearray(small)
    empty[3*SIZE:3*SIZE+11] = b'SCORE   DAT'
    disk.write_bytes(empty)
    with XT(work) as xt:
        xt.enter('open "i",1,"score.dat"')
        xt.enter('print eof(1)', '-1')
        xt.enter('close')
        for name in ('a=b.dat', 'score.data', 'abcdefghi', 'a.bas'):
            xt.enter(f'open "o",1,"{name}"', 'Bad file name')
        xt.enter('open "o",1,"score.dat"')
        xt.enter('write #1,"amy",42')
        xt.enter('open "o",2,"other.dat"', 'File already open')
        xt.enter('print #1,"hello"')
        xt.enter('close')
        xt.enter('files')
    assert files(disk.read_bytes()) == {b'SCORE   DAT': b'"amy",42\r\nhello\r\n\x1a'}
    with XT(work) as xt:
        xt.enter('open "i",1,"score.dat"')
        xt.enter('print eof(1)', ' 0')
        xt.enter('input #1,n$,s')
        xt.enter('print n$,s', 'amy            42')
        xt.enter('line input #1,l$')
        xt.enter('print l$', 'hello')
        xt.enter('print eof(1)', '-1')
        xt.enter('close')
    print('PASS empty file, names, one stream, WRITE, PRINT, INPUT, LINE INPUT and EOF', flush=True)



def test_large(work, disk):
    large = blank(work, 720)
    unformatted = bytearray(len(large))
    unformatted[:4] = b'\xcd\x18\xeb\xfe'  # BIOS fallback before INIT installs the loader
    unformatted[510:512] = large[510:512]
    disk.write_bytes(unformatted)
    with XT(work) as xt:
        xt.line('init 720')
        xt.line('yes')
        xt.enter('files')
    assert disk.read_bytes() == large
    with XT(work) as xt:
        xt.line('10 print 720')
        xt.enter('save "large"')
        xt.enter('new')
        xt.enter('run "large"', ' 720')
        xt.enter('new')
        for line in ('10 open "o",1,"long.dat"', '20 for i=1 to 350',
                     '30 write #1,i', '40 next i', '50 close'):
            xt.line(line)
        xt.enter('run')
    records = b''.join(f'{n}\r\n'.encode() for n in range(1, 351)) + b'\x1a'
    assert files(disk.read_bytes())[b'LONG    DAT'] == records
    with XT(work) as xt:
        xt.enter('files', 'LARGE')
        for line in ('10 open "i",1,"long.dat"', '20 for i=1 to 350',
                     '30 input #1,j', '40 if i=j then 60', '50 print "fail"',
                     '60 next i', '70 print j', '80 print eof(1)', '90 close'):
            xt.line(line)
        xt.enter('run', ' 350', '-1')
    print('PASS 720 KiB INIT, cold boot, named RUN and multi-cluster data', flush=True)


def test_dos(config, rom, work):
    """Use both interpreters on the same tokenized file, without conversion."""
    def dos(*commands):
        script = work/'session.txt'
        script.write_text('\n'.join(commands))
        output = subprocess.check_output(
            [sys.executable, ROOT/'tools/runbas.py', work, 'mbasic86.com', script],
            timeout=30, text=True)
        return [s.strip() for s in output.splitlines() if s.strip()]

    shutil.copyfile(ROOT/'build/dos/mbasic86.com', work/'mbasic86.com')
    # Branch target and numeric tokens include embedded NULs.
    dos('10 print 42', '20 goto 40', '30 print 13', '40 print 256',
        '50 print 3.125', 'save "demo.bas"')
    program = (work/'demo.bas').read_bytes()
    assert len(program) == 128 and program[0] == 255
    # Install this one-record fixture at cluster 2 of a blank 320 KiB floppy.
    image = bytearray(blank(work, 320))
    for fat in (SIZE, 2*SIZE):
        image[fat+3:fat+5] = b'\xff\x0f'
    struct.pack_into('<11s15xHI', image, 3*SIZE, b'DEMO    BAS', 2, len(program))
    image[10*SIZE:10*SIZE+len(program)] = program
    disk = work/'rombasic.img'
    disk.write_bytes(image)
    cfg = configuration(config, rom)
    (work/'test.cfg').write_text(cfg + '\ndisk { drive=0 type="auto" file="rombasic.img" }\n')
    with XT(work) as xt:
        xt.enter('run "demo.bas"', ' 42', ' 256', ' 3.125')
        xt.enter('save "round"')
        xt.line('10 print 77')
        xt.enter('save "edited.bas"')
    saved = files(disk.read_bytes())
    (work/'round.bas').write_bytes(saved[b'ROUND   BAS'])
    (work/'edited.bas').write_bytes(saved[b'EDITED  BAS'])
    output = dos('run "round.bas"', 'save "again.bas"', 'run "edited.bas"')
    expected = ['run "round.bas"', '42', '256', '3.125', 'Ok',
                'save "again.bas"', 'Ok', 'run "edited.bas"', '77', '256', '3.125', 'Ok']
    start = output.index(expected[0])
    assert output[start:start+len(expected)] == expected, output
    end = program.index(b'\x00\x00\x00\x1a') + 4
    assert (work/'again.bas').read_bytes()[:end] == program[:end]
    print('PASS DOS SAVE, ROM RUN and SAVE, DOS RUN and binary round trip', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', nargs='?', type=Path, default=ROOT/'tests/xt.cfg',
                        help='IBM XT configuration (default: tests/xt.cfg)')
    parser.add_argument('--dos', action='store_true',
                        help='also exchange programs with the DOS build under emu2')
    args = parser.parse_args()
    rom = ROOT/'build/rom/mbasic.rom'
    with tempfile.TemporaryDirectory() as tmp:
        test(args.config.resolve(), rom, Path(tmp))
    if args.dos:
        with tempfile.TemporaryDirectory() as tmp:
            test_dos(args.config.resolve(), rom, Path(tmp))
