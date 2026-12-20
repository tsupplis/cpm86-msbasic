; FAT12 record service for the standalone disk build. GIODSK owns the FDB
; and its 128-byte buffer. The embedded FCB moves with the FDB, so never
; retain a pointer to it across calls. SS=DS. BIOS I/O always uses sector.
include cfg.inc
include msdosu.inc
DSEG segment public 'DATASG'
extrn sector:byte,rootSec:word,dataSec:word,clLimit:word,sysDrive:byte
extrn FILTAB:word,STKLOW:word
dma dw ?
fn db ?
currentFCB dw ?
mounted db ?
rootIndex dw ?
dirLba dw ?
dirSlot dw ?
emptyLba dw ?
emptySlot dw ?
firstCl dw ?
blocks dw ?
dest dw ?
valid dw ?
dirty db ?
DSEG ends
CSEG segment byte public 'CODESG'
assume cs:CSEG,ds:DSEG
extrn openVolume:near,readSec:near,writeSec:near,blankSector:near,keepEnd:near
extrn fatGet:near,fatSet:near,clSector:near,flushFat:near
extrn DERDNA:near,DERIOE:near,DERDFL:near,DERNMF:near,DERFAO:near
public SYSFCB,idle,diskError

; Private offsets relative to the FCB at BP. 0..11 = drive and 8.3 name.
pending equ 12                 ; replacement waits until CLOSE
sizeLo equ 16
sizeHi equ 18
headCl equ 20
entrySec equ 22
entryPtr equ 24
original equ 26
nChars equ FCB_LEN-F_FCB
recNo equ 33

; INIT may run only with all files closed. It targets physical drive A:.
idle:
        mov ax,FILTAB
        cmp ax,STKLOW
        je isIdle
        jmp DERFAO
isIdle:
        mov fn,0
        mov sysDrive,0
        mov mounted,0
        ret

; Preserve the GIODSK call convention (AH function, DS:DX FCB, AL result).
; File contents are accessed by record number, also for sequential files.
SYSFCB:
        cmp ah,C_BUFF
        jne service
        mov dma,dx
        ret
service:
        mov fn,ah
        push bp
        push di
        push si
        push dx
        push cx
        push bx
        push es
        push ds
        pop es
        cld
        mov bp,dx
        mov currentFCB,bp
        call dispatch
        mov ah,fn
        pop es
        pop bx
        pop cx
        pop dx
        pop si
        pop di
        pop bp
        ret
dispatch:
        cmp ah,C_GDRV
        je okay
        cmp ah,C_REST
        je resetDisk
        cmp ah,C_SDRV
        je okay
        mov al,[bp]
        or al,al
        jnz hasDrive
        inc al
        mov [bp],al
hasDrive:
        dec al
        cmp al,1
        jbe floppy
        jmp DERDNA
floppy:
        cmp al,sysDrive
        je sameDrive
        mov sysDrive,al
        mov mounted,0
sameDrive:
        cmp ah,C_CLOS
        jne active
        cmp byte ptr [bp+pending],1
        jne okay
active:
        cmp ah,C_RNDR
        je recordIO
        cmp ah,C_RNDW
        je recordIO
        call mount
        cmp fn,C_CLOS
        jne lookup
        jmp finishOutput
recordIO:
        cmp mounted,0
        jne haveFat
        call mount
haveFat:
        jmp transferRecord
resetDisk:
        mov mounted,0
okay:
        xor al,al
        ret
missing:
        mov al,0ffh
        ret
mount:
        mov mounted,0
        call openVolume
        mov mounted,1
        ret

; Walk the root. A search cursor is an index, not a sector-buffer pointer.
; Deleted slots may be reused. Skip volume labels, directories and VFAT.
lookup:
        lea si,[bp+1]
        call checkName
        mov emptyLba,0
        cmp fn,C_SEAR+1
        je nextEntry
        mov rootIndex,0
nextEntry:
        mov ax,rootIndex
        mov di,ax
        mov cl,4
        shr ax,cl
        add ax,rootSec
        cmp ax,dataSec
        jb inRoot
        jmp exhausted
