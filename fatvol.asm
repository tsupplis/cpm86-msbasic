include cfg.inc
; BIOS FAT12 for ROM (A:) and SYS (A: and B:). FATBOOT owns the BPBs.
; One 512-byte DMA buffer (below the first 64 KiB boundary) and one complete
; FAT are shared. Mount for each new operation. The caller serializes access.
CSEG segment byte public 'CODESG'
CSEG ends
DSEG segment public 'DATASG'
IF SYSBAS
public sector,rootSec,dataSec,clLimit,sysDrive
sysDrive db ?
ELSE
public wanted,found,dsize,remain,failed
wanted db 11 dup (?)           ; padded 8.3 name for lookup and commit
tailSec dw ?                   ; root sector to update, zero if full
found dw ?                     ; nonzero if the requested name exists
oldcl dw ?                     ; starting cluster, zero for new or empty files
remain dw ?
lba dw ?
failed db ?                    ; suppress publication after an output error
cursor dw ?
ENDIF
volCount dw ?
trackSize db ?
sector db 512 dup (?)
fatbuf db 1536 dup (?)
fatLen dw ?
rootSec dw ?
dataSec dw ?
clLimit dw ?
IF ROMBAS
slot dw ?
curcl dw ?
newcl dw ?
dsize dw ?
listing db ?
ENDIF
        db ?                    ; reserve the zero before TXTTAB for RUN
DSEG ends
CSEG segment byte public 'CODESG'
assume cs:CSEG,ds:DSEG
extrn diskError:near,DERDNA:near,copyBoot:near
public openVolume,initVolume
IF SYSBAS
public readSec,writeSec,blankSector,fatGet,fatSet,clSector,flushFat
ELSE
extrn DERDFL:near,showName:near
public listFat,scan,rewind,take,prepare,emit,closeFile
ENDIF

; Transfer one sector. ROM startup places the buffer below the DMA boundary.
; AX = linear sector, AH of operation in BP (0201h read, 0301h write).
readSec:
        push bp
        mov bp,0201h
        jmp short transfer
writeSec:
        push bp
        mov bp,0301h
transfer:
        push ax
        push bx
        push cx
        push dx
        push si
        push di
        push es
        push ds
        pop es
        cmp ax,volCount
        jae ioError
        mov si,ax
        mov di,3
retryIO:
        mov ax,si
        mov cl,trackSize
        div cl                   ; AL = track/head pair, AH = zero-based sector
        mov cl,ah
        inc cl
        xor dx,dx
        shr al,1
        rcl dh,1
        mov ch,al
IF SYSBAS
        mov dl,sysDrive
ENDIF
        mov bx,offset sector
        mov ax,bp
        int 13h
        jnc transferDone
        xor ax,ax
IF SYSBAS
        mov dl,sysDrive
ELSE
        xor dl,dl
ENDIF
        int 13h
        dec di
        jnz retryIO
ioError:
IF ROMBAS
        mov failed,1
ENDIF
        jmp diskError
transferDone:
        pop es
        pop di
        pop si
        pop dx
        pop cx
        pop bx
        pop ax
        pop bp
        ret


; The loader and filesystem use identical 17-byte BPB fields (11..27).
; Both root directories are seven sectors, starting after two FATs.
bootStart db 0ebh,3ch,90h,'MBASIC86'
extrn b320:word,b720:word
geometry:
        cld
        push ds
        pop es
        mov si,offset b320
        cmp al,2
        jne selected
        mov si,offset b720
selected:
        mov ax,cs:[si+8]
        mov volCount,ax
        mov ax,cs:[si+13]
        mov trackSize,al
        mov ax,cs:[si+11]
        mov fatLen,ax
        shl ax,1
        inc ax
        mov rootSec,ax
        add ax,7
        mov dataSec,ax
        mov dx,volCount
        sub dx,ax
        shr dx,1
        add dx,2
        mov clLimit,dx
        ret

openVolume:
        mov al,1
        call geometry
        xor ax,ax
        call readSec
        cmp word ptr sector+19,1440
        jne compareBPB
        mov al,2
        call geometry
compareBPB:
        mov dl,cs:[si+10]       ; expected FAT media descriptor
        mov di,offset sector+11
        mov cx,17
        push ds
        push cs
        pop ds
        repe cmpsb
        pop ds
        jne badVol
        mov ax,1
        mov di,offset fatbuf
loadFat:
        call readSec
        mov si,offset sector
        mov cx,256
        rep movsw
        inc ax
        cmp ax,fatLen
        jbe loadFat
        mov di,offset fatbuf
