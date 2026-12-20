# MBASIC 5.50B — BASIC-86 for MS-DOS, CP/M-86, ROM and floppy boot

This text-mode interpreter uses the 1983 GW-BASIC sources with the
BASIC-86 language and token format. One source tree builds four configurations.

| Build | File | Startup |
|---|---|---|
| `make dos` | `build/dos/mbasic86.com` | MS-DOS |
| `make cpm` | `build/cpm/mbasic86.cmd` | CP/M-86 |
| `make rom` | `build/rom/mbasic.rom` | [32 KiB ROM](#ibm-pc-standalone-rom) with FAT12 on A: |
| `make sys` | `build/sys/mbasic.sys` | [Disk BASIC](#ibm-pc-disk-basic) from FAT12 with A: and B: |

Both standalone configurations use the PC system BIOS. Disk BASIC runs
from RAM on a machine without a BASIC ROM or installed operating system.

GW-BASIC is also integrated to the companion project [msdos40-kernel](https://github.com/tsupplis/msdos40-kernel) with the explicit goal to be a 3.23 compatible replacement.

A similar but far more advanced approach can also be found at [gw-basic-2026](https://github.com/evvaletov/gw-basic-2026). If you intent to work on *nix and more recent ms-dos environment, have a look at it.

Another interesting project is [mbasic 5.21 reconstruction](https://github.com/avwohl/mbasic2025).

## 1. Why and what

| | |
|---|---|
| Why | Fun, nostalgia and history: get a working, buildable Microsoft BASIC-86 back from published source |
| Source | [microsoft/GW-BASIC](https://github.com/microsoft/GW-BASIC) (1983, MIT) |
| Result | A shared interpreter with DOS, CP/M-86 and standalone PC BIOS backends |
| Rule | May do more than 5.28 / 5.22, never less |
| Manual | [docs/basic-5.0.pdf](docs/basic-5.0.pdf): BASIC-80 5.0 reference manual, also valid for this version (5.50 follows the 5.x language) |

### The family, as far as the sources tell

| Product | Year | CPU / OS | Relation |
|---|---|---|---|
| Altair BASIC | 1975 | 8080 | Origin of `BINTRP` ("Bill Gates and Paul Allen", Monte Davidoff math) |
| BASIC Rev. 4.51 [CP/M Version] | 1977 | 8080 / CP/M-80 | Earlier CP/M release (banner: "Copyright 1977 (C) by Microsoft"), before the 5.x line and MBASIC.COM naming; not part of these sources, binary kept in `ref/` |
| BASIC-80 (MBASIC) 5.21 | ~1981 | 8080 / CP/M-80 | Disk BASIC 5.x, the language MBASIC users know |
| BASIC-86 5.22 | 1982 | 8086 / CP/M-86 | 5.x mechanically translated from 8080 to 8086 (headers: "translation created … by Version 4.3") |
| MBASIC 5.28 | 1983 | 8086 / MS-DOS | Same 5.x line on MS-DOS; adds BLOAD/BSAVE, CALLS, DATE$, TIME$ |
| GW-BASIC | 1983 | 8086 / MS-DOS | Same translated core + generalized I/O (GIO), screen editor, graphics, sound, events |
| **MBASIC 5.50B** (this) | 2026 | 8086 / MS-DOS, CP/M-86, ROM, SYS | GW-BASIC core, 5.28 tokens and behaviour, teletype console |

## 2. Runs on

Quick start-up checks (banner, `FILES`, program entry) on PCE/ibmpc; not an extensive test.

<p align="center">
<img src="images/dos-1.10.png" alt="PC-DOS 1.10" width="48%">
<img src="images/cpm-1.1.png" alt="CP/M-86 1.1" width="48%">
<br><sub>PC-DOS 1.10 (.EXE) &nbsp;·&nbsp; CP/M-86 1.1 (.CMD)</sub><br>
<img src="images/ccpm-4.1.png" alt="Concurrent DOS 4.1" width="48%">
<img src="images/dosplus-1.2.png" alt="DOS Plus 1.2" width="48%">
<br><sub>Concurrent DOS 4.1 (.CMD) &nbsp;·&nbsp; DOS Plus 1.2 (.CMD)</sub>
</p>

| Platform | Status | Notes |
|---|---|---|
| MS-DOS / PC-DOS 1.10+ | ✔ checked on PC-DOS 1.10 | Only DOS 1.x calls (00h–2Eh), FCB files, 8.3 names, no paths |
| MS-DOS 2.x–6.x | ✔  checked on MS-DOS 6.22 | Same binary |
| CP/M-86 1.1 (BDOS 2.2) | ✔ checked | DATE$/TIME$ → "Illegal function call" (no BDOS clock API) |
| Personal CP/M-86 2.0 | Clock tested in PCE | BDOS 105 read / 104 write |
| Concurrent CP/M-86 1.0 and 3.1, Concurrent DOS 3.2, 4.1 and XM 6.21 | Clock tested in PCE | Same interface |
| DOS Plus 1.2 | Clock tested in PCE | Minute-resolution writes |
| CP/M-86 Plus | Separate guest unverified | Requires compatible BDOS 105/104 services |
| DOS and CP/M-86 on 8086/8088 | ✔ | No BIOS, video or port access by the interpreter |
| Standalone IBM XT ROM | Tested in PCE | BIOS console and FAT12 floppy access on A: |
| Standalone IBM XT Disk BASIC | Tested in PCE | 128 KiB RAM, BIOS console and FAT12 floppies on A: and B: |
| emu2-cpm86 (DOS and CP/M-86) | ✔ fully tested | All `tests/` run here |

**CP/M file lengths.** BASIC requests the final record's byte count on Concurrent
CP/M 3.1 and later Concurrent DOS, Personal CP/M 2.0 and DOS Plus 1.2.
Sequential writes store the count at close. After reopening, `LOF` includes
the bytes BASIC wrote, including its final Ctrl-Z. Binary data ending in
zero or Ctrl-Z is preserved. Random `GET` and `PUT` still transfer fixed
records. CP/M-86 1.1, Concurrent CP/M 1.0 and unrecognized BDOS versions
use 128-byte record lengths. A zero byte count denotes a full final record,
including on older files with no recorded count. Text input still recognizes
Ctrl-Z, and append retains that convention on these record-sized files.

To check a guest, copy `tests/length.bas` as CP/M text and the current
`MBASIC86.CMD` to a scratch disk. Run `RUN "LENGTH"` in BASIC and enter
`1` for byte counts or `0` for record lengths. A successful run prints
`LENGTH PASS`.

On the tested clock-capable guests, `DATE$` accepts dates from 1978 through
2099. BDOS day 1 is January 1, 1978. `TIME$` reads hours, minutes and
seconds. Setting either value writes the combined BDOS timestamp: a date
assignment preserves hours and minutes, a time assignment preserves the date,
and the OS resets seconds to zero. Inline BASIC programs can observe the
clock ticking normally across midnight.

To repeat the clock checks, run
`python3 tests/clockpce.py tests/xt.cfg BOOT DATA minute` with a system disk
and a data floppy containing the current `MBASIC86.CMD` on B:.
Use `unsupported` for CP/M-86 1.1, `--program-drive a` for a program on the
boot floppy, or `--hard-disk` for an XM hard-disk boot configuration.
The harness copies both images before starting PCE and checks literal
BASIC values, error messages and the year transition at midnight.

| Binary | Size | Memory |
|---|---|---|
| `build/dos/mbasic86.com` | ~34 KB | 64 KB data segment |
| `build/cpm/mbasic86.cmd` | ~35 KB | code group + data group up to 64 KB |

## 3. Command line

These options apply to DOS and CP/M-86. ROM and SYS start at the BASIC prompt.

`mbasic86 [file] [options]`: the optional program file is loaded and run, options start with `/` and may come before or after the file name (only one file name allowed). Anything else gives "Error detected in command line".

| Option | Effect |
|---|---|
| `/F:n` | Number of files: accepted for compatibility, ignored (files are dynamic) |
| `/S:n` | Maximum record size: accepted for compatibility, ignored (records are dynamic) |
| `/M:n` | Limit the data segment to n bytes (decimal or `&H` hex), e.g. `/M:&HC000` leaves 46922 bytes free instead of 63290; more than is available is refused |
| `/NOB[ANNER]` | No banner and no "Bytes free" message (5.50 extension) |
| `/NOR[UN]` | Load the program but do not run it, stay at `Ok` (5.50 extension) |

Option names are case-insensitive and may be abbreviated down to three letters (`/NOB`, `/NOR`). Examples: `mbasic86 pspdump`, `mbasic86 /nob /nor pspdump`, `mbasic86 prog /m:&HC000`.

## 4. Feature parity

The table describes the DOS and CP/M-86 builds. The standalone sections below cover BIOS file services and the 32 KiB ROM limits.

| Area | 5.22 CP/M-86 | 5.28 DOS | GW-BASIC | 5.50B |
|---|---|---|---|---|
| Tokens (tokenised programs interchangeable) | 131 keywords | 136 keywords | own numbering | **5.28 numbering, 136** |
| Core language, math, strings, PRINT USING, arrays, DEF FN | ✔ | ✔ | ✔ | ✔ |
| WHILE/WEND, CHAIN/COMMON/MERGE, ON ERROR/RESUME | ✔ | ✔ | ✔ | ✔ |
| Sequential/random files, FIELD/LSET, FILES/KILL/NAME | ✔ | ✔ | ✔ | ✔ |
| OPEN "A" (append) | ✘ | ✔ | ✔ | ✔ |
| BLOAD/BSAVE, CALLS | ✘ | ✔ | ✔ | ✔ |
| DATE$, TIME$ | ✘ | ✔ | ✔ | ✔ |
| PEEK/POKE/DEF SEG/USR/CALL/INP/OUT/WAIT | ✔ | ✔ | ✔ | ✔ (WAIT breakable with ^C) |
| USR "undefined" check (slot = `FFFF`) | ✘ byte compare `CMP DL,0FFh`: `DEF USR` address `&HxxFF` gives "Illegal function call" | ✔ word compare | ✔ word compare | ✔ word compare, both targets |
| SAVE ,A | ✔ | ✔ | ✔ | ✔ |
| SAVE ,P (protected: `FE` header, XOR-encoded; LIST/EDIT/PEEK/POKE/binary SAVE blocked) | ✔ | ✔ | ✔ own tokens | ✔ files interchangeable with 5.28 both ways |
| EDIT line editor (D C S K I X H L A E Q) | ✔ | ✔ | full screen | ✔ MBASIC style |
| AUTO, RENUM, DELETE, TRON/TROFF, NULL | ✔ | ✔ | ✔ (no NULL) | ✔ |
| Input keys ^U ^X ^R ^O, rubout `\x\`, ^C/^S | ✔ | ✔ | screen keys | ✔ |
| Device names KYBD: SCRN: LPT1: | ✘ | partial | ✔ | ✔ |
| Division by zero trappable by ON ERROR | ✘ | ✔ | ✔ | ✔ |
| ERR 57 message | "Disk I/O error" | "Device I/O Error" | "Device I/O Error" | CP/M-86: "Disk I/O error", DOS: "Device I/O Error" |
| ERR 68 message | Unprintable error | Unprintable error | "Device Unavailable" | "Device Unavailable" (device names) |
| Command line `/F:` `/S:` `/M:` | ✔ | ✔ | ✔ | ✔ (`/F:` `/S:` accepted, ignored: files and records are dynamic) |
| Command line `/NOB[ANNER]` (no banner, no "Bytes free"), `/NOR[UN]` (load the program, don't run it) | ✘ | ✘ | ✘ | ✔ before or after the file name, e.g. `mbasic86 /nob pspdump` (5.28 accepts options only after the file name) |
| Graphics, sound, CLS/LOCATE/COLOR/SCREEN, KEY | ✘ | ✘ | ✔ | ✘ removed |
| COM:, light pen, joystick, cassette, events (ON KEY…) | ✘ | ✘ | ✔ | ✘ removed |
| CHDIR/MKDIR/SHELL/ENVIRON, VARPTR$, Kanji | ✘ | ✘ | ✔ | ✘ removed |

Verification: identical to 5.28 (DOS) and 5.22 (CP/M-86) on all `tests/`
scripts except the reviewed extras in `tests/accept/dos` and `tests/accept/cpm`;
both builds identical to each other except ERR 57's wording and an emulator
limit (`tests/accept/parity`).

## 5. Dependencies

| What | Where | Used for |
|---|---|---|
| cpm86-crossdev | https://github.com/tsupplis/cpm86-crossdev | `pcdev_masm` (MASM 5.10), `pcdev_link` (LINK 3.65a), `cmdinfo` |
| emu2-cpm86 | https://github.com/johnsonjh/emu2-cpm86 | runs the DOS tools, both builds and the reference BASICs |
| GNU make, python3, unix2dos | host | build scripts, test driver, CMD packer |
| Reference binaries | `ref/` | test oracles, see below |
| `pce-ibmpc` | host | optional standalone tests and demos |

| Reference binary | Version | Target | Used by |
|---|---|---|---|
| `ref/mbasic86.com` | MBASIC 5.28 | MS-DOS | `make test` (DOS) |
| `ref/mbasic86.cmd` | BASIC-86 5.22 | CP/M-86 | `make TARGET=cpm test` |
| `ref/mbas521.com` | MBASIC 5.21 | CP/M-80 | reference only (not used by tests) |
| `ref/obas451.com` | BASIC Rev. 4.51 | CP/M-80 | reference only (not used by tests) |

## 6. Build and test

| Command | Does |
|---|---|
| `make` / `make rom` | 32 KiB ROM and a writable FAT12 disk if missing |
| `make sys` | Disk BASIC, a 720 KiB boot master and a separate demo disk |
| `make all` | DOS and CP/M-86 binaries |
| `make all rom sys` | all four configurations |
| `make dos` / `make cpm` | one target (`build/dos/mbasic86.com`, `build/cpm/mbasic86.cmd`) |
| `make run` / `make TARGET=cpm run` | start the interpreter under emu2 |
| `make test` / `make TARGET=cpm test` | every `tests/*.txt` on reference and build, diff |
| `make parity` | every test on both builds, diff |
| `make testall` | the three suites (dos, cpm, parity) in parallel, logs in `build/test-*.log`, PASS/FAIL summary |
| `make DEBUG=1 …` | build with error tracing |
| `make dist` | `build/mbasic.zip` with all four builds, reference binaries, licenses and two ready-to-boot PCE configurations |
| `make clean` | remove `build/` |

| Layout | |
|---|---|
| `*.asm`, `*.inc` | interpreter (MASM 5.10), `oem.inc` switches, `cfg.inc` generated per target |
| `giotty.asm`, `oemio.asm` | teletype console, line editor, OS primitives |
| `romboot.asm`, `romio.asm` | shared standalone startup, BIOS console and printer |
| `fatboot.asm`, `fatinit.asm`, `fatvol.asm` | FAT12 loader, direct-mode INIT, volume and BIOS sector I/O |
| `romdisk.asm` | compact ROM program and sequential I/O |
| `giodsk.asm`, `sysfile.asm`, `sysclock.asm` | full BASIC disk verbs, standalone FAT12 record service and session clock |
| `tools/mkrom.py`, `tools/mkfat.py` | pack ROM or SYS and extract the loader, create FAT12 images |
| `tools/` | `runbas.py` test driver, `mkcom.py` EXE→COM, `mkcmd.py` EXE→CMD, `normout.sh` |
| `tests/` | scripts (`\k` ^C, `\e` ESC, `\^X` control keys, first line `#args:` = command line, `NAME.bas` companion file), `accept/` reviewed differences |
| `examples/` | `ivtdump.bas`: 8086 interrupt vector table (`DEF SEG=0`, `PEEK`); `pspdump.bas`: MS-DOS PSP / CP/M-86 base page at BASIC's DS:0 (`DEF SEG`, `PEEK`); `beep.bas`: PC speaker beep (`OUT`, `INP`, PC hardware only). emu2 shows placeholder vectors; real values on real hardware |

### PCE quick start

Build the desired target from the project root or unzip `build/mbasic.zip`
and skip the build. Each launcher starts an XT with a single writable A:
drive. The two demos have independent programs, files and visit counters.

| Build | Launch from project or archive root | PCE configuration | Floppy |
|---|---|---|---|
| `make rom` | `./pce/rombasic` | [rombasic.cfg](pce/rombasic.cfg) | `pce/rombasic.img`, 320 KiB |
| `make sys` | `./pce/diskbasic` | [diskbasic.cfg](pce/diskbasic.cfg) | `pce/diskbasic.img`, 720 KiB |

At either prompt, enter `FILES` and `RUN "DEMO"`. See the
[PCE guide](pce/README.md) for the manual launch commands and examples.

### IBM PC Disk BASIC

`make sys` builds the complete interpreter in `build/sys/mbasic.sys` and
installs it in the root of `build/sys/mbasic.img`. The latter is a fresh
720 KiB FAT12 boot disk. The system file has the hidden, system and
read-only attributes. The separate `build/sys/diskbasic.img` also contains
[DEMO.BAS](pce/diskdemo.bas) as ASCII BASIC. Its random file example
updates a fixed-length record in `DEMO.DAT` using `FIELD`, `GET` and `PUT`.

Run `./pce/diskbasic` or, from `pce/`, `pce-ibmpc -c diskbasic.cfg -r`.
This configuration maps only GLaBIOS. The `[Disk BASIC]` banner confirms
that `MBASIC.SYS` started. `make sys` copies the demo to `pce/diskbasic.img` only
when that file is missing. To try a newer build, stop PCE, move the working
`pce/diskbasic.img` somewhere safe and run `make sys` again.

| Operation | Disk BASIC |
|---|---|
| Programs | Native tokenized `.BAS`, ASCII `SAVE ,A`, protected `SAVE ,P`, `LOAD`, `RUN`, `MERGE`, `CHAIN`, `CHAIN MERGE` |
| Sequential I/O | `OPEN` modes `"I"`, `"O"` and `"A"`, `INPUT #`, `LINE INPUT #`, `INPUT$`, `PRINT #`, `WRITE #`, `EOF`, `CLOSE` |
| Random access | `OPEN "R"`, `FIELD`, `LSET`, `RSET`, `GET`, `PUT`, `LOC`, `LOF` |
| File management | `FILES` with wildcard patterns, `NAME`, `KILL`, `RESET`, `INIT` |
| Memory and system | `BSAVE`, `BLOAD`, `DATE$`, `TIME$` and `SYSTEM` |

Files use 8.3 names in the root of A: or B:. A: is the default.
Several distinct files can be open at once. Close them before changing
media. Sequential replacement needs room for a second copy until close.
Random I/O uses 128-byte physical records and zero-fills skipped records.
The clock starts on January 1, 1980 at the BIOS time of day. Date and time
assignments last for the session. `SYSTEM` closes files and reboots.

The BIOS loads the boot sector from A:. With at least 128 KiB of RAM,
the loader checks the disk layout and FAT copies, searches the root and
follows the FAT12 chain of `MBASIC.SYS`, including fragmented files.
It checks the file size, header and byte checksum before jumping to
`1100:0000`. The first 4 KiB are reserved for the BIOS and BASIC data
occupies the next 64 KiB. The system image can use up to 60 KiB. The
current build occupies 35 KiB including padding. The checksum detects
some accidental damage and does not authenticate the file.

After `make sys rom`, run `python3 tests/syspce.py` to test floppy boot
with and without a BASIC ROM, file operations, the clock and both GLaBIOS
demos. The tests use disposable images.

### IBM PC standalone ROM

`make rom` builds `build/rom/mbasic.rom`, a 32 KiB text BASIC for the IBM
Cassette BASIC window at physical F6000h–FDFFFh. The BIOS enters it through
INT 18h. In the PCE XT configuration, substitute this file for
`ibm-basic-1.10.rom` and leave the system BIOS in place. The target requires
at least 16 KiB conventional RAM. IBM DOS BASICA compatibility is untested.

Run `./pce/rombasic` or, from `pce/`, `pce-ibmpc -c rombasic.cfg -r`.
This configuration maps the BASIC ROM and GLaBIOS. The demo floppy
contains no system file, so its boot sector starts ROM BASIC via INT 18h.
The `[ROM BASIC]` banner confirms that the ROM started.
The CGA XT boots straight into BASIC. At the `Ok` prompt, try the
[floppy demo](pce/README.md).

```basic
FILES
RUN "DEMO"
```

`DEMO.BAS` updates a sequential visit counter in `DEMO.DAT` and reads it back.
Restart PCE and run the program again to see the count increase.

Drive A: uses a writable 320 KiB FAT12 image, `pce/rombasic.img`. Keep it
to retain your files. In a source checkout, `make rom` builds
`build/rom/rombasic.img` from the current loader and the tokenized program
`pce/romdemo.bas`. It copies the demo to `pce/rombasic.img` only if that file
is missing. Each distribution gets a fresh copy of the demo disk. The bundled 8088 XT
BIOS is [GLaBIOS v0.4.2](https://github.com/640-KB/GLaBIOS/releases/tag/v0.4.2).
See [source](https://github.com/640-KB/GLaBIOS/tree/v0.4.2) and `pce/rom/LICENSE.md`.

**Programs.** Copy ordinary unprotected, tokenized BASIC-86 `.BAS` files
between DOS and the floppy's root directory. `SAVE "HELLO"` and
`SAVE "HELLO.BAS"` write the same file. `LOAD`, named `RUN` and `CHAIN`
accept either spelling. Use one to eight letters, digits or underscores for
the name. Case is ignored. `FILES` lists visible program names without the
extension. ASCII and protected program files are unsupported.

`CHAIN "NEXT"` carries variables declared in `COMMON`. The name can be a
string expression. `CHAIN "NEXT",100` starts at line 100 and
`CHAIN "NEXT",,ALL` retains all variables. `CHAIN MERGE` and its
`DELETE` option report `Illegal function call`.

**Sequential data.** One disk file can be open at a time. Use an 8.3 name
with the same character set. The ROM reserves `.BAS` for programs. Mode
`"O"` creates or replaces the file on `CLOSE`. Mode `"I"` reads up to
Ctrl-Z or the physical end of the file. `READ` still consumes inline `DATA`.

```basic
NEW
10 OPEN "O",1,"SCORE.DAT"
20 WRITE #1,"Amy",42
30 PRINT #1,"Round one"
40 CLOSE
50 OPEN "I",1,"SCORE.DAT"
60 INPUT #1,N$,S
70 LINE INPUT #1,L$
80 PRINT N$,S,L$
90 PRINT EOF(1)
100 CLOSE
RUN
```

Keep the disk inserted until `CLOSE`. Close the file before loading or
saving a program, using `FILES` or initializing a disk. Files are limited
to 65,535 bytes including the final Ctrl-Z on output. Append, random
records, subdirectories, rename and delete are unavailable in ROM.

**Initializing a floppy.** At the direct `Ok` prompt, type `INIT` or
`INIT 320` for a 320 KiB disk, or `INIT 720` for 720 KiB. **Typing `YES`
erases the directory and both FATs on A:.** Use a sector-formatted disk
matching the requested geometry and a BIOS that supports it.

ROM and SYS both install the same loader. **`INIT` erases any existing
`MBASIC.SYS` and does not copy the interpreter.** Copy the built system
file into the new root directory to boot Disk BASIC. If the file is absent,
invalid or cannot be loaded, the loader invokes BIOS INT 18h. This starts
ROM BASIC when installed. Otherwise the system BIOS handles boot failure.
`INIT` is a console command and adds no language token.

On the host, after `make rom`, `python3 tools/mkfat.py new.img` creates
a new 320 KiB image. Add `--size 720` for 720 KiB. To create a system
floppy after `make sys`, use the SYS build's own loader.

```sh
python3 tools/mkfat.py --size 320 --boot build/sys/boot.bin --system build/sys/mbasic.sys new.img
```

The tool refuses to overwrite an existing file. Only the following two layouts are supported. Both use 512-byte
sectors, two sectors per cluster, one reserved sector and 112 root entries.

| Capacity | Cylinders | Heads | Sectors per track | Sectors per FAT | Media byte |
|---|---:|---:|---:|---:|---|
| 320 KiB | 40 | 2 | 8 | 1 | FFh |
| 720 KiB | 80 | 2 | 9 | 3 | F9h |

**Storage details.** The ROM checks the BIOS parameter block and compares
both FATs on each new operation. Replacement requires enough free clusters
for the entire new file. BASIC writes the data, both FATs and the directory
entry before releasing the old chain. A full disk leaves the previous
file accessible. Interrupted writes can leave lost clusters or mismatched
FAT copies. Repair such media on a separate system.

The program file contains FFh, tokenized lines, a zero link and Ctrl-Z.
`SAVE` pads the final 128-byte FCB record with zeros. Line addresses depend
on the interpreter's RAM layout. The ROM checks the cluster chain, length
and relative line links before replacing the program in RAM, then rebuilds
the links for its own text base. Native files have no CRC, so a change that
still forms valid tokens can go undetected.

| BASIC operation | ROM implementation |
|---|---|
| Console output | BIOS INT 10h, AH=0Eh |
| Keyboard read and poll | BIOS INT 16h, AH=00h and 01h |
| Printer output | BIOS INT 17h, AH=00h, printer 0 |
| Startup memory sizing | BIOS INT 12h |
| FAT12 on A: | BIOS INT 13h, AH=02h read, 03h write, 00h reset on retry |

Run `python3 tests/rompce.py` after `make rom`. The tests use the IBM XT
11/08/82 BIOS and temporary floppy images. After `make dos`, add `--dos`
to check a native program round trip with the DOS interpreter under emu2.

## 7. Possible evolution

| Idea | Note |
|---|---|
| Extensive testing on real DOS 1.10 / CP/M-86 1.1 / Concurrent DOS | start-up checked, full `tests/` not yet run there |
| LINK 5.10b | currently rejects the object set; LINK 3.65a used |
| 8087 support, more devices | only if it stays OS-generic |

## 8. Fun facts and quirks (found in the 1983 code)

| Finding | Where |
|---|---|
| Machine-translated 8080 code: every module says "translation created … by Version 4.3", and 8080 tricks survive, e.g. `DB 271O` (the 8080 `LXI B` opcode) to jump over the next two bytes | `gwmain.asm` `SNERR`…`TMERR` |
| `SAVE ,P` "encryption" is two XOR passes keyed on the floating-point coefficient tables of EXP and LOG (`$EXPCN`, `$LOGP`, comments say ATNCON/SINCON) | `giodsk.asm` `PENCOD`/`PDECOD` |
| It was once "GW-CPM BASIC": the switch file is titled "Common file to produce 2-segment 8086 GW-CPM BASIC", and half-finished CP/M-86 date code (BDOS 155) was left in | `oem.h`, `gwsts.asm` |
| OEM ghosts: switches for MELCO, ZENITH, SIRIUS, TSHIBA, PC8A (NEC)…, and a `CLD ;Because of Melco BIOS Bug` | `gwmain.asm`, `gwsts.asm` |
| Exit to DOS by pushing segment:offset and doing a far `RET`, because the "translator can't handle JMPI ,adr yet"; many instructions are hand-assembled in octal with the `INS86` macro | `giodsk.asm` `SYSTME`, `oem.h` |
| Credits in the header: "originally written on the PDP-10 from February 9 to April 9 1975 — Bill Gates wrote a lot of stuff, Paul Allen wrote a lot of other stuff and fast code, Monte Davidoff wrote the math package" | `gwmain.asm` |
| Generated switch files: "Pascal program HFILE searches for the following line - DO NOT MODIFY" | `oem.h` |
| Honest comments: `RET ;YOU WOULDN'T BELIEVE IT IF I TOLD YOU`, `RET ;THIS IS A KLUDGE TO MAKE CHRGET WORK` | `gwmain.asm`, `gwdata.asm` |
| GW-BASIC still thinks it is MBASIC: "FIX … SO THAT IF ^C DURING MBASIC FOO, WONT EXIT TO SYSTEM" | `dskcom.asm` |
| Typing fossils: literal backspace characters in comments (`EXPECT USUALL^H NUMBERS`), and files padded with NULs / ^Z to 128-byte CP/M records | `gwmain.asm`, `bimisc.asm`, all `.h` files |
| The DOS critical-error handler (INT 24h) never returns with `IRET`: it discards 20 bytes of DOS stack and jumps straight into BASIC's `ERROR` | `gio86.asm` `DSKERR` |
| "8086 versions force stack entries to be an even length": every `FOR` entry carries an extra padding byte on the stack | `gwmain.asm` |
| The `USR` "undefined slot" check is hand-assembled in octal (`INS86 203,372` + `DB 377O` = `CMP DX,-1`); BASIC-86 5.22 got it wrong as a byte compare (`80 FA FF`) | `gweval.asm` `USRFN` |
| `NULL n` still sends n NUL characters after each line — padding for mechanical teletypes that need time to return the carriage | `bimisc.asm` `NULL` |

--

## Companion projects

| Project | Description |
|---------|-------------|
| [cpm86-kernel](https://github.com/tsupplis/cpm86-kernel)     | CP/M-86 1.1 distribution rebuilt from patched and reconstituted sources |
| [cpm80-kernel](https://github.com/tsupplis/cpm80-kernel)     | CP/M-80 2.2 distribution for v20 rebuilt from patched and reconstituted sources |
| [mpm80-kernel](https://github.com/tsupplis/mpm80-kernel)     | MP/M-80 II 2.0 distribution for v20 rebuilt from patched and reconstituted sources |
| [ccpm86-kernel](https://github.com/tsupplis/ccpm86-kernel)         | CCP/M-86 3.1 distribution rebuilt from patched and reconstituted sources |
| [cdos41-kernel](https://github.com/tsupplis/cdos41-kernel)         | Concurrent DOS 4.1 distribution rebuilt from patched and reconstituted sources |
| [cpm86-speedstart](https://github.com/tsupplis/cpm86-speedstart)     | CP/M-86 speedstart example and reconstituted sources |
| [cpm86-crossdev](https://github.com/tsupplis/cpm86-crossdev) | Unix CP/M-86 cross development project (compilers, emulation and tools) |
| [cpm86-hacking](https://github.com/tsupplis/cpm86-hacking)   | CP/M-86 miscellaneous tools and PCE emulator helpers |
| [cpm86-cmdtools](https://github.com/tsupplis/cpm86-cmdtools) | CP/M-86 `.cmd` file manipulation tools |
| [cpm86-ports](https://github.com/tsupplis/cpm86-ports)       | CP/M-86 application ports in C and assembler |
| [cpm86-vi](https://github.com/tsupplis/cpm86-vi)             | STevie vi port for CP/M-86 and PC-DOS |
| [cpm86-msbasic](https://github.com/tsupplis/cpm86-msbasic)   | A recreaction of msbasic-86 for CP/M-86 and PC-DOS 1.1 from gwbasic sources |
| [cpm86-menu](https://github.com/tsupplis/cpm86-menu)   | A submit replacement and a menu system for submit orchestration for CP/M-86 1.1 |
| [cpm86-make](https://github.com/tsupplis/cpm86-make)   | A simple submit based make tool for CP/M-86 |
| [pcdos11-hacking](https://github.com/tsupplis/pcdos11-hacking) | PC-DOS 1.1 distribution, tools and notes |
| [msdos40-kernel](https://github.com/tsupplis/msdos40-kernel) | MS-DOS 4.0 distribution, tools and notes |

--

## License

The whole repository is under MIT [License](LICENSE.md) unless specified otherwise in a subdirectory.


