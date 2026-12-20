; ROM BASIC program-store statements and interactive initialization on drive A:.
; Tokenized BASIC-86 .BAS files. No ROM-specific header.
include cfg.inc
include msdosu.inc
DSEG segment public 'DATASG'
extrn TXTTAB:word,VARTAB:word,STKLOW:word,NLONLY:word,CHNFLG:word
extrn wanted:byte,found:word,remain:word,dsize:word,failed:byte
extrn FILMOD:byte,FILNM:byte
busy db ?                      ; one shared stream for all disk statements
copying db ?                   ; only the second pass changes program memory
nbytes dw ?
reloc dw ?
limit dw ?
runLoad db ?
DSEG ends
CSEG segment byte public 'CODESG'
assume cs:CSEG,ds:DSEG
extrn DERDNA:near,DERFNF:near,DERIOE:near,DERDFL:near,DERNMF:near
extrn FCERR:near,SNERR:near,OMERR:near,READY:near,NEWSTT:near
public ROMCHOP,ROMCHLD,ROMCHSZ
extrn FRMEVL:near,FRESTR:near,CHNRET:near
extrn SCCPTR:near,RUNC:near,SCRTCH:near,OUTDO:near,CRDO:near
public DSKDSP, DFSTLD, PROCHK, PRODIR, PROSAV, PROLOD, CMPFBC
public FILES, KILL, NAME, RESET, SYSTEM, SYSTME, ROMSAVE, ROMLOAD, ROMRUN
extrn DERFAO:near,DERBFM:near,INIFDB:near,INCHSI:near,BCHRSI:near
extrn openVolume:near,listFat:near,scan:near
extrn rewind:near,take:near,prepare:near,emit:near,closeFile:near
; Dispatch order follows GIO86U.INC. File zero is reserved by BASIC.
DSKDSP dw seqEOF,DERDNA,DERDNA,seqClose,FCERR,DERDNA,seqOpen,seqIn,seqOut
       dw seqPos,seqWidth,FCERR,FCERR,DERDNA,DERDNA
DFSTLD:
PROSAV:
PROLOD:
CMPFBC:
KILL:
NAME:
SYSTEM:
SYSTME:
        jmp DERDNA
PROCHK:
PRODIR:
RESET:
        ret

public diskError,showName
diskError:
        cmp copying,0
        je reportIO
        jmp invalidLoad
reportIO:
        jmp DERIOE

; One sector buffer. Other disk commands cannot disturb an open stream.
public idle
idle:
        cmp busy,0
        je idleOK
        jmp DERFAO
idleOK:
        ret
clearName:
        call idle
        push ds
        pop es
        cld
        mov di,offset wanted
        mov cx,8
        mov al,' '
        rep stosb
        mov ax,4142h
        stosw
        mov al,'S'
        stosb
        mov di,offset wanted
        ret
nameChar:
        cmp di,offset wanted+8
        ja suffix
        cmp al,'.'
        je period
        cmp di,offset wanted+8
        je badName
        call checkChar
        stosb
        ret
checkChar:
        cmp al,'_'
        je goodName
        cmp al,'0'
        jb badName
        cmp al,'9'
        jbe goodName
        and al,0dfh
        cmp al,'A'
        jb badName
        cmp al,'Z'
        ja badName
goodName:
        ret
; DI beyond the stem denotes an explicit suffix. Compare against BAS
; already in the padded name, leaving the rest of the input untouched.
period:
        cmp di,offset wanted
        je badName
        mov di,offset wanted+9
        ret
suffix:
        cmp di,offset wanted+12
        jae badName
        and al,0dfh
        cmp al,[di-1]
        jne badName
        inc di
        ret
endName:
        cmp di,offset wanted
        je badName
        cmp di,offset wanted+8
        jbe nameDone
        cmp di,offset wanted+12
        jne badName
nameDone:
        ret
badName:
        jmp DERNMF

; Parse an explicitly quoted, case-insensitive name of 1..8 letters, digits or underscores.
getName:
        cmp byte ptr [bx],34
        je nameStart
        jmp SNERR
