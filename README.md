# MBASIC 5.50B — BASIC-86 for MS-DOS, CP/M-86, ROM and floppy boot

A text-mode BASIC-86 interpreter built from the 1983 GW-BASIC sources.

| Version | File | Requirements |
|---|---|---|
| MS-DOS | `MBASIC86.COM` | DOS 1.10 or later |
| CP/M-86 | `MBASIC86.CMD` | CP/M-86 1.1 or later |
| [ROM BASIC](#ibm-pc-standalone-rom) | `MBASIC.ROM` | IBM PC BIOS, 32 KiB ROM, 16 KiB RAM |
| [Disk BASIC](#ibm-pc-disk-basic) | `MBASIC.SYS` | IBM PC BIOS, 128 KiB RAM, FAT12 boot floppy |

[Build and test](BUILD.md) · [PCE demos](pce/README.md) · [BASIC manual](docs/basic-5.0.pdf)

Related work includes [GW-BASIC for MS-DOS 4](https://github.com/tsupplis/msdos40-kernel),
[gw-basic-2026](https://github.com/evvaletov/gw-basic-2026) and
[MBASIC 5.21](https://github.com/avwohl/mbasic2025).

## 1. Why and what

| | |
|---|---|
| Why | Fun, nostalgia and history: get a working, buildable Microsoft BASIC-86 back from published source |
| Source | [microsoft/GW-BASIC](https://github.com/microsoft/GW-BASIC) (1983, MIT) |
| Result | A shared interpreter with DOS, CP/M-86 and standalone PC BIOS backends |
| Rule | May do more than 5.28 / 5.22, never less |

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

<p align="center">
<img src="images/dos-1.10.png" alt="PC-DOS 1.10" width="48%">
<img src="images/cpm-1.1.png" alt="CP/M-86 1.1" width="48%">
<br><sub>PC-DOS 1.10 (.EXE) &nbsp;·&nbsp; CP/M-86 1.1 (.CMD)</sub><br>
<img src="images/ccpm-4.1.png" alt="Concurrent DOS 4.1" width="48%">
<img src="images/dosplus-1.2.png" alt="DOS Plus 1.2" width="48%">
<br><sub>Concurrent DOS 4.1 (.CMD) &nbsp;·&nbsp; DOS Plus 1.2 (.CMD)</sub>
</p>

| Platform | Notes |
|---|---|
| MS-DOS / PC-DOS 1.10–6.x | One binary, DOS 1.x calls, 8.3 FCB names, no paths |
| CP/M-86 1.1 (BDOS 2.2) | `DATE$` and `TIME$` raise “Illegal function call” |
| Personal CP/M-86 2.0 | BDOS 105 reads the clock, 104 sets it |
| Concurrent CP/M-86 1.0 and 3.1, Concurrent DOS 3.2, 4.1 and XM 6.21 | Same BDOS clock interface |
| DOS Plus 1.2 | Minute-resolution clock writes |
| CP/M-86 Plus | Requires BDOS 105/104 for clock support. Untested. |
| DOS and CP/M-86 on 8086/8088 | Console, printer, files and clock use DOS or BDOS. No IBM PC BIOS required. |
| Standalone IBM XT ROM | BIOS console and FAT12 on A: |
| Standalone IBM XT Disk BASIC | 128 KiB RAM, BIOS console and FAT12 on A: and B: |
| emu2-cpm86 | DOS and CP/M-86 reference and parity tests |

Programs that access ports, hardware addresses or machine-specific routines
depend on the target machine.

**CP/M file lengths.** `LOF` counts bytes, including the final Ctrl-Z, on
Personal CP/M 2.0, Concurrent CP/M-86 3.1, Concurrent DOS and DOS Plus 1.2.
Other versions round up to 128-byte records.

**CP/M clock.** Where supported, `DATE$` accepts 1978–2099.
Setting the date or time resets seconds to zero on the tested systems.

## 3. Command line

`mbasic86 [file] [options]` loads and runs the named program on DOS and
CP/M-86. Options are case-insensitive and may precede or follow the filename.

| Option | Effect |
|---|---|
| `/F:n`, `/S:n` | Accepted for compatibility. Files and records are allocated dynamically. |
| `/M:n` | Limit the data segment to `n` bytes, e.g. `/M:&HC000` |
| `/NOB[ANNER]` | Suppress the banner and free memory count |
| `/NOR[UN]` | Load the program and stop at `Ok` |

## 4. Feature parity

| Area | 5.22 CP/M-86 | 5.28 DOS | GW-BASIC | 5.50B DOS and CP/M-86 |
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
| Command line `/F:` `/S:` `/M:` | ✔ | ✔ | ✔ | ✔ (`/F:` and `/S:` ignored) |
| Command line `/NOB[ANNER]` and `/NOR[UN]` | ✘ | ✘ | ✘ | ✔ |
| 8087 for double multiply and divide, with identical results | ✘ | ✘ | ✘ | ✔ when installed |
| Graphics, sound, CLS/LOCATE/COLOR/SCREEN, KEY | ✘ | ✘ | ✔ | ✘ removed |
| COM:, light pen, joystick, cassette, events (ON KEY…) | ✘ | ✘ | ✔ | ✘ removed |
| CHDIR/MKDIR/SHELL/ENVIRON, VARPTR$, Kanji | ✘ | ✘ | ✔ | ✘ removed |

## 5. Standalone BASIC

Both versions use FAT12 floppies with 8.3 names in the root directory.
Close all files before changing disks.

| | Disk BASIC | ROM BASIC |
|---|---|---|
| Drives | A: and B: | A: |
| `.BAS` files | Tokenized, ASCII, protected | Unprotected tokenized only |
| Programs | `LOAD`, `SAVE`, `RUN`, `CHAIN`, `MERGE`, `CHAIN MERGE` | `LOAD`, `SAVE`, `RUN`, `CHAIN` |
| Data | Multiple files, sequential, append, random | One sequential file, 65,535 bytes maximum |
| Directory | `FILES` with wildcards, `NAME`, `KILL` | `FILES` lists program names |
| 8087 | Double multiply and divide, when installed | Not used, no room in the ROM |

Use `INIT` for a formatted 320 KiB floppy or `INIT 720` for 720 KiB.
**Typing `YES` at the prompt erases all files on A:, including `MBASIC.SYS`.**
The new boot sector tries `MBASIC.SYS` first, then ROM BASIC.

### IBM PC Disk BASIC

`MBASIC.SYS` boots from A: without DOS or a BASIC ROM.
It runs `AUTOEXEC.BAS` at boot. Hold **Shift** to skip it.
`SYSTEM` acts like `NEW`. The built-in text statements `CLS`, `COLOR` and
`LOCATE` are specific to Disk BASIC. Try [`RUN "MANDEL"`](pce/README.md#disk-basic-console).

At `Ok`, [`MON`](pce/README.md#disk-basic-monitor) opens the 8086 monitor.
`L` and `W` exchange files with `BSAVE` and `BLOAD`. `Q` returns to BASIC.

<p align="center">
<img src="pce/images/sysmon.png" alt="Disk BASIC in PCE with MON displaying memory at 1C00:0000" width="752">
</p>

### IBM PC standalone ROM

The BIOS enters the 32 KiB ROM at F600:0000 via INT 18h.
BASIC starts at `Ok` with or without a floppy. Filenames accept letters,
digits and underscores.

## 6. Possible evolution

| Idea | Note |
|---|---|
| Extensive testing on real DOS 1.10 / CP/M-86 1.1 / Concurrent DOS | start-up checked, full `tests/` not yet run there |
| LINK 5.10b | currently rejects the object set; LINK 3.65a used |
| More devices | only if it stays OS-generic |

## 7. Fun facts and quirks (found in the 1983 code)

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

## 8. Dependencies

| Tool | Purpose |
|---|---|
| [cpm86-crossdev](https://github.com/tsupplis/cpm86-crossdev) | MASM 5.10 (`pcdev_masm`), LINK 3.65a (`pcdev_link`) |
| [emu2-cpm86](https://github.com/johnsonjh/emu2-cpm86) | DOS tools and reference tests |
| GNU make, Python 3, unix2dos | Build and test scripts |
| zip, unzip | Distribution archive |
| `pce-ibmpc` | Optional XT tests and demos |
| [GLaBIOS 0.8.0-8E](https://github.com/640-KB/GLaBIOS/releases) | Bundled emulator BIOS for PCE demos · [Source](https://github.com/640-KB/GLaBIOS) · [License](pce/rom/LICENSE.md) |

---

## Companion projects

| Project | Description |
|---------|-------------|
| [cpm86-kernel](https://github.com/tsupplis/cpm86-kernel)     | CP/M-86 1.1 distribution rebuilt from patched and reconstituted sources |
| [cpm80-kernel](https://github.com/tsupplis/cpm80-kernel)     | CP/M-80 2.2 distribution for v20 rebuilt from patched and reconstituted sources |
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

---

## License

The whole repository is under MIT [License](LICENSE.md) unless specified otherwise in a subdirectory.


