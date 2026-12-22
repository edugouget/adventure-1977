#!/usr/bin/env python3
"""
Gera os dados do jogo para a versão MSX-DOS (arquivo C) a partir do .dat.

    python3 gendata.py ../python/adventure_pt.dat pt > data.c

Reaproveita o leitor do adventure.py (GameData), então o MSX lê exatamente
os mesmos textos, vocabulário e tabelas da versão Python.

- Cada mensagem vira um parágrafo só; o MSX quebra as linhas na largura da
  tela (40 ou 80 colunas). Linha que começa com "(" abre parágrafo novo.
- Letras acentuadas viram os códigos 0x80..0x8A, cujos desenhos o programa
  grava na memória de vídeo ao iniciar (o conjunto de caracteres do MSX não
  tem À Á Â Ã É Ê Í Ó Õ Ú maiúsculos, e os modelos nacionais diferem).
- O vocabulário fica só sem acentos: o jogador digita LAMPADA, nunca LÂMPADA.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "python"))
import adventure as A   # noqa: E402

ACCENTS = "ÀÁÂÃÇÉÊÍÓÕÚ"          # código 0x80 + posição

# 6x8 pixels (os 6 bits da esquerda), linhas 0-1 = acento
GLYPHS = {
    "À": [0x40, 0x20, 0x70, 0x88, 0x88, 0xF8, 0x88, 0x88],
    "Á": [0x10, 0x20, 0x70, 0x88, 0x88, 0xF8, 0x88, 0x88],
    "Â": [0x20, 0x50, 0x70, 0x88, 0x88, 0xF8, 0x88, 0x88],
    "Ã": [0x68, 0xB0, 0x70, 0x88, 0x88, 0xF8, 0x88, 0x88],
    "Ç": [0x70, 0x88, 0x80, 0x80, 0x88, 0x70, 0x20, 0x60],
    "É": [0x10, 0x20, 0xF8, 0x80, 0xF0, 0x80, 0x80, 0xF8],
    "Ê": [0x20, 0x50, 0xF8, 0x80, 0xF0, 0x80, 0x80, 0xF8],
    "Í": [0x10, 0x20, 0x70, 0x20, 0x20, 0x20, 0x20, 0x70],
    "Ó": [0x10, 0x20, 0x70, 0x88, 0x88, 0x88, 0x88, 0x70],
    "Õ": [0x68, 0xB0, 0x70, 0x88, 0x88, 0x88, 0x88, 0x70],
    "Ú": [0x10, 0x20, 0x88, 0x88, 0x88, 0x88, 0x88, 0x70],
}

# Textos que só existem na versão MSX
MSX_TEXT = {
    "pt": {"MORE": "[MAIS]", "DISKERR": "ERRO NO DISCO",
           "NOFILE": "ARQUIVO NÃO ENCONTRADO",
           "BANNER": "ADVENTURE - WILL CROWTHER, 1977",
           "MODE": "MSX{} - {} COLUNAS"},
    "en": {"MORE": "[MORE]", "DISKERR": "DISK ERROR",
           "NOFILE": "FILE NOT FOUND",
           "BANNER": "ADVENTURE - WILL CROWTHER, 1977",
           "MODE": "MSX{} - {} COLUMNS"},
}


def enc(text):
    out = bytearray()
    for ch in text.upper():
        if ch in ACCENTS:
            out.append(0x80 + ACCENTS.index(ch))
        elif ch == "\n" or 32 <= ord(ch) < 127:
            out.append(ord(ch))
        else:
            raise ValueError(f"caractere sem glifo no MSX: {ch!r} em {text!r}")
    return bytes(out)


def paragraph(lines):
    out = ""
    for ln in lines:
        if not out:
            out = ln
        elif ln.startswith("(") and out.rstrip()[-1:] in ".!?)":
            out += "\n" + ln
        else:
            out += " " + ln
    return out


class Blob:
    """Todas as strings num vetor só; strings iguais são guardadas uma vez."""
    def __init__(self):
        self.data = bytearray()
        self.index = {}

    def add(self, b):
        if b not in self.index:
            self.index[b] = len(self.data)
            self.data += b + b"\0"
        return self.index[b]


def c_bytes(name, data, const=True):
    rows = [", ".join(f"0x{x:02X}" for x in data[i:i + 16])
            for i in range(0, len(data), 16)]
    q = "const " if const else ""
    return f"{q}unsigned char {name}[{len(data)}] = {{\n  " + \
        ",\n  ".join(rows) + "\n};\n"


def c_words(name, words):
    blob = b"".join(enc(w) + b"\0" for w in words) + b"\0"
    return c_bytes(name, blob)


def main():
    path, lang = sys.argv[1], sys.argv[2]
    d = A.GameData(path)
    nloc = max(max(d.ltext), max(d.travel)) + 1
    txt = Blob()
    NONE = 0xFFFF

    def table(src, size):
        return [txt.add(enc(paragraph(src[i]))) if i in src else NONE
                for i in range(size)]

    ltext, stext = table(d.ltext, nloc), table(d.stext, nloc)
    btext, rtext = table(d.btext, 300), table(d.rtext, 100)

    msgs = {}
    for key in ("MSG_SEENO", "MSG_WHATDO", "MSG_WHAT", "MSG_DWARVES",
                "MSG_KNIVES", "MSG_GETYOU", "MSG_PAUSE", "MSG_PAUSEHELP",
                "MSG_GAMEOVER", "MSG_GAMESOVER", "MSG_SAVED", "MSG_CANTSAVE",
                "MSG_RESTORED", "MSG_CANTREAD", "MSG_NOTSAVE"):
        msgs[key] = txt.add(enc(d.cfg[key]))
    for key, val in MSX_TEXT[lang].items():
        msgs["MSX_" + key] = txt.add(enc(val))

    o = []
    o.append(f"/* Gerado por gendata.py a partir de {os.path.basename(path)}"
             f" -- não edite à mão */\n#include \"data.h\"\n")
    o.append(f"const unsigned char LANG_ID = {0 if lang == 'pt' else 1};\n")
    o.append(f"const unsigned char WORDLEN = {d.wordlen};\n")
    o.append(f"const unsigned char PAUSE_EXIT = '{A.norm(d.cfg['PAUSEEXIT'])[0]}';\n")
    o.append(c_bytes("TXT", txt.data))
    for name, tab in (("LTEXT", ltext), ("STEXT", stext),
                      ("BTEXT", btext), ("RTEXT", rtext)):
        o.append(f"const unsigned int {name}[{len(tab)}] = {{" +
                 ", ".join(str(x) for x in tab) + "};\n")
    for key, off in msgs.items():
        o.append(f"const unsigned int {key} = {off};\n")

    # vocabulário (chaves já normalizadas e cortadas em WORDLEN)
    vocab = list(d.vocab.items())
    o.append(c_words("VOCAB_W", [w for w, _ in vocab]))
    o.append(f"const unsigned int VOCAB_C[{len(vocab)}] = {{" +
             ", ".join(str(c) for _, c in vocab) + "};\n")

    # tabela de viagem
    start, count, dest, kw = [], [], [], []
    for loc in range(nloc):
        r = d.travel.get(loc, [])
        start.append(len(dest))
        count.append(len(r))
        for de, k in r:
            dest.append(de)
            kw.append(k)
    o.append(f"const unsigned int TR_START[{nloc}] = {{" + ", ".join(map(str, start)) + "};\n")
    o.append(f"const unsigned char TR_COUNT[{nloc}] = {{" + ", ".join(map(str, count)) + "};\n")
    o.append(f"const unsigned int TR_DEST[{len(dest)}] = {{" + ", ".join(map(str, dest)) + "};\n")
    o.append(f"const unsigned int TR_KW[{len(kw)}] = {{" + ", ".join(map(str, kw)) + "};\n")

    # listas de palavras da configuração do idioma
    for name, key in (("W_STOP", "STOPWORDS"), ("W_NO", "NOWORDS"),
                      ("W_ENTER", "ENTERWORDS"), ("W_STREAM", "STREAMWORDS"),
                      ("W_WEST", "WESTWORD"), ("W_SAVE", "SAVEWORDS"),
                      ("W_RESTORE", "RESTOREWORDS")):
        o.append(c_words(name, sorted(d.words(key))))

    # expressões: palavra\0palavra\0\0destino\0 ... \0
    pb = bytearray()
    for src, dst in d.phrases:
        for w in src:
            pb += enc(w) + b"\0"
        pb += b"\0" + enc(A.norm(dst)) + b"\0"
    pb += b"\0"
    o.append(c_bytes("PHRASES", pb))

    gb = bytearray()
    for ch in ACCENTS:
        gb += bytes(GLYPHS[ch])
    o.append(f"const unsigned char NGLYPHS = {len(ACCENTS)};\n")
    o.append(c_bytes("GLYPH_DATA", gb))

    print("".join(o))

    assert nloc == 80, nloc
    h = ["/* Gerado por gendata.py -- não edite à mão */",
         "#ifndef DATA_H", "#define DATA_H",
         f"#define NLOC {nloc}",
         "#define TXT_NONE 0xFFFF",
         "extern const unsigned char LANG_ID, WORDLEN, PAUSE_EXIT, NGLYPHS;",
         "extern const unsigned char TXT[], VOCAB_W[], PHRASES[], GLYPH_DATA[];",
         "extern const unsigned int LTEXT[], STEXT[], BTEXT[], RTEXT[];",
         "extern const unsigned int VOCAB_C[], TR_START[], TR_DEST[], TR_KW[];",
         "extern const unsigned char TR_COUNT[];",
         "extern const unsigned char W_STOP[], W_NO[], W_ENTER[], W_STREAM[],",
         "    W_WEST[], W_SAVE[], W_RESTORE[];"]
    h.append("extern const unsigned int " + ", ".join(msgs) + ";")
    h.append("#endif")
    with open(os.path.join(os.path.dirname(sys.argv[0]) or ".", "data.h"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(h) + "\n")
    print(f"/* texto: {len(txt.data)} bytes; vocabulário: {len(vocab)} "
          f"palavras; viagem: {len(dest)} entradas; locais: {nloc} */")


if __name__ == "__main__":
    main()
