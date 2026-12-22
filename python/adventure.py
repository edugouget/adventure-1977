#!/usr/bin/env python3
"""
ADVENTURE -- conversão para Python da versão FORTRAN de 31/03/1977
(Colossal Cave Adventure, de Will Crowther, para PDP-10).

Uso:
    python3 adventure.py [arquivo.dat] [--seed N]

O arquivo de dados (adventure.dat) contém, em seções numeradas:
    1  descrições longas das salas         (LTEXT)
    2  descrições curtas das salas         (STEXT)
    3  tabela de viagem                    (TRAVEL / KEY)
    4  vocabulário                         (KTAB / ATAB)
    5  descrições dos objetos              (BTEXT)
    6  mensagens diversas                  (RTEXT)
    7  configuração de idioma (EXTENSÃO, opcional; ver DEFAULT_CFG)
    0  fim do arquivo

Idiomas: adventure.dat é o original em inglês; adventure_pt.dat é a
tradução para o português. Escolha o idioma pelo arquivo de dados:
    python3 adventure.py adventure_pt.dat
A seção 7 define o que muda no parser de um idioma para outro: tamanho
das palavras, palavras ignoradas (artigos, preposições), expressões de
várias palavras, respostas sim/não e as frases que o código monta.
Acentos são ignorados na comparação (LÂMPADA = LAMPADA).

A conversão segue a lógica do original quase linha a linha. O código
FORTRAN é um emaranhado de GOTOs; aqui cada rótulo (ou grupo de rótulos)
virou um método `s_<nome>` que devolve o nome do próximo passo, e um laço
despachante executa os passos. O número do rótulo original aparece no
comentário de cada método.

Extensão (não existe no original): SAVE [arquivo] grava a partida e
RESTORE [arquivo] (ou LOAD) a recupera; o arquivo padrão é adventure.sav.
Em português: SALVAR e RESTAURAR (ver SAVEWORDS/RESTOREWORDS).

Peculiaridades do original foram mantidas (ex.: STRIKE FISSURE não exige o
bastão; ATTACK DWARF diz "I SEE NO DWARF HERE", só ATTACK sozinho funciona).
Só foram corrigidos pontos que no original travariam, sairiam do limite de
vetores ou dependeriam de lixo de memória -- marcados com "CORREÇÃO".
"""

import argparse
import json
import os
import random
import re
import sys
import unicodedata

PROMPT = "> "          # o original não exibia prompt (ACCEPT puro)
SAVE_VERSION = 1

# Configuração de idioma: valores padrão = comportamento do original em
# inglês. A seção 7 do arquivo de dados pode substituir qualquer um deles.
DEFAULT_CFG = {
    "WORDLEN": "5",                  # letras significativas por palavra
    "STOPWORDS": "",                 # palavras ignoradas na entrada
    "NOWORDS": "NO N",               # respostas negativas em YES()
    "ENTERWORDS": "ENTER",           # teste do rótulo 2020
    "STREAMWORDS": "STREAM WATER",
    "WESTWORD": "WEST",              # contador do rótulo 2021
    "SAVEWORDS": "SAVE",
    "RESTOREWORDS": "RESTORE LOAD",
    "SAVEFILE": "adventure.sav",
    "PAUSEEXIT": "X",
    "MSG_SEENO": "I SEE NO {} HERE.",
    "MSG_WHATDO": "WHAT DO YOU WANT TO DO WITH THE {}?",
    "MSG_WHAT": "{} WHAT?",
    "MSG_DWARVES": "THERE ARE {} THREATENING LITTLE DWARVES IN THE ROOM WITH YOU.",
    "MSG_KNIVES": "{} OF THEM THROW KNIVES AT YOU!",
    "MSG_GETYOU": "{} OF THEM GET YOU.",
    "MSG_PAUSE": "PAUSE -- {}",
    "MSG_PAUSEHELP": "TYPE G TO CONTINUE, X TO EXIT",
    "MSG_GAMEOVER": "GAME IS OVER",
    "MSG_GAMESOVER": "GAMES OVER",
    "MSG_SAVED": "GAME SAVED IN {}.",
    "MSG_CANTSAVE": "CAN'T SAVE TO {}: {}",
    "MSG_RESTORED": "GAME RESTORED FROM {}.",
    "MSG_CANTREAD": "CAN'T READ {}: {}",
    "MSG_NOTSAVE": "{} IS NOT A SAVED ADVENTURE GAME.",
    # --- interface gráfica (adventure_gui.py) ---------------------------
    # Os verbos e direções são enviados ao parser como palavras comuns,
    # por isso precisam existir no vocabulário (seção 4).
    "GUI_TITLE": "ADVENTURE",
    "GUI_GOTO": "GO TO",
    "GUI_LOOK": "LOOK",
    "GUI_VERBS": "TAKE DROP OPEN CLOSE LIGHT EXTINGUISH STRIKE ATTACK "
                 "WAVE RUB EAT DRINK POUR",
    "GUI_COMPASS": "NW N NE W E SW S SE",
    "GUI_MOVES": "UP DOWN IN OUT",
    "GUI_NAMES": "1=KEYS 2=LAMP 4=CAGE 5=ROD 7=BIRD 10=NUGGET 13=DIAMONDS "
                 "14=SILVER 15=JEWELRY 16=COINS 19=FOOD 20=BOTTLE 21=AXE",
    "GUI_DWARF": "DWARF",
    "GUI_HERE": "HERE",
    "GUI_INV": "INVENTORY",
    "GUI_SAY": "SAY",
    "GUI_SAVE": "SAVE",
    "GUI_RESTORE": "RESTORE",
    "GUI_HELP": "HELP",
    "GUI_YES": "YES",
    "GUI_NO": "NO",
    "GUI_CONTINUE": "CONTINUE",
    "GUI_QUIT": "QUIT",
}


