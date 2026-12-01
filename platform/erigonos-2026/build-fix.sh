#!/bin/sh
# build-fix.sh — correzioni puntuali, idempotenti, ai sorgenti della build.
# Serve perche' la toolchain pkgsrc 2025Q4 (texinfo 7.2) e' piu' severa di quella
# con cui questi sorgenti (libidn 1.11) sono stati scritti.
#
# libidn: gdoc genera "@code{code}{...}" (graffa doppia) in due .texi e makeinfo 7.2
# lo rifiuta con "misplaced {"; il .texi viene rigenerato solo se il .c e' piu' nuovo.
# Vale per ogni variante: -32strap, -32 (extra), -64, ecc.
for S in /data/erigonos-2026/smartos-live/projects/illumos-extra/libidn/libidn-1.11-*; do
    [ -d "$S" ] || continue
    for f in "$S"/doc/texi/*.texi; do
        [ -f "$f" ] || continue
        if grep -q '@code{code}' "$f"; then
            perl -pi -e 's/\@code\{code\}\{/\@code\{/g' "$f"
            echo "patch libidn: $f"
        fi
    done
done
# perl 5.12.3-32strap: il Configure di perl si aspetta un build system con i link
# di sviluppo (-lld, -lucb) che la live image non ha (/usr e' un ramdisk in sola
# lettura, senza /usr/lib/libld.so). Il link di prova fallisce e install_strap si
# ferma con "library -lld: not found". Nessuna delle due serve a perl: la lista
# librerie viene fissata a quelle realmente presenti (Configure la rispetta
# perche' config.over viene letto prima del test).
CO=/data/erigonos-2026/smartos-live/projects/illumos-extra/perl/config.over.in
if [ -f "$CO" ] && ! grep -q "^libs='-lsocket" "$CO"; then
    perl -pi -e "s|^(libsfound=.*)$|\$1\nlibs='-lsocket -lnsl -lmalloc -ldl -lm -lcrypt -lsec -lc'|" "$CO"
    grep -q "^libs='-lsocket" "$CO" && echo "patch perl: libs senza -lld/-lucb"
fi
# Configure parte da $libs ma poi AGGIUNGE ogni libreria di $libswanted che trova
# (trovava /lib/libld.so.4 e libucb): la lista va tolta anche da libswanted.
if [ -f "$CO" ] && ! grep -q "^libswanted=" "$CO"; then
    perl -pi -e "s|^(libs='-lsocket.*)$|\$1\nlibswanted='c_s crypt dl m malloc nsl sec socket'|" "$CO"
    grep -q "^libswanted=" "$CO" && echo "patch perl: libswanted senza ld/ucb"
fi

# Il vero punto: il Configure di perl calcola $libs (riga ~4945) PRIMA di leggere
# config.over (riga ~22224), e gli hints non vengono usati perche' osname viene
# rilevato come "sunos". Quindi l'unico modo e' passare libswanted sulla riga di
# comando (le -D sono lette subito): senza ld/ucb non prova a linkarle.
PM=/data/erigonos-2026/smartos-live/projects/illumos-extra/perl/Makefile
if [ -f "$PM" ] && ! grep -q 'Dlibswanted=' "$PM"; then
    perl -pi -e "s|-Duse64bitint\)|-Duse64bitint -Dlibswanted='c_s crypt dl m malloc nsl sec socket')|" "$PM"
    grep -q 'Dlibswanted=' "$PM" && echo "patch perl: -Dlibswanted sul Configure del Makefile"
fi

# Se un Configure precedente e' stato abortito la directory resta parzialmente
# configurata (config.sh senza cflags): va rifatta da zero. Non toccarla se una
# build e' in corso.
PD=/data/erigonos-2026/smartos-live/projects/illumos-extra/perl/perl-5.12.3-32strap
if [ -d "$PD" ] && [ ! -f "$PD/cflags" ] && \
   ! pgrep -f '[g]make' >/dev/null 2>&1; then
    rm -rf "$PD"
    echo "perl 32strap: directory parzialmente configurata rimossa"
fi

# illumos world (cmd/sgs/common/string_table.c): in build -O con -Werror gcc
# segnala "variable 'res' set but not used" perche' l'assert viene eliminato;
# il valore e' usato solo dall'assert, quindi lo si usa esplicitamente.
ST=/data/erigonos-2026/smartos-live/projects/illumos/usr/src/cmd/sgs/common/string_table.c
if [ -f "$ST" ] && ! grep -q '(void) res;' "$ST"; then
    perl -0pi -e 's/(res = st_setstring\(stp, str->sm_str, NULL\);\n\s*assert\(res == 0\);)/$1\n\t\t(void) res;/' "$ST"
    grep -q '(void) res;' "$ST" && echo "patch illumos: string_table.c res usato"
fi

# illumos world: /etc/versions/build (cmd/nsadmin) chiama BUILDVERSION_EXEC, che
# senza .git fallisce e fa fallire "dmake install" di nsadmin. Patch tollerante.
if [ -x /opt/local/bin/python3 ] && [ -f /data/nsadmin-fix.py ]; then
    /opt/local/bin/python3 /data/nsadmin-fix.py
fi
# build_live genera output/gitstatus.json con tools/build_etcrelease: se un .git
# non ha remote/commit lo script esce e la live fallisce. Patch in etcrelease-fix.py.
if [ -x /opt/local/bin/python3 ] && [ -f /data/etcrelease-fix.py ]; then
    /opt/local/bin/python3 /data/etcrelease-fix.py
fi

# dockerinit: nel bundle i sorgenti di src/ e proto.c/proto.h del mdata-client
# mancano (la build si ferma con "No rule to make target 'build/dockerinit'").
# Gli originali sono nel bundle stesso; li teniamo in /data come archivi.
DI=/data/erigonos-2026/smartos-live/src/dockerinit
if [ -d "$DI" ] && [ -z "$(ls -A "$DI/src" 2>/dev/null)" ] && \
   [ -f /data/dockerinit.tar.gz ]; then
    (cd /data && tar xzf /data/dockerinit.tar.gz)
    echo "dockerinit: sorgenti ripristinati da /data/dockerinit.tar.gz"
fi
if [ -d "$DI" ] && [ ! -f "$DI/mdata-client/proto.c" ] && \
   [ -f /data/mdata-proto.tar.gz ]; then
    (cd /data && tar xzf /data/mdata-proto.tar.gz)
    echo "dockerinit: proto.c/proto.h ripristinati"
fi
# Il proto.c del repo usa const char ** per l'errore, il plat.h venduto in
# smartos-live (piu' vecchio) dichiara char **: cast esplicito per -Werror.
PC=/data/erigonos-2026/smartos-live/src/dockerinit/mdata-client/proto.c
if [ -f "$PC" ] && grep -q 'plat_init(&mdp->mdp_plat, &mdp->mdp_errmsg' "$PC"; then
    perl -pi -e 's/plat_init\(&mdp->mdp_plat, &mdp->mdp_errmsg, &permfail\)/plat_init(\&mdp->mdp_plat, (char **)\&mdp->mdp_errmsg, \&permfail)/' "$PC"
    grep -q '(char \*\*)&mdp->mdp_errmsg' "$PC" && echo "patch dockerinit: cast plat_init"
fi
# Stessa differenza di firma sulle chiamate di docker-common.c (proto.h del repo
# dichiara const char **, il chiamante passa char **).
# Vale per ogni sorgente di src/ che usa l'API mdata (docker-common, routeinfo,
# lx_hook_postnet, ...).
for f in /data/erigonos-2026/smartos-live/src/dockerinit/src/*.c \
         /data/erigonos-2026/smartos-live/src/*/*.c; do
    [ -f "$f" ] || continue
    if grep -q 'proto_init(&[A-Za-z_]*, &[A-Za-z_]*)' "$f"; then
        perl -pi -e 's/proto_init\(&(\w+), &(\w+)\)/proto_init(\&$1, (const char **)\&$2)/g' "$f"
        echo "patch proto_init: $f"
    fi
