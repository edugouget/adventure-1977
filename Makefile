# ADVENTURE (Crowther, 1977) -- tarefas do projeto
.PHONY: jogar jogar-en janela msx test test-python clean

jogar:          ## versão de terminal em português
	cd python && python3 adventure.py adventure_pt.dat

jogar-en:       ## versão de terminal em inglês (original)
	cd python && python3 adventure.py adventure.dat

janela:         ## interface estilo LucasArts (tkinter)
	cd python && python3 adventure_gui.py adventure_pt.dat

msx:            ## compila ADVPT.COM e ADVEN.COM e atualiza msx/dist
	cd msx && sh build.sh
	cp msx/build/ADVPT.COM msx/build/ADVEN.COM msx/dist/
	cd msx/dist && rm -f ADVENTURE.DSK && \
	  mformat -C -f 720 -v ADVENTURE -i ADVENTURE.DSK :: && \
	  mcopy -i ADVENTURE.DSK ADVPT.COM ADVEN.COM LEIAME.TXT ::

test:           ## todos os testes (os do MSX são pulados sem SDCC/z80)
	python3 -m unittest discover -s tests -v

test-python:    ## só os testes da versão Python
	python3 -m unittest tests.test_jogo.TestPython tests.test_jogo.TestInterfaceGrafica -v

clean:
	rm -rf msx/build python/__pycache__ tests/__pycache__ msx/test/__pycache__
