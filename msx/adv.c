/*
 * ADVENTURE (Will Crowther, 1977) -- versão para MSX-DOS
 *
 * Port do adventure.py, que por sua vez segue o FORTRAN original rótulo a
 * rótulo. Cada passo do jogo é uma função s_xxx() que devolve o próximo
 * passo; os comentários citam os rótulos do FORTRAN.
 *
 * Particularidades do MSX:
 *   - Detecta MSX1 (40 colunas) ou MSX2/2+/turbo R (80 colunas).
 *   - Grava na VRAM o desenho das maiúsculas acentuadas (À Á Â Ã Ç É Ê Í Ó
 *     Õ Ú), que o conjunto de caracteres do MSX não tem.
 *   - A entrada só aceita A-Z, 0-9 e pontuação simples: teclas acentuadas
 *     são ignoradas, e o vocabulário não tem acentos.
 *   - Quebra as linhas por palavra na largura da tela e pausa com [MAIS]
 *     quando o texto não cabe.
 *   - SALVAR/RESTAURAR gravam a partida em disquete (arquivo .SAV).
 *
 * Compilar: ver build.sh (SDCC 4.2, alvo Z80).
 */
#include <string.h>
#include "data.h"

typedef unsigned char u8;
typedef unsigned int u16;

/* --- rotinas em assembly (msx.s) ------------------------------------- */
unsigned int bdos(unsigned int fn, unsigned int de) __sdcccall(0);
unsigned int rom_peek(unsigned int addr) __sdcccall(0);
void bios(unsigned int addr) __sdcccall(0);
void vram_write(unsigned int vaddr, const unsigned char *src,
                unsigned int len) __sdcccall(0);

#define PEEK(a)     (*(volatile u8 *)(a))
#define POKE(a, v)  (*(volatile u8 *)(a) = (v))

/* variáveis de sistema e rotinas da BIOS */
#define LINL40  0xF3AE
#define LINLEN  0xF3B0
#define CRTCNT  0xF3B1
#define CNSDFG  0xF3DE
#define RG4SAV  0xF3E3
#define FORCLR  0xF3E9
#define BAKCLR  0xF3EA
#define BDRCLR  0xF3EB
#define JIFFY   0xFC9E
#define B_CHGCLR 0x0062
#define B_INITXT 0x006C
#define B_ERAFNK 0x00CC
#define B_DSPFNK 0x00CF

/* objetos */
#define KEYS 1
#define LAMP 2
#define GRATE 3
#define CAGE 4
#define ROD 5
#define STEPS 6
#define BIRD 7
#define GRATE_BELOW 8
#define STEPS_DOME 9
#define NUGGET 10
#define SNAKE 11
#define FISSURE 12
#define KNIFE 18
#define FOOD 19
#define WATER 20
#define AXE 21
#define NOBJ 101

/* probabilidades: RAN() > p  <=>  rnd() > P */
#define P05 3277u
#define P10 6554u
#define P20 13107u
#define P25 16384u
#define P40 26214u
#define P50 32768u
#define P80 52429u

static const u8 IPLT[21] = {0, 3, 3, 8, 10, 11, 14, 13, 9, 15, 18, 19, 17,
                            27, 28, 29, 30, 0, 0, 3, 3};
static const u8 IFIXT[21] = {0, 0, 0, 1, 0, 0, 1, 0, 1, 1, 0, 1, 1,
                             0, 0, 0, 0, 0, 0, 0, 0};
static const u8 JSPKT[17] = {0, 24, 29, 0, 31, 0, 31, 38, 38, 42, 42, 43,
                             46, 77, 71, 73, 75};
static const u16 DTRAV[16] = {0, 36, 28, 19, 30, 62, 60, 41, 27, 17, 15,
                              19, 28, 36, 300, 300};
static const u8 FORCED[11] = {16, 20, 21, 22, 23, 24, 25, 26, 31, 32, 79};

/* --- estado da partida (é o que vai para o disquete) ------------------ */
typedef struct {
    int iplace[NOBJ];
    u8 ifixed[NOBJ];
    u8 prop[NOBJ];
    u8 cond[NLOC];
    u8 abb[NLOC];
    u8 iobj[NLOC];          /* cadeia IOBJ/ICHAIN do original */
    u8 ichain[NOBJ];
    int idwarf, ifirst, iwest, idetal;
    int dloc[4], odloc[4];
    u8 dseen[4];
    int l, loc, j, lold, k, ltrubl;
    u8 idark;
} State;

static State G;

/* lê o local de um estado salvo (antes dos apelidos abaixo) */
static int state_loc(const State *s) { return s->loc; }

#define iplace G.iplace
#define ifixed G.ifixed
#define prop   G.prop
#define cond   G.cond
#define abb    G.abb
#define iobj   G.iobj
#define ichain G.ichain
#define idwarf G.idwarf
#define ifirst G.ifirst
#define iwest  G.iwest
#define idetal G.idetal
#define dloc   G.dloc
#define odloc  G.odloc
#define dseen  G.dseen
#define l      G.l
#define loc    G.loc
#define j      G.j
#define lold   G.lold
#define k      G.k
#define ltrubl G.ltrubl
#define idark  G.idark

