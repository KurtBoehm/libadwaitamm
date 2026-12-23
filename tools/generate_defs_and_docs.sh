#!/usr/bin/env bash

# Regenerates these files in libadwaita/src:
#   libadwaita_docs.xml
#   libadwaita_enums.defs
#   libadwaita_methods.defs
#   libadwaita_signals.defs
# See tools/README.md for the other .defs files.
#
# This needs the source trees of glibmm and libadwaita next to this one, as in a
# jhbuild checkout. For another layout, set these environment variables:
#   GMMPROC_GEN_SOURCE_DIR  Directory with the source trees.
#                           Default: the parent of this repository.
#   GMMPROC_GEN_BUILD_DIR   Directory with the build trees.
#                           Default: $GMMPROC_GEN_SOURCE_DIR, where each project
#                           is expected to be built in its "build" directory.

# Root directory of libadwaitamm source files.
root_dir="$(dirname "$0")/.."

# Where to search for source files.
if [ -z "$GMMPROC_GEN_SOURCE_DIR" ]; then
  GMMPROC_GEN_SOURCE_DIR="$root_dir/.."
fi

# Where to search for built files.
if [ -z "$GMMPROC_GEN_BUILD_DIR" ]; then
  GMMPROC_GEN_BUILD_DIR="$GMMPROC_GEN_SOURCE_DIR"
fi

# Scripts in glibmm. These are source files.
gen_docs="$GMMPROC_GEN_SOURCE_DIR/glibmm/tools/defs_gen/docextract_to_xml.py"
gen_methods="$GMMPROC_GEN_SOURCE_DIR/glibmm/tools/defs_gen/h2def.py"
gen_enums="$GMMPROC_GEN_SOURCE_DIR/glibmm/tools/enum.pl"

# Where to find the executable that generates extra defs (signals and properties).
extra_defs_gen_dir="$GMMPROC_GEN_BUILD_DIR/libadwaitamm/tools/extra_defs_gen"
if [ "$GMMPROC_GEN_SOURCE_DIR" == "$GMMPROC_GEN_BUILD_DIR" ]; then
  extra_defs_gen_dir="$GMMPROC_GEN_BUILD_DIR/libadwaitamm/build/tools/extra_defs_gen"
fi

source_prefix="$GMMPROC_GEN_SOURCE_DIR/libadwaita"
build_prefix="$GMMPROC_GEN_BUILD_DIR/libadwaita"
if [ "$source_prefix" == "$build_prefix" ]; then
  build_prefix="$build_prefix/build"
fi

out_dir="$root_dir/libadwaita/src"

# The installed libadwaita headers.
system_include_dir="/usr/include/libadwaita-1"
if pkg_includedir="$(pkg-config --variable=includedir libadwaita-1 2>/dev/null)" \
    && [ -d "$pkg_includedir/libadwaita-1" ]; then
  system_include_dir="$pkg_includedir/libadwaita-1"
fi

# Documentation
echo === libadwaita_docs.xml ===
params="--with-properties --no-recursion"
for dir in "$source_prefix/src" "$build_prefix/libadwaita"; do
  if [ -d "$dir" ]; then
    params="$params -s $dir"
  fi
done
"$gen_docs" $params > "$out_dir/libadwaita_docs.xml"

shopt -s nullglob # Skip a filename pattern that matches no file

# Enums
echo === libadwaita_enums.defs ===
"$gen_enums" "$system_include_dir"/*.h "$build_prefix"/libadwaita/*.h  > "$out_dir/libadwaita_enums.defs"

# Functions and methods
echo === libadwaita_methods.defs ===
"$gen_methods" "$system_include_dir"/*.h "$build_prefix"/libadwaita/*.h  > "$out_dir/libadwaita_methods.defs"

# Properties and signals
echo === libadwaita_signals.defs ===
"$extra_defs_gen_dir"/generate_defs_libadwaita > "$out_dir/libadwaita_signals.defs"

