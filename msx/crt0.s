;; crt0.s -- inicialização de um programa .COM do MSX-DOS (SDCC, Z80)
;; O MSX-DOS carrega o arquivo em 0100h. A pilha fica no topo da TPA
;; (o endereço em 0006h é o início do BDOS).

        .module crt0
        .globl  _main

        .area   _HEADER (ABS)
        .org    0x0100
        ld      sp,(0x0006)
        call    gsinit
        call    _main
        ld      c,#0            ; BDOS 00h: volta ao MSX-DOS
        jp      5

        ;; ordem das áreas na memória
        .area   _HOME
        .area   _CODE
        .area   _INITIALIZER
        .area   _GSINIT
        .area   _GSFINAL
        .area   _DATA
        .area   _INITIALIZED
        .area   _BSEG
        .area   _BSS
        .area   _HEAP

        .area   _GSINIT
gsinit::
        ;; zera as variáveis globais (_DATA)
        ld      hl,#s__DATA
        ld      bc,#l__DATA
        ld      a,b
        or      c
        jr      z,1$
        ld      (hl),#0
        dec     bc
        ld      a,b
        or      c
        jr      z,1$
        ld      e,l
        ld      d,h
        inc     de
        ldir
1$:
        ;; copia os valores iniciais de variáveis inicializadas
        ld      bc,#l__INITIALIZER
        ld      a,b
        or      c
        jr      z,2$
        ld      de,#s__INITIALIZED
        ld      hl,#s__INITIALIZER
        ldir
2$:
        .area   _GSFINAL
        ret
