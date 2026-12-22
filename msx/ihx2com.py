#!/usr/bin/env python3
"""Converte o .ihx do SDCC num .COM (bytes a partir de 0100h)."""
import sys
mem, top = bytearray(65536), 0
for line in open(sys.argv[1]):
    line = line.strip()
    if not line.startswith(":"):
        continue
    n, addr, typ = int(line[1:3], 16), int(line[3:7], 16), int(line[7:9], 16)
    if typ == 0:
        data = bytes.fromhex(line[9:9 + 2 * n])
        mem[addr:addr + n] = data
        top = max(top, addr + n)
open(sys.argv[2], "wb").write(mem[0x100:top])
print(f"{sys.argv[2]}: {top - 0x100} bytes (0100h-{top - 1:04X}h)")
