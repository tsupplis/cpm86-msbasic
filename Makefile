# BASIC-86 for MS-DOS, CP/M-86, IBM PC ROM and floppy boot.
#
# Toolchain (all run under emu2 through the pcdev_* wrappers):
#   pcdev_masm   MASM 5.10
#   pcdev_link   LINK 3.65a   (LINK 5.10b, pcdev_link5, currently rejects the
#                              combined object set with L1101)
#
# emu2 needs a controlling tty.  Every tool is therefore run through a
# pseudo terminal (PTY below), which also works when make itself has no
# terminal (scripts, IDE tasks).  Override with PTY= to disable.
#
# Sources are kept LF in git.  Each target is built in its own flat 8.3
# directory (build/dos, build/cpm, build/rom, build/sys) holding CRLF
# copies, because the DOS tools know nothing about directories.

TARGET  ?= dos
BLD      = build/$(TARGET)

MASM    ?= pcdev_masm
LINK    ?= pcdev_link
EXE2BIN ?= pcdev_exe2bin
EXE2CMD ?= exe2cmd
UNIX2DOS?= unix2dos
AFLAGS  ?=

UNAME   := $(shell uname -s)
ifeq ($(UNAME),Darwin)
PTY     ?= script -q /dev/null
endif
PTY     ?=

# Modules linked into the interpreter.  gwmain must come first (its entry
# label has to be first in the code segment); itsa86 holds CSEND, so all code
# after it is discarded when the data segment is moved; biboot comes last: it
# is the entry point and its LSTVAR marks the end of the data segment.
MODS    = gwmain gwdata gweval gwlist gwsts gwram gwinit \
          bimisc biprtu biptrg bistrs \
          dskcom fiveo call86 next86 math1 \
          gio86 giodsk giotbl giolpt giotty oemio \
          ibmres itsa86 biboot

ifeq ($(TARGET),rom)
MODS := $(filter-out giodsk oemio biboot,$(MODS)) romdisk fatinit fatvol fatboot romio romboot
# Place a checksum object inside each occupied bank. mkrom checks the map.
MODS := $(subst gwdata,romchk0 gwdata,$(MODS))
MODS := $(subst biprtu,romchk1 biprtu,$(MODS))
MODS := $(subst gio86,romchk2 gio86,$(MODS))
endif

ifeq ($(TARGET),sys)
MODS := $(filter-out oemio biboot,$(MODS)) sysfile sysclock sysvideo sysmon fatinit fatvol fatboot romio romboot
endif

INCS    = oem bintrp ibmres gio86u msdosu cfg math87

OBJS    = $(addprefix $(BLD)/,$(addsuffix .obj,$(MODS)))
STAGED  = $(addprefix $(BLD)/,$(addsuffix .asm,$(MODS)) $(addsuffix .inc,$(INCS)))

.PHONY: all dos cpm objs exe prog run check dump refcheck compare accept test parity parity-run testall dist clean distclean FORCE
.SUFFIXES:
.SECONDARY:

.PHONY: rom sys
# ROM BASIC loads the interpreter separately from the writable floppy.
rom:
	$(MAKE) --no-print-directory TARGET=rom build/rom/mbasic.rom build/rom/rombasic.img
	test -e pce/rombasic.img || cp -n build/rom/rombasic.img pce/rombasic.img

sys:
	$(MAKE) --no-print-directory TARGET=sys build/sys/mbasic.img build/sys/diskbasic.img

$(BLD)/rombasic.img: $(BLD)/boot.bin pce/romdemo.bas tools/mkfat.py
	python3 tools/mkfat.py --boot $< --size 320 --demo pce/romdemo.bas $@.new
	mv $@.new $@

# The launcher writes to the build image. Package a fresh demo from the same inputs.
SYS_DEMOS = pce/bios.bas pce/window.bas pce/notes.bas pce/mandel.bas pce/maze.bas pce/hamurs.bas
SYS_EXTENSIONS = $(BLD)/bios $(BLD)/window
SYS_EXAMPLES = $(addsuffix .bin,$(SYS_EXTENSIONS)) $(SYS_DEMOS)
$(BLD)/diskbasic.img build/dist/pce/diskbasic.img: pce/diskdemo.bas $(SYS_EXAMPLES)
$(BLD)/mbasic.img $(BLD)/diskbasic.img build/dist/pce/diskbasic.img: $(BLD)/mbasic.sys $(BLD)/boot.bin tools/mkfat.py
	python3 tools/mkfat.py $@.new --boot $(BLD)/boot.bin --system $(BLD)/mbasic.sys --size 720 \
	    $(if $(filter diskbasic.img,$(@F)),--demo pce/diskdemo.bas --examples $(SYS_EXAMPLES))
	mv $@.new $@

