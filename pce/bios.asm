; BIOS.BIN for Disk BASIC. BLOAD at 1C00:0000, then CALL the offsets below.
; CALL pushes argument offsets left to right. DS points at BASIC data.
; Each far return removes its arguments. Only the jump table is fixed.
code segment byte public 'CODE'
assume cs:code
entry:
        jmp near ptr readKey    ; 0  CALL kbd%(k%)
        jmp near ptr readLine   ; 3  CALL txt%(s$)
        jmp near ptr cls        ; 6  CALL wipe%
        jmp near ptr locate     ; 9  CALL move%(row%,col%)
if ($-entry) ne 12
        .err
endif

key:
        xor ah,ah
        int 16h
        or al,al                ; skip extended keys
        jz key
        ret

readKey:
        push bp
        mov bp,sp
        call key
        xor ah,ah
        mov bx,[bp+6]
        mov [bx],ax
        pop bp
        retf 2

; Pass a fresh SPACE$(n). The three-byte descriptor holds the capacity
; followed by the data offset. Return the actual length in the first byte.
readLine:
        push bp
        mov bp,sp
        push si
        push di
        mov si,[bp+6]
        mov di,[si+1]
        xor cx,cx
nextKey:
        call key
        cmp al,13
        je finish
        cmp al,8
        je erase
        cmp al,32
        jb nextKey
        cmp cl,[si]
        jae nextKey
        mov [di],al
        inc di
        inc cx
        call echo
        jmp short nextKey
erase:
        jcxz nextKey
        dec di
        dec cx
        call echo
        mov al,' '
        call echo
        mov al,8
        call echo
        jmp short nextKey
finish:
        mov [si],cl
        pop di
        pop si
        pop bp
        retf 2
echo:
        push bp
        mov bx,7
        mov ah,0eh
        int 10h
        pop bp
        ret

cls:
        push bp
        mov ah,0fh
        int 10h
        mov dl,ah
        dec dl
        mov dh,24
        xor cx,cx
        mov bh,7
        mov ax,0600h
        int 10h
        xor dx,dx
        xor bh,bh
        mov ah,2
        int 10h
        pop bp
        retf

; LOCATE uses one-based row, column. Ignore coordinates off the page.
locate:
        push bp
        mov bp,sp
        mov ah,0fh
        int 10h
        mov bx,[bp+8]
        mov dx,[bx]
        dec dx
        cmp dx,25
        jae done
        mov dh,dl
        mov bx,[bp+6]
        mov cx,[bx]
        dec cx
        or ch,ch
        jnz done
        cmp cl,ah
        jae done
        mov dl,cl
        xor bh,bh
        mov ah,2
        int 10h
done:
        pop bp
        retf 4
code ends
end entry
