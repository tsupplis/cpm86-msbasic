; 8087 mantissa kernels for the double precision multiply and divide.
; $FMULD and $DDIV enter here when HaveNpx is set, after their own exponent
; and sign work, and get back a normalized 64-bit mantissa for their own
; rounding code. Results are therefore identical with and without an 8087.
;
; Truncating at 64 bits keeps 8 bits below the 56-bit mantissa. The inexact
; flag stands for all lower bits and is merged into the lowest kept bit.
; Both operands are 56-bit integers, so the 8087 never sees a special value.
; The caller's control word is preserved and two free stack registers are used.

	.8087
	.RADIX	10

DSEG	SEGMENT PUBLIC 'DATASG'
	extrn HaveNpx:byte,NpxWork:word
DSEG	ENDS

NpxChop dw 0FBFh                ; exceptions masked, 64-bit precision, truncate
NpxInexact=20h                  ; status word precision flag

; Bracket one operation: select NpxChop, then capture the status word in
; NpxWork+2 and give the caller's control word back.
NpxEnter MACRO
        fstcw NpxWork
        fldcw NpxChop
        fclex
        ENDM
NpxLeave MACRO
        fstsw NpxWork+2
        fclex                   ; the caller may have unmasked exceptions
        fldcw NpxWork
        fwait
        ENDM

; Entry: mantissas with the leading 1 in $ARGLO (8 bytes, top byte 0) and
; $DBUFF+1 (7 bytes). The exponent and sign of the product are on the stack.
Mul87:  mov byte ptr $DBUFF+8,0
        NpxEnter
        fild qword ptr $ARGLO
        fild qword ptr $DBUFF+1
        fmulp st(1),st
        fstp tbyte ptr $DFACL-1 ; guard byte, mantissa, then exponent over $FAC
        NpxLeave
        test byte ptr NpxWork+2,NpxInexact
        jz Mul87Exact
        or byte ptr $DFACL-1,1
Mul87Exact:
        mov al,byte ptr $FAC    ; exponent is even for a 112-bit product
        pop word ptr $FAC
        test al,1
        jnz Mul87Round
        jmp M6                  ; the larger product takes the higher exponent
Mul87Round:
        jmp M5B

; Entry: SI and DI point to the MBF dividend and divisor, both nonzero. The
; sign and tentative exponent of the quotient are on the stack.
Div87:  mov bx,si
        call Div87Push
        mov bx,di
        call Div87Push
        mov bp,sp               ; [bp] divisor, [bp+8] dividend
        NpxEnter
        fild qword ptr [bp+8]
        fild qword ptr [bp]
        fdivp st(1),st
        fstp tbyte ptr [bp+6]
        NpxLeave
        add sp,6
        pop dx                  ; quotient in DI:BX:CX:DX
        pop cx
        pop bx
        pop di
        pop si                  ; 3FFFh when dividend mantissa >= divisor mantissa
        test byte ptr NpxWork+2,NpxInexact
        jz Div87Exact
        or dl,1
Div87Exact:
        pop ax
        cmp si,3FFFh
        jne Div87Low
        jmp DINCEX
Div87Low:
        jmp DUNDCHK

; Push the mantissa of the MBF double at BX as a 56-bit integer.
Div87Push:
        pop dx
        mov ax,6[bx]
        or al,80h               ; leading 1 replaces the sign
        xor ah,ah
        push ax
        push word ptr 4[bx]
        push word ptr 2[bx]
        push word ptr [bx]
        jmp dx

	.RADIX	8