$(addsuffix .asm,$(SYS_EXTENSIONS)): $(BLD)/%.asm: pce/%.asm | $(BLD)
	$(UNIX2DOS) -q -n $< $@

$(addsuffix .exe,$(SYS_EXTENSIONS)): $(BLD)/%.exe: $(BLD)/%.obj
	cd $(BLD) && $(PTY) $(LINK) '$*,$*,$*;'

$(addsuffix .bin,$(SYS_EXTENSIONS)): $(BLD)/%.bin: $(BLD)/%.exe tools/mkbsave.py
	python3 tools/mkbsave.py $< $@

$(BLD)/mbasic.rom $(BLD)/mbasic.sys: $(BLD)/boot.bin
$(BLD)/mbasic.rom $(BLD)/mbasic.sys $(BLD)/boot.bin: $(BLD)/mbasic86.exe tools/mkrom.py
	python3 tools/mkrom.py $< $(BLD)/mbasic86.map $@

all: dos cpm

dos:
	$(MAKE) --no-print-directory TARGET=dos prog

cpm:
	$(MAKE) --no-print-directory TARGET=cpm prog

objs: $(OBJS)

exe: $(BLD)/mbasic86.exe

# The program for the target: MBASIC86.COM on MS-DOS, MBASIC86.CMD on CP/M-86,
# both made from the linked MBASIC86.EXE
ifeq ($(TARGET),rom)
PROG     = mbasic.rom
else ifeq ($(TARGET),sys)
PROG     = mbasic.sys
else ifeq ($(TARGET),cpm)
PROG     = mbasic86.cmd
REFPROG  = ref/mbasic86.cmd
else
PROG     = mbasic86.com
REFPROG  = ref/mbasic86.com
endif
REFDIR   = build/ref$(TARGET)
# Transcripts and diffs, one directory per suite so suites can run in parallel
OUT      = build/out$(TARGET)
prog: $(BLD)/$(PROG)

$(BLD)/mbasic86.com: $(BLD)/mbasic86.exe tools/mkcom.py
	python3 tools/mkcom.py $(BLD)/mbasic86.exe $@

$(BLD)/mbasic86.cmd: $(BLD)/mbasic86.exe tools/mkcmd.py
	python3 tools/mkcmd.py $(BLD)/mbasic86.exe $(BLD)/mbasic86.map $@

# One response line per module keeps every line below LINK's 128 character limit.
$(BLD)/mbasic86.lnk: Makefile | $(BLD)
	printf '%s\n' $(addsuffix +,$(MODS)) | sed '$$s/+$$//' > $@
	echo 'mbasic86.exe' >> $@
	echo 'mbasic86.map /M' >> $@
	echo ';' >> $@

$(BLD)/mbasic86.exe: $(OBJS) $(BLD)/mbasic86.lnk
	if ! ( cd $(BLD) && $(PTY) $(LINK) @mbasic86.lnk ) >$(BLD)/link.log 2>&1; then \
	    tr -d '\r' <$(BLD)/link.log | grep -vE '^$$|Object Modules|Run File|List File|Libraries|Copyright|Linker'; exit 1; \
	fi

$(BLD):
	mkdir -p $@

# Target selection, seen by every module through OEM.INC.  The file is only
# rewritten when its content changes, so modules rebuild only when needed.
# make DEBUG=1 enables the DEBUG code (error tracing in OEMIO).
DEBUG   ?= 0
$(BLD)/cfg.inc: FORCE | $(BLD)
	c=$(if $(filter cpm,$(TARGET)),1,0); s=$(if $(filter dos,$(TARGET)),1,0); \
	 printf 'CPM86=%s\r\nSCP=%s\r\nDEBUG=%s\r\nROMBAS=%s\r\nSYSBAS=%s\r\nBIOSBAS=ROMBAS OR SYSBAS\r\n' $$c $$s $(DEBUG) $(if $(filter rom,$(TARGET)),1,0) $(if $(filter sys,$(TARGET)),1,0) > $@.new; \
	 if cmp -s $@.new $@; then rm -f $@.new; else mv $@.new $@; fi

