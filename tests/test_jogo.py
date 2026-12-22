"""
Testes do ADVENTURE. Rode da raiz do repositório:

    python3 -m unittest discover -s tests -v      (ou: make test)

- Python: partidas roteirizadas em português e em inglês.
- Interface gráfica: a lógica de verbos/objetos (sem abrir janela).
- MSX: compila os .COM e compara com a versão Python no emulador de Z80.
  Esses testes são pulados se faltar o SDCC ou o pacote `z80` (pip).
"""
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, "python")
MSX = os.path.join(ROOT, "msx")
sys.path.insert(0, PY)

import adventure as A          # noqa: E402


def play(datfile, commands, seed=3):
    """Roda a versão de terminal com os comandos e devolve a saída."""
    out = subprocess.run(
        [sys.executable, "-I", os.path.join(PY, "adventure.py"),
         os.path.join(PY, datfile), "--seed", str(seed)],
        input="\n".join(commands) + "\n", capture_output=True, text=True,
        cwd=tempfile.mkdtemp(), timeout=60)
    return out.stdout


WALK_PT = ["NÃO", "entrar no prédio", "pegar as chaves", "LÂMPADA", "PEGUE",
           "sair", "rio abaixo", "seguir o riacho", "jusante",
           "abrir a grade", "desça", "acender a lampada", "O",
           "pegar a gaiola", "O", "pegar o bastão", "O", "O",
           "largar o bastão", "pegar o pássaro", "O", "descer", "N",
           "soltar o pássaro"]

WALK_EN = ["NO", "BUILDING", "TAKE KEYS", "TAKE LAMP", "OUT", "DOWNSTREAM",
           "DOWNSTREAM", "DOWNSTREAM", "UNLOCK GRATE", "DOWN", "LIGHT LAMP",
           "W", "TAKE CAGE", "W", "TAKE ROD", "W", "W", "DROP ROD",
           "TAKE BIRD", "W", "DOWN", "N", "DROP BIRD"]


class TestPython(unittest.TestCase):
    def test_portugues_ate_a_cobra(self):
        out = play("adventure_pt.dat", WALK_PT)
        self.assertIn("A GRADE AGORA ESTÁ DESTRANCADA.", out)
        self.assertIn("SUA LÂMPADA AGORA ESTÁ ACESA.", out)
        self.assertIn("EXPULSA A COBRA", out)

    def test_ingles_ate_a_cobra(self):
        out = play("adventure.dat", WALK_EN)
        self.assertIn("THE GRATE IS NOW UNLOCKED.", out)
        self.assertIn("DRIVES THE SNAKE AWAY", out)

    def test_artigos_acentos_e_expressoes(self):
        out = play("adventure_pt.dat", ["N", "ENTRAR NO PRÉDIO",
                                        "PEGAR A LÂMPADA", "sair",
                                        "rio abaixo"])
        self.assertIn("DENTRO DE UM PRÉDIO", out)
        self.assertIn("OK", out)
        self.assertIn("NUM VALE DA FLORESTA", out)

    def test_salvar_e_restaurar(self):
        out = play("adventure_pt.dat", ["N", "PREDIO", "PEGAR CHAVES",
                                        "SALVAR TESTE", "SAIR",
                                        "RESTAURAR TESTE"])
        self.assertIn("PARTIDA GRAVADA EM", out)
        self.assertIn("PARTIDA RESTAURADA DE", out)

    def test_dados_completos(self):
        en = A.GameData(os.path.join(PY, "adventure.dat"))
        pt = A.GameData(os.path.join(PY, "adventure_pt.dat"))
        self.assertEqual(en.travel, pt.travel)
        for name in ("ltext", "stext", "btext", "rtext"):
            self.assertEqual(set(getattr(en, name)), set(getattr(pt, name)),
                             name)


class TestInterfaceGrafica(unittest.TestCase):
    def test_verbo_mais_objeto(self):
        import adventure_gui as G
        data = A.GameData(os.path.join(PY, "adventure_pt.dat"))
        g = G.GuiAdventure(data, random.Random(1))
        g.init_state()
        g.loc = 3
        snap = G.scene(g)
        labels = [h["label"] for h in snap["hotspots"]]
        self.assertIn("Chaves", labels)
        keys = next(h for h in snap["hotspots"] if h["label"] == "Chaves")
        verb = {"kind": "verb", "word": "PEGAR"}
        self.assertEqual(G.compose(data.cfg, verb, keys, 3), "PEGAR CHAVES")
        # sob a grade, ABRIR + Grade vira ABRIR sozinho (como no original)
        grade = {"word": "GRADE", "code": 1003, "kind": "object"}
        self.assertEqual(G.compose(data.cfg, {"kind": "verb",
                                              "word": "ABRIR"}, grade, 9),
                         "ABRIR")


def have_msx_tools():
    try:
        import z80  # noqa: F401
    except ImportError:
        return False
    return shutil.which("sdcc") is not None


@unittest.skipUnless(have_msx_tools(), "precisa do SDCC e do pacote z80")
class TestMSX(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["sh", "build.sh"], cwd=MSX, check=True,
                       capture_output=True, timeout=900)

    def compare(self, dat, com, cmds):
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(MSX, "test", "compare.py"),
             os.path.join(PY, dat), os.path.join(MSX, "build", com),
             "|".join(cmds)], capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_msx_igual_ao_python_pt(self):
        self.compare("adventure_pt.dat", "ADVPT.COM",
                     ["N", "ENTRAR NO PREDIO", "PEGAR AS CHAVES", "LAMPADA",
                      "PEGUE", "SAIR", "RIO ABAIXO", "JUSANTE", "JUSANTE",
                      "ABRIR A GRADE", "DESCA", "O", "ACENDER A LAMPADA",
                      "PEGAR A GAIOLA", "O", "PEGAR O BASTAO", "O", "O",
                      "OLHAR", "XYZZY", "XYZZY", "PLUGH"])

    def test_msx_igual_ao_python_en(self):
        self.compare("adventure.dat", "ADVEN.COM", WALK_EN[:18])

    def test_msx_80_colunas_e_disco(self):
        sys.path.insert(0, os.path.join(MSX, "test"))
        from harness import MSX as Emu
        disk = tempfile.mkdtemp()
        com = open(os.path.join(MSX, "build", "ADVPT.COM"), "rb").read()
        pc = Emu(com, 1, "N\rPREDIO\rSALVAR JOGO\rRESTAURAR JOGO\r", disk)
        out = "\n".join(pc.run())
        self.assertIn("MSX2 - 80 COLUNAS", out)
        self.assertIn("PARTIDA RESTAURADA DE JOGO.SAV", out)
        self.assertTrue(os.path.exists(os.path.join(disk, "JOGO.SAV")))
        self.assertEqual(pc.autowrap, 0)


if __name__ == "__main__":
    unittest.main()