/* transitórios (não são salvos, como no original) */
static int jverb, jobj, twowds, jspk;
static u8 a[12], wd2[12];               /* palavras na forma de comparação */
static const u8 *a_disp, *wd2_disp;     /* como foram digitadas */

/* =====================================================================
 *  Tela
 * ===================================================================== */
static u8 W, H, col, nlines, msxver;
static u8 o_linl40, o_for, o_bak, o_bdr, o_fnk;
static u8 buf[200];

static void raw_putc(u8 c) { bdos(2, c); }

static void raw_puts(const u8 *s)
{
    while (*s)
        raw_putc(*s++);
}

static u16 rs = 0xACE1;                 /* xorshift de 16 bits */
static u16 rnd(void)
{
    rs ^= rs << 7;
    rs ^= rs >> 9;
    rs ^= rs << 8;
    return rs;
}

static u8 get_key(void)
{
    while (!(bdos(0x0B, 0) & 0xFF))     /* enquanto espera, embaralha */
        rnd();
    return (u8)bdos(0x07, 0);
}

static void newline(void);

static void more(void)
{
    u8 n;
    raw_puts(TXT + MSX_MORE);
    get_key();
    raw_putc(13);
    for (n = 0; TXT[MSX_MORE + n]; n++)
        raw_putc(' ');
    raw_putc(13);
    nlines = 0;
}

static void newline(void)
{
    raw_putc(13);
    raw_putc(10);
    col = 0;
    if (++nlines >= H - 1)
        more();
}

/* escreve quebrando as linhas por palavra (nunca na última coluna, para o
 * cursor não pular de linha sozinho) */
static void pr(const u8 *s)
{
    const u8 *e;
    u8 n;
    while (*s) {
        if (*s == '\n') {
            newline();
            s++;
        } else if (*s == ' ') {
            if (col > 0 && col < W - 1) {
                raw_putc(' ');
                col++;
            }
            s++;
        } else {
            for (e = s, n = 0; *e && *e != ' ' && *e != '\n'; e++)
                n++;
            if (col > 0 && col + n > W - 1)
                newline();
            while (s < e) {
                if (col >= W - 1)
                    newline();
                raw_putc(*s++);
                col++;
            }
        }
    }
}

static void show(u16 off)               /* texto + linha em branco */
{
    if (off == TXT_NONE)
        return;
    pr(TXT + off);
    newline();
    newline();
}

static void speak(u8 n) { show(RTEXT[n]); }

static void fmt(u16 off, const u8 *a1, const u8 *a2)
{
    const u8 *f = TXT + off, *arg;
    u8 *o = buf, ai = 0;
    while (*f && o < buf + sizeof(buf) - 20) {
        if (f[0] == '{' && f[1] == '}') {
            arg = ai++ ? a2 : a1;
            while (arg && *arg && o < buf + sizeof(buf) - 1)
                *o++ = *arg++;
            f += 2;
        } else
            *o++ = *f++;
    }
    *o = 0;
}

static void say_fmt(u16 off, const u8 *a1, const u8 *a2)
{
    fmt(off, a1, a2);
    pr(buf);
    newline();
    newline();
}

static u8 numbuf[6];
static const u8 *num(int v)
{
    u8 *p = numbuf + 5;
    *p = 0;
    do {
        *--p = '0' + v % 10;
        v /= 10;
    } while (v && p > numbuf);
    return p;
}

static void screen_init(void)
{
    u16 base;
    o_linl40 = PEEK(LINL40);
    o_for = PEEK(FORCLR);
    o_bak = PEEK(BAKCLR);
    o_bdr = PEEK(BDRCLR);
    o_fnk = PEEK(CNSDFG);

    msxver = (u8)rom_peek(0x002D);      /* 0=MSX1 1=MSX2 2=MSX2+ 3=turbo R */
    POKE(LINL40, msxver ? 80 : 40);     /* MSX2 em diante: 80 colunas */
    POKE(FORCLR, 15);                   /* branco sobre azul */
    POKE(BAKCLR, 4);
    POKE(BDRCLR, 4);
    bios(B_INITXT);
    bios(B_CHGCLR);
    bios(B_ERAFNK);                     /* esconde as teclas de função */
    W = PEEK(LINLEN);
    H = PEEK(CRTCNT);
    if (W < 32)
        W = 40;
    if (H < 12)
        H = 24;

    /* desenho das letras acentuadas nos códigos 80h.. da tabela de
     * padrões (0800h no modo de 40 colunas, 1000h no de 80) */
    base = (u16)(PEEK(RG4SAV) & 0x3F) << 11;
    vram_write(base + 0x80 * 8, GLYPH_DATA, NGLYPHS * 8);

    raw_putc(12);                       /* limpa a tela */
    col = nlines = 0;
}

