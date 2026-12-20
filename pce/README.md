# ROM BASIC and Disk BASIC on the IBM XT

Run either launcher from this directory. The archive includes both
floppies. In a source checkout, first run the indicated build at the
project root.

| BASIC | Build | Launcher | Equivalent PCE command | Writable A: |
|---|---|---|---|---|
| ROM | `make rom` | `./rombasic` | `pce-ibmpc -c rombasic.cfg -r` | `rombasic.img`, 320 KiB |
| Disk | `make sys` | `./diskbasic` | `pce-ibmpc -c diskbasic.cfg -r` | `diskbasic.img`, 720 KiB |

Both XT configurations use GLaBIOS 0.8.0-8E, 128 KiB RAM and `speed = 8`.
Both boot to `Ok`. `[ROM BASIC]` runs from `mbasic.rom`. `[Disk BASIC]` runs
from `MBASIC.SYS` on its own floppy and requires no BASIC ROM.

Disk BASIC uses `build/sys/diskbasic.img` in a source checkout and the
floppy beside the launcher in the archive. Back up files before rebuilding.

On Disk BASIC, type **`RUN "WINDOW"`** for the demo menu. Press **H** for
help, **1–5** to run a sample, or **Q** to quit.

## Try either floppy

```basic
FILES
RUN "DEMO"
```

The ROM demo uses a sequential text file. The disk demo uses a random
file with a 16-byte record and reads it back with `GET`. Each demo has
its own `DEMO.BAS` and counter.

The first run prints `Visit number 1`. The program saves the count to
`DEMO.DAT`, closes the file, then opens it again to read back the value.
Restart PCE and run the same command again. You should see `Visit number 2`.
Type `LIST` to see how the program works.

<img src="images/rombasic.png" width="640" height="400" alt="GLaBIOS booting ROM BASIC on an XT and reading visit number 2 from the FAT12 floppy">

## Disk BASIC console

`CLS`, `COLOR` and `LOCATE` are built in. Try this at `Ok` or in a program.

```basic
COLOR 14,1:CLS
LOCATE 3,5:PRINT "HELLO"
COLOR 7,0
```

`LOCATE row,column` starts at 1,1. The optional third argument hides
(`0`) or shows (`1`) the cursor. `COLOR foreground,background` uses
0–15 for text, 16–31 for blinking text and 0–7 for the background.
Omitted fields keep their values. `COLOR` alone restores gray on black.

| Run | Program |
|---|---|
| `RUN "MANDEL"` | Draw a Mandelbrot set with colored CP437 blocks. |
| `RUN "NOTES"` | Edit a 60-character note in a CP437 frame. E edits, Enter saves to `NOTES.DAT`, Esc cancels and Q quits. |
| `RUN "MAZE"` | Generate a maze. Try `8,6` for width and length. |
| `RUN "HAMURS"` | Manage an ancient city. Answer `NO` to stay in office. |

## Start the demo automatically in Disk BASIC

If `AUTOEXEC.BAS` is unused, save a copy of the demo and restart PCE.

```basic
LOAD "DEMO"
SAVE "AUTOEXEC.BAS"
```

Disk BASIC runs `A:AUTOEXEC.BAS` once per boot. Hold **Shift** during
boot until `Ok` to skip it. To stop automatic startup, rename the copy
with `NAME "AUTOEXEC.BAS" AS "START.BAS"` if `START.BAS` is unused.
`SYSTEM` works like `NEW` and closes open files. ROM BASIC ignores `AUTOEXEC.BAS`.

## Disk BASIC monitor

Type `MON` at `Ok`. Use `?` for help, `V` for the memory map and `Q` to return.
The monitor starts with CS, DS, ES and SS at `1C00h`. User code and its
stack share 16 KiB on a 128 KiB PC, up to 64 KiB with 176 KiB or more.

Enter these bytes in hex, disassemble them and stop before `INC AX`.
`T` steps from AX=1234 to AX=1235.

```text
E 0 B8 34 12 40 2E A2 10 00 CB
U 0 L 9
G =0 3
T
Q
```

Back in BASIC, `CALL` uses the segment selected by `DEF SEG`. DS and SS
still belong to BASIC. The routine stores AL at CS:0010 and returns
with `RETF`. `PEEK` prints 53.

```basic
DEF SEG=&H1C00
P=0:CALL P
PRINT PEEK(16)
DEF SEG
```

With `DEF SEG=&H1C00`, use `BSAVE "INC.BIN",0,9` and `BLOAD "INC.BIN",0`
to save and reload the routine.

### Read and write files

Addresses and lengths are hexadecimal. File transfers stay in the available
RAM at `1C00h`. Use a literal 8.3 name, optionally prefixed by `A:` or `B:`.