cmpFat:
        call readSec
        mov si,offset sector
        mov cx,256
        repe cmpsw
        jne fatFail
        inc ax
        cmp ax,rootSec
        jb cmpFat
        mov si,offset fatbuf
        cmp [si],dl
        jne fatFail
        cmp word ptr [si+1],0ffffh
        jne fatFail
        ret
badVol:
        jmp DERDNA
fatFail:
        jmp diskError

blankSector:
        mov di,offset sector
        mov cx,256
        xor ax,ax
        rep stosw
        ret
; AL=1 (320 KiB) or 2 (720 KiB), confirmed by the caller. Probe the
; last sector, initialize FATs and root, then install the FAT12 bootstrap.
initVolume:
        call geometry
        mov ax,volCount
        dec ax
        call readSec
        call blankSector
        mov ax,dataSec
wipeDir:
        dec ax
        call writeSec
        cmp ax,2
        ja wipeDir
        mov al,cs:[si+10]
        mov sector,al
        mov word ptr sector+1,0ffffh
        mov ax,1
        call writeSec
        add ax,fatLen
        call writeSec
        call blankSector
        mov di,offset sector
        push si
        mov si,offset bootStart
        mov cx,11
        push ds
        push cs
        pop ds
        rep movsb
        pop ds
        pop si
        mov word ptr sector+510,0aa55h
        mov cx,17
        push ds
        push cs
        pop ds
        rep movsb
        mov di,offset sector+62
        call copyBoot
        pop ds
        jmp writeSec

; AX = root sector in the buffer, DI = slot being filled. If this
; consumes the end marker, move it forward before publishing the entry.
; Never overwrite the successor of a deleted slot, or the first data sector.
public keepEnd
keepEnd:
        cmp byte ptr [di],0
        jne endKept
        cmp di,offset sector+480
        je nextRoot
        mov byte ptr [di+32],0
endKept:
        ret
nextRoot:
        inc ax
        cmp ax,dataSec
        jae rootFull
        call readSec
        cmp sector,0
        je restoreRoot
        mov sector,0
        call writeSec
restoreRoot:
        dec ax
        jmp readSec
rootFull:
        dec ax
        ret

IF ROMBAS
; FAT directory, no hidden, system, directory or label entries for FILES.
listFat:
        mov al,1
        jmp short scanRoot
scan:
        xor al,al
scanRoot:
        mov listing,al
        xor ax,ax
        mov found,ax
        mov oldcl,ax
        mov tailSec,ax
        mov ax,rootSec
dirRead:
        call readSec
        mov bx,offset sector
dirEntry:
        cmp byte ptr [bx],0
        je freeEnt
        cmp byte ptr [bx],0e5h
        je freeEnt
        cmp listing,0
        jne dirList
        mov si,offset wanted
        mov di,bx
        mov cx,11
        repe cmpsb
        jne advance
        test byte ptr [bx+11],1eh
        jnz reject
        mov found,bx
        mov dx,[bx+26]
        mov oldcl,dx
        cmp word ptr [bx+30],0
        jne reject
        mov dx,[bx+28]
        mov dsize,dx
        mov tailSec,ax
        mov slot,bx
        ret
reject:
        jmp diskError
freeEnt:
        cmp tailSec,0
        jne checkEnd
        mov tailSec,ax
        mov slot,bx
checkEnd:
        cmp byte ptr [bx],0
        je dirEnd
advance:
        add bx,32
        cmp bx,offset sector+512
        jb dirEntry
        inc ax
        cmp ax,dataSec
        jb dirRead
dirEnd:
        ret
dirList:
        cmp word ptr [bx+8],4142h
        jne advance
        cmp byte ptr [bx+10],'S'
        jne advance
        test byte ptr [bx+11],1eh
        jnz advance
        push ax
        push bx
        mov si,bx
        call showName
        push ds
        pop es
        pop bx
        pop ax
        jmp short advance

ENDIF
; AX=cluster, offset into full in-memory FAT, CL=0/4
; Validate before indexing. A packed 12-bit entry may span two sectors.
fatPtr:
        cmp ax,2
        jb badChain
        cmp ax,clLimit
        jae badChain
        mov bx,ax
        mov cl,0
        shr bx,1
        jnc evenCl
        mov cl,4
evenCl:
        add bx,ax
        ret
badChain:
        jmp diskError
fatGet:
        call fatPtr
        mov ax,word ptr fatbuf[bx]
        shr ax,cl
        and ax,0fffh
        ret
fatSet:
        call fatPtr
        push dx
        push ax
        mov ax,0fffh
        shl ax,cl
        not ax
        and word ptr fatbuf[bx],ax
        shl dx,cl
        or word ptr fatbuf[bx],dx
        pop ax
        pop dx
        ret
