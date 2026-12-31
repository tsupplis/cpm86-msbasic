# Build and test

Run from the project root with the [build tools](README.md#8-dependencies) on `PATH`.

## Build

| Command | Output |
|---|---|
| `make` or `make rom` | `build/rom/mbasic.rom` (32 KiB) and `rombasic.img` |
| `make sys` | `build/sys/mbasic.sys`, boot disk `mbasic.img` and demo disk `diskbasic.img` |
| `make dos` | `build/dos/mbasic86.com` |
| `make cpm` | `build/cpm/mbasic86.cmd` |
| `make all` | DOS and CP/M-86 |
| `make all rom sys` | All four configurations |
| `make DEBUG=1 dos` | DOS with error tracing |
| `make dist` | `build/mbasic.zip` with all four builds, reference binaries, licenses and fresh PCE demos |
| `make clean` | Remove `build/` |

## Run

| Target | Command | Configuration |
|---|---|---|
| DOS | `make run` | emu2 |
| CP/M-86 | `make TARGET=cpm run` | emu2 |
| ROM BASIC | `./pce/rombasic` | [rombasic.cfg](pce/rombasic.cfg), 320 KiB |
| Disk BASIC | `./pce/diskbasic` | [diskbasic.cfg](pce/diskbasic.cfg), 720 KiB |

At either [PCE demo](pce/README.md) prompt, type `RUN "DEMO"`.
Disk BASIC writes directly to `build/sys/diskbasic.img`. Back up saved
files before rebuilding or cleaning. The archive gets a fresh demo.

Edit the demo sources in [pce/](pce/). `make sys` assembles [bios.asm](pce/bios.asm)
and [window.asm](pce/window.asm), converts them to `BSAVE` files with
[mkbsave.py](tools/mkbsave.py) and rebuilds the demo floppy.
The plain `mbasic.img` contains only `MBASIC.SYS`.

## FAT12 images

`tools/mkfat.py` creates a new image and refuses to overwrite an existing one.
Use `--size 320` (default) or `--size 720`.

```sh
# Blank floppy after make rom
python3 tools/mkfat.py new.img

# Disk BASIC floppy after make sys
python3 tools/mkfat.py --system build/sys/mbasic.sys system.img

# Boot straight into a BASIC program on a separate floppy
python3 tools/mkfat.py --size 720 --system build/sys/mbasic.sys \
    --autoexec pce/diskdemo.bas app.img
./pce/diskbasic -I 'disk.file = "../app.img"' -r
```

The launcher runs in `pce/`, so `../app.img` selects the image in the project root.

## Tests

| Command | Coverage |
|---|---|
| `make test` | DOS against MBASIC 5.28 |
| `make TARGET=cpm test` | CP/M-86 against BASIC-86 5.22 |
| `make parity` | DOS against CP/M-86 |
| `make testall` | All three suites in parallel, logs in `build/test-*.log` |
| `python3 tests/rompce.py` | ROM and FAT12 after `make rom` |
| `python3 tests/rompce.py --dos` | Also exchange tokenized programs with DOS after `make rom dos` |
| `python3 tests/npxpce.py` | Disk BASIC double multiply and divide with and without an 8087, against exact results, after `make sys` |
| `python3 tests/syspce.py` | Boot, `AUTOEXEC.BAS`, `SYSTEM`, `MON`, text screen, BIOS extension, file I/O, clock and PCE demos after `make sys rom` |

The emu2 suites compare `tests/*.txt` transcripts with reviewed differences
in [tests/accept](tests/accept). The PCE suites use temporary disk images.

### CP/M-86 guest checks

- **File lengths** — Copy [length.bas](tests/length.bas) as CP/M text and `MBASIC86.CMD` to a scratch disk. Enter `RUN "LENGTH"`, then `1` for byte counts or `0` for 128-byte records. Expect `LENGTH PASS`.
- **Clock** — Run `python3 tests/clockpce.py tests/xt.cfg BOOT DATA minute` with a boot image and a data floppy containing `MBASIC86.CMD` on B:. Use `unsupported` for CP/M-86 1.1, `--program-drive a` for A: or `--hard-disk` for an XM hard disk.

## Reference binaries

| Reference binary | Version | Target | Used by |
|---|---|---|---|
| `ref/mbasic86.com` | MBASIC 5.28 | MS-DOS | `make test` (DOS) |
| `ref/mbasic86.cmd` | BASIC-86 5.22 | CP/M-86 | `make TARGET=cpm test` |
| `ref/mbas521.com` | MBASIC 5.21 | CP/M-80 | reference only (not used by tests) |
| `ref/obas451.com` | BASIC Rev. 4.51 | CP/M-80 | reference only (not used by tests) |

## Source layout

| Files | Purpose |
|---|---|
| `*.asm`, `*.inc` | MASM sources, `oem.inc` switches and per-target generated `cfg.inc` |
| `giotty.asm`, `oemio.asm` | Console, line editor and OS calls |
| `math87.inc` | 8087 double multiply and divide, in every build except ROM (`NPX87` in `oem.inc`) |
| `romboot.asm`, `romio.asm` | Standalone startup, BIOS console and printer |
| `fatboot.asm`, `fatinit.asm`, `fatvol.asm` | Boot sector, `INIT` and FAT12 |
| `romdisk.asm` | ROM program and sequential I/O |
| `giodsk.asm`, `sysfile.asm`, `sysclock.asm` | Disk commands, FAT12 record I/O and clock |
| `sysvideo.asm` | Disk BASIC text output, `CLS`, `COLOR` and `LOCATE` |
| `sysmon.asm` | Disk BASIC monitor, adapted from the DEBUG ROM in `pcdos11-hacking` (266fa5f) |
| [tools](tools) | Executable and floppy image builders, test driver and output normalization |
| [tests](tests) | Scripts, companion `.bas` files and expected differences |
| [examples](examples) | BASIC programs including `ivtdump.bas`, `pspdump.bas` and `beep.bas` |

Test scripts accept a leading `#args:` line, `\k` for Ctrl-C, `\e` for Escape
and `\^X` for control keys. A matching `.bas` file is copied into the test directory.
