#!/usr/bin/env python3
#Pydroid run tkinter
"""
ADVENTURE com interface gráfica no estilo dos jogos da LucasArts (SCUMM).

Uso:
    python3 adventure_gui.py [arquivo.dat] [--seed N]
    python3 adventure_gui.py adventure_pt.dat        # em português

Requer adventure.py na mesma pasta e o tkinter (já vem com o Python no
Windows e no macOS; no Linux: sudo apt install python3-tk).

Como jogar:
  * Clique num VERBO e depois num item de AQUI ou do INVENTÁRIO
    ("Pegar" + "Lâmpada"). A frase sendo montada aparece em roxo.
  * Clicar duas vezes no mesmo verbo (ou em ▶) executa o verbo sozinho,
    como digitar só ATACAR ou ACENDER no original.
  * Clicar num item sem verbo: um lugar leva até ele; um objeto pergunta
    o que fazer com ele (e o próximo verbo se aplica a ele).
  * A rosa dos ventos move nas direções; ela mostra todas as direções
    sempre, para não revelar quais saídas existem.
  * AQUI lista os lugares e coisas citados na descrição da sala, como
    os pontos clicáveis de uma cena da LucasArts.
  * DIZER aceita qualquer comando digitado: palavras mágicas, por exemplo.
  * Botão direito do mouse cancela o verbo escolhido.

O jogo em si é o motor de adventure.py, sem alterações: a interface só
monta frases de 1 ou 2 palavras e as envia ao parser original.
"""

import argparse
import queue
import random
import re
import sys
import threading

import adventure as A

# Palavras de movimento que não viram "pontos clicáveis": direções (já
# estão na rosa dos ventos), verbos de movimento (pular, rastejar,
# atravessar...), adjetivos e palavras genéricas.
NOT_HOTSPOT = {3, 7, 8, 11, 17, 19, 21, 22, 24, 26, 29, 30, 36, 37, 39,
               40, 41, 42, 43, 44, 45, 46, 54, 56, 60, 62, 63, 64, 66, 68,
               69,
               1017, 1018, 3049, 3079}


# =========================================================================
#  Lógica da interface (sem tkinter; testável sozinha)
# =========================================================================
def label(word):
    """PRÉDIO -> Prédio; IR PARA -> Ir para."""
    return word[:1].upper() + word[1:].lower()