nameStart:
        call clearName
nameNext:
        inc bx
        mov al,[bx]
        cmp al,34
        je nameEnd
        call nameChar
        jmp short nameNext
nameEnd:
        call endName
        inc bx
        cmp byte ptr [bx],0
        je nameOk
        cmp byte ptr [bx],':'
        jne badName
nameOk:
        ret

ROMSAVE:
        call getName
        push bx
        call openVolume
        call scan
        call SCCPTR
        call saveNative
        pop bx
        ret

ROMRUN:
        mov runLoad,1
        jmp short readProgram
ROMLOAD:
        mov runLoad,0
readProgram:
        call getName
        call verifyProgram
        jmp copyProgram

; CHAIN accepts a BASIC string expression and leaves BX at its delimiter.
ROMCHOP:
        call FRMEVL
        push bx
        call FRESTR
        mov si,[bx+1]
        xor ch,ch
        mov cl,[bx]
        jcxz invalidName
        push cx
        call clearName
        pop cx
chainName:
        lodsb
        call nameChar
        loop chainName
        call endName
        call verifyProgram
        pop bx
        ret
invalidName:
        jmp DERNMF

; BX = top of string space, CX-DX = bytes of variables to preserve.
; BLTUC consumes the original register values after this check.
ROMCHSZ:
        mov ax,bx
        sub ax,cx
        add ax,dx
        sub ax,128
        jc tooLarge
        sub ax,TXTTAB
        jc tooLarge
        cmp ax,nbytes
        jbe tooLarge
        ret

verifyProgram:
        call openVolume
        call scan
        mov ax,found
        or ax,ax
        jnz loadFound
        jmp DERFNF
loadFound:
        call readNative
        mov dx,nbytes
        mov bx,TXTTAB
        add bx,dx
        jc tooLarge
        add bx,128               ; interpreter working margin
        jc tooLarge
        cmp bx,STKLOW
        jb loadFits
tooLarge:
        jmp OMERR
loadFits:
        ret

ROMCHLD:
        mov byte ptr NLONLY,81h  ; CHNRET finishes the transfer with devices open
        mov runLoad,2
copyProgram:
        call SCRTCH
        mov copying,1
        call readNative
        mov copying,0
        mov VARTAB,di
        call RUNC
        cmp runLoad,2
        jne ordinaryLoad
        jmp CHNRET
ordinaryLoad:
        cmp runLoad,0
        je loadOnly
        jmp NEWSTT
loadOnly:
        jmp READY
invalidLoad:
        mov copying,0
        mov byte ptr CHNFLG,0
        mov byte ptr NLONLY,0
        call SCRTCH
        jmp DERIOE

FILES:
        call idle
        push bx
        call openVolume
        call listFat
        pop bx
        ret

; SI points to a root entry in the shared sector.
showName:
        mov cx,8
listChar:
        lodsb
        cmp al,32
        je listEnd
        push cx
        push si
        call OUTDO
        pop si
        pop cx
        loop listChar
listEnd:
        call CRDO
        ret

mustGet:
        call take
        jnc haveByte
        jmp diskError
haveByte:
        ret

; Scan before SCRTCH, then repeat with a hard copy bound. DOS and ROM
; have different text bases. Validate relative links as we walk the tokens.
readNative:
        call rewind
        call mustGet
        cmp al,0ffh
        je binary
        jmp diskError
binary:
        mov di,TXTTAB
        mov ax,di
        add ax,nbytes
        mov limit,ax
readLine:
        mov si,di
        call takeText
        mov dl,al
        call takeText
        mov dh,al
        or dx,dx
        jz readEnd
        mov cx,2
skipArgs:
        call takeText
        loop skipArgs
token:
        call takeText
        or al,al
        jz lineDone
        cmp al,31
        ja token
        xor ah,ah
        mov bx,ax
        mov cl,cs:operands[bx]
        jcxz token
        jmp short skipArgs
