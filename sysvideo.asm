; Disk BASIC text screen, IBM BIOS page zero. TTYPOS is one-based.
include cfg.inc
include msdosu.inc
DSEG segment public 'DATASG'
extrn TTYPOS:word,LINLEN:word
attribute db 7
args db 5 dup (?)
DSEG ends
CSEG segment byte public 'CODESG'
assume cs:CSEG,ds:DSEG
public CONOUT,CLS,COLOR,LOCATE
extrn GETBYT:near,CHRGTR:near,SNERR:near,FCERR:near

; Set the cell's attribute before advancing the cursor. When the BASIC
; margin falls on the last screen column, SCNPUT or CRDO supplies the
; newline. Advancing with BIOS teletype there would wrap a second time.
CONOUT:
        push ax
        push bx
        push bp
        mov bl,attribute
        xor bh,bh
        cmp al,32
        jb teletype
        push ax
        push cx
        mov cx,1
        mov ah,9
        int 10h
        mov ah,byte ptr LINLEN
        or si,si                ; SCRN: files have their own WIDTH
        jz checkMargin
        mov ah,byte ptr F_WID[si]
checkMargin:
        cmp ah,255
        je advance
        cmp ah,byte ptr TTYPOS
        jne advance
        push dx
        mov ah,3
        int 10h
        mov ah,0fh
        int 10h
        inc dl
        cmp dl,ah
        pop dx
        je cellDone
advance:
        pop cx
        pop ax
teletype:
        mov ah,0eh
        int 10h
        jmp short outputDone
cellDone:
        pop cx
        pop ax
outputDone:
        pop bp
        pop bx
        pop ax
        ret

; Parse up to CX optional byte expressions. FFh denotes an omitted field.
; CHRGTR has already scanned the first token, including inline constants.
parseArgs:
        mov di,offset args
        jz fillArgs
nextArg:
        cmp al,','
        je omitArg
        push di
        push cx
        call GETBYT
        pop cx
        pop di
        cmp al,0ffh
        je badValue
        mov [di],al
        inc di
        dec cx
        mov al,[bx]
        or al,al
        jz fillArgs
        cmp al,':'
        je fillArgs
        cmp al,','
        jne badSyntax
        jmp short comma
omitArg:
        mov byte ptr [di],0ffh
        inc di
        dec cx
comma:
        jcxz badSyntax
        call CHRGTR
        jnz nextArg
fillArgs:
        mov al,0ffh
        cld
        rep stosb
        ret
badSyntax:
        jmp SNERR
badValue:
        jmp FCERR

; CLS clears the entire visible text page in the current colors.
CLS:
        jnz badSyntax
        push bx
        push bp
        mov ah,0fh
        int 10h
        mov dl,ah
        dec dl
        mov dh,24
        xor cx,cx
        mov bh,attribute
        mov ax,0600h
        int 10h
        xor dx,dx
        jmp position

; COLOR [foreground][,[background][,border]]. Foreground bit 4 blinks.
COLOR:
        mov cx,3
        call parseArgs
        push bx
        mov bl,attribute
        mov al,args
        cmp al,0ffh
        je background
        cmp al,31
        ja badValue
        and bl,70h
        test al,10h
        jz steady
        xor al,90h
steady:
        or bl,al
background:
        mov al,args+1
        cmp al,0ffh
        je border
        cmp al,7
        ja badValue
        mov cl,4
        shl al,cl
        and bl,8fh
        or bl,al
border:
        mov al,args+2
        cmp al,0ffh
        jne setBorder
        cmp word ptr args,0ffffh
        jne applyColor
        mov bl,7
        xor al,al
setBorder:
        cmp al,15
        ja badColor
        push bx
        xor bh,bh
        mov bl,al
        mov ah,0bh
        int 10h
        pop bx
applyColor:
        mov attribute,bl
        pop bx
        ret
badColor:
        jmp FCERR

; LOCATE [row][,[column][,[visible][,[start][,stop]]]].
LOCATE:
        mov cx,5
        call parseArgs
        push bx
        push bp
        mov ah,0fh
        int 10h
        mov bl,ah              ; columns in the current video mode
        xor bh,bh
        mov ah,3
        int 10h
        mov al,args
        cmp al,0ffh
        je column
        dec al
        cmp al,25
        jae badColor
        mov dh,al
column:
        mov al,args+1
        cmp al,0ffh
        je cursor
        dec al
        cmp al,bl
        jae badColor
        mov dl,al
cursor:
        mov al,args+2
        cmp al,0ffh
        je startLine
        cmp al,1
        ja badColor
        and ch,1fh
        or al,al
        jnz startLine
        or ch,20h
startLine:
        mov al,args+3
        cmp al,0ffh
        je endLine
        cmp al,31
        ja badCursor
        and ch,0e0h
        or ch,al
endLine:
        mov al,args+4
        cmp al,0ffh
        je setCursor
        cmp al,31
        ja badCursor
        mov cl,al
setCursor:
        push dx
        mov ah,1
        int 10h
        pop dx
position:
        mov byte ptr TTYPOS,dl
        inc byte ptr TTYPOS
        xor bh,bh
        mov ah,2
        int 10h
        pop bp
        pop bx
        ret
badCursor:
        jmp FCERR
CSEG ends
end
