"""Joga a mesma sequência de comandos na versão Python e no .COM (emulado)
e compara o texto palavra por palavra.

    compare.py ../python/adventure_pt.dat build/ADVPT.COM "N|PREDIO|PEGAR CHAVES"

Só vale até os anões aparecerem (sala 15 em diante), porque o sorteio das
duas versões é diferente.
"""
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import MSX
ADVENTURE_PY = os.path.join(HERE, '..', '..', 'python', 'adventure.py')
cmds = sys.argv[3].split('|')
dat, com = sys.argv[1], sys.argv[2]
py = subprocess.run([sys.executable, '-I', ADVENTURE_PY, dat, '--seed', '1'],
                    input='\n'.join(cmds) + '\n', capture_output=True, text=True).stdout
msx = '\n'.join(MSX(open(com, 'rb').read(), 1, '\r'.join(cmds) + '\r', tempfile.mkdtemp()).run())
def words(t, echo):
    t = re.sub(r'<<[^>]*>>', ' ', t)
    t = t.split('INSTRUÇÕES?', 1)[-1] if 'INSTRUÇÕES?' in t else t.split('INSTRUCTIONS?', 1)[-1]
    if echo:   # MSX: a linha do comando aparece na tela
        t = re.sub(r'(^|\n)> ?[^\n]*', '\n', t)
    else:      # Python: o prompt fica grudado no texto
        t = t.replace('> ', ' ')
    return t.split()
a, b = words(py, False), words(msx, True)
if a == b:
    print(f'IGUAIS: {len(a)} palavras')
    sys.exit(0)
else:
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            print('DIFERENÇA na palavra', i, ':', ' '.join(a[i-8:i+8]), '|||', ' '.join(b[i-8:i+8])); break
    else:
        print('tamanhos diferentes', len(a), len(b)); print(' '.join(a[-20:])); print(' '.join(b[-20:]))
    sys.exit(1)