lineDone:
        sub dx,di
        cmp si,TXTTAB
        jne compareLink
        mov reloc,dx
compareLink:
        cmp dx,reloc
        jne invalid
        cmp copying,0
        je readLine
        mov [si],di
        jmp short readLine
readEnd:
        call mustGet
        cmp al,1ah
        jne invalid
        cmp remain,0
        je lengthOK
        cmp remain,127
        ja invalid
        test dsize,127
        jnz invalid
lengthOK:
        mov ax,di
        sub ax,TXTTAB
        cmp copying,0
        je gotLength
        cmp ax,nbytes
        jne invalid
gotLength:
        mov nbytes,ax
        ret
takeText:
        call mustGet
        cmp copying,0
        je countOnly
        cmp di,limit
        jae invalid
        mov [di],al
countOnly:
        inc di
        jz invalid
        ret
invalid:
        jmp diskError
; Inline numeric operands (00h..1Fh) can contain both NUL and 1Ah.
operands db 11 dup (0),2,2,2,2,1,12 dup (0),2,4,0,8

; Mirror DOS BINSAV and DSKCLS. The logical file ends at 1Ah. Fill the
; remainder of the last 128-byte FCB record without leaking RAM contents.
saveNative:
        cmp found,0
        je startFile
        call rewind
        call mustGet
        cmp al,0ffh
        jne wrongType
startFile:
        call prepare
        mov al,0ffh
        call emit
        mov si,TXTTAB
saveloop:
        lodsb
        call emit
        cmp si,VARTAB
        jb saveloop
        mov al,1ah
        call emit
padFCB:
        test dsize,127
        jnz padByte
        jmp closeFile
padByte:
        xor al,al
        call emit
        jmp short padFCB
wrongType:
        jmp diskError

; Single sequential A: file using the same FAT, sector and chain state.
seqOpen:
        or bx,bx               ; file zero is reserved for interpreter I/O
        jz unavailable
        cmp al,1
        ja unavailable
        test FILMOD,MD_SQI+MD_SQO
        jz modeErr
        call idle
        push bx
        call openVolume
        mov si,offset FILNM
        mov di,offset wanted
        mov cx,11
seqName:
        lodsb
        cmp al,' '
        je seqChar
        call checkChar
seqChar:
        stosb
        loop seqName
        cmp wanted,' '
        je badFile
        cmp word ptr wanted+8,4142h
        jne startSeq
        cmp byte ptr wanted+10,'S'
        je badFile
startSeq:
        call scan
        cmp FILMOD,MD_SQI
        jne seqCreate
        cmp found,0
        je notHere
        call rewind
        jmp short linkSeq
seqCreate:
        call prepare
linkSeq:
        pop bx
        mov ax,0300h           ; mode mask SQI | SQO, device 0
        xor cx,cx
        mov dx,255
        call INIFDB
        mov failed,0
        mov busy,1
        ret
unavailable:
        jmp DERDNA
badFile:
        jmp DERNMF
notHere:
        jmp DERFNF
modeErr:
        jmp DERBFM
seqClose:
        mov busy,0
        cmp failed,0
        jne endSeq
        cmp byte ptr F_MODE[si],MD_SQO
        jne endSeq
        mov al,1ah
        call emit
        jmp closeFile
endSeq:
        ret
seqEOF:
        call INCHSI
        mov bx,-1
        jc endSeq
        inc bx
        jmp BCHRSI
seqIn:
        call take
        jc endSeq
        cmp al,1ah
        je pastEOF
        clc
        ret
pastEOF:
        stc
        ret
seqOut:
        cmp byte ptr F_MODE[si],MD_SQI
        je endSeq
        cmp failed,0
        jne badStream
        cmp al,13
        jne printable
        mov byte ptr F_POS[si],0
printable:
        cmp al,32
        jb sendByte
        inc byte ptr F_POS[si]
sendByte:
        jmp emit
badStream:
        jmp diskError
seqPos:
        mov ah,F_POS[si]
        ret
seqWidth:
        mov ah,F_WID[si]
        ret

CSEG ends
end
