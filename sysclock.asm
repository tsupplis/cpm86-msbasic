; Standalone session clock. Reuse GWSTS's Gregorian date and BCD routines.
; Read IBM BIOS ticks without setting the hardware clock. Software time
; starts at the BIOS time of day on 1 January 1980 and lasts until reboot.
DSEG segment public 'DATASG'
extrn DATIME:word
prevLo dw ?
prevHi dw ?
secsLo dw ?
secsHi dw ?
DSEG ends
CSEG segment byte public 'CODESG'
assume cs:CSEG,ds:DSEG
public GDTIME,SDTIME
GDTIME:
        push ax
        push bx
        push cx
        push dx
        xor ah,ah
        int 1ah
        ; CX:DX ticks * 86400 / 1800B0h = ticks * 1080 / 19663.
        mov ax,dx
        mov bx,1080
        mul bx
        push ax
        push dx
        mov ax,cx
        mul bx
        pop dx
        add ax,dx
        xor dx,dx
        mov bx,19663
        div bx
        mov cx,ax
        pop ax
        div bx
        mov dx,cx
        mov bx,ax
        sub ax,prevLo
        sbb dx,prevHi
        mov prevLo,bx
        mov prevHi,cx
        jnc elapsed
        add ax,5180h
        adc dx,1
elapsed:
        cmp DATIME,0
        jne running
        mov DATIME,731
running:
        add ax,secsLo
        adc dx,secsHi
        cmp dx,1
        jb today
        ja tomorrow
        cmp ax,5180h
        jb today
tomorrow:
        sub ax,5180h
        sbb dx,1
        inc DATIME
today:
        mov secsLo,ax
        mov secsHi,dx
        mov bx,60
        div bx
        push dx
        xor dx,dx
        div bx
        call toBCD
        mov byte ptr DATIME+2,al
        mov al,dl
        call toBCD
        mov byte ptr DATIME+3,al
        pop ax
        call toBCD
        mov byte ptr DATIME+4,al
done:
        pop dx
        pop cx
        pop bx
        pop ax
        ret
toBCD:
        aam
        mov cl,4
        shl ah,cl
        or al,ah
        ret
fromBCD:
        mov ah,al
        and al,15
        mov cl,4
        shr ah,cl
        aad
        ret
; GWSTS calls GDTIME before each assignment, so the baseline is current.
SDTIME:
        push ax
        push bx
        push cx
        push dx
        mov al,byte ptr DATIME+2
        call fromBCD
        mov bx,60
        mul bx
        push ax
        mov al,byte ptr DATIME+3
        call fromBCD
        pop dx
        add ax,dx
        mul bx
        mov secsLo,ax
        mov secsHi,dx
        mov al,byte ptr DATIME+4
        call fromBCD
        add secsLo,ax
        adc secsHi,0
        jmp done
CSEG ends
end