| MON command | Effect |
|---|---|
| `W INC.BIN 0 L 9` | Write nine bytes from offset 0 as a `BSAVE` file. Replaces an existing file. |
| `W INC.BIN 0 8` | Write the same bytes using an inclusive end offset. |
| `L INC.BIN` | Load at the address in the header. |
| `L INC.BIN 100` | Load the same bytes at `1C00:0100`. |

`L` takes the length from the header. Disk errors return to BASIC.

<img src="images/sysmon.png" width="752" alt="Disk BASIC monitor in PCE displaying memory at 1C00:0000">

## Loadable assembly examples

Both extensions load at `1C00:0000`. Loading one replaces the other.

### Pop-up window

[`WINDOW.BAS`](window.bas) uses [window.asm](window.asm) to save the text
and colors under the help panel. Press any key to restore the menu.
The two calls below open and close one window on BIOS page zero.

```basic
10 DEF SEG=&H1C00:BLOAD "WINDOW.BIN",0
20 SHOW%=0:HIDE%=3
30 R%=6:C%=17:H%=11:W%=48:A%=&H1F
40 CALL SHOW%(R%,C%,H%,W%,A%)
50 COLOR 15,1:LOCATE 8,20:PRINT "Press a key";
60 IF INKEY$="" THEN 60
70 CALL HIDE%:COLOR 7,0:DEF SEG
```

Coordinates start at 1. Height and width include the frame, with a
minimum of 3 each. The last argument is the text attribute. Allow up
to 4,000 bytes after the code for saved screen cells.

### BIOS calls

`RUN "BIOS"` loads `BIOS.BIN` and calls four [BIOS routines](bios.asm).
Press a key, then type a name and press Enter. [BIOS.BAS](bios.bas) shows
the calling convention. The console demos above run without this file.

| Offset | BASIC call | Result |
|---|---|---|
| 0 | `KBD%=0:CALL KBD%(K%)` | Wait for one ASCII key without echo. |
| 3 | `TXT%=3:S$=SPACE$(24):CALL TXT%(S$)` | Read up to 24 characters with echo and Backspace. Allocate a fresh string for each call. |
| 6 | `WIPE%=6:CALL WIPE%` | Clear the screen through the BIOS. |
| 9 | `MOVE%=9:R%=4:C%=12:CALL MOVE%(R%,C%)` | Position the cursor at row 4, column 12. |

### Edit and test the extension in MON

Start `MON` at `Ok`. Load the extension and inspect the clear routine.
At `0081`, `B7 07` sets the fill attribute to gray on black. Change the
second byte to white on blue and verify `MOV BH,1F`.

```text
L BIOS.BIN
U 74 91
E 82 1F
U 81 82
```

The routine returns with `RETF`, so test it with a far call. Enter a
temporary `CALL 1C00:0006` at `0100` and stop at the following `NOP`.
The screen should turn blue and the register display should show `IP=0105`.

```text
E 100 9A 06 00 00 1C 90
G =100 105
W BLUE.BIN 0 L C0
Q
```

The supplied extension occupies `C0` hex bytes (192 decimal). Saving
only that range excludes the test call and leaves `BIOS.BIN` intact.
At `Ok`, load and call the edited copy.

```basic
DEF SEG=&H1C00
BLOAD "BLUE.BIN",0
WIPE%=6:CALL WIPE%
DEF SEG
```

Use `COLOR 7,0:CLS` to restore the normal screen.

## Save a program

```basic
NEW
10 PRINT "HELLO FROM A:"
SAVE "HELLO"
NEW
FILES
RUN "HELLO.BAS"
```

The 320 KiB demo disk and 720 KiB system disk are writable FAT12
images. Keep both to retain your programs and data. While PCE is stopped,
you can copy tokenized DOS BASIC-86 `.BAS` files directly into either
root directory.

## Read and write a data file

```basic
OPEN "O",1,"SCORE.DAT"
WRITE #1,"Amy",42
CLOSE
OPEN "I",1,"SCORE.DAT"
INPUT #1,N$,S
PRINT N$,S
CLOSE
```

Close all files before changing disks. ROM BASIC allows one open file.
Disk BASIC also supports append, multiple open files and random records.

```basic
OPEN "R",1,"ITEMS.DAT",20
FIELD #1,20 AS N$
LSET N$="APPLE"
PUT #1,2
GET #1,2
PRINT N$
CLOSE
```

## Initializing a disk

Use `INIT` for a 320 KiB floppy or `INIT 720` for a 720 KiB floppy.
**Typing `YES` erases everything on A:, including
`MBASIC.SYS` on a system disk.** The new boot sector looks for
`MBASIC.SYS`, then asks the BIOS to start ROM BASIC if loading fails.
To boot without a BASIC ROM, copy the supplied `mbasic.sys` into the
new disk's root directory before restarting. Keep a backup of `diskbasic.img`.