def norm(word):
    """Maiúsculas e sem acentos (LÂMPADA -> LAMPADA, AÇÃO -> ACAO)."""
    word = unicodedata.normalize("NFD", word.upper())
    return "".join(c for c in word if not unicodedata.combining(c))

# --- números de objetos (seção 4: 1xxx) ---------------------------------
KEYS, LAMP, GRATE, CAGE, ROD, STEPS = 1, 2, 3, 4, 5, 6
BIRD, GRATE_BELOW, STEPS_DOME, NUGGET, SNAKE, FISSURE = 7, 8, 9, 10, 11, 12
KNIFE, FOOD, WATER, AXE = 18, 19, 20, 21

# --- tabelas DATA do original (índice 0 sem uso, para manter base 1) ----
IPLT = [0, 3, 3, 8, 10, 11, 14, 13, 9, 15, 18, 19, 17, 27, 28, 29, 30, 0, 0, 3, 3]
IFIXT = [0, 0, 0, 1, 0, 0, 1, 0, 1, 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0]
JSPKT = [0, 24, 29, 0, 31, 0, 31, 38, 38, 42, 42, 43, 46, 77, 71, 73, 75]
DTRAV = [0, 36, 28, 19, 30, 62, 60, 41, 27, 17, 15, 19, 28, 36, 300, 300]

# salas com COND=2: mensagem + movimento forçado (palavra-chave 1 = "qualquer")
FORCED_ROOMS = (16, 20, 21, 22, 23, 24, 25, 26, 31, 32, 79)

# GOTO computado 2027 (verbo com objeto) e 2036 (verbo sem objeto)
DISPATCH = {1: "carry", 2: "drop", 3: "unknown", 4: "lock", 5: "ok",
            6: "lock", 7: "light", 8: "off", 9: "strike", 10: "say",
            11: "say", 12: "attack", 13: "pour", 14: "eat", 15: "drink",
            16: "rub"}
INTRANS = {1: "take_any", 2: "what", 3: "what", 4: "lock_noobj", 5: "ok",
           6: "lock_noobj", 7: "light", 8: "off", 9: "what", 10: "what",
           11: "say", 12: "attack", 13: "what", 14: "what", 15: "what",
           16: "what"}


class GameRestart(Exception):
    """PAUSE 'GAME IS OVER' seguido de GOTO 1100 (reinicia o jogo)."""


