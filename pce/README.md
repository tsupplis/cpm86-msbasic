# ROM BASIC and Disk BASIC on the IBM XT

Run either launcher from this directory. The archive includes both
floppies. In a source checkout, first run the indicated build at the
project root.

| BASIC | Build | Launcher | Equivalent PCE command | Writable A: |
|---|---|---|---|---|
| ROM | `make rom` | `./rombasic` | `pce-ibmpc -c rombasic.cfg -r` | `rombasic.img`, 320 KiB |
| Disk | `make sys` | `./diskbasic` | `pce-ibmpc -c diskbasic.cfg -r` | `diskbasic.img`, 720 KiB |

Both XT configurations use GLaBIOS and boot to `Ok`. The banner identifies
the interpreter. `[ROM BASIC]` runs from `mbasic.rom`. `[Disk BASIC]` runs
from `MBASIC.SYS` on its own floppy and requires no BASIC ROM.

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
**Confirming with `YES` erases everything on A:, including
`MBASIC.SYS` on a system disk.** The new boot sector looks for
`MBASIC.SYS`, then asks the BIOS to start ROM BASIC if loading fails.
To boot without a BASIC ROM, copy the supplied `mbasic.sys` into the
new disk's root directory before restarting. Keep a backup of `diskbasic.img`.
