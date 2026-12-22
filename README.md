# ADVENTURE (Will Crowther, 1977) — Python, português e MSX

Conversões da versão FORTRAN de **31/03/1977** do *Colossal Cave Adventure*,
a primeira aventura de texto, escrita por Will Crowther para o PDP-10.

- **Python** — motor fiel ao original, rótulo a rótulo, em inglês ou em
  **português** (tradução completa, jogável sem acentos, com artigos e
  expressões como "RIO ABAIXO").
- **Interface estilo LucasArts** — verbos, objetos da cena, inventário e
  rosa dos ventos, em tkinter (roda também no Android com o Pydroid 3).
- **MSX-DOS** — `.COM` para MSX1 (40 colunas) e MSX2/2+/turbo R (80
  colunas), com salvamento em disquete.

## Jogar

```sh
cd python
python3 adventure.py adventure_pt.dat        # terminal, português
python3 adventure.py adventure.dat           # terminal, inglês
python3 adventure_gui.py adventure_pt.dat    # interface gráfica
```

Comandos de uma ou duas palavras: `PEGAR LÂMPADA`, `ENTRAR NO PRÉDIO`,
`NORTE` (ou `N`), `SALVAR`, `RESTAURAR`, `AJUDA`.

### No MSX

Os binários estão em [`msx/dist/`](msx/dist): `ADVPT.COM` (português),
`ADVEN.COM` (inglês) e `ADVENTURE.DSK` (disquete de 720 KB com os dois).
Precisa de 64 KB de RAM, drive e MSX-DOS 1/2 ou Nextor. Copie o .COM para
o disquete de boot e digite `ADVPT`. Digite as palavras sem acento.

## Estrutura

```
original/   FORTRAN e dados de 1977 (referência, não editar)
python/     motor, interface gráfica e os arquivos .dat (EN e PT)
msx/        versão MSX-DOS em C (SDCC) + gerador de dados + emulador de teste
tests/      testes automáticos
.claude/    comandos e permissões para o Claude Code
CLAUDE.md   guia da arquitetura para o Claude Code
```

## Desenvolvimento

```sh
make test     # testes (os do MSX precisam de: apt install sdcc mtools; pip install z80)
make msx      # recompila os .COM e o .DSK
```

O projeto está preparado para o [Claude Code](https://claude.com/claude-code):
o `CLAUDE.md` explica a arquitetura, e há comandos prontos:

| Comando | O que faz |
|---|---|
| `/testar` | roda os testes e explica falhas |
| `/compilar-msx` | recompila e testa o .COM em MSX1 e MSX2 |
| `/novo-idioma espanhol` | cria a tradução para outro idioma |

## Sobre o original

O ADVENTURE foi escrito por Will Crowther em 1975–76 e ampliado depois por
Don Woods. Esta é a versão anterior à de Woods, só com a caverna de Crowther.
O código e os textos originais em `original/` são reproduzidos para fins de
preservação e estudo; o material novo deste repositório (conversões,
tradução, versão MSX) foi feito a partir deles.
