; Shared boot sector body. DS=CS, ES:DI=sector+62, AX=0 at INIT.
; The packer also extracts BOOTBEG..BOOTEND for host-created floppies.
CSEG segment byte public 'CODESG'
assume cs:CSEG
public copyBoot,BOOTBEG,BOOTEND,b320,b720
copyBoot:
        mov si,offset BOOTBEG
        mov cx,BOOTEND-BOOTBEG
        rep movsb
        ret

; The BIOS starts at 0000:7C00 or 07C0:0000. Use only relative branches
; and addresses relative to the physical sector. Metadata occupies low RAM
; above the BIOS area. BASIC data uses 1000h..10FFFh after the far jump.
; Position-independent bootstrap for A:. Code runs at physical 7C3Eh.
BOOTBEG:
        cli
        xor ax,ax
        mov ss,ax
        mov sp,7c00h
        mov ds,ax
        mov es,ax
        sti
        cld
        int 12h
        cmp ax,128
        jae enough
        int 18h
enough:
        ; Use the same BPB bytes as INIT and openVolume. The tables
        ; travel with the loader and the BIOS has mapped the sector at 7C00h.
        mov si,7c3eh+(b320-BOOTBEG)
        cmp word ptr ds:[7c13h],1440
        jne checkBPB
        mov si,7c3eh+(b720-BOOTBEG)
checkBPB:
        mov di,7c0bh
        mov cx,17
        repe cmpsb
        jne fallback
        mov bp,ds:[7c16h]
        shl bp,1
        add bp,8                ; first data sector, 1 + 2*fatsz + 7
        mov ax,1
        mov bx,1200h
readMeta:
        call bootRead
        add bh,2
        inc ax
        cmp ax,bp
        jb readMeta
        mov si,1200h
        mov al,ds:[7c15h]
        cmp [si],al
        jne fallback
        cmp word ptr [si+1],0ffffh
        jne fallback
        mov ch,ds:[7c16h]
        xor cl,cl
        mov di,si
        add di,cx
        add di,cx
        repe cmpsw
        jne fallback
        ; DI at root directory, BX points to end
findSys:
        cmp byte ptr [di],0
        je fallback
        test byte ptr [di+11],18h
        jnz skipSys
        mov si,7c3eh+(sysName-BOOTBEG)
        mov cx,11
        push di
        repe cmpsb
        pop di
        je foundSys
skipSys:
        add di,32
        cmp di,bx
        jb findSys
fallback:
        int 18h
        jmp short fallback
foundSys:
        mov ax,[di+28]
        or ax,ax
        jz fallback
        test ax,03ffh
        jnz fallback
        cmp ax,0f000h            ; below the 128 KiB DMA boundary
        ja fallback
        mov ds:[7c1ch],ax
        cmp word ptr [di+30],0
        jne fallback
        mov si,[di+26]
        mov ax,1100h
        mov es,ax
        xor bx,bx
loadCluster:
        mov ax,si
        sub ax,2
        cmp ax,713
        jae fallback
        shl ax,1
        add ax,bp
        cmp ax,ds:[7c13h]
        jae fallback
        call bootRead
        add bh,2
        inc ax
        call bootRead
        add bh,2
        mov di,si
        shr di,1
        mov cl,0
        jnc evenSys
        mov cl,4
evenSys:
        add di,si
        mov si,[di+1200h]
        shr si,cl
        and si,0fffh
        cmp bx,ds:[7c1ch]
        jb loadCluster
        cmp si,0ff8h
        jb fallback
        cmp byte ptr es:[0],0e9h
        jne rejected
        cmp word ptr es:[3],424dh
        jne rejected
        cmp word ptr es:[5],3638h
        jne rejected
        xor di,di
        xor ax,ax
        mov cx,bx
sumImage:
        add al,es:[di]
        inc di
        loop sumImage
        or al,al
        jz startSys
rejected:
        jmp fallback
startSys:
        db 0eah
        dw 0,1100h
sysName db 'MBASIC  SYS'
bootRead:
        push di
        mov di,3
tryRead:
        push ax
        div byte ptr ds:[7c18h]
        mov cl,ah
        inc cl
        xor dx,dx
        shr al,1
        rcl dh,1
        mov ch,al
        mov ax,0201h
        int 13h
        pop ax
        jnc bootDone
        push ax
        xor ax,ax
        xor dx,dx
        int 13h
        pop ax
        dec di
        jnz tryRead
        jmp fallback
bootDone:
        pop di
        ret

; BPB bytes 11..27, shared with FATVOL.
b320    dw 512
        db 2
        dw 1
        db 2
        dw 112,640
        db 0ffh
        dw 1,8,2
b720    dw 512
        db 2
        dw 1
        db 2
        dw 112,1440
        db 0f9h
        dw 3,9,2
BOOTEND:
CSEG ends
end
