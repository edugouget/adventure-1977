---
description: Recompila a versão MSX-DOS e testa em MSX1 e MSX2
---
1. Rode `make msx` (gera `msx/build/` e atualiza `msx/dist/`, inclusive
   o `ADVENTURE.DSK`).
2. Informe o tamanho de `ADVPT.COM` e `ADVEN.COM` e o fim do programa na
   memória (procure `s__BSS` em `msx/build/adv_pt.map`). Avise se passar
   de C000h: a memória livre do MSX-DOS 1 termina por volta de D000h.
3. Rode no emulador, em MSX1 (`--msx 0`) e em MSX2 (`--msx 1`):
   `cd msx && python3 test/harness.py build/ADVPT.COM --msx N --keys 'N\rPREDIO\rPEGAR CHAVES\rSALVAR\rRESTAURAR\r'`
   Confira que aparecem 40 e 80 colunas, que "quebras automáticas" é 0 e
   que os glifos foram gravados na VRAM.
4. Resuma o resultado em poucas linhas.
