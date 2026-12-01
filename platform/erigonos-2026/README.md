# ErigonOS 2026 — build della piattaforma

Materiale per ricostruire la piattaforma **ErigonOS 2026** (`esdc_20261126T091550Z`),
rebase su SmartOS `release-20260903`. L'artefatto prodotto e le verifiche fatte
sono descritti nel documento `BUILD-erigonos-2026.md` consegnato con la build.

| Voce | Valore |
|---|---|
| Versione / GATE | `esdc_20261126T091550Z` |
| Sorgente | bundle `erigonos-2026-src.tar.gz` (albero `/data/erigonos-2026`) |
| Branch `smartos-live` | `erigonos/2026` = upstream `release-20260903` + delta ErigonOS |
| Branch `illumos-joyent` | `erigonos/2026` |
| Toolchain | pkgsrc di SmartOS 2026, `PRIMARY_COMPILER=gcc10`, `ENABLE_SMATCH=yes` |
| Durata | ≈39 minuti con `MAX_JOBS=12` (VM 16 vCPU / 32 GB) |

## Contenuto

| File | Ruolo |
|---|---|
| `smartos-live-erigonos-2026.patch` | delta applicati all'albero `smartos-live` della build (7 file) |
| `build-fix.sh` | correzioni idempotenti ai sorgenti, da rilanciare prima di ogni build |
| `etcrelease-fix.py` | `tools/build_etcrelease` tollera repo git senza remote/commit (già incluso nella patch, utile come script a sé) |
| `nsadmin-fix.py` | `cmd/nsadmin/Makefile` tollerante a `BUILDVERSION_EXEC` (in un tree senza `.git` `/etc/versions/build` fallisce) |
| `illumos-18349.patch` | Correzione runtime illumos #18349 (`pchsmbus`): guardia `ps_req == NULL` in `pchsmbus_io` e clear di `HSTS` in attach; applicata da `build-fix.sh` a `illumos-joyent` e `smartos-live/projects/illumos` |

Le correzioni `build-fix.sh`/`*.py` usano i percorsi del build host
(`/data/erigonos-2026`): se il bundle sta altrove vanno adattati i percorsi in
testa ai file.

## Procedura

Prerequisiti: una VM SmartOS 2026 con pkgsrc (`build-essential`, `nasm`,
`cdrtools`, `smartos-build-tools`, `libxslt`, `gsed`, `pigz`, `gawk`, `python312`)
e `git` di pkgsrc in `/opt/local/bin/git`. Il `dist/` del bundle deve contenere
`illumos-adjunct.20240926.tgz` e le closed bins (`on-closed-bins*.i386.tar.bz2`).

```bash
tar xzf erigonos-2026-src.tar.gz && cd erigonos-2026
cd smartos-live
patch -p1 < /path/to/erigonos-ce/platform/erigonos-2026/smartos-live-erigonos-2026.patch
cd ..
./build-fix.sh                  # o:  sh platform/erigonos-2026/build-fix.sh
FORCE_PKGSRC=1 SKIP_PKGIN=yes MAX_JOBS=12 ./setup.sh
# risultato: smartos-live/output/platform-<stamp>.tgz
```

`illumos-18349.patch` deve essere presente in `/data/illumos-18349.patch` sul
build host (oppure passare `PATCH_FILE=/percorso/illumos-18349.patch`);
`build-fix.sh` lo applica a entrambi i tree e rimuove gli oggetti `pchsmbus`
per forzare la ricompilazione. La build risultante resta una piattaforma
`esdc_<stamp>` (ErigonOS/Danube Cloud), non un SmartOS vanilla.

Il `default.configure-build` del bundle punta alle closed bins e a
`illumos-adjunct` con URL `file://` locali: è una modifica d'ambiente, non parte
della patch, e viene riscritta da `setup.sh` a ogni build.

## Cosa cambia nella patch

Le modifiche della patch `smartos-live` sono di build/adattamento e non toccano il
runtime. `illumos-18349.patch` è invece l'unica modifica runtime: corregge il
panic `pchsmbus` che si verifica su sun2 (X4150) quando un interrupt SMBus
spurio arriva senza una richiesta attiva.

| File | Modifica |
|---|---|
| `configure` | `FORCE_PKGSRC` consente la build nel global zone del nodo; `SKIP_PKGIN=yes` salta `pkgin update/upgrade` con pkgsrc già installato |
| `src/dockerinit/mdata-client/proto.c`, `proto.h` | cast `(char **)` / `const char **` coerenti con il `plat.h` del tree |
| `src/dockerinit/src/docker-common.c` | idem su `proto_init` |
| `src/routeinfo/main.c` | idem |
| `src/fw/tools/fwrule/docs/media/img/protocol.svg` | rimosso (binario non gestibile dalla toolchain) |
| `tools/build_etcrelease` | tollera repo git senza remote/commit, altrimenti `build_live` fallisce su `output/gitstatus.json` |

Correzioni fatte da `build-fix.sh` e non versionate come patch perché dipendono
dalla toolchain installata: `.texi` di libidn rigenerati con makeinfo 7.2,
`-Dlibswanted` per perl 5.12.3-32strap, `(void) res;` in
`cmd/sgs/common/string_table.c`, `cmd/nsadmin/Makefile` tollerante a
`BUILDVERSION_EXEC`, ripristino dei sorgenti `dockerinit` e `proto.c`, copia
delle closed binaries C++ dal global zone nel `proto/`.

## Upgrade di un nodo USB

La piattaforma prodotta si installa su una chiavetta Danube con
`bin/eslib/usb-platform-upgrade.sh` (nel global zone del nodo, chiavetta inserita):

```bash
bin/eslib/usb-platform-upgrade.sh \
    -u file:///var/tmp/platform-20261126T091550Z.tgz \
    -s file:///var/tmp/md5sums.txt
```

Lo script verifica l'md5 della tgz, copia la piattaforma sulla partizione pcfs,
controlla lo SHA-1 del kernel e l'hash del `boot_archive`, poi scambia la
directory `platform`. Richiede ≈930 MiB liberi in `/tmp` e ≈355 MiB liberi sulla
chiavetta. `esdc-platform-upgrade-usb.sh` (riscrittura completa della chiavetta
da un'immagine `.img.gz`) non serve per una piattaforma costruita internamente.

Per il rollback da sun1 alla 20240627 usare `usb-platform-upgrade.sh -f`
(sun1 è già su 20240627) con il device esplicito della chiavetta di sun2 e
`/zones/PAOLO/md5sums.txt`; la tgz e l'md5 sono in `/zones/PAOLO`.
