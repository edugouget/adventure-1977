---
description: Cria a tradução do jogo para outro idioma
argument-hint: <idioma, ex.: espanhol>
---
Crie uma tradução do ADVENTURE para: $ARGUMENTS

1. Copie `python/adventure_pt.dat` para `python/adventure_<código>.dat`.
2. Traduza as seções 1, 2, 5 e 6 (textos). Mantenha os números das
   linhas e a seção 3 (tabela de viagem) **sem mudança**.
3. Refaça a seção 4 (vocabulário) com palavras do novo idioma, mantendo os
   mesmos códigos. Rode a checagem de colisões: duas palavras com códigos
   diferentes não podem ficar iguais depois de cortadas em `WORDLEN` letras.
4. Ajuste a seção 7: `WORDLEN`, `STOPWORDS`, `NOWORDS`, `PHRASE`, `MSG_*`,
   `GUI_*` e `PAUSEEXIT`.
5. Para o MSX: acrescente o idioma em `MSX_TEXT` (`msx/gendata.py`) e, se
   o idioma tiver letras que não estão em `ACCENTS`, desenhe os glifos em
   `GLYPHS` (6x8, até 16 no total). Inclua o novo .COM em `build.sh`.
6. Teste com `python3 python/adventure.py python/adventure_<código>.dat`
   e com `make test`.