def scene(game):
    """Fotografia do que o jogador pode clicar agora. Roda na thread do
    motor, no momento em que ele pede um comando."""
    d, loc = game.d, game.loc
    carried = {i for i in range(1, 101) if game.iplace[i] == -1}

    # textos visíveis: descrição da sala + descrições dos objetos
    texts = list(d.ltext.get(loc, []))
    for i in game.objs_at(loc):
        if i in (A.STEPS, A.STEPS_DOME) and game.iplace[A.NUGGET] == -1:
            continue
        ilk = i + 100 if game.prop[i] else i
        texts += d.btext.get(ilk, [])

    hotspots, seen = [], set()
    for tok in re.findall(r"[^\W\d_]+", " ".join(texts)):
        if len(A.norm(tok)) < 3 or d.key(tok) in d.stopwords:
            continue
        code = d.vocab.get(d.key(tok))
        if code is None or code in NOT_HOTSPOT or code in seen:
            continue
        kind = {0: "place", 1: "object", 3: "special"}.get(code // 1000)
        if kind is None or (kind == "object" and code - 1000 in carried):
            continue
        seen.add(code)
        hotspots.append({"label": label(tok), "word": tok, "kind": kind,
                         "code": code})

    if any(game.dseen[i] and game.dloc[i] == loc for i in range(1, 4)):
        w = d.cfg["GUI_DWARF"]
        hotspots.append({"label": label(w), "word": w, "kind": "dwarf",
                         "code": 1017})

    names = dict(item.split("=", 1) for item in d.cfg["GUI_NAMES"].split())
    inventory = []
    for i in sorted(carried):
        w = names.get(str(i)) or d.first_word.get(1000 + i)
        if w:
            inventory.append({"label": label(w), "word": w,
                              "kind": "object", "code": 1000 + i})
    return {"loc": loc, "hotspots": hotspots, "inventory": inventory}


def compose(cfg, verb, item, loc):
    """Monta o comando (texto) a partir do verbo escolhido e do item.
    verb: None ou {"kind": "goto"|"look"|"verb", "word": ...}
    item: None (verbo sozinho) ou um item de scene()."""
    look = cfg["GUI_LOOK"]
    if item is None:                          # verbo sozinho
        if verb is None or verb["kind"] == "goto":
            return None
        return verb["word"]
    if item["kind"] == "dwarf":
        # o original só ataca anões com o verbo sozinho (ATTACK DWARF
        # responde "I SEE NO DWARF HERE")
        if verb is None or verb["kind"] in ("goto", "look"):
            return look
        return verb["word"]
    if verb is None or verb["kind"] == "goto":
        return item["word"]
    if verb["kind"] == "look":
        return item["word"] if item["kind"] == "special" else look
    if item["code"] == 1000 + A.GRATE and loc == 9:
        # sob a grade o objeto GRATE não está "aqui" para o parser; o
        # original só destranca daqui com ABRIR/FECHAR sozinho (9403)
        return verb["word"]
    return f'{verb["word"]} {item["word"]}'


class GuiAdventure(A.Adventure):
    """O motor original, com a E/S trocada por filas entre threads."""

    def __init__(self, data, rng):
        super().__init__(data, rng)
        self.events = queue.Queue()      # motor -> interface
        self.commands = queue.Queue()    # interface -> motor

    def out(self, text=""):
        self.events.put(("text", text))

    def ask(self, prompt, kind):
        snap = scene(self) if kind == "cmd" else None
        self.events.put(("ask", kind, snap))
        return self.commands.get()

    def start(self):
        def run():
            try:
                self.run()
            except SystemExit:
                pass
            self.events.put(("quit",))
        threading.Thread(target=run, daemon=True).start()


# =========================================================================
#  Janela (tkinter)
# =========================================================================
BG = "#000000"
FG_TEXT = "#e0e0e0"
FG_CMD = "#808080"
FG_VERB = "#3ccf4e"
FG_HOVER = "#ffe74c"
FG_SENTENCE = "#d65cff"
FG_ITEM = "#5ad7ff"
FG_DIM = "#3a3a3a"
FG_HEAD = "#9a9a9a"

# Tamanhos de fonte (em pontos). Ajuste aqui se ficar grande ou pequeno.
FONT_TEXT = 10      # texto do jogo        (era 12)
FONT_UI = 10        # verbos, bússola, itens (era 12)
FONT_SMALL = 9      # títulos e rodapé       (era 10)


class App:
    def __init__(self, game):
        import tkinter as tk
        import tkinter.font as tkfont
        self.tk = tk
        self.game = game
        self.cfg = game.d.cfg
        self.mode = "busy"
        self.verb = None
        self.snap = {"loc": 1, "hotspots": [], "inventory": []}

        root = self.root = tk.Tk()
        root.title(self.cfg["GUI_TITLE"])
        root.configure(bg=BG)
        # cabe na tela (no celular a tela é menor que 980x720)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(980, sw)}x{min(720, sh)}")
        self.wide = None

        mono = tkfont.nametofont("TkFixedFont").copy()
        mono.configure(size=FONT_TEXT)
        self.f_ui = tkfont.Font(family="Helvetica", size=FONT_UI, weight="bold")
        self.f_small = tkfont.Font(family="Helvetica", size=FONT_SMALL,
                                   weight="bold")

        # --- texto do jogo ---------------------------------------------
        top = tk.Frame(root, bg=BG)
        self.text = tk.Text(top, bg=BG, fg=FG_TEXT, font=mono, wrap="word",
                            height=6, width=40,
                            bd=0, highlightthickness=0, padx=6, pady=4,
                            state="disabled", cursor="arrow")
        sb = tk.Scrollbar(top, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("cmd", foreground=FG_CMD)

        # --- linha da frase --------------------------------------------
        self.sentence_bar = tk.Frame(root, bg=BG)

        # --- painel: verbos | bússola | aqui | inventário ---------------
        panel = tk.Frame(root, bg=BG)

        verbs_f = tk.Frame(panel, bg=BG)
        verbs_f.grid(row=0, column=0, sticky="nw", padx=(0, 18))
        verbs = [{"kind": "goto", "word": self.cfg["GUI_GOTO"]},
                 {"kind": "look", "word": self.cfg["GUI_LOOK"]}]
        verbs += [{"kind": "verb", "word": w}
                  for w in self.cfg["GUI_VERBS"].split()]
        for n, v in enumerate(verbs):
            self.clickable(verbs_f, label(v["word"]), FG_VERB,
                           lambda v=v: self.on_verb(v), font=self.f_ui
                           ).grid(row=n // 3, column=n % 3, sticky="w",
                                  padx=6, pady=2)

        comp_f = tk.Frame(panel, bg=BG)
        comp_f.grid(row=0, column=1, sticky="n", padx=(0, 18))
        dirs = self.cfg["GUI_COMPASS"].split()
        cells = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)]
        for (r, c), w in zip(cells, dirs):
            self.clickable(comp_f, w, FG_VERB, lambda w=w: self.send(w),
                           font=self.f_ui, width=3
                           ).grid(row=r, column=c, padx=2, pady=2)
        tk.Label(comp_f, text="✦", bg=BG, fg=FG_DIM, font=self.f_ui
                 ).grid(row=1, column=1)
        moves = tk.Frame(comp_f, bg=BG)
        moves.grid(row=3, column=0, columnspan=3, pady=(6, 0))
        for n, w in enumerate(self.cfg["GUI_MOVES"].split()):
            self.clickable(moves, label(w), FG_VERB, lambda w=w: self.send(w),
                           font=self.f_small
                           ).grid(row=n // 2, column=n % 2, padx=4, pady=1)

        here_col, self.here_f = self.item_column(panel, self.cfg["GUI_HERE"], 2)
        inv_col, self.inv_f = self.item_column(panel, self.cfg["GUI_INV"], 3)
        self.panel_parts = [verbs_f, comp_f, here_col, inv_col]

        # --- barra inferior: DIZER, salvar, restaurar, ajuda ---------------
        bottom = tk.Frame(root, bg=BG)
        tk.Label(bottom, text=label(self.cfg["GUI_SAY"]) + ":", bg=BG,
                 fg=FG_HEAD, font=self.f_small).pack(side="left")
        self.entry = tk.Entry(bottom, bg="#111111", fg=FG_TEXT,
                              insertbackground=FG_TEXT, font=mono,
                              relief="flat", width=28)
        self.entry.pack(side="left", padx=6)
        self.entry.bind("<Return>", lambda e: self.on_say())
        self.clickable(bottom, "OK", FG_VERB, self.on_say,
                       font=self.f_small).pack(side="left")
        for key in ("GUI_HELP", "GUI_RESTORE", "GUI_SAVE"):
            w = self.cfg[key]
            self.clickable(bottom, label(w), FG_HEAD,
                           lambda w=w: self.send(w), font=self.f_small
                           ).pack(side="right", padx=8)

        # Ordem de encaixe: de baixo para cima. Se faltar espaço, quem
        # encolhe é o texto (encaixado por último), não os controles.
        bottom.pack(side="bottom", fill="x", padx=10, pady=(4, 10))
        panel.pack(side="bottom", fill="x", padx=10, pady=4)
        self.sentence_bar.pack(side="bottom", fill="x", padx=10, pady=4)
        top.pack(side="top", fill="both", expand=True, padx=10, pady=(10, 4))
        root.bind("<Configure>", self.relayout)

        root.bind("<Button-3>", lambda e: self.set_verb(None))
        root.bind("<Button-2>", lambda e: self.set_verb(None))   # macOS
        self.render_sentence()
        root.after(0, game.start)
        root.after(30, self.poll)

    # ------------------------------------------------------- widgets ----
    def clickable(self, parent, text, fg, command, font=None, width=None):
        """Texto clicável (como os verbos da LucasArts), sem visual de
        botão do sistema."""
        lab = self.tk.Label(parent, text=text, bg=BG, fg=fg, cursor="hand2",
                            font=font or self.f_ui, anchor="w")
        if width:
            lab.configure(width=width, anchor="center")
        lab.bind("<Button-1>", lambda e: command())
        lab.bind("<Enter>", lambda e: lab.configure(fg=FG_HOVER))
        lab.bind("<Leave>", lambda e: lab.configure(fg=fg))
        return lab

    def item_column(self, panel, title, col):
        f = self.tk.Frame(panel, bg=BG)
        f.grid(row=0, column=col, sticky="nw", padx=(0, 12))
        self.tk.Label(f, text=title, bg=BG, fg=FG_HEAD, font=self.f_small
                      ).pack(anchor="w")
        body = self.tk.Frame(f, bg=BG)
        body.pack(anchor="w")
        return f, body

    def relayout(self, event=None):
        """Tela larga: verbos | bússola | aqui | inventário numa linha.
        Tela estreita (celular): aqui e inventário descem para uma 2ª linha."""
        if event is not None and event.widget is not self.root:
            return
        self.root.update_idletasks()
        need = sum(p.winfo_reqwidth() for p in self.panel_parts) + 100
        wide = self.root.winfo_width() >= need
        if wide == self.wide:
            return
        self.wide = wide
        cells = ([(0, 0), (0, 1), (0, 2), (0, 3)] if wide
                 else [(0, 0), (0, 1), (1, 0), (1, 1)])
        for part, (r, c) in zip(self.panel_parts, cells):
            part.grid_configure(row=r, column=c, pady=(0 if r == 0 else 8, 0))

    def fill_items(self, frame, items):
        for w in frame.winfo_children():
            w.destroy()
        for n, it in enumerate(items):
            lab = self.clickable(frame, it["label"], FG_ITEM,
                                 lambda it=it: self.on_item(it))
            lab.bind("<Enter>", lambda e, it=it, lab=lab: (
                lab.configure(fg=FG_HOVER), self.render_sentence(it)))
            lab.bind("<Leave>", lambda e, lab=lab: (
                lab.configure(fg=FG_ITEM), self.render_sentence()))
            lab.grid(row=n // 2, column=n % 2, sticky="w", padx=4, pady=1)
        self.wide = None                 # o conteúdo mudou de largura
        self.relayout()

    # ------------------------------------------------- linha da frase --
    def render_sentence(self, hover=None):
        bar = self.sentence_bar
        for w in bar.winfo_children():
            w.destroy()
        tk = self.tk
        if self.mode in ("yesno", "pause"):
            if self.mode == "yesno":
                opts = [(self.cfg["GUI_YES"], self.cfg["GUI_YES"]),
                        (self.cfg["GUI_NO"], self.cfg["GUI_NO"])]
            else:
                opts = [(self.cfg["GUI_CONTINUE"], ""),
                        (self.cfg["GUI_QUIT"], self.cfg["PAUSEEXIT"])]
            for text, value in opts:
                self.clickable(bar, label(text), FG_SENTENCE,
                               lambda v=value: self.send(v, echo=v or None)
                               ).pack(side="left", padx=(0, 24))
            return
        parts = []
        if self.verb:
            parts.append(label(self.verb["word"]))
        if hover:
            parts.append(hover["label"])
        tk.Label(bar, text=" ".join(parts) or " ", bg=BG, fg=FG_SENTENCE,
                 font=self.f_ui).pack(side="left")
        if self.verb and self.verb["kind"] != "goto":
            self.clickable(bar, "▶", FG_SENTENCE, self.on_run_verb
                           ).pack(side="left", padx=10)

    def set_verb(self, verb):
        self.verb = verb
        self.render_sentence()

    # -------------------------------------------------------- ações -----
    def on_verb(self, verb):
        if self.mode != "cmd":
            return
        if self.verb and self.verb["word"] == verb["word"]:
            self.on_run_verb()           # 2º clique: verbo sozinho
        else:
            self.set_verb(verb)

    def on_run_verb(self):
        cmd = compose(self.cfg, self.verb, None, self.snap["loc"])
        if cmd:
            self.send(cmd)

    def on_item(self, item):
        cmd = compose(self.cfg, self.verb, item, self.snap["loc"])
        if cmd:
            self.send(cmd)

    def on_say(self):
        text = self.entry.get().strip()
        if text and self.mode == "cmd":
            self.entry.delete(0, "end")
            self.send(text)

    def send(self, cmd, echo=True):
        if self.mode == "busy" or self.mode == "quit":
            return
        if self.mode == "cmd" and not cmd:
            return
        if echo:
            self.write("> " + (cmd if echo is True else echo).upper(), "cmd")
        self.mode = "busy"
        self.verb = None
        self.render_sentence()
        self.game.commands.put(cmd)

    # ------------------------------------------- mensagens do motor ----
    def write(self, line, tag=None):
        self.text.configure(state="normal")
        self.text.insert("end", line + "\n", tag or ())
        self.text.configure(state="disabled")
        self.text.see("end")

    def poll(self):
        try:
            while True:
                ev = self.game.events.get_nowait()
                if ev[0] == "text":
                    self.write(ev[1])
                elif ev[0] == "ask":
                    self.mode = ev[1]
                    if ev[2] is not None:
                        self.snap = ev[2]
                        self.fill_items(self.here_f, self.snap["hotspots"])
                        self.fill_items(self.inv_f, self.snap["inventory"])
                    self.render_sentence()
                elif ev[0] == "quit":
                    self.mode = "quit"
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        self.root.after(30, self.poll)

    def mainloop(self):
        self.root.mainloop()


def main():
    ap = argparse.ArgumentParser(description="ADVENTURE com interface gráfica")
    ap.add_argument("datafile", nargs="?", help="arquivo de dados")
    ap.add_argument("--seed", type=int, help="semente do gerador aleatório")
    args = ap.parse_args()
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("Este programa precisa do tkinter. No Linux: "
                 "sudo apt install python3-tk")
    data = A.GameData(A.find_datafile(args.datafile))
    App(GuiAdventure(data, random.Random(args.seed))).mainloop()


if __name__ == "__main__":
    main()
