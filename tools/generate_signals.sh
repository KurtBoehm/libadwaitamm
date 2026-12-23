#!/bin/bash -e

# Writes libadwaita/src/libadwaita_signals.defs. Meson runs this for
#   ninja -C <builddir> gen-signals
# with the path of the generate_defs_libadwaita executable as $1.

"$1" > "${MESON_SOURCE_ROOT}/libadwaita/src/libadwaita_signals.defs"
