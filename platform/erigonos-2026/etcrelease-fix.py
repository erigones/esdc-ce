#!/usr/bin/env python3
"""etcrelease-fix.py — build_etcrelease tollera repo git senza metadati.

Nel bundle alcuni progetti hanno una directory .git ma nessun remote/commit:
`git config remote.origin.url` e `git rev-parse HEAD` falliscono e lo script
esce con "failed to get git origin url", facendo fallire build_live su
output/gitstatus.json. Qui la condizione "non e' un repo git" viene estesa a
"non ha i metadati che ci servono", cosi' si usa il ramo di fallback che
scrive l'entry con il warning.

Idempotente.
"""
import sys

BR = "/data/erigonos-2026/smartos-live/tools/build_etcrelease"

OLD = "\tif [[ ! -d .git ]]; then\n"
NEW = ("\tif [[ ! -d .git ]] ||\n"
       "\t    ! git config remote.origin.url >/dev/null 2>&1 ||\n"
       "\t    ! git rev-parse --verify -q HEAD >/dev/null 2>&1; then\n")

try:
    with open(BR) as f:
        src = f.read()
except OSError as e:
    sys.exit("etcrelease-fix: %s" % e)

if NEW in src:
    print("etcrelease-fix: gia' applicata")
elif src.count(OLD) == 1:
    with open(BR, "w") as f:
        f.write(src.replace(OLD, NEW))
    print("etcrelease-fix: patch applicata")
else:
    print("etcrelease-fix: ATTENZIONE, %d occorrenze del blocco" %
          src.count(OLD))
    sys.exit(1)
