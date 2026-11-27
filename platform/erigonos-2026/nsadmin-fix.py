#!/usr/bin/env python3
"""nsadmin-fix.py — rende tollerante la generazione di /etc/versions/build.

Nella tree ErigonOS il target `$(ROOTETCVERSIONSFILES)` di
projects/illumos/usr/src/cmd/nsadmin/Makefile esegue $BUILDVERSION_EXEC, che
interroga git (origin url) e, in un tree senza .git, esce con errore:
    build_etcrelease: failed to get git origin url
    json: error: input is not JSON ...
e fa fallire `dmake install` in cmd/nsadmin (e quindi tutta la world).

La patch scrive su un file temporaneo e, se il comando fallisce, lascia il file
esistente (vuoto) invece di propagare l'errore. Idempotente.
"""
import sys

MK = ("/data/erigonos-2026/smartos-live/projects/illumos/usr/src/cmd/"
      "nsadmin/Makefile")

OLD = "\t\t$$BUILDVERSION_EXEC >$(ROOTETCVERSIONSFILES) ; \\\n"
NEW = (
    "\t\tif $$BUILDVERSION_EXEC >$(ROOTETCVERSIONSFILES).tmp 2>/dev/null; then \\\n"
    "\t\t\tmv $(ROOTETCVERSIONSFILES).tmp $(ROOTETCVERSIONSFILES) ; \\\n"
    "\t\telse \\\n"
    "\t\t\trm -f $(ROOTETCVERSIONSFILES).tmp ; \\\n"
    "\t\t\ttouch $(ROOTETCVERSIONSFILES) ; \\\n"
    "\t\tfi ; \\\n"
)

try:
    with open(MK) as f:
        src = f.read()
except OSError as e:
    sys.exit("nsadmin-fix: %s" % e)

if NEW in src:
    print("nsadmin-fix: gia' applicata")
elif OLD in src:
    with open(MK, "w") as f:
        f.write(src.replace(OLD, NEW))
    print("nsadmin-fix: patch applicata a %s" % MK)
else:
    print("nsadmin-fix: ATTENZIONE, blocco non trovato in %s" % MK)
    sys.exit(1)