inRoot:
        mov dirLba,ax
        call readSec
        and di,15
        mov cl,5
        shl di,cl
        add di,offset sector
entryLoop:
        mov dirSlot,di
        inc rootIndex
        cmp byte ptr [di],0
        je vacant
        cmp byte ptr [di],0e5h
        je vacant
        lea si,[bp+1]
        mov cx,11
compare:
        lodsb
        cmp al,'?'
        je matched
        cmp al,[di]
        jne advance
matched:
        inc di
        loop compare
        mov di,dirSlot
        cmp fn,C_SEAR
        je foundMatch
        cmp fn,C_SEAR+1
        jne existing
foundMatch:
        test byte ptr [di+11],1eh
        jnz advance
        mov si,di
        mov di,dma
        mov al,[bp]
        stosb
        mov cx,11
        rep movsb
        jmp okay
advance:
        mov di,dirSlot
        add di,32
        cmp di,offset sector+512
        jb entryLoop
        jmp nextEntry
vacant:
        cmp emptyLba,0
        jne saved
        mov ax,dirLba
        mov emptyLba,ax
        mov emptySlot,di
saved:
        cmp byte ptr [di],0
        jne advance
exhausted:
        cmp fn,C_MAKE
        je createFile
        jmp missing
existing:
        test byte ptr [di+11],1eh
        jz normal
        jmp diskError
normal:
        cmp fn,0
        jne targetFile
        jmp okay
targetFile:
        cmp fn,C_RENA
        jne inspect
        jmp renameFile
inspect:
        call checkChain
        cmp fn,C_OPEN
        jne changeFile
        jmp remember
changeFile:
        call writable
        cmp fn,C_DELE
        jne replaceFile
        mov byte ptr [di],0e5h
        mov ax,dirLba
        call writeSec
        mov ax,firstCl
        call release
        jmp okay
replaceFile:
        ; C_MAKE for existing sequential output. Allocate a separate chain
        ; and keep the original directory entry intact until close.
        call remember
        mov byte ptr [bp+pending],1
        mov ax,[bp+headCl]
        mov [bp+original],ax
        xor ax,ax
        mov [bp+headCl],ax
        mov [bp+sizeLo],ax
        mov [bp+sizeHi],ax
        ret
createFile:
        mov ax,emptyLba
        or ax,ax
        jnz room
        jmp DERDFL
room:
        ; Every sequential CLOSE writes at least the Ctrl-Z. Refuse an
        ; impossible create before reserving a directory slot.
        mov dirLba,ax
        cmp byte ptr [bp+F_MODE-F_FCB],MD_RND
        je reserve
        call findFree
        jnc reserve
        jmp DERDFL
reserve:
        mov ax,dirLba
        call readSec
        mov di,emptySlot
        call keepEnd
        mov dirSlot,di
        lea si,[bp+1]
        mov cx,11
        rep movsb
        mov al,20h
        stosb
        xor ax,ax
        mov cx,10
        rep stosw
        mov di,dirSlot
        mov word ptr [di+24],21h
        mov ax,dirLba
        call writeSec
remember:
        mov ax,dirLba
        mov [bp+entrySec],ax
        mov [bp+entryPtr],di
        mov ax,[di+26]
        mov [bp+headCl],ax
        mov ax,[di+28]
        mov [bp+sizeLo],ax
        mov ax,[di+30]
        mov [bp+sizeHi],ax
        mov byte ptr [bp+pending],0
        xor al,al
        ret
writable:
        test byte ptr [di+11],7
        jz permitted
        jmp diskError
permitted:
        ret

; Check the entire chain once at OPEN. A dangling, cyclic or overlong chain
; is an I/O error. 32-bit file lengths cover the whole floppy.
checkChain:
        push di
        mov ax,[di+28]
        mov dx,[di+30]
        cmp dx,12
        ja corrupt
        add ax,1023
        adc dx,0
        mov bx,1024
        div bx
        mov si,ax
        mov ax,[di+26]
        mov firstCl,ax
        or si,si
        jnz moreCl
        or ax,ax
        jnz corrupt
        jmp short checked
