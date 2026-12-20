; Direct-mode INIT is shared by the standalone interpreters.
include cfg.inc
DSEG segment public 'DATASG'
extrn AUTFLG:word
DSEG ends
CSEG segment byte public 'CODESG'
assume cs:CSEG,ds:DSEG
extrn idle:near,initVolume:near,OUTDO:near
; Standalone, literal keyboard command. On a non-match BX still points one
; byte before BUF and the normal BASIC tokenizer receives the original line.
extrn ISFLIO:near,PINLIN:near
public ROMPROMPT
initText db 'INIT'
askInit db 'Erase all files on A:? Type YES: ',0
ROMPROMPT:
        cmp byte ptr AUTFLG,0
        jne promptReturn
        call ISFLIO
        jnz promptReturn
        lea si,[bx+1]
        call spaces
if SYSBAS
        ; Like INIT, MON is a complete keyboard command, never a token.
        extrn SYSMON:near
        mov ax,[si]
        and ax,0dfdfh
        cmp ax,4f4dh            ; MO
        jne tryInit
        mov al,[si+2]
        and al,0dfh
        cmp al,'N'
        jne promptReturn
        add si,3
        call spaces
        cmp byte ptr [si],0
        jne promptReturn
        call SYSMON
        stc
        ret
tryInit:
endif
        mov di,offset initText
        mov cx,4
matchInit:
        lodsb
        and al,0dfh
        cmp al,cs:[di]
        jne promptReturn
        inc di
        loop matchInit
        mov dl,1
        cmp byte ptr [si],0
        je askErase
        cmp byte ptr [si],' '
        jne promptReturn
        call spaces
        cmp byte ptr [si],0
        je askErase
        mov ax,[si]
        cmp ax,3233h            ; "32"
        je lastDigit
        cmp ax,3237h            ; "72"
        jne promptReturn
        inc dl
lastDigit:
        cmp byte ptr [si+2],'0'
        jne promptReturn
        add si,3
        call spaces
        cmp byte ptr [si],0
        jne promptReturn
        jmp short askErase
promptReturn:
        clc
        ret
askErase:
        call idle
        push dx
        mov si,offset askInit
askChar:
        mov al,cs:[si]
        inc si
        or al,al
        jz getAnswer
        push si
        call OUTDO
        pop si
        jmp short askChar
getAnswer:
        call PINLIN
        pop dx
        jc returnReady
        lea si,[bx+1]
        call spaces
        lodsw
        and ax,0dfdfh
        cmp ax,4559h
        jne returnReady
        lodsb
        and al,0dfh
        cmp al,'S'
        jne returnReady
        call spaces
        cmp byte ptr [si],0
        jne returnReady
        mov al,dl
        call initVolume
returnReady:
        stc
        ret
spaces:
        cmp byte ptr [si],' '
        jne promptReturn
        inc si
        jmp short spaces
CSEG ends
end
