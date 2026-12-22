#!/usr/bin/env python3
"""
Roda um .COM do MSX-DOS num emulador de Z80, simulando o necessário:
BDOS (console, disco por FCB), RDSLT/CALSLT para a BIOS (INITXT, CHGCLR,
ERAFNK, DSPFNK), variáveis de sistema, VDP (portas 98h/99h) e uma tela de
texto com a largura que o programa escolheu.

    harness.py ADVPT.COM --msx 1 --keys "N\\rPREDIO\\r" [--disk DIR]
"""
import argparse
import os
import random
import sys

import z80

ACCENTS = "ÀÁÂÃÇÉÊÍÓÕÚ"


class Done(Exception):
    pass


class MSX:
    def __init__(self, com, version, keys, disk, seed=1):
        self.m = m = z80.Z80Machine()
        self.version = version
        self.keys = list(keys)
        self.disk = disk
        self.dta = 0x80
        self.files = {}
        self.vram = bytearray(0x20000)
        self.vaddr = 0
        self.latch = None
        self.lines, self.cur, self.x = [], "", 0
        self.autowrap = 0
        self.exited = False
        mem = bytearray(65536)
        mem[0x100:0x100 + len(com)] = com
        mem[0x0005:0x0008] = bytes([0xC3, 0x00, 0xD0])     # BDOS em D000h
        mem[0xF3AE] = 37            # LINL40 inicial do DOS
        mem[0xF3B0] = 37            # LINLEN
        mem[0xF3B1] = 24            # CRTCNT
        mem[0xF3DE] = 1             # teclas de função visíveis
        mem[0xF3E3] = 1             # RG4SAV
        mem[0xF3E9:0xF3EC] = bytes([15, 4, 7])
        mem[0xFCC1] = 0             # EXPTBL
        r = random.Random(seed)
        mem[0xFC9E] = r.randrange(256)
        mem[0xFC9F] = r.randrange(256)
        m.set_memory_block(0, bytes(mem))
        for bp in (0x0000, 0x0005, 0x000C, 0x001C):
            m.set_breakpoint(bp)
        m.set_output_callback(self.out_port)
        m.set_input_callback(lambda p: 0xFF)
        m.pc = 0x100
        m.sp = 0xFFF0
        # no MSX-DOS a pilha começa no topo da TPA (crt0 lê 0006h)

    # --- VDP ----------------------------------------------------------
    def out_port(self, port, val):
        port &= 0xFF
        if port == 0x99:
            if self.latch is None:
                self.latch = val
            else:
                self.vaddr = self.latch | ((val & 0x3F) << 8)
                self.latch = None
        elif port == 0x98:
            self.vram[self.vaddr] = val
            self.vaddr = (self.vaddr + 1) & 0x3FFF
            self.latch = None

    # --- tela -----------------------------------------------------------
    @property
    def width(self):
        return self.m.memory[0xF3B0]

    def putc(self, c):
        if getattr(self, "esc", 0):
            self.esc -= 1
            return
        if c == 27:
            self.esc = 2                # ESC x5 / ESC y5
            return
        if c == 13:
            self.x = 0                  # volta ao início da linha
            return
        if c == 10:
            self.lines.append(self.cur.rstrip())
            self.cur, self.x = "", 0
            return
        if c == 8:
            self.x = max(0, self.x - 1)
            return
        if c == 12:
            self.lines.append("<<LIMPA TELA>>")
            self.cur, self.x = "", 0
            return
        if self.x >= self.width:
            self.autowrap += 1          # o programa nunca deveria chegar aqui
            self.lines.append(self.cur)
            self.cur, self.x = "", 0
        if 0x80 <= c < 0x80 + len(ACCENTS):
            ch = ACCENTS[c - 0x80]
        elif 32 <= c < 127:
            ch = chr(c)
        else:
            ch = "?"
        self.cur = self.cur[:self.x].ljust(self.x) + ch + self.cur[self.x + 1:]
        self.x += 1

    def next_key(self):
        if self.cur[:self.x].rstrip().endswith(("[MAIS]", "[MORE]")):
            return 0x20                 # responde à paginação
        if not self.keys:
            raise Done
        return ord(self.keys.pop(0))

    # --- disco (FCB) ------------------------------------------------------
    def fcb_name(self, addr):
        mem = self.m.memory
        name = bytes(mem[addr + 1:addr + 9]).decode().strip()
        ext = bytes(mem[addr + 9:addr + 12]).decode().strip()
        drive = mem[addr]
        return os.path.join(self.disk, (f"{chr(64 + drive)}_" if drive else "")
                            + name + ("." + ext if ext else ""))

    def bdos(self):
        m = self.m
        fn, de = m.c, m.de
        a = 0
        if fn == 0:
            self.exited = True
            raise Done
        elif fn == 2:
            self.putc(m.e)
        elif fn in (7, 8):
            a = self.next_key()
        elif fn == 0x0B:
            if not self.keys and not self.cur[:self.x].rstrip().endswith(("[MAIS]", "[MORE]")):
                raise Done
            a = 0xFF
        elif fn == 0x1A:
            self.dta = de
        elif fn == 0x13:
            p = self.fcb_name(de)
            a = 0 if os.path.exists(p) else 0xFF
            if a == 0:
                os.remove(p)
        elif fn == 0x16:
            p = self.fcb_name(de)
            self.files[de] = [p, bytearray(), 0, "w"]
            a = 0
        elif fn == 0x0F:
            p = self.fcb_name(de)
            if os.path.exists(p):
                self.files[de] = [p, bytearray(open(p, "rb").read()), 0, "r"]
                a = 0
            else:
                a = 0xFF
        elif fn == 0x15:
            f = self.files[de]
            f[1] += bytes(m.memory[self.dta:self.dta + 128])
        elif fn == 0x14:
            f = self.files[de]
            if f[2] >= len(f[1]):
                a = 1
            else:
                blk = bytes(f[1][f[2]:f[2] + 128]).ljust(128, b"\x1a")
                m.set_memory_block(self.dta, blk)
                f[2] += 128
        elif fn == 0x10:
            f = self.files.pop(de, None)
            if f and f[3] == "w":
                open(f[0], "wb").write(f[1])
        else:
            raise RuntimeError(f"BDOS {fn:02X}h não simulada")
        m.a = a
        m.l = a

    def bios(self):
        m = self.m
        mem = m.memory
        addr = m.ix
        if addr == 0x006C:              # INITXT
            want = mem[0xF3AE]
            w = min(want, 40 if self.version == 0 else 80)
            m.set_memory_block(0xF3B0, bytes([w]))
            m.set_memory_block(0xF3E3, bytes([2 if w > 40 else 1]))
            self.lines.append(f"<<INITXT {w} COLUNAS>>")
        elif addr in (0x0062, 0x00CC, 0x00CF):
            pass
        else:
            raise RuntimeError(f"BIOS {addr:04X}h não simulada")

    def ret(self):
        m = self.m
        sp = m.sp
        m.pc = m.memory[sp] | (m.memory[sp + 1] << 8)
        m.sp = sp + 2

    def run(self, max_steps=5_000_000):
        m = self.m
        try:
            for _ in range(max_steps):
                m.ticks_to_stop = 50_000_000
                ev = m.run()
                pc = m.pc
                if pc == 0x0005:
                    self.bdos()
                    self.ret()
                elif pc == 0x000C:      # RDSLT
                    m.a = self.version if m.hl == 0x002D else 0
                    self.ret()
                elif pc == 0x001C:      # CALSLT
                    self.bios()
                    self.ret()
                elif pc == 0x0000:
                    self.exited = True
                    raise Done
                elif ev & 4:
                    raise RuntimeError("tempo esgotado (laço infinito?)")
                else:
                    if ev & 8:
                        continue        # fim de quadro: segue
                    raise RuntimeError(f"parada inesperada em {pc:04X}h ev={ev}")
        except Done:
            pass
        if self.cur:
            self.lines.append(self.cur)
            self.cur = ""
        return self.lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("com")
    ap.add_argument("--msx", type=int, default=0, help="0=MSX1 1=MSX2 2=MSX2+")
    ap.add_argument("--keys", default="")
    ap.add_argument("--disk", default=".")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    keys = args.keys.encode().decode("unicode_escape")
    pc = MSX(open(args.com, "rb").read(), args.msx, keys, args.disk, args.seed)
    for ln in pc.run():
        print(ln)
    base = (pc.m.memory[0xF3E3] & 0x3F) << 11
    g = pc.vram[base + 0x80 * 8: base + 0x80 * 8 + 11 * 8]
    print(f"--- quebras automáticas de linha: {pc.autowrap}; "
          f"glifos na VRAM em {base + 0x400:04X}h: {'OK' if any(g) else 'AUSENTES'}"
          f"; saiu para o DOS: {pc.exited}")


if __name__ == "__main__":
    main()
