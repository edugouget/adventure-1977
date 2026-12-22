#!/bin/sh
# Compila ADVPT.COM (português) e ADVEN.COM (inglês) com o SDCC.
set -e
cd "$(dirname "$0")"
mkdir -p build
python3 gendata.py ../python/adventure_pt.dat pt > build/data_pt.c
python3 gendata.py ../python/adventure.dat en > build/data_en.c
sdasz80 -g -o build/crt0.rel crt0.s
sdasz80 -g -o build/msx.rel msx.s
CFLAGS="-mz80 --opt-code-size --max-allocs-per-node 20000 -I."
sdcc $CFLAGS -c adv.c -o build/adv.rel
for lang in pt en; do
  sdcc $CFLAGS -c build/data_$lang.c -o build/data_$lang.rel
  sdcc -mz80 --no-std-crt0 --code-loc 0x0110 --data-loc 0 \
       -o build/adv_$lang.ihx build/crt0.rel build/msx.rel build/adv.rel \
       build/data_$lang.rel
  python3 ihx2com.py build/adv_$lang.ihx build/ADV$(echo $lang | tr a-z A-Z).COM
done
