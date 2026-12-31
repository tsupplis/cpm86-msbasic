"""Check Disk BASIC double multiply and divide in PCE with and without an 8087.

Both runs must match the exact results of mbf.py and each other. The 8087
run must also be faster, which shows that the 8087 was used. Run after make sys.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import mbf
from rompce import ROOT, XT, files
from syspce import BOOT, SYSTEM, configure

CASES = 1000
LOOPS = 12000
PROGRAM = f'''10 OPEN "R",1,"OPS.BIN",16:FIELD 1,8 AS A$,8 AS B$
20 OPEN "R",2,"RES.DAT",16:FIELD 2,8 AS P$,8 AS Q$
30 FOR I=1 TO {CASES}:GET 1,I:A#=CVD(A$):B#=CVD(B$)
40 LSET P$=MKD$(A#*B#):LSET Q$=MKD$(A#/B#):PUT 2,I:NEXT
50 CLOSE:OPEN "O",3,"TIME.TXT":DEF SEG=&H40
60 A#=1.234567890123456#:B#=7.654321098765432#
70 GOSUB 200:FOR I=1 TO {LOOPS}:C#=A#:NEXT:GOSUB 210
80 GOSUB 200:FOR I=1 TO {LOOPS}:C#=A#*B#:NEXT:GOSUB 210
90 GOSUB 200:FOR I=1 TO {LOOPS}:C#=A#/B#:NEXT:GOSUB 210
100 CLOSE:PRINT "NPXDONE":END
200 T=PEEK(&H6C)+256*PEEK(&H6D):RETURN
210 U=PEEK(&H6C)+256*PEEK(&H6D)-T:IF U<0 THEN U=U+65536!
220 PRINT #3,U:RETURN
'''


class Batch(XT):
    def __enter__(self):
        # Overflow messages scroll the banner away, so skip the base check for it.
        try:
            self.prompt()
            self.ready()
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def ready(self):
        """Wait for AUTOEXEC.BAS to return to the prompt."""
        for _ in range(200):
            try:
                super().ready()
            except AssertionError:
                continue
            if 'NPXDONE' in self.screen():
                return
        raise TimeoutError('\n'.join(self.screen()))


def run(work, pairs, npx):
    """Boot once. Return the result records and 4.77 MHz milliseconds per loop pass."""
    work.mkdir()
    configure(work)
    cfg = work/'test.cfg'
    text = cfg.read_text()
    speed = int(re.search(r'(?m)^\s*speed\s*=\s*(\d+)$', text)[1])
    cfg.write_text(text + ('npx { model = "8087" timing = 1 }\n' if npx else ''))
    (work/'ops.bin').write_bytes(b''.join(a + b for a, b in pairs))
    (work/'autoexec.bas').write_bytes(PROGRAM.replace('\n', '\r\n').encode('ascii') + b'\x1a')
    disk = work/'a.img'
    disk.unlink(missing_ok=True)
    subprocess.run([sys.executable, ROOT/'tools/mkfat.py', disk, '--boot', BOOT, '--system', SYSTEM,
                    '--size', '720', '--autoexec', work/'autoexec.bas', '--examples', work/'ops.bin'],
                   check=True)
    (work/'b.img').write_bytes(disk.read_bytes())
    with Batch(work):
        pass
    saved = files(disk.read_bytes())
    ticks = [float(value) for value in saved[b'TIME    TXT'].partition(b'\x1a')[0].split()]
    return saved[b'RES     DAT'], [t / 18.2065 / LOOPS * speed * 1000 for t in ticks]


def main(work):
    pairs = mbf.operands(CASES)
    with ThreadPoolExecutor() as pool:
        plain = pool.submit(run, work/'software', pairs, False)
        npx = pool.submit(run, work/'8087', pairs, True)
        (software, slow), (hardware, fast) = plain.result(), npx.result()
    mbf.check('software', pairs, software)
    mbf.check('8087', pairs, hardware)
    assert hardware == software, '8087 and software results differ'
    print(f'PASS {2*CASES} double multiply and divide results exact and identical '
          'with and without an 8087', flush=True)
    # PCE times the 8087 register operations only, so its gain is an upper bound.
    for name, before, after in zip(('multiply', 'divide'), slow[1:], fast[1:]):
        before, after = before - slow[0], after - fast[0]
        assert after < 0.8 * before, (name, before, after)
        print(f'PASS 8087 {name} {before/after:.1f} times faster at 4.77 MHz '
              f'({before:.2f} ms to {after:.2f} ms)', flush=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        main(Path(tmp))
