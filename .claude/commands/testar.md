---
description: Roda todos os testes e explica qualquer falha
---
Rode `make test` na raiz do repositório.

Se algum teste falhar:
1. Mostre qual teste falhou e a saída relevante.
2. Se for um teste do MSX que compara com o Python, rode
   `msx/test/compare.py` com os mesmos comandos para achar a primeira
   palavra diferente, e diga qual das duas versões se afastou do FORTRAN
   (`original/adventure.f`).
3. Proponha a correção, mas não altere nada sem confirmação.

Se os testes do MSX forem pulados, diga o que falta instalar
(`apt install sdcc mtools`, `pip install z80`).
