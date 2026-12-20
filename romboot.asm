; ROM enters at F600:0000 via INT 18h. Disk BASIC enters at 1100:0000
; from the FAT12 loader. Both reserve the low 4 KiB for the BIOS.
CSEG SEGMENT BYTE PUBLIC 'CODESG'
assume cs:CSEG, ds:DSEG
extrn START:near
public BIBOOT,ROMSEED,CMDERR
BIBOOT:
        cli
        mov ax,100h
        mov ss,ax
        mov sp,0ff0h
        sti
        int 12h
        cmp ax,16
        jb noMemory
        cmp ax,68                ; 4 KiB reserved + one 64 KiB data segment
        jbe gotSize
        mov ax,68
gotSize:
        sub ax,4
        mov cl,10
        shl ax,cl                ; bytes available from DS=0100h
        sub ax,16                ; keep the last paragraph out of BASIC
        mov bp,ax
        mov ax,100h
        mov es,ax
        xor ax,ax
        xor di,di
        mov cx,offset LSTVAR
        cld
        rep stosb
        push cs
        pop ds
        mov si,offset ROMSEED
seedNext:
        lodsw                    ; length, offset, bytes; zero length ends table
        mov cx,ax
        jcxz seeded
        lodsw
        mov di,ax
        rep movsb
        jmp short seedNext
seeded:
        push es
        pop ds
        mov MAXMEM,bp
        jmp START
; Early initialization failed before BASIC could handle errors.
; There is no operating system to return to.
CMDERR:
noMemory:
        int 19h
        jmp short noMemory
ROMSEED label byte
CSEG ends
DSEG segment public 'DATASG'
extrn MAXMEM:word
public LSTVAR
LSTVAR label word
DSEG ends
end BIBOOT