done

# Closed binaries: le librerie C++ Studio (libC/libCrun/libCstd/libiostream),
# libdemangle e demangle.h non si compilano da questo tree ma manifest.d/live.manifest
# le richiede nell'immagine (build_live fallisce con "FAILED"). La piattaforma in
# esecuzione e' la stessa release e le ha in /usr: le copiamo nel proto.
P=/data/erigonos-2026/smartos-live/proto
for f in usr/include/demangle.h \
         usr/lib/libC.so.5 usr/lib/libCrun.so.1 usr/lib/libCstd.so.1 \
         usr/lib/libiostream.so.1 usr/lib/libdemangle.so.1 \
         usr/lib/amd64/libCrun.so.1 usr/lib/amd64/libCstd.so.1 \
         usr/lib/amd64/libiostream.so.1 usr/lib/amd64/libdemangle.so.1; do
    if [ -f "/$f" ] && [ ! -e "$P/$f" ]; then
        mkdir -p "$P/$(dirname "$f")"
        if cp -p "/$f" "$P/$f"; then echo "closed binary: $f"; fi
    fi
done

# illumos 18349: pchsmbus panics on unexpected I/O error.
# Un interrupt SMBus spurio con ps_req == NULL fa dereferenziare NULL in
# pchsmbus_io_error(); la correzione upstream aggiunge la guardia e azzera
# HSTS in attach. Va applicata al sorgente e al tree di build.
PATCH_FILE="${PATCH_FILE:-/data/illumos-18349.patch}"
if [ -f "$PATCH_FILE" ]; then
    for T in /data/erigonos-2026/illumos-joyent \
             /data/erigonos-2026/smartos-live/projects/illumos; do
        P="$T/usr/src/uts/common/io/i2c/ctrl/pchsmbus/pchsmbus.c"
        [ -f "$P" ] || continue
        if ! grep -q 'ps_stat_nintr' "$P"; then
            (cd "$T" && patch -p1 < "$PATCH_FILE") || exit 1
            echo "patch illumos 18349: $T"
        fi
    done
    # forza la ricompilazione del modulo e del boot_archive che lo contiene
    rm -f /data/erigonos-2026/smartos-live/projects/illumos/usr/src/uts/intel/pchsmbus/obj64/pchsmbus.o \
          /data/erigonos-2026/smartos-live/projects/illumos/usr/src/uts/intel/pchsmbus/obj64/pchsmbus
fi

echo "build-fix completato"