FORCE:

# CRLF copies for the DOS assembler
$(BLD)/%.asm: %.asm | $(BLD)
	$(UNIX2DOS) -q -n $< $@

$(BLD)/%.inc: %.inc | $(BLD)
	$(UNIX2DOS) -q -n $< $@

# MASM returns non-zero on any error; show the diagnostics when it does.
$(BLD)/%.obj: $(BLD)/%.asm $(addprefix $(BLD)/,$(addsuffix .inc,$(INCS)))
	if ! ( cd $(BLD) && $(PTY) $(MASM) $(AFLAGS) '$*,$*,$*;' ) >$(BLD)/$*.log 2>&1; then \
	    tr -d '\r' <$(BLD)/$*.log | grep -iE 'error' | grep -v emu2; \
	    rm -f $@; exit 1; \
	fi

# Type tests/smoke.txt (or TESTS=file) into the interpreter and show the
# session.  EMU2_RAMDUMP, when set, receives the guest memory image at exit.
TESTS   ?= tests/smoke.txt
check: prog
	python3 tools/runbas.py $(BLD) $(PROG) $(TESTS)

# The same session on the reference MBASIC 5.28 (ref/mbasic86.com)
refcheck:
	mkdir -p $(REFDIR) && cp $(REFPROG) $(REFDIR)/
	python3 tools/runbas.py $(REFDIR) $(notdir $(REFPROG)) $(TESTS) $(ref_options)

# Diff our session against the reference (MBASIC 5.28 for dos, 5.22 for cpm),
# ignoring the sign-on banner, free memory and the clock.  Differences that
# were reviewed (5.50 doing more than the reference) are recorded in
# tests/accept/<target>/<test>.diff and accepted.
# Save raw output first so a failed runner cannot be masked by the filter.
transcript = python3 tools/runbas.py $(1) $(2) $(3) $(5) > $(4).raw && tools/normout.sh $(6) < $(4).raw > $(4)
# Both reference binaries reject these newer startup options before the prompt.
ref_options = $(if $(filter cmdopts.txt cmdopt2.txt,$(notdir $(TESTS))),--expect-option-error)

.PHONY: transcripts
transcripts: prog
	mkdir -p $(REFDIR) $(OUT) && cp $(REFPROG) $(REFDIR)/
	$(call transcript,$(REFDIR),$(notdir $(REFPROG)),$(TESTS),$(OUT)/ref.out,$(ref_options))
	$(call transcript,$(BLD),$(PROG),$(TESTS),$(OUT)/ours.out,,$(if $(filter cpm/dostime.txt,$(TARGET)/$(notdir $(TESTS))),cpm-dostime))
	diff $(OUT)/ref.out $(OUT)/ours.out > $(OUT)/diff.out || test $$? -eq 1

compare: transcripts
	@acc=tests/accept/$(TARGET)/$(notdir $(TESTS:.txt=.diff)); \
	 if [ ! -s $(OUT)/diff.out ]; then echo "compare $(TARGET): identical ($(TESTS))"; \
	 elif [ -f $$acc ] && cmp -s $(OUT)/diff.out $$acc; then echo "compare $(TARGET): reviewed differences ($(TESTS))"; \
	 else echo "compare $(TARGET): DIFFERENT ($(TESTS))"; cat $(OUT)/diff.out; exit 1; fi

# Same behaviour on both targets: run every test on our MS-DOS and our CP/M-86
# build and diff the two transcripts (banner, free memory and clock masked).
# The programs run in their own directories (build/pardos, build/parcpm) so
# parity can run alongside the dos and cpm suites.
parity:
	$(MAKE) --no-print-directory TARGET=dos prog
	$(MAKE) --no-print-directory TARGET=cpm prog
	$(MAKE) --no-print-directory parity-run

