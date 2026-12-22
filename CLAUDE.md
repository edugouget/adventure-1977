# CLAUDE.md

Guia para o Claude Code trabalhar neste repositório. Responda e comente o
código em **português**; os textos do jogo ficam em MAIÚSCULAS, como no
original.

## O que é

Conversões do **ADVENTURE** de Will Crowther (versão FORTRAN de 31/03/1977,
a primeira aventura de texto) para:

| Pasta | O que tem |
|---|---|
| `original/` | Fonte FORTRAN (`adventure.f`) e banco de dados (`adventure.dat`) de 1977. **Não editar.** |
| `python/adventure.py` | Motor do jogo em Python, fiel ao FORTRAN rótulo a rótulo. Terminal. |
| `python/adventure_gui.py` | Interface estilo LucasArts (verbos + objetos) em tkinter, sobre o mesmo motor. |
| `python/adventure.dat` | Dados em inglês (cópia do original). |
| `python/adventure_pt.dat` | Tradução para o português + seção 7 (configuração do idioma). |
| `msx/` | Versão MSX-DOS (.COM) em C para Z80, compilada com SDCC. |
| `msx/dist/` | Binários prontos: `ADVPT.COM`, `ADVEN.COM`, `ADVENTURE.DSK`. |
| `tests/` | Testes de todas as versões. |

## Comandos

```sh
make jogar          # terminal, português
make janela         # interface gráfica
make test           # todos os testes (MSX é pulado sem SDCC e pip z80)
make msx            # recompila os .COM e atualiza msx/dist e o .DSK
```

Ferramentas da versão MSX: `sdcc` 4.2 (`apt install sdcc`), `mtools`
(para o .DSK) e `pip install z80` (emulador usado nos testes).

## Arquitetura

### Os arquivos .dat são a única fonte dos textos
Seções numeradas: 1 descrições longas, 2 curtas, 3 tabela de viagem,
4 vocabulário, 5 objetos, 6 mensagens, **7 configuração do idioma**
(extensão nossa: `WORDLEN`, `STOPWORDS`, `PHRASE`, `MSG_*`, `GUI_*`), 0 fim.
Mudou um texto? Mude o `.dat`; a versão MSX é gerada dele por
`msx/gendata.py`. Nunca edite `msx/build/data_*.c` à mão.

### O motor é uma máquina de estados copiada do FORTRAN
O FORTRAN é feito de GOTOs. Cada rótulo (ou grupo) virou um passo:
`s_<nome>()` em Python e em C, que devolve o próximo passo. Os comentários
citam o rótulo original (`# 2020`, `/* 5000 */`). Ao mexer na lógica:

1. Confira o rótulo correspondente em `original/adventure.f`.
2. Mude **as duas versões** (`python/adventure.py` e `msx/adv.c`) do mesmo
   jeito — os testes do MSX comparam a saída das duas palavra por palavra.
3. Peculiaridades do original são mantidas de propósito (ex.: `MATAR ANÃO`
   responde "NÃO HÁ ANÃO AQUI"; só `MATAR` sozinho ataca). Só se corrige o
   que travaria ou leria fora de vetores, marcado com `CORREÇÃO`.

### Pontos específicos
- **Parser:** acentos são ignorados na comparação (`norm()`), artigos e
  preposições saem (`STOPWORDS`), expressões viram uma palavra (`PHRASE`).
  "O" sozinho é OESTE; só é artigo quando há outras palavras.
- **E/S do motor Python** passa por `out()` e `ask()`; a interface gráfica
  substitui só esses dois métodos (motor numa thread, filas entre elas).
- **MSX:** detecta a versão lendo o byte 002Dh da ROM (0 = MSX1 → 40
  colunas; ≥1 → 80 colunas). As maiúsculas acentuadas são desenhadas na
  VRAM (códigos 80h–8Ah, ver `GLYPHS` em `gendata.py`). A entrada aceita
  só A-Z, 0-9 e `? - . :` — teclas acentuadas são ignoradas. Salva com FCB
  do MSX-DOS 1 (compatível com DOS 2 e Nextor).
- **Memória do MSX:** o .COM vai de 0100h a ~8050h. Código e dados
  constantes ficam nas páginas 0–1; nada de passar ponteiros dessas páginas
  para rotinas da BIOS via CALSLT (a página 0 vira ROM durante a chamada).
  Por isso a VRAM é escrita direto pelas portas 98h/99h.

## Testes

`make test` antes de qualquer commit. Para investigar o MSX:

```sh
cd msx && sh build.sh
python3 test/harness.py build/ADVPT.COM --msx 0 --keys 'N\rPREDIO\r'   # MSX1
python3 test/compare.py ../python/adventure_pt.dat build/ADVPT.COM "N|PREDIO"
```

`harness.py` imprime a tela e avisa se o texto chegou a quebrar sozinho na
última coluna (`quebras automáticas` deve ser 0). Comparações com o Python
só valem até a sala 15: dali em diante os anões dependem do sorteio.

## Convenções
- Depois de mudar um `.dat` ou `msx/*.c`, rode `make msx` para atualizar
  os binários de `msx/dist/` e faça commit deles junto.
- Mensagens de commit em português, no imperativo ("Corrige...", "Adiciona...").