# =========================================================================
#  Leitura do banco de dados (rótulos 1002-1022 do original)
# =========================================================================
class GameData:
    def __init__(self, path):
        self.ltext, self.stext, self.btext, self.rtext = {}, {}, {}, {}
        self.travel = {}   # sala -> [(destino, palavra-chave), ...] em ordem
        self.vocab = {}    # palavra (WORDLEN letras) -> código KTAB
        self.cfg = dict(DEFAULT_CFG)
        self.phrases = []  # [(tupla de palavras, palavra única), ...]
        raw_b = {}
        raw_vocab = []

        self.folder = os.path.dirname(os.path.abspath(path))
        with open(path, "rb") as f:
            blob = f.read()
        try:
            text = blob.decode("utf-8")
        except UnicodeDecodeError:
            text = blob.decode("latin-1")
        lines = iter(text.splitlines())

        def next_line():
            # linhas em branco são ignoradas (o original pararia com STOP)
            for ln in lines:
                if ln.strip():
                    return ln
            raise ValueError("fim inesperado do arquivo de dados")

        while True:
            try:
                kind = int(next_line().split()[0])
            except ValueError:
                break
            if kind == 0:
                break
            if kind in (1, 2, 5, 6):
                target = {1: self.ltext, 2: self.stext, 5: raw_b, 6: self.rtext}[kind]
                while True:
                    m = re.match(r"\s*(-?\d+)(.*)$", next_line())
                    key = int(m.group(1))
                    if key == -1:
                        break
                    # o 1º caractere do texto era controle de carro (espaço)
                    target.setdefault(key, []).append(m.group(2).strip())
            elif kind == 3:
                while True:
                    nums = [int(x) for x in next_line().split()]
                    if nums[0] == -1:
                        break
                    route = self.travel.setdefault(nums[0], [])
                    for kw in nums[2:12]:        # até 10 palavras por linha
                        if kw == 0:
                            break
                        route.append((nums[1], kw))
            elif kind == 4:
                while True:
                    parts = next_line().split()
                    code = int(parts[0])
                    if code == -1:
                        break
                    if len(parts) > 1:
                        raw_vocab.append((parts[1], code))
            elif kind == 7:                      # EXTENSÃO: idioma
                while True:
                    parts = next_line().strip().split(None, 1)
                    if parts[0] == "-1":
                        break
                    key = parts[0].upper()
                    val = parts[1] if len(parts) > 1 else ""
                    if key == "PHRASE":          # ex.: RIO ACIMA=MONTANTE
                        src, _, dst = val.partition("=")
                        self.phrases.append((tuple(norm(src).split()),
                                             dst.strip()))
                    else:
                        self.cfg[key] = val
            else:
                raise ValueError(f"seção desconhecida: {kind}")

        self.wordlen = int(self.cfg["WORDLEN"])
        # a busca do original é linear: vale a 1ª ocorrência
        # (ROCK=movimento 15, STEPS=34, CONTI=7, KNIFE=1018)
        self.first_word = {}               # código -> 1ª palavra do .dat
        for word, code in raw_vocab:
            self.vocab.setdefault(self.key(word), code)
            self.first_word.setdefault(code, word)

        # Seção 5: n<100 = objeto no estado 0; 1xx = estado PROP<>0;
        # 2xx = mesmo texto nos dois estados (rótulos 1011/1012)
        for key, txt in raw_b.items():
            if key >= 200:
                self.btext[key - 100] = txt
                self.btext[key - 200] = txt
            else:
                self.btext[key] = txt

        self.stopwords = self.words("STOPWORDS")
        self.nowords = self.words("NOWORDS")

    def key(self, word):
        """Forma de comparação: sem acento e cortada em WORDLEN letras."""
        return norm(word)[:self.wordlen]

    def words(self, cfg_key):
        return {self.key(w) for w in self.cfg[cfg_key].split()}

    def msg(self, cfg_key, *args):
        text = self.cfg[cfg_key]
        for arg in args:
            text = text.replace("{}", str(arg), 1)
        return text