moreCl:
        call fatGet
        dec si
        jnz moreCl
        cmp ax,0ff8h
        jb corrupt
checked:
        pop di
        ret
corrupt:
        jmp diskError

; The caller has already checked that the source is closed. Make a separate
; lookup for the destination so even a hidden or read-only file blocks it.
renameFile:
        call writable
        push dirLba
        push di
        push bp
        add bp,16
        mov fn,0
        call lookup
        mov fn,C_RENA
        pop bp
        pop di
        pop dx
        cmp al,0ffh
        je renameOK
        jmp missing
renameOK:
        mov ax,dx
        call readSec
        lea si,[bp+17]
        mov cx,11
        rep movsb
        call writeSec
        jmp okay

checkName:
        cmp byte ptr [si],' '
        je illegal
        mov cx,11
nextChar:
        lodsb
        cmp al,'?'
        jne literal
        cmp fn,C_SEAR
        je allowed
        cmp fn,C_SEAR+1
        je allowed
        jmp short illegal
literal:
        cmp al,20h
        jb illegal
        cmp al,7fh
        jae illegal
        mov di,offset forbidden
badChar:
        cmp byte ptr cs:[di],0
        je allowed
        cmp al,cs:[di]
        je illegal
        inc di
        jmp short badChar
allowed:
        loop nextChar
        ret
illegal:
        jmp DERNMF
forbidden db '"*+,./:;<=>[\]|',0

; Newly allocated clusters are blank, but a host file may have arbitrary
; padding in its last cluster. If PUT skips past EOF, clear that slack
; before extending the visible file. DX:dest is the write offset.
clearGap:
        mov ax,[bp+sizeLo]
        test ax,1023
        jz gapDone
        cmp dx,[bp+sizeHi]
        jb gapDone
        ja gapTail
        cmp ax,dest
        jae gapDone
gapTail:
        mov dx,[bp+sizeHi]
        mov cx,1024
        div cx                  ; AX = last cluster index, DX = EOF within it
        mov si,ax
        mov ax,[bp+headCl]
gapWalk:
        or si,si
        jz gapFound
        call fatGet
        dec si
        jmp short gapWalk
gapFound:
        call clSector
        test dx,512
        jnz gapSecond
        call clearSlack
        xor dx,dx
gapSecond:
        inc ax
        and dx,511
clearSlack:
        call readSec
        mov di,offset sector
        add di,dx
        mov cx,512
        sub cx,dx
        push ax
        xor al,al
        repe scasb
        je alreadyZero
        dec di
        inc cx
        rep stosb
        pop ax
        jmp writeSec
alreadyZero:
        pop ax
gapDone:
        ret

; Find the requested 128-byte record in a possibly fragmented file.
; Only allocation extends a chain. Zero-fill skipped clusters for random PUT.
transferRecord:
        cmp word ptr [bp+recNo+2],0
        je bounded
        jmp outOfRange
bounded:
        mov ax,[bp+recNo]
        cmp ax,713*8
        jb inRange
        jmp outOfRange
inRange:
        mov dx,128
        mul dx
        mov dest,ax
        mov valid,128
        cmp fn,C_RNDW
        je writeSize
        mov bx,[bp+sizeLo]
        mov cx,[bp+sizeHi]
        sub bx,ax
        sbb cx,dx
        jb atEnd
        or cx,cx
        jnz seek
        or bx,bx
        jz atEnd
        cmp bx,128
        jae seek
        mov valid,bx
        jmp short seek
atEnd:
        mov al,1
        ret
writeSize:
        call verifySlot
        ; GIODSK updates complete physical records for random access.
        ; Preserve short text records. Program saves use 128-byte FCBs.
        cmp byte ptr [bp+F_MODE-F_FCB],MD_RND
        jne textSize
        call clearGap
        jmp short seek
textSize:
        xor bx,bx
        mov bl,[bp+nChars]
        mov valid,bx
seek:
        mov ax,[bp+recNo]
        mov cl,3
        shr ax,cl
        mov blocks,ax
        mov dirty,0
        mov ax,[bp+headCl]
        xor si,si
walk:
        cmp ax,0ff8h
        jae extend
        or ax,ax
        jz extend
