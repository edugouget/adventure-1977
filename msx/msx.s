;; msx.s -- acesso ao MSX-DOS, à BIOS e ao chip de vídeo (VDP)
;; Convenção de chamada: __sdcccall(0) -- argumentos de 16 bits na pilha,
;; retorno em L (8 bits) ou HL (16 bits).

        .module msx
        .area   _CODE

EXPTBL  = 0xFCC1                ; slot da ROM principal (BIOS)
RDSLT   = 0x000C
CALSLT  = 0x001C

;; unsigned int bdos(unsigned int fn, unsigned int de)
;; Chama a função C=fn do MSX-DOS com DE=de; devolve A.
_bdos::
        push    ix
        push    iy
        ld      ix,#0
        add     ix,sp
        ld      c,6(ix)
        ld      e,8(ix)
        ld      d,9(ix)
        call    5
        ld      l,a
        ld      h,#0
        pop     iy
        pop     ix
        ret

;; unsigned int rom_peek(unsigned int addr)
;; Lê um byte da ROM principal (ex.: 002Dh = versão do MSX).
_rom_peek::
        push    ix
        push    iy
        ld      ix,#0
        add     ix,sp
        ld      l,6(ix)
        ld      h,7(ix)
        ld      a,(EXPTBL)
        call    RDSLT
        ei
        ld      l,a
        ld      h,#0
        pop     iy
        pop     ix
        ret

;; void bios(unsigned int addr)
;; Chama uma rotina da BIOS (sem argumentos em registradores).
_bios::
        push    ix
        push    iy
        ld      ix,#0
        add     ix,sp
        ld      l,6(ix)
        ld      h,7(ix)
        push    hl
        pop     ix              ; IX = endereço da rotina
        ld      iy,(EXPTBL-1)       ; IYH = slot da BIOS
        call    CALSLT
        ei
        pop     iy
        pop     ix
        ret

;; void vram_write(unsigned int vaddr, const unsigned char *src,
;;                 unsigned int len)
;; Copia bytes da RAM para a VRAM (endereços abaixo de 16 KB), direto
;; pelas portas 98h/99h do VDP.
_vram_write::
        push    ix
        ld      ix,#0
        add     ix,sp
        ld      e,4(ix)
        ld      d,5(ix)
        ld      l,6(ix)
        ld      h,7(ix)
        ld      c,8(ix)
        ld      b,9(ix)
        di
        ld      a,e
        out     (0x99),a
        ld      a,d
        and     #0x3F
        or      #0x40           ; bit 6 = escrita
        out     (0x99),a
        ei
1$:
        ld      a,b
        or      c
        jr      z,2$
        ld      a,(hl)
        out     (0x98),a
        inc     hl
        dec     bc
        jr      1$
2$:
        pop     ix
        ret