# =========================================================================
#  O jogo
# =========================================================================
class Adventure:
    def __init__(self, data, rng):
        self.d = data
        self.rng = rng

    def ran(self):                       # RAN(QZ)
        return self.rng.random()

    # ---------------------------------------------------------- E/S -----
    # Toda a E/S passa por out() e ask(); uma interface gráfica só
    # precisa substituir estes dois métodos (ver adventure_gui.py).
    def out(self, text=""):
        print(text)

    def ask(self, prompt, kind):
        """Lê uma linha. kind: 'cmd' (comando), 'yesno' ou 'pause'."""
        try:
            return input(prompt)
        except EOFError:
            print()
            sys.exit(0)

    def show(self, lines):
        for ln in lines:
            self.out(ln)
        self.out()                       # FORMAT(/)

    def speak(self, n):                  # SUBROUTINE SPEAK
        txt = self.d.rtext.get(n)
        if txt:
            self.show(txt)

    def tokenize(self, line):
        """Divide a linha em palavras: [(forma de comparação, forma digitada)].
        Aplica as expressões (PHRASE) e remove as palavras ignoradas."""
        disp = line.upper().replace("-", " ").split()
        toks = [(norm(w), w) for w in disp]
        for src, dst in self.d.phrases:        # ex.: RIO ACIMA -> MONTANTE
            n, i = len(src), 0
            while i + n <= len(toks):
                if tuple(t for t, _ in toks[i:i + n]) == src:
                    toks[i:i + n] = [(norm(dst), dst.upper())]
                i += 1
        kept = [t for t in toks if self.d.key(t[0]) not in self.d.stopwords]
        if not kept and toks:            # "O" sozinho é OESTE, não artigo
            kept = toks[:1]
        return [(self.d.key(t), w) for t, w in kept]

    def getin(self, kind="cmd"):
        """SUBROUTINE GETIN: devolve (TWOW, 1ª palavra, 2ª palavra, e as
        duas palavras como foram digitadas, para as mensagens de eco).
        O original lia só 20 caracteres e cortava as palavras em 5 letras;
        o corte agora vem de WORDLEN."""
        line = self.ask(PROMPT, kind)
        self.last_line = line            # linha completa (para SAVE/RESTORE)
        toks = self.tokenize(line) + [("", ""), ("", "")]
        twow = 1 if toks[1][0] else 0
        return twow, toks[0][0], toks[1][0], toks[0][1], toks[1][1]

    def yes(self, x, y, z):              # SUBROUTINE YES
        self.speak(x)
        a = self.getin("yesno")[1]
        if a in self.d.nowords:
            if z:
                self.speak(z)
            return 0
        if y:
            self.speak(y)
        return 1

    def pause(self, cfg_key):
        """PAUSE do FORTRAN do PDP-10: mostra a mensagem e espera o
        operador continuar ou sair."""
        self.out(self.d.msg("MSG_PAUSE", self.d.msg(cfg_key)))
        r = self.ask(self.d.msg("MSG_PAUSEHELP") + "\n*", "pause")
        if norm(r.strip()).startswith(norm(self.d.cfg["PAUSEEXIT"])):
            sys.exit(0)
        self.out()

    def echo_word(self):
        """A palavra como o jogador a digitou (o original ecoava até 10
        caracteres com FORMAT 2A5)."""
        return self.a_disp

    # ------------------------------------------------- objetos/salas ----
    def objs_at(self, loc):              # cadeia IOBJ/ICHAIN
        return self.objs.setdefault(loc, [])

    def put(self, loc, obj):             # insere no início da cadeia
        self.objs_at(loc).insert(0, obj)

    def remove(self, loc, obj):
        lst = self.objs_at(loc)
        if obj in lst:                   # CORREÇÃO: original travava se o
            lst.remove(obj)              # objeto não estivesse na cadeia

    def here_or_carried(self, obj):
        return self.iplace[obj] in (self.loc, -1)

    # ------------------------------------------- 1100: inicialização ----
    def init_state(self):
        self.iplace = [0] * 101
        self.ifixed = [0] * 101
        for i in range(1, len(IPLT)):
            self.iplace[i] = IPLT[i]
            self.ifixed[i] = IFIXT[i]
        self.prop = [0] * 201            # CORREÇÃO: o original não zerava
                                         # PROP ao reiniciar
        self.cond = [0] * 301
        self.abb = [0] * 301
        for i in range(1, 11):
            self.cond[i] = 1             # salas iluminadas
        for i in FORCED_ROOMS:
            self.cond[i] = 2
        self.objs = {}
        for i in range(1, 101):
            if self.iplace[i]:
                self.objs_at(self.iplace[i]).append(i)

        self.idwarf = 0
        self.ifirst = 1
        self.iwest = 0
        self.idetal = 0
        # CORREÇÃO: anões zerados também ao reiniciar
        self.dloc, self.odloc, self.dseen = [0] * 4, [0] * 4, [0] * 4

        self.l = self.loc = self.j = 1
        self.lold = 1                    # CORREÇÃO: LOLD era indefinido
        self.k = 0
        self.jverb = self.jobj = self.twowds = self.jspk = 0
        self.a = self.wd2 = self.a_disp = self.wd2_disp = ""
        self.ltrubl = 0
        self.idark = 0

    # ------------------------------ EXTENSÃO: SAVE / RESTORE ----------
    # Todo o estado da partida fica nestes atributos; gravamos em JSON.
    STATE_FIELDS = ("iplace", "ifixed", "prop", "cond", "abb", "idwarf",
                    "ifirst", "iwest", "idetal", "dloc", "odloc", "dseen",
                    "l", "loc", "j", "lold", "k", "ltrubl", "idark")

    def save_filename(self):
        """Arquivo de SAVE/RESTORE, na mesma pasta do arquivo de dados
        (no Android a pasta de trabalho pode não aceitar gravação)."""
        name = self._save_name()
        return name if os.path.isabs(name) else os.path.join(self.d.folder, name)

    def _save_name(self):
        # 1ª palavra depois do comando que não seja artigo/preposição;
        # sem extensão, recebe ".sav" (SALVAR O JOGO -> JOGO.sav)
        for word in self.last_line.split()[1:]:
            if self.d.key(word) not in self.d.stopwords:
                return word if "." in word else word + ".sav"
        return self.d.cfg["SAVEFILE"]

    def save_game(self):
        path = self.save_filename()
        state = {f: getattr(self, f) for f in self.STATE_FIELDS}
        state["objs"] = {str(k): v for k, v in self.objs.items() if v}
        state["version"] = SAVE_VERSION
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(state, f)
        except OSError as e:
            self.out(self.d.msg("MSG_CANTSAVE", path, e.strerror) + "\n")
            return "cmd"
        self.out(self.d.msg("MSG_SAVED", path) + "\n")
        return "cmd"

    def restore_game(self):
        path = self.save_filename()
        try:
            with open(path, encoding="utf-8") as f:
                state = json.load(f)
            if state.get("version") != SAVE_VERSION:
                raise ValueError
            new = {fld: state[fld] for fld in self.STATE_FIELDS}
            objs = {int(k): list(v) for k, v in state["objs"].items()}
        except OSError as e:
            self.out(self.d.msg("MSG_CANTREAD", path, e.strerror) + "\n")
            return "cmd"
        except (ValueError, KeyError, TypeError, AttributeError):
            self.out(self.d.msg("MSG_NOTSAVE", path) + "\n")
            return "cmd"
        for fld, val in new.items():
            setattr(self, fld, val)
        self.objs = objs
        self.out(self.d.msg("MSG_RESTORED", path) + "\n")
        txt = self.d.ltext.get(self.loc)    # mostra onde o jogador está
        if txt:
            self.show(txt)
        self.l = self.j = self.loc
        return "prompt"

    # -------------------------------------------- laço principal ----
    def run(self):
        while True:
            self.init_state()
            try:
                self.yes(65, 1, 0)       # rótulo 1
                self.l = self.loc = 1
                step = "arrive"
                while True:
                    step = getattr(self, "s_" + step)()
            except GameRestart:
                continue

    # ============================ MOVIMENTO ==============================
    def s_arrive(self):                  # 2 / 73 / 74
        for i in range(1, 4):
            if self.odloc[i] == self.l and self.dseen[i]:
                self.l = self.loc
                self.speak(2)            # um anão bloqueia o caminho
                break
        self.loc = self.l
        self.dwarves()
        return "describe"

    def dwarves(self):                   # 60-83 "DWARF STUFF"
        if self.idwarf == 0:
            if self.loc == 15:
                self.idwarf = 1
            return
        if self.idwarf == 1:
            if self.ran() > 0.05:
                return
            self.idwarf = 2
            for i in range(1, 4):
                self.dloc[i] = self.odloc[i] = self.dseen[i] = 0
            self.speak(3)                # o anão atira o machado e foge
            self.put(self.loc, AXE)
            self.iplace[AXE] = self.loc
            return

        self.idwarf += 1
        attack = dtot = stick = 0
        for i in range(1, 4):
            n = 2 * i + self.idwarf
            if n < 8:
                continue
            if n > 23 and self.dseen[i] == 0:
                continue
            self.odloc[i] = self.dloc[i]
            if not (self.dseen[i] and self.loc > 14):
                # CORREÇÃO: fora de 1..15 o original lia fora do vetor DTRAV
                idx = n - 8
                self.dloc[i] = DTRAV[idx] if 1 <= idx < len(DTRAV) else 0
                self.dseen[i] = 0
                if self.dloc[i] != self.loc and self.odloc[i] != self.loc:
                    continue
            self.dseen[i] = 1            # 65: o anão segue o jogador
            self.dloc[i] = self.loc
            dtot += 1
            if self.odloc[i] != self.dloc[i]:
                continue
            attack += 1
            if self.ran() < 0.1:
                stick += 1

        if dtot == 0:
            return
        if dtot == 1:
            self.speak(4)
        else:
            self.out(self.d.msg("MSG_DWARVES", dtot) + "\n")
        if attack == 0:
            return
        if attack == 1:
            self.speak(5)
            self.speak(52 + stick)
            if stick == 0:
                return
        else:
            self.out(self.d.msg("MSG_KNIVES", attack) + "\n")
            if stick == 0:
                self.speak(7)
                return
            if stick == 1:
                self.speak(6)
            else:
                self.out(self.d.msg("MSG_GETYOU", stick) + "\n")
        self.pause("MSG_GAMESOVER")         # 83: depois o jogo segue (GOTO 71)

    def s_describe(self):                # 71 / 4 / 7
        l = self.l
        txt = self.d.stext.get(l)
        if self.abb[l] == 0 or not txt:
            txt = self.d.ltext.get(l)
        if txt:
            self.show(txt)
        if self.cond[l] == 2:
            return "travel"              # sala de mensagem: anda sozinho
        if self.loc == 33 and self.ran() < 0.25:
            self.speak(8)                # voz oca diz 'PLUGH'
        self.j = l
        return "prompt"

    def s_travel(self):                  # 8 / 9 / 10 / 11 / 19
        routes = self.d.travel.get(self.loc)
        if not routes:
            if self.cond[self.loc] == 2:
                # CORREÇÃO: a sala 26 (morte) não tem saída e o original
                # entrava em laço infinito; tratamos como fim de jogo.
                self.pause("MSG_GAMEOVER")
                raise GameRestart
            self.speak(13)               # 19
            self.l = self.loc
            if self.ifirst == 0:
                self.speak(14)
            return self.go()
        k = self.k
        if k == 57:                      # LOOK
            return self.look()
        if k == 67:                      # CAVE
            return self.cave()
        if k == 8:                       # BACK -> 12
            self.l, self.lold = self.lold, self.l
            return self.go()
        self.lold = self.l
        for dest, kw in routes:
            if kw == 1 or kw == k:
                self.l = dest
                return self.go()
        # 11: não há caminho nessa direção
        jspk = 12
        if 43 <= k <= 46 or k in (29, 30):
            jspk = 9
        if k in (7, 8, 36, 37, 68):
            jspk = 10
        if k in (11, 19):
            jspk = 11
        if self.jverb == 1:
            jspk = 59
        if k == 48:
            jspk = 42
        if k == 17:
            jspk = 80
        self.speak(jspk)
        return "arrive"

    def look(self):                      # 32
        if self.idetal < 3:
            self.speak(15)
        self.idetal += 1
        self.l = self.loc
        self.abb[self.l] = 0
        return "arrive"

    def cave(self):                      # 40
        self.speak(57 if self.loc < 8 else 58)
        self.l = self.loc
        return "arrive"

    def go(self):                        # 21: destinos especiais >= 300
        l = self.l
        if l < 300:
            return "arrive"
        p = self.prop
        if l == 300:                     # 22: floresta aleatória
            self.l = 5 if self.ran() > 0.5 else 6
        elif l == 301:                   # 23: entrar pela grade
            self.l = 9 if p[GRATE] else 23
        elif l == 302:                   # 24: sair pela grade (sem
            self.l = 8 if p[GRATE] else 9   # mensagem se trancada; assim
                                            # no original)
        elif l == 303:                   # 25: descer com o ouro = queda
            self.l = 15 if self.iplace[NUGGET] != -1 else 20
        elif l == 304:                   # 26: subir com o ouro
            self.l = 14 if self.iplace[NUGGET] != -1 else 22
        elif l == 305:                   # 31
            self.pause("MSG_GAMEOVER")
            raise GameRestart
        elif l == 306:                   # 27: ponte de cristal
            self.l = 27 if p[FISSURE] else 31
        elif l in (307, 308, 309):       # 28-30: cobra
            self.l = (28, 29, 30)[l - 307] if p[SNAKE] else 32
        elif l == 310:                   # 33: depressão
            self.l = 8 if p[GRATE] else 9
        elif l == 311:                   # 34
            if self.ran() > 0.2:
                return self.crawled(65)
            self.l = 68
        elif l == 312:                   # 36
            if self.ran() > 0.2:
                return self.crawled(65)
            self.l = 70 if self.ran() > 0.5 else 39
        elif l == 313:                   # 37
            self.l = 66
            if self.ran() > 0.4:
                return self.crawled(66)
            self.l = 72 if self.ran() > 0.25 else 71
        elif l == 314:
            # CORREÇÃO: o GOTO computado do original só tinha 14 alvos; o
            # destino 314 caía fora e levava à "sala 314". O rótulo 39,
            # nunca alcançado, é claramente o que se pretendia.
            self.l = 66
            if self.ran() > 0.2:
                return self.crawled(66)
            self.l = 77
        return "arrive"

    def crawled(self, room):             # 35 / 38
        self.l = room
        self.speak(56)
        return "arrive"

    # ========================= ENTRADA DE COMANDOS =======================
    def s_prompt(self):                  # 2000-2001
        j = self.j
        self.ltrubl = 0
        self.loc = j
        self.abb[j] = (self.abb[j] + 1) % 5
        self.idark = 0
        if self.cond[j] % 2 != 1:
            if not (self.here_or_carried(LAMP) and self.prop[LAMP] == 1):
                self.speak(16)           # escuridão total
                self.idark = 1
        return "objects"

    def s_objects(self):                 # 2003-2008
        for i in self.objs_at(self.loc):
            if i in (STEPS, STEPS_DOME) and self.iplace[NUGGET] == -1:
                continue                 # com o ouro, os degraus somem
            ilk = i + 100 if self.prop[i] else i
            txt = self.d.btext.get(ilk)
            if txt:
                self.show(txt)
        return "cmd"

    def s_cmd(self):                     # 2011
        self.jverb = self.jobj = self.twowds = 0
        return "read"

    def s_read(self):                    # 2020
        (self.twowds, self.a, self.wd2,
         self.a_disp, self.wd2_disp) = self.getin()
        if self.a in self.d.words("SAVEWORDS"):     # EXTENSÃO
            return self.save_game()
        if self.a in self.d.words("RESTOREWORDS"):
            return self.restore_game()
        self.k = 70
        enter = self.a in self.d.words("ENTERWORDS")
        if enter and self.wd2 in self.d.words("STREAMWORDS"):
            self.speak(70)               # pés molhados
            return "cmd"
        if enter and self.twowds:               # 2012
            self.a, self.a_disp, self.twowds = self.wd2, self.wd2_disp, 0
        return "parse"

    def s_parse(self):                   # 2021
        if self.a in self.d.words("WESTWORD"):
            self.iwest += 1
            if self.iwest == 10:
                self.speak(17)
        return "lookup"

    def s_lookup(self):                  # 2023 / 2025
        code = self.d.vocab.get(self.a)
        if code is None:
            return "unknown"
        self.k = code % 1000
        return ("motion", "object", "verb", "special")[code // 1000]

    def s_second(self):                  # 2028: processa a 2ª palavra
        self.a, self.a_disp, self.twowds = self.wd2, self.wd2_disp, 0
        return "lookup"

    def s_special(self):                 # 2010: palavra = mensagem
        self.speak(self.k)
        return "cmd"

    def s_motion(self):                  # 5014 / 5017
        if self.idark and self.ran() <= 0.25:
            self.speak(23)               # caiu num poço
            self.pause("MSG_GAMEOVER")
            return "cmd"                 # (o original continua o jogo)
        return "travel"

    def s_object(self):                  # 5000
        k = self.k
        self.jobj = k
        if self.twowds:
            return "second"
        if self.here_or_carried(k):      # 5004
            if self.jverb:
                return "dispatch"
            self.out(self.d.msg("MSG_WHATDO", self.echo_word()) + "\n")
            return "read"
        if k == GRATE:
            if self.loc in (1, 4, 7):    # 5098
                self.k = 49
                return "motion"
            if 9 < self.loc < 15:        # 5097
                self.k = 50
                return "motion"
        self.out(self.d.msg("MSG_SEENO", self.echo_word()) + "\n")
        return "cmd"

    def s_verb(self):                    # 2026
        self.jverb = self.k
        self.jspk = JSPKT[self.jverb]
        if self.twowds:
            return "second"
        if self.jobj == 0:
            return "intrans"
        return "dispatch"

    def s_dispatch(self):                # 2027
        return DISPATCH[self.jverb]

    def s_intrans(self):                 # 2036
        return INTRANS[self.jverb]

    def s_unknown(self):                 # 3000: palavra desconhecida
        jspk = 60
        if self.ran() > 0.8:
            jspk = 61
        if self.ran() > 0.8:
            jspk = 13
        self.speak(jspk)
        self.ltrubl += 1
        if self.ltrubl != 3:
            return "read"
        # na 3ª palavra incompreendida na mesma sala, oferece uma dica
        loc, ip = self.loc, self.iplace
        if loc == 13 and ip[BIRD] == 13 and ip[ROD] == -1:
            yea = self.yes(18, 19, 54)
        elif loc == 19 and self.prop[SNAKE] == 0 and ip[BIRD] != -1:
            yea = self.yes(20, 21, 54)
        elif loc == 8 and self.prop[GRATE] == 0:
            yea = self.yes(62, 63, 54)
        else:                            # 2035
            if self.here_or_carried(ROD) and self.jobj == ROD:
                self.speak(22)
            return "read"
        return "cmd" if yea == 0 else "read"

    def s_what(self):                    # 5062 / 5333
        self.out(self.d.msg("MSG_WHAT", self.echo_word()) + "\n")
        return "read"

    def s_ok(self):                      # 2009
        self.speak(54)
        return "cmd"

    def s_say(self):                     # 5200
        self.speak(self.jspk)
        return "cmd"

    # ============================== VERBOS ===============================
    def s_take_any(self):                # 2037: TAKE sem objeto
        objs = self.objs_at(self.loc)
        if len(objs) != 1 or any(self.dseen[1:]):
            return "what"
        self.jobj = objs[0]
        return "dispatch"

    def s_carry(self):                   # 9000 CARRY
        o, loc = self.jobj, self.loc
        if o == KNIFE:
            return "ok"
        if self.iplace[o] != loc:
            return "say"                 # já está carregando
        if self.ifixed[o]:
            self.speak(25)
            return "cmd"
        if o == BIRD:
            if self.iplace[ROD] == -1:
                self.speak(26)           # o bastão assusta o pássaro
                return "cmd"
            if not self.here_or_carried(CAGE):
                self.speak(27)
                return "cmd"
        self.iplace[o] = -1
        self.remove(loc, o)
        return "ok"

    def s_drop(self):                    # 5066 DISCARD
        o, loc = self.jobj, self.loc
        if o == KNIFE:
            return "ok"
        if self.iplace[o] != -1:
            return "say"                 # não está carregando
        if o == BIRD and loc == 19 and self.prop[SNAKE] != 1:
            self.speak(30)               # o pássaro espanta a cobra
            self.prop[SNAKE] = 1
        else:
            self.speak(54)
        self.put(loc, o)                 # 5160
        self.iplace[o] = loc
        return "cmd"

    def s_lock_noobj(self):              # 9403
        if self.loc in (8, 9):
            self.jobj = GRATE
            return "dispatch"
        self.speak(28)
        return "cmd"

    def s_lock(self):                    # 5031 LOCK / UNLOCK
        if not self.here_or_carried(KEYS):
            return "say"                 # sem chaves
        o = self.jobj
        if o == CAGE:
            self.speak(32)
        elif o == KEYS:
            self.speak(55)
        elif o != GRATE:
            self.speak(33)
        elif self.jverb == 4:            # UNLOCK
            if self.prop[GRATE] == 0:
                self.speak(37)
                self.prop[GRATE] = self.prop[GRATE_BELOW] = 1
            else:
                self.speak(36)
        else:                            # LOCK
            if self.prop[GRATE] != 0:
                self.speak(35)
                self.prop[GRATE] = self.prop[GRATE_BELOW] = 0
            else:
                self.speak(34)
        return "cmd"

    def s_light(self):                   # 9404
        if not self.here_or_carried(LAMP):
            return "say"
        self.prop[LAMP] = 1
        self.idark = 0
        self.speak(39)
        return "cmd"

    def s_off(self):                     # 9406
        if not self.here_or_carried(LAMP):
            return "say"
        self.prop[LAMP] = 0
        self.speak(40)
        return "cmd"

    def s_strike(self):                  # 5081
        if self.jobj != FISSURE:
            return "say"
        self.prop[FISSURE] = 1           # surge a ponte de cristal
        return "objects"

    def s_attack(self):                  # 5300
        for i in range(1, 4):
            if self.dseen[i]:            # 5307
                if self.ran() > 0.4:
                    self.speak(48)
                else:
                    self.dseen[i] = self.odloc[i] = self.dloc[i] = 0
                    self.speak(47)
                # 5311: passa a vez com a palavra NULL (21); como no
                # original, isso também mostra a mensagem 12.
                self.k = 21
                return "motion"
        if self.jobj == 0:
            return "what"
        if self.jobj == SNAKE:
            return "say"
        if self.jobj == BIRD:            # 5302
            self.speak(45)
            self.iplace[BIRD] = 300
            self.remove(self.loc, BIRD)
            return "ok"
        self.speak(44)
        return "cmd"

    def s_eat(self):                     # 5502
        if (not self.here_or_carried(FOOD) or self.prop[FOOD]
                or self.jobj != FOOD):
            return "say"
        self.prop[FOOD] = 1
        self.jspk = 72
        return "say"

    def s_drink(self):                   # 5504
        if (not self.here_or_carried(WATER) or self.prop[WATER]
                or self.jobj != WATER):
            return "say"
        self.prop[WATER] = 1
        self.jspk = 74
        return "say"

    def s_rub(self):                     # 5505
        if self.jobj != LAMP:
            self.jspk = 76
        return "say"

    def s_pour(self):                    # 5506 (esvazia a garrafa mesmo
        if self.jobj != WATER:           # com outro objeto, como no original)
            self.jspk = 78
        self.prop[WATER] = 1
        return "say"


# =========================================================================
def find_datafile(arg):
    if arg:
        return arg
    here = os.path.dirname(os.path.abspath(__file__))
    # sem argumento (ex.: no Pydroid, no Android) usa o 1º que existir;
    # se só houver o arquivo em português, o jogo abre em português
    for name in ("adventure.dat", "adventure.dat.txt",
                 "77-03-31_adventure.dat.txt", "adventure_pt.dat"):
        p = os.path.join(here, name)
        if os.path.exists(p):
            return p
    sys.exit("Arquivo de dados não encontrado. Uso: adventure.py adventure.dat")


def main():
    ap = argparse.ArgumentParser(description="ADVENTURE (FORTRAN, 1977) em Python")
    ap.add_argument("datafile", nargs="?", help="arquivo de dados (adventure.dat)")
    ap.add_argument("--seed", type=int, help="semente do gerador aleatório")
    args = ap.parse_args()
    data = GameData(find_datafile(args.datafile))
    try:
        Adventure(data, random.Random(args.seed)).run()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