static void quit(void)                  /* volta ao MSX-DOS como estava */
{
    POKE(LINL40, o_linl40);
    POKE(FORCLR, o_for);
    POKE(BAKCLR, o_bak);
    POKE(BDRCLR, o_bdr);
    bios(B_INITXT);                     /* também recarrega a fonte da ROM */
    bios(B_CHGCLR);
    if (o_fnk)
        bios(B_DSPFNK);
    bdos(0, 0);
}

/* =====================================================================
 *  Entrada
 * ===================================================================== */
#define MAXTOK 10
static u8 line[64];
static u8 tok[MAXTOK][16];
static u8 ntok;

static void read_line(const u8 *prompt)
{
    u8 n = 0, c, max = W - 4;
    if (max > sizeof(line) - 1)
        max = sizeof(line) - 1;
    raw_puts(prompt);
    raw_puts((const u8 *)"\x1By5");     /* cursor visível */
    for (;;) {
        c = get_key();
        if (c == 13)
            break;
        if (c == 8 || c == 127) {
            if (n) {
                n--;
                raw_puts((const u8 *)"\x08 \x08");
            }
            continue;
        }
        if (c >= 'a' && c <= 'z')
            c -= 32;
        /* só letras sem acento, dígitos e pontuação simples */
        if (!((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
              c == ' ' || c == '?' || c == '-' || c == '.' || c == ':'))
            continue;
        if (n < max) {
            line[n++] = c;
            raw_putc(c);
        }
    }
    line[n] = 0;
    raw_puts((const u8 *)"\x1Bx5");     /* esconde o cursor */
    raw_putc(13);
    raw_putc(10);
    col = 0;
    nlines = 0;
}

static void keycopy(u8 *dst, const u8 *src)
{
    u8 n = 0;
    while (*src && n < WORDLEN)
        dst[n++] = *src++;
    dst[n] = 0;
}

static u8 in_list(const u8 *list, const u8 *key)
{
    while (*list) {
        if (!strcmp((const char *)list, (const char *)key))
            return 1;
        list += strlen((const char *)list) + 1;
    }
    return 0;
}

static u8 is_stop(const u8 *word)
{
    u8 key[12];
    keycopy(key, word);
    return in_list(W_STOP, key);
}

static void split(void)
{
    u8 i = 0, n;
    ntok = 0;
    while (line[i] && ntok < MAXTOK) {
        while (line[i] == ' ' || line[i] == '-')
            i++;
        if (!line[i])
            break;
        n = 0;
        while (line[i] && line[i] != ' ' && line[i] != '-') {
            if (n < 15)
                tok[ntok][n++] = line[i];
            i++;
        }
        tok[ntok][n] = 0;
        ntok++;
    }
}

static void drop_tok(u8 i, u8 count)
{
    u8 t;
    for (t = i; t + count < ntok; t++)
        strcpy((char *)tok[t], (const char *)tok[t + count]);
    ntok -= count;
}

/* SUBROUTINE GETIN: aplica as expressões (RIO ABAIXO -> JUSANTE), tira
 * artigos e preposições e devolve as duas primeiras palavras */
static void getin(const u8 *prompt)
{
    const u8 *p, *src[6], *dst;
    u8 n, i, t, kept;

    read_line(prompt);
    split();

    for (p = PHRASES; *p;) {
        n = 0;
        while (*p) {
            if (n < 6)
                src[n++] = p;
            p += strlen((const char *)p) + 1;
        }
        p++;
        dst = p;
        p += strlen((const char *)p) + 1;
        for (i = 0; i + n <= ntok; i++) {
            for (t = 0; t < n; t++)
                if (strcmp((const char *)tok[i + t], (const char *)src[t]))
                    break;
            if (t == n) {
                strcpy((char *)tok[i], (const char *)dst);
                drop_tok(i + 1, n - 1);
            }
        }
    }

    /* "O" sozinho é OESTE, não artigo: se tudo for ignorado, fica o 1º */
    for (i = 0, kept = 0; i < ntok; i++)
        if (!is_stop(tok[i]))
            kept++;
    if (kept)
        for (i = 0; i < ntok;)
            if (is_stop(tok[i]))
                drop_tok(i, 1);
            else
                i++;
    else if (ntok > 1)
        ntok = 1;

    twowds = ntok > 1;
    a[0] = wd2[0] = 0;
    a_disp = wd2_disp = (const u8 *)"";
    if (ntok > 0) {
        keycopy(a, tok[0]);
        a_disp = tok[0];
    }
    if (ntok > 1) {
        keycopy(wd2, tok[1]);
        wd2_disp = tok[1];
    }
}

static int vocab(const u8 *key)
{
    const u8 *w = VOCAB_W;
    u16 i = 0;
    while (*w) {
        if (!strcmp((const char *)w, (const char *)key))
            return VOCAB_C[i];
        w += strlen((const char *)w) + 1;
        i++;
    }
    return -1;
}

static u8 yes(u8 x, u8 y, u8 z)          /* SUBROUTINE YES */
{
    speak(x);
    getin((const u8 *)"> ");
    if (in_list(W_NO, a)) {
        if (z)
            speak(z);
        return 0;
    }
    if (y)
        speak(y);
    return 1;
}

static void do_pause(u16 msgkey)        /* PAUSE do FORTRAN */
{
    u8 i = 0;
    fmt(MSG_PAUSE, TXT + msgkey, 0);
    pr(buf);
    newline();
    pr(TXT + MSG_PAUSEHELP);
    newline();
    read_line((const u8 *)"*");
    while (line[i] == ' ')
        i++;
    if (line[i] == PAUSE_EXIT)
        quit();
    newline();
}

/* =====================================================================
 *  Objetos
 * ===================================================================== */
static void put_obj(int where, u8 obj)
{
    ichain[obj] = iobj[where];
    iobj[where] = obj;
}

static void remove_obj(int where, u8 obj)
{
    u8 *p;
    if (where < 0 || where >= NLOC)
        return;
    for (p = &iobj[where]; *p; p = &ichain[*p])
        if (*p == obj) {
            *p = ichain[obj];
            return;
        }
}

static u8 here_or_carried(int obj)
{
    return iplace[obj] == loc || iplace[obj] == -1;
}

static void init_state(void)            /* 1100 */
{
    u8 i, t;
    memset(&G, 0, sizeof(G));
    for (i = 1; i < 21; i++) {
        iplace[i] = IPLT[i];
        ifixed[i] = IFIXT[i];
    }
    for (i = 1; i < 11; i++)
        cond[i] = 1;
    for (i = 0; i < sizeof(FORCED); i++)
        cond[FORCED[i]] = 2;
    for (i = 1; i < NOBJ; i++)          /* cadeias: na ordem dos objetos */
        if (iplace[i] > 0) {
            if (!iobj[iplace[i]])
                iobj[iplace[i]] = i;
            else {
                for (t = iobj[iplace[i]]; ichain[t]; t = ichain[t])
                    ;
                ichain[t] = i;
            }
        }
    ifirst = 1;
    l = loc = j = lold = 1;
}

/* =====================================================================
 *  Passos do jogo
 * ===================================================================== */
enum {
    S_ARRIVE, S_DESCRIBE, S_TRAVEL, S_PROMPT, S_OBJECTS, S_CMD, S_READ,
    S_PARSE, S_LOOKUP, S_SECOND, S_SPECIAL, S_MOTION, S_OBJECT, S_VERB,
    S_DISPATCH, S_INTRANS, S_UNKNOWN, S_WHAT, S_OK, S_SAY, S_TAKE_ANY,
    S_CARRY, S_DROP, S_LOCK_NOOBJ, S_LOCK, S_LIGHT, S_OFF, S_STRIKE,
    S_ATTACK, S_EAT, S_DRINK, S_RUB, S_POUR, S_RESTART
};

static const u8 DISPATCH[17] = {0, S_CARRY, S_DROP, S_UNKNOWN, S_LOCK, S_OK,
    S_LOCK, S_LIGHT, S_OFF, S_STRIKE, S_SAY, S_SAY, S_ATTACK, S_POUR, S_EAT,
    S_DRINK, S_RUB};
static const u8 INTRANS[17] = {0, S_TAKE_ANY, S_WHAT, S_WHAT, S_LOCK_NOOBJ,
    S_OK, S_LOCK_NOOBJ, S_LIGHT, S_OFF, S_WHAT, S_WHAT, S_SAY, S_ATTACK,
    S_WHAT, S_WHAT, S_WHAT, S_WHAT};

static void dwarves(void)               /* 60-83 */
{
    u8 i;
    int n, idx, attack = 0, dtot = 0, stick = 0;
    if (idwarf == 0) {
        if (loc == 15)
            idwarf = 1;
        return;
    }
    if (idwarf == 1) {
        if (rnd() > P05)
            return;
        idwarf = 2;
        for (i = 1; i < 4; i++) {
            dloc[i] = odloc[i] = 0;
            dseen[i] = 0;
        }
        speak(3);                       /* o anão atira o machado e foge */
        put_obj(loc, AXE);
        iplace[AXE] = loc;
        return;
    }
    if (idwarf < 30000)
        idwarf++;
    for (i = 1; i < 4; i++) {
        n = 2 * i + idwarf;
        if (n < 8)
            continue;
        if (n > 23 && !dseen[i])
            continue;
        odloc[i] = dloc[i];
        if (!(dseen[i] && loc > 14)) {
            idx = n - 8;                /* CORREÇÃO: limites de DTRAV */
            dloc[i] = (idx >= 1 && idx <= 15) ? DTRAV[idx] : 0;
            dseen[i] = 0;
            if (dloc[i] != loc && odloc[i] != loc)
                continue;
        }
        dseen[i] = 1;                   /* 65: o anão segue o jogador */
        dloc[i] = loc;
        dtot++;
        if (odloc[i] != dloc[i])
            continue;
        attack++;
        if (rnd() < P10)
            stick++;
    }
    if (dtot == 0)
        return;
    if (dtot == 1)
        speak(4);
    else
        say_fmt(MSG_DWARVES, num(dtot), 0);
    if (attack == 0)
        return;
    if (attack == 1) {
        speak(5);
        speak(52 + stick);
        if (stick == 0)
            return;
    } else {
        say_fmt(MSG_KNIVES, num(attack), 0);
        if (stick == 0) {
            speak(7);
            return;
        }
        if (stick == 1)
            speak(6);
        else
            say_fmt(MSG_GETYOU, num(stick), 0);
    }
    do_pause(MSG_GAMESOVER);            /* 83: o jogo continua */
}

static u8 s_arrive(void)                /* 2 */
{
    u8 i;
    for (i = 1; i < 4; i++)
        if (odloc[i] == l && dseen[i]) {
            l = loc;
            speak(2);                   /* um anão bloqueia o caminho */
            break;
        }
    loc = l;
    dwarves();
    return S_DESCRIBE;
}

static u8 s_describe(void)              /* 71 */
{
    u16 t = STEXT[l];
    if (abb[l] == 0 || t == TXT_NONE)
        t = LTEXT[l];
    show(t);
    if (cond[l] == 2)
        return S_TRAVEL;                /* sala de mensagem */
    if (loc == 33 && rnd() < P25)
        speak(8);                       /* voz diz PLUGH */
    j = l;
    return S_PROMPT;
}

static u8 crawled(int room)             /* 35 / 38 */
{
    l = room;
    speak(56);
    return S_ARRIVE;
}

static u8 go(void)                      /* 21: destinos especiais */
{
    if (l < 300)
        return S_ARRIVE;
    switch (l) {
    case 300: l = rnd() > P50 ? 5 : 6; break;
    case 301: l = prop[GRATE] ? 9 : 23; break;
    case 302: l = prop[GRATE] ? 8 : 9; break;
    case 303: l = iplace[NUGGET] != -1 ? 15 : 20; break;
    case 304: l = iplace[NUGGET] != -1 ? 14 : 22; break;
    case 305:
        do_pause(MSG_GAMEOVER);
        return S_RESTART;
    case 306: l = prop[FISSURE] ? 27 : 31; break;
    case 307: case 308: case 309:
        l = prop[SNAKE] ? 28 + (l - 307) : 32;
        break;
    case 310: l = prop[GRATE] ? 8 : 9; break;
    case 311:
        if (rnd() > P20)
            return crawled(65);
        l = 68;
        break;
    case 312:
        if (rnd() > P20)
            return crawled(65);
        l = rnd() > P50 ? 70 : 39;
        break;
    case 313:
        l = 66;
        if (rnd() > P40)
            return crawled(66);
        l = rnd() > P25 ? 72 : 71;
        break;
    case 314:                           /* CORREÇÃO: rótulo 39 */
        l = 66;
        if (rnd() > P20)
            return crawled(66);
        l = 77;
        break;
    }
    return S_ARRIVE;
}

static u8 s_travel(void)                /* 8 / 9 / 10 / 11 / 19 */
{
    u16 r, end;
    int tmp;
    u8 sp;
    if (TR_COUNT[loc] == 0) {
        if (cond[loc] == 2) {           /* CORREÇÃO: sala 26 sem saída */
            do_pause(MSG_GAMEOVER);
            return S_RESTART;
        }
        speak(13);
        l = loc;
        if (ifirst == 0)
            speak(14);
        return go();
    }
    if (k == 57) {                      /* LOOK -> 32 */
        if (idetal < 3)
            speak(15);
        idetal++;
        l = loc;
        abb[l] = 0;
        return S_ARRIVE;
    }
    if (k == 67) {                      /* CAVE -> 40 */
        speak(loc < 8 ? 57 : 58);
        l = loc;
        return S_ARRIVE;
    }
    if (k == 8) {                       /* BACK -> 12 */
        tmp = lold;
        lold = l;
        l = tmp;
        return go();
    }
    lold = l;
    end = TR_START[loc] + TR_COUNT[loc];
    for (r = TR_START[loc]; r < end; r++)
        if (TR_KW[r] == 1 || TR_KW[r] == (u16)k) {
            l = TR_DEST[r];
            return go();
        }
    sp = 12;                            /* 11: não há caminho */
    if ((k >= 43 && k <= 46) || k == 29 || k == 30)
        sp = 9;
    if (k == 7 || k == 8 || k == 36 || k == 37 || k == 68)
        sp = 10;
    if (k == 11 || k == 19)
        sp = 11;
    if (jverb == 1)
        sp = 59;
    if (k == 48)
        sp = 42;
    if (k == 17)
        sp = 80;
    speak(sp);
    return S_ARRIVE;
}

static u8 s_prompt(void)                /* 2000 */
{
    ltrubl = 0;
    loc = j;
    abb[j] = (abb[j] + 1) % 5;
    idark = 0;
    if (cond[j] % 2 != 1)
        if (!(here_or_carried(LAMP) && prop[LAMP] == 1)) {
            speak(16);                  /* escuridão */
            idark = 1;
        }
    return S_OBJECTS;
}

static u8 s_objects(void)               /* 2003 */
{
    u8 i;
    for (i = iobj[loc]; i; i = ichain[i]) {
        if ((i == STEPS || i == STEPS_DOME) && iplace[NUGGET] == -1)
            continue;
        show(BTEXT[prop[i] ? i + 100 : i]);
    }
    return S_CMD;
}

/* --- SALVAR / RESTAURAR (disquete, FCB do MSX-DOS) -------------------- */
static u8 fcb[37];
static u8 dta[128];
static u8 fname[16];
static State tmp_state;
static const u8 MAGIC[4] = {'A', 'D', 'V', 1};

static void make_fcb(void)
{
    const u8 *name = (const u8 *)"ADVENT";
    u8 i, n, *f;
    split();                            /* palavras como foram digitadas */
    for (i = 1; i < ntok; i++)
        if (!is_stop(tok[i])) {
            name = tok[i];
            break;
        }
    memset(fcb, 0, sizeof(fcb));
    memset(fcb + 1, ' ', 11);
    f = fname;
    if (name[0] >= 'A' && name[0] <= 'H' && name[1] == ':') {
        fcb[0] = name[0] - 'A' + 1;
        *f++ = name[0];
        *f++ = ':';
        name += 2;
    }
    for (n = 0; *name && *name != '.'; name++)
        if (n < 8 && ((*name >= 'A' && *name <= 'Z') ||
                      (*name >= '0' && *name <= '9'))) {
            fcb[1 + n++] = *name;
            *f++ = *name;
        }
    if (n == 0) {
        memcpy(fcb + 1, "ADVENT", 6);
        memcpy(f, "ADVENT", 6);
        f += 6;
    }
    *f++ = '.';
    if (*name == '.' && name[1]) {
        for (name++, n = 0; *name && n < 3; name++, n++) {
            fcb[9 + n] = *name;
            *f++ = *name;
        }
    } else {
        memcpy(fcb + 9, "SAV", 3);
        memcpy(f, "SAV", 3);
        f += 3;
    }
    *f = 0;
}

static u8 s_save(void)
{
    const u8 *src = (const u8 *)&G;
    u16 left = sizeof(G), n;
    u8 ok = 1, hdr = 1;
    make_fcb();
    bdos(0x1A, (u16)dta);
    bdos(0x13, (u16)fcb);               /* apaga a versão anterior */
    memset(fcb + 12, 0, sizeof(fcb) - 12);
    if (bdos(0x16, (u16)fcb) & 0xFF) {  /* cria */
        say_fmt(MSG_CANTSAVE, fname, TXT + MSX_DISKERR);
        return S_CMD;
    }
    fcb[32] = 0;
    while (ok && (left || hdr)) {
        memset(dta, 0, 128);
        n = 0;
        if (hdr) {
            memcpy(dta, MAGIC, 4);
            dta[4] = LANG_ID;
            n = 5;
            hdr = 0;
        }
        while (n < 128 && left) {
            dta[n++] = *src++;
            left--;
        }
        if (bdos(0x15, (u16)fcb) & 0xFF)
            ok = 0;
    }
    if (bdos(0x10, (u16)fcb) & 0xFF)
        ok = 0;
    if (ok)
        say_fmt(MSG_SAVED, fname, 0);
    else
        say_fmt(MSG_CANTSAVE, fname, TXT + MSX_DISKERR);
    return S_CMD;
}

static u8 s_restore(void)
{
    u8 *dst = (u8 *)&tmp_state;
    u16 left = sizeof(State), n;
    u8 first = 1, bad = 0;
    make_fcb();
    bdos(0x1A, (u16)dta);
    if (bdos(0x0F, (u16)fcb) & 0xFF) {
        say_fmt(MSG_CANTREAD, fname, TXT + MSX_NOFILE);
        return S_CMD;
    }
    fcb[32] = 0;
    while (left && !bad) {
        if (bdos(0x14, (u16)fcb) & 0xFF) {
            bad = 1;                    /* arquivo curto demais */
            break;
        }
        n = 0;
        if (first) {
            if (memcmp(dta, MAGIC, 4))
                bad = 1;
            n = 5;
            first = 0;
        }
        while (n < 128 && left) {
            *dst++ = dta[n++];
            left--;
        }
    }
    bdos(0x10, (u16)fcb);
    if (bad || state_loc(&tmp_state) < 1 || state_loc(&tmp_state) >= NLOC) {
        say_fmt(MSG_NOTSAVE, fname, 0);
        return S_CMD;
    }
    memcpy(&G, &tmp_state, sizeof(State));
    say_fmt(MSG_RESTORED, fname, 0);
    show(LTEXT[loc]);                   /* mostra onde o jogador está */
    l = j = loc;
    return S_PROMPT;
}

/* --- leitura de comandos --------------------------------------------- */
static u8 s_read(void)                  /* 2020 */
{
    u8 enter;
    getin((const u8 *)"> ");
    if (in_list(W_SAVE, a))             /* EXTENSÃO */
        return s_save();
    if (in_list(W_RESTORE, a))
        return s_restore();
    k = 70;
    enter = in_list(W_ENTER, a);
    if (enter && in_list(W_STREAM, wd2)) {
        speak(70);                      /* pés molhados */
        return S_CMD;
    }
    if (enter && twowds) {              /* 2012 */
        strcpy((char *)a, (const char *)wd2);
        a_disp = wd2_disp;
        twowds = 0;
    }
    return S_PARSE;
}

static u8 s_parse(void)                 /* 2021 */
{
    if (in_list(W_WEST, a)) {
        iwest++;
        if (iwest == 10)
            speak(17);
    }
    return S_LOOKUP;
}

static u8 s_lookup(void)                /* 2023 */
{
    int code = vocab(a);
    if (code < 0)
        return S_UNKNOWN;
    k = code % 1000;
    switch (code / 1000) {
    case 0: return S_MOTION;
    case 1: return S_OBJECT;
    case 2: return S_VERB;
    }
    return S_SPECIAL;
}

static u8 s_second(void)                /* 2028 */
{
    strcpy((char *)a, (const char *)wd2);
    a_disp = wd2_disp;
    twowds = 0;
    return S_LOOKUP;
}

static u8 s_motion(void)                /* 5014 */
{
    if (idark && rnd() <= P25) {
        speak(23);                      /* caiu num poço */
        do_pause(MSG_GAMEOVER);
        return S_CMD;
    }
    return S_TRAVEL;
}

static u8 s_object(void)                /* 5000 */
{
    jobj = k;
    if (twowds)
        return S_SECOND;
    if (here_or_carried(k)) {
        jobj = k;
        if (jverb)
            return S_DISPATCH;
        say_fmt(MSG_WHATDO, a_disp, 0);
        return S_READ;
    }
    if (k == GRATE) {
        if (loc == 1 || loc == 4 || loc == 7) {
            k = 49;
            return S_MOTION;
        }
        if (loc > 9 && loc < 15) {
            k = 50;
            return S_MOTION;
        }
    }
    say_fmt(MSG_SEENO, a_disp, 0);
    return S_CMD;
}

static u8 s_verb(void)                  /* 2026 */
{
    jverb = k;
    jspk = JSPKT[jverb];
    if (twowds)
        return S_SECOND;
    return jobj == 0 ? S_INTRANS : S_DISPATCH;
}

static u8 s_unknown(void)               /* 3000 */
{
    u8 sp = 60, yea;
    if (rnd() > P80)
        sp = 61;
    if (rnd() > P80)
        sp = 13;
    speak(sp);
    ltrubl++;
    if (ltrubl != 3)
        return S_READ;
    if (loc == 13 && iplace[BIRD] == 13 && iplace[ROD] == -1)
        yea = yes(18, 19, 54);
    else if (loc == 19 && prop[SNAKE] == 0 && iplace[BIRD] != -1)
        yea = yes(20, 21, 54);
    else if (loc == 8 && prop[GRATE] == 0)
        yea = yes(62, 63, 54);
    else {                              /* 2035 */
        if (here_or_carried(ROD) && jobj == ROD)
            speak(22);
        return S_READ;
    }
    return yea ? S_READ : S_CMD;
}

/* --- verbos ---------------------------------------------------------- */
static u8 s_take_any(void)              /* 2037 */
{
    u8 h = iobj[loc];
    if (!h || ichain[h] || dseen[1] || dseen[2] || dseen[3])
        return S_WHAT;
    jobj = h;
    return S_DISPATCH;
}

static u8 s_carry(void)                 /* 9000 */
{
    int o = jobj;
    if (o == KNIFE)
        return S_OK;
    if (iplace[o] != loc)
        return S_SAY;                   /* já está carregando */
    if (ifixed[o]) {
        speak(25);
        return S_CMD;
    }
    if (o == BIRD) {
        if (iplace[ROD] == -1) {
            speak(26);                  /* o bastão assusta o pássaro */
            return S_CMD;
        }
        if (!here_or_carried(CAGE)) {
            speak(27);
            return S_CMD;
        }
    }
    iplace[o] = -1;
    remove_obj(loc, o);
    return S_OK;
}

static u8 s_drop(void)                  /* 5066 */
{
    int o = jobj;
    if (o == KNIFE)
        return S_OK;
    if (iplace[o] != -1)
        return S_SAY;                   /* não está carregando */
    if (o == BIRD && loc == 19 && prop[SNAKE] != 1) {
        speak(30);                      /* o pássaro espanta a cobra */
        prop[SNAKE] = 1;
    } else
        speak(54);
    put_obj(loc, o);                    /* 5160 */
    iplace[o] = loc;
    return S_CMD;
}

static u8 s_lock_noobj(void)            /* 9403 */
{
    if (loc == 8 || loc == 9) {
        jobj = GRATE;
        return S_DISPATCH;
    }
    speak(28);
    return S_CMD;
}

static u8 s_lock(void)                  /* 5031 */
{
    if (!here_or_carried(KEYS))
        return S_SAY;                   /* sem chaves */
    if (jobj == CAGE)
        speak(32);
    else if (jobj == KEYS)
        speak(55);
    else if (jobj != GRATE)
        speak(33);
    else if (jverb == 4) {              /* DESTRANCAR */
        if (prop[GRATE] == 0) {
            speak(37);
            prop[GRATE] = prop[GRATE_BELOW] = 1;
        } else
            speak(36);
    } else {                            /* TRANCAR */
        if (prop[GRATE] != 0) {
            speak(35);
            prop[GRATE] = prop[GRATE_BELOW] = 0;
        } else
            speak(34);
    }
    return S_CMD;
}

static u8 s_light(void)                 /* 9404 */
{
    if (!here_or_carried(LAMP))
        return S_SAY;
    prop[LAMP] = 1;
    idark = 0;
    speak(39);
    return S_CMD;
}

static u8 s_off(void)                   /* 9406 */
{
    if (!here_or_carried(LAMP))
        return S_SAY;
    prop[LAMP] = 0;
    speak(40);
    return S_CMD;
}

static u8 s_strike(void)                /* 5081 */
{
    if (jobj != FISSURE)
        return S_SAY;
    prop[FISSURE] = 1;                  /* a ponte de cristal */
    return S_OBJECTS;
}

static u8 s_attack(void)                /* 5300 */
{
    u8 i;
    for (i = 1; i < 4; i++)
        if (dseen[i]) {                 /* 5307 */
            if (rnd() > P40)
                speak(48);
            else {
                dseen[i] = 0;
                odloc[i] = dloc[i] = 0;
                speak(47);
            }
            k = 21;                     /* 5311: passa a vez (NULL) */
            return S_MOTION;
        }
    if (jobj == 0)
        return S_WHAT;
    if (jobj == SNAKE)
        return S_SAY;
    if (jobj == BIRD) {                 /* 5302 */
        speak(45);
        iplace[BIRD] = 300;
        remove_obj(loc, BIRD);
        return S_OK;
    }
    speak(44);
    return S_CMD;
}

static u8 s_eat(void)                   /* 5502 */
{
    if (!here_or_carried(FOOD) || prop[FOOD] || jobj != FOOD)
        return S_SAY;
    prop[FOOD] = 1;
    jspk = 72;
    return S_SAY;
}

static u8 s_drink(void)                 /* 5504 */
{
    if (!here_or_carried(WATER) || prop[WATER] || jobj != WATER)
        return S_SAY;
    prop[WATER] = 1;
    jspk = 74;
    return S_SAY;
}

static u8 step(u8 st)
{
    switch (st) {
    case S_ARRIVE:   return s_arrive();
    case S_DESCRIBE: return s_describe();
    case S_TRAVEL:   return s_travel();
    case S_PROMPT:   return s_prompt();
    case S_OBJECTS:  return s_objects();
    case S_CMD:
        jverb = jobj = twowds = 0;      /* 2011 */
        return S_READ;
    case S_READ:     return s_read();
    case S_PARSE:    return s_parse();
    case S_LOOKUP:   return s_lookup();
    case S_SECOND:   return s_second();
    case S_SPECIAL:
        speak(k);                       /* 2010 */
        return S_CMD;
    case S_MOTION:   return s_motion();
    case S_OBJECT:   return s_object();
    case S_VERB:     return s_verb();
    case S_DISPATCH: return DISPATCH[jverb];
    case S_INTRANS:  return INTRANS[jverb];
    case S_UNKNOWN:  return s_unknown();
    case S_WHAT:
        say_fmt(MSG_WHAT, a_disp, 0);   /* 5062 */
        return S_READ;
    case S_OK:
        speak(54);
        return S_CMD;
    case S_SAY:
        speak(jspk);                    /* 5200 */
        return S_CMD;
    case S_TAKE_ANY: return s_take_any();
    case S_CARRY:    return s_carry();
    case S_DROP:     return s_drop();
    case S_LOCK_NOOBJ: return s_lock_noobj();
    case S_LOCK:     return s_lock();
    case S_LIGHT:    return s_light();
    case S_OFF:      return s_off();
    case S_STRIKE:   return s_strike();
    case S_ATTACK:   return s_attack();
    case S_EAT:      return s_eat();
    case S_DRINK:    return s_drink();
    case S_RUB:                         /* 5505 */
        if (jobj != LAMP)
            jspk = 76;
        return S_SAY;
    case S_POUR:                        /* 5506 */
        if (jobj != WATER)
            jspk = 78;
        prop[WATER] = 1;
        return S_SAY;
    }
    return S_CMD;
}

void main(void)
{
    static const char *const VER[4] = {"1", "2", "2+", " TURBO R"};
    u8 st;
    rs ^= PEEK(JIFFY) | (PEEK(JIFFY + 1) << 8);
    if (!rs)
        rs = 0xACE1;
    screen_init();
    pr(TXT + MSX_BANNER);
    newline();
    fmt(MSX_MODE, (const u8 *)VER[msxver & 3], (const u8 *)(W > 40 ? "80" : "40"));
    pr(buf);
    newline();
    newline();
    for (;;) {
        init_state();
        yes(65, 1, 0);                  /* rótulo 1 */
        l = loc = 1;
        st = S_ARRIVE;
        while (st != S_RESTART)
            st = step(st);
    }
}
