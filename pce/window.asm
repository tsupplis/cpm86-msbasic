; WINDOW.BIN - one text window on BIOS page 0, loaded at 1C00:0000.
; CALL show%(row%,col%,height%,width%,attr%) saves the rectangle and
; draws a double-line frame. CALL hide% restores all cells and the cursor.
; Only one window can be open. Ignore invalid rectangles or nested calls.
code segment byte public 'CODE'
assume cs:code
entry:
        jmp near ptr showWindow
        jmp near ptr hideWindow
if ($-entry) ne 6
        .err
endif

active  db 0
paint   db 0
origin  dw 0                    ; DH row, DL column (zero based)
corner  dw 0                    ; inclusive bottom right
cursor  dw 0

showWindow:
        push bp
        mov bp,sp
        cmp active,0
        jne skipShow
        mov ah,0fh
        int 10h
        mov al,ah
        xor ah,ah               ; screen width in columns
        mov bx,[bp+12]
        mov dx,[bx]
        dec dx
        cmp dx,ax
        jae skipShow
        mov bx,[bp+8]
        mov cx,[bx]
        cmp cx,3
        jb skipShow
        dec cx
        add cx,dx
        jc skipShow
        cmp cx,ax
        jae skipShow
        mov bx,[bp+14]
        mov ax,[bx]
        dec ax
        cmp ax,25
        jae skipShow
        mov dh,al
        mov bx,[bp+10]
        mov bx,[bx]
        cmp bx,3
        jb skipShow
        dec bx
        add ax,bx
        jc skipShow
        cmp ax,25
        jae skipShow
        mov ch,al
        mov origin,dx
        mov corner,cx
        mov bx,[bp+6]
        mov al,[bx]
        mov paint,al
        xor bh,bh
        mov ah,3
        int 10h
        mov cursor,dx
        call windowCells
        mov active,1
skipShow:
        pop bp
        retf 10

hideWindow:
        cmp active,0
        je skipHide
        push bp
        call windowCells
        mov active,0
        pop bp
skipHide:
        retf

; Read and write character/attribute pairs through INT 10h. No video
; memory segment or adapter-specific stride is needed.
windowCells:
        push si
        mov si,offset cells
        mov dx,origin
nextCell:
        call setPos
        cmp active,0
        jne restoreCell
        mov ah,8
        int 10h
        mov cs:[si],ax
        call frameChar
        mov bl,paint
        jmp short drawCell
restoreCell:
        mov ax,cs:[si]
        mov bl,ah
drawCell:
        mov ah,9
        mov cx,1
        int 10h
        add si,2
        cmp dl,byte ptr corner
        je endRow
        inc dl
        jmp short nextCell
endRow:
        cmp dh,byte ptr corner+1
        je complete
        mov dl,byte ptr origin
        inc dh
        jmp short nextCell
complete:
        pop si
        mov dx,cursor
setPos:
        xor bh,bh
        mov ah,2
        int 10h
        ret

frameChar:
        mov al,186
        cmp dh,byte ptr origin+1
        je top
        cmp dh,byte ptr corner+1
        je bottom
        cmp dl,byte ptr origin
        je haveChar
        cmp dl,byte ptr corner
        je haveChar
        mov al,' '
        ret
top:
        mov ax,0bbc9h           ; top left, top right
        jmp short horizontal
bottom:
        mov ax,0bcc8h           ; bottom left, bottom right
horizontal:
        cmp dl,byte ptr origin
        je haveChar
        mov al,ah
        cmp dl,byte ptr corner
        je haveChar
        mov al,205
haveChar:
        ret

; Private scratch follows the loaded image. At most 80*25 words.
cells label word
code ends
end entry
