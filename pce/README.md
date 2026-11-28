# ROM BASIC on the IBM XT

Run `pce-ibmpc -c pce.cfg -r` from this directory. At the BASIC prompt:

```basic
10 PRINT 7*9
SAVE "DEMO"
NEW
RUN "DEMO"
```

Drive A: is the writable 320 KiB library in `blank.img`. Keep that file to retain your programs.

![MSBASIC running from ROM on a CGA IBM XT in PCE](images/rombasic.png)