parity-run:
	mkdir -p build/pardos build/parcpm build/outpar
	cp build/dos/mbasic86.com build/pardos/
	cp build/cpm/mbasic86.cmd build/parcpm/
	rc=0; for t in tests/*.txt; do \
	  $(call transcript,build/pardos,mbasic86.com,$$t,build/outpar/dos.out) || exit 1; \
	  $(call transcript,build/parcpm,mbasic86.cmd,$$t,build/outpar/cpm.out,,$$(if [ "$$t" = tests/dostime.txt ]; then echo cpm-dostime; fi)) || exit 1; \
	  acc=tests/accept/parity/$$(basename $$t .txt).diff; \
	  if diff build/outpar/dos.out build/outpar/cpm.out > build/outpar/diff.out; then echo "parity: same      $$t"; \
	  elif [ $$? -eq 1 ] && [ -f $$acc ] && cmp -s build/outpar/diff.out $$acc; then echo "parity: reviewed  $$t"; \
	  else echo "parity: DIFFERENT $$t"; cat build/outpar/diff.out; rc=1; fi; \
	done; exit $$rc

# All three suites at once (dos vs 5.28, cpm vs 5.22, dos vs cpm), one log
# each in build/, printed when all are done.  About a third of the time of
# running them one after the other.
testall: all
	rc=0; \
	$(MAKE) -s --no-print-directory TARGET=dos test > build/test-dos.log 2>&1 & p1=$$!; \
	$(MAKE) -s --no-print-directory TARGET=cpm test > build/test-cpm.log 2>&1 & p2=$$!; \
	$(MAKE) -s --no-print-directory parity-run > build/test-par.log 2>&1 & p3=$$!; \
	wait $$p1; r1=$$?; wait $$p2; r2=$$?; wait $$p3; r3=$$?; \
	cat build/test-dos.log build/test-cpm.log build/test-par.log; \
	for x in "dos:$$r1" "cpm:$$r2" "parity:$$r3"; do \
	  if [ "$${x#*:}" = 0 ]; then echo "testall: $${x%:*} PASS"; else echo "testall: $${x%:*} FAIL"; rc=1; fi; \
	done; exit $$rc

# Record the current differences of TESTS as reviewed (after checking them!)
accept: transcripts
	mkdir -p tests/accept/$(TARGET)
	cp $(OUT)/diff.out tests/accept/$(TARGET)/$(notdir $(TESTS:.txt=.diff))
	@echo "accepted: $(TESTS) ($(TARGET))"

# Run every tests/*.txt script against the reference and diff the results
test: prog
	for t in tests/*.txt; do $(MAKE) --no-print-directory compare TESTS=$$t || exit 1; done

# Same session, keeping the guest memory image in $(BLD)/ram.bin
dump: prog
	EMU2_RAMDUMP=ram.bin python3 tools/runbas.py $(BLD) $(PROG) $(TESTS)

# Start the DOS interpreter under emu2 (interactive)
run: prog
	cd $(BLD) && emu2 $(PROG)

# Package fresh floppies. Never distribute disks from an interactive session.
dist: all rom sys
	rm -rf build/dist build/mbasic.zip
	mkdir -p build/dist
	cp build/dos/mbasic86.com build/cpm/mbasic86.cmd build/rom/mbasic.rom build/sys/mbasic.sys LICENSE.md build/dist/
	cp ref/mbasic86.com build/dist/mbas528.com
	cp ref/mbasic86.cmd build/dist/mbas522.cmd
	cp ref/mbas521.com ref/obas451.com build/dist/
	mkdir -p build/dist/pce/rom build/dist/pce/images
	cp pce/images/rombasic.png pce/images/sysmon.png build/dist/pce/images/
	cp pce/rombasic.cfg pce/rombasic pce/diskbasic pce/README.md build/dist/pce/
	cp pce/bios.asm pce/window.asm pce/diskdemo.bas pce/romdemo.bas $(SYS_DEMOS) build/dist/pce/
	sed 's|"../build/sys/diskbasic.img"|"diskbasic.img"|' pce/diskbasic.cfg > build/dist/pce/diskbasic.cfg
	cp build/rom/rombasic.img build/dist/pce/rombasic.img
	$(MAKE) --no-print-directory TARGET=sys build/dist/pce/diskbasic.img
	cp pce/rom/glabios-emul-0.8.0.rom pce/rom/LICENSE.md build/dist/pce/rom/
	cd build/dist && zip -qr ../mbasic.zip *
	unzip -l build/mbasic.zip

clean:
	rm -rf build

distclean: clean