; AX=cluster to first sector
clSector:
        call fatPtr
IF ROMBAS
        mov curcl,ax
ENDIF
        shl ax,1
        add ax,dataSec
        sub ax,4
        ret
IF ROMBAS
nextSector:
        test al,1
        jnz follow
        inc ax
        ret
follow:
        mov ax,curcl
        call fatGet
        jmp short clSector

ENDIF
flushFat:
        mov ax,1
        mov si,offset fatbuf
flushNext:
        mov di,offset sector
        mov cx,256
        rep movsw
        call writeSec
        add ax,fatLen
        call writeSec
        sub ax,fatLen
        inc ax
        cmp ax,fatLen
        jbe flushNext
        ret
IF ROMBAS
; Require a complete chain before reading a file or replacing it.
chainOK:
        mov si,dsize
        mov ax,oldcl
        or si,si
        jnz chainNext
        or ax,ax                ; empty files own no clusters
        jnz fileBad
        ret
chainNext:
        call fatGet
        sub si,1024
        ja chainNext
        cmp ax,0ff8h
        jb fileBad
        ret
fileBad:
        jmp diskError
rewind:
        call chainOK
        mov ax,dsize
        mov remain,ax
        or ax,ax
        jz rewound
        mov ax,oldcl
        call clSector
loadSec:
        mov lba,ax
        call readSec
        mov cursor,offset sector
rewound:
        ret
; Carry set at physical EOF. Preserve BX, CX, DX and the string pointers.
take:
        cmp remain,0
        je atEnd
        push bx
        mov bx,cursor
        cmp bx,offset sector+512
        jb buffered
        push cx
        mov ax,lba
        call nextSector
        call loadSec
        pop cx
        mov bx,cursor
buffered:
        dec remain
        mov al,[bx]
        inc cursor
        pop bx
        clc
        ret
atEnd:
        stc
        ret
; Replacement is deferred until the new data and both FATs are on disk.
prepare:
        mov ax,tailSec
        or ax,ax
        jz noRoom
        call readSec
        mov bx,slot
        cmp found,0
        je prepared
        test byte ptr [bx+11],1
        jnz fileBad
        call chainOK
prepared:
        xor ax,ax
        mov newcl,ax
        mov dsize,ax
        mov curcl,1
        mov cursor,offset sector
        ret

; Stream into unreferenced clusters. Only closeFile publishes them.
flush:
        mov ax,lba
        cmp newcl,0
        je newCluster
        test al,1
        jnz newCluster
        inc ax
        jmp short send
newCluster:
        mov di,curcl
findCl:
        inc di
        cmp di,clLimit
        jb testCl
noRoom:
        mov failed,1
        jmp DERDFL
testCl:
        mov ax,di
        call fatGet
        or ax,ax
        jnz findCl
        mov dx,di
        cmp newcl,0
        jne addNext
        mov newcl,dx
        jmp short mark
addNext:
        mov ax,curcl
        call fatSet
mark:
        mov ax,di
        mov dx,0fffh
        call fatSet
        call clSector
send:
        mov lba,ax
        call writeSec
        mov cursor,offset sector
        ret
emit:
        push bx
        inc dsize
        jz noRoom
        mov bx,cursor
        mov [bx],al
        inc bx
        mov cursor,bx
        cmp bx,offset sector+512
        jb sent
        push cx
        push dx
        push di
        call flush
        pop di
        pop dx
        pop cx
sent:
        pop bx
        ret

; Finish a nonempty stream. Write both FATs before the directory points
; to the new chain. Only then reclaim the old chain. Power failure can
; leave orphan clusters or disagreeing FAT copies. Refuse mismatched FATs.
closeFile:
        push ds
        pop es
        cld
        mov di,cursor
        cmp di,offset sector
        je committed
        mov cx,offset sector+512
        sub cx,di
        xor al,al
        rep stosb
        call flush
committed:
        call flushFat
        mov ax,tailSec
        call readSec
        mov di,slot
        call keepEnd
        mov si,offset wanted
        mov cx,11
        rep movsb
        mov al,20h
        stosb
        xor ax,ax
        mov cx,6
        rep stosw
        mov al,21h
        stosw
        mov ax,newcl
        stosw
        mov ax,dsize
        stosw
        xor ax,ax
        stosw
        mov ax,tailSec
        call writeSec
        mov ax,oldcl
        or ax,ax
        jz saveDone
freeOld:
        push ax
        call fatGet
        mov si,ax
        pop ax
        xor dx,dx
        call fatSet
        mov ax,si
        cmp ax,0ff8h
        jb freeOld
        jmp flushFat
saveDone:
        ret
ENDIF

CSEG ends
end