haveBlock:
        cmp blocks,0
        je located
        mov si,ax
        call fatGet
        dec blocks
        jmp short walk
findFree:
        mov di,2
lookFree:
        cmp di,clLimit
        jb tryFree
        stc
        ret
tryFree:
        mov ax,di
        call fatGet
        inc di
        or ax,ax
        jnz lookFree
        dec di
        clc
        ret
extend:
        cmp fn,C_RNDW
        jne corruptIO
        call findFree
        jnc allocate
        jmp full
allocate:
        mov ax,di
        mov dx,0fffh
        call fatSet
        or si,si
        jz firstBlock
        mov ax,si
        mov dx,di
        call fatSet
        jmp short clearBlock
firstBlock:
        mov [bp+headCl],di
clearBlock:
        mov dirty,1
        push di
        call blankSector
        pop ax
        push ax
        call clSector
        call writeSec
        inc ax
        call writeSec
        pop ax
        jmp short haveBlock
corruptIO:
        jmp diskError
located:
        call clSector
        test dest,512
        jz firstHalf
        inc ax
firstHalf:
        call readSec
        mov di,dest
        and di,511
        add di,offset sector
        mov cx,valid
        cmp fn,C_RNDW
        je putRecord
        mov [bp+nChars],cl
        mov si,di
        mov di,dma
        rep movsb
        jmp okay

putRecord:
        mov cx,valid
        mov si,dma
        rep movsb
        cmp byte ptr [bp+F_NUM-F_FCB],0
        jne saveRecord
        ; Zero the tail of the interpreter's private FCB record.
        push ax
        mov cx,128
        sub cx,valid
        xor ax,ax
        rep stosb
        mov valid,128
        pop ax
saveRecord:
        call writeSec
        cmp dirty,0
        je sizeUpdate
        call flushFat
sizeUpdate:
        mov ax,[bp+recNo]
        mov dx,128
        mul dx
        add ax,valid
        adc dx,0
        cmp dx,[bp+sizeHi]
        jb completed
        ja larger
        cmp ax,[bp+sizeLo]
        jbe completed
larger:
        mov [bp+sizeLo],ax
        mov [bp+sizeHi],dx
        cmp byte ptr [bp+pending],1
        je completed
        call publish
completed:
        jmp okay

verifySlot:
        mov ax,[bp+entrySec]
        call readSec
        mov di,[bp+entryPtr]
        call writable
        push di
        lea si,[bp+1]
        mov cx,11
        repe cmpsb
        pop di
        jne diskError
        ret
publish:
        call verifySlot
        mov bx,[bp+headCl]
        mov [di+26],bx
        mov bx,[bp+sizeLo]
        mov [di+28],bx
        mov bx,[bp+sizeHi]
        mov [di+30],bx
        jmp writeSec
finishOutput:
        call publish
        mov byte ptr [bp+pending],0
        mov ax,[bp+original]
        call release
        jmp okay
release:
        or ax,ax
        jz released
freeBlock:
        push ax
        call fatGet
        mov si,ax
        pop ax
        xor dx,dx
        call fatSet
        mov ax,si
        cmp ax,0ff8h
        jb freeBlock
        jmp flushFat
released:
        ret
outOfRange:
        cmp fn,C_RNDW
        je full
        mov al,1
        ret
full:
        ; Discard uncommitted allocations, including any previous clusters
        ; from a failed replacement. Preserve the directory's original file.
        call mount
        cmp byte ptr [bp+pending],1
        jne failedWrite
        mov byte ptr [bp+pending],0
        mov ax,[bp+headCl]
        or ax,ax
        jz failedWrite
        push ax
        call fatGet
        or ax,ax
        pop ax
        jz failedWrite
        call release
failedWrite:
        mov byte ptr [bp+F_MODE-F_FCB],MD_SQI
        jmp DERDFL
diskError:
        mov mounted,0
        cmp fn,C_RNDW
        jne report
        mov bp,currentFCB
        mov byte ptr [bp+pending],0
        mov byte ptr [bp+F_MODE-F_FCB],MD_SQI
report:
        jmp DERIOE
CSEG ends
end
