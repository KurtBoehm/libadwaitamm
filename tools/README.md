# Regenerating the binding

The C++ sources are generated in two steps:

```text
libadwaita ──(scripts in this directory)──▶ libadwaita/src/ ──(gmmproc, during the build)──▶ C++
```

This directory is about the first step.
You need it when `libadwaita` gets a new version or when you add or remove a class.

## What to run

Run these from the root of the repository, in this order.
`<builddir>` is a Meson build directory in maintainer mode.
The scripts read the _installed_ version of `libadwaita`, so install the one you want to wrap first.

| Step | Command                            | Writes                                                        |
| ---- | ---------------------------------- | ------------------------------------------------------------- |
| 1    | `tools/gir_to_hg.py`               | `*.hg`, `*.ccg`, `m4/convert_libadwaitamm_generated.m4`       |
| 2    | `tools/update_extra_defs_types.py` | The list of types in `extra_defs_gen/generate_defs_libadwaita.cc` |
| 3    | `tools/generate_defs_and_docs.sh`  | `libadwaita_{enums,methods,signals}.defs`, `libadwaita_docs.xml` |
| 4    | `ninja -C <builddir> gen-vfuncs`   | `libadwaita_vfuncs.defs`                                      |

All of these overwrite their output, so review the changes with `git diff`.

- If only signals or properties changed, `ninja -C <builddir> gen-signals` replaces step 3.
- Step 3 runs a program that contains the list from step 2, so build that first: `ninja -C <builddir> tools/extra_defs_gen/generate_defs_libadwaita`
- New `.hg` files have to be added to `libadwaita/libadwaitamm/meson.build`.

The Python scripts have a `--help` option, and `--dry-run` prints the result instead of writing it.

## The files in `libadwaita/src`

| File                      | Contents                                                          |
| ------------------------- | ----------------------------------------------------------------- |
| `*.hg`                    | The C++ classes, mostly as `_WRAP_*` macros                       |
| `*.ccg`                   | Implementations that `gmmproc` cannot generate                    |
| `libadwaita_enums.defs`   | C enumerations                                                    |
| `libadwaita_methods.defs` | C functions                                                       |
| `libadwaita_signals.defs` | Properties and signals                                            |
| `libadwaita_vfuncs.defs`  | Virtual functions                                                 |
| `libadwaita_docs.xml`     | The C documentation, which `gmmproc` copies into the C++ headers  |
| `libadwaita.defs`         | Includes the other `.defs` files; the only one written by hand    |

A `.defs` file only describes the C API.
What gets wrapped is decided by the macros in the `.hg` files.

## The scripts

### `gir_to_hg.py`

Generates the `.hg` and `.ccg` files, following the rules in [`doc/gmmproc-rules.md`](../doc/gmmproc-rules.md).
To look at the result without changing the repository:

```sh
tools/gir_to_hg.py --out-dir /tmp/hg --classes Sidebar,SidebarItem
```

It reads:

- **`Adw-1.gir`** and the GIR files of its dependencies, for the API itself.
- **The `libadwaita` headers**, for which file each type belongs to, how methods are grouped, and which classes are final.
- **The `libadwaita` library**, for the order of properties and signals, which GIR does not have. It does not need a display. `--no-runtime-order` skips this.
- **The `gtkmm` headers**, for which header to include for each type.
- **The existing `.hg` and `.ccg` files**, for their copyright notices, which are kept.

Members that it cannot wrap are marked with `TODO(gir_to_hg)` and are not declared, so they cannot cause linker errors.
Search for that marker to find what is left to do by hand.

`cssclassbinding.hg` and `cssclassbinding.ccg` are written by hand, so the script leaves them alone.

Some things that GIR does not say are listed in tables at the top of the script, such as the item type of each `GListModel`.

### `update_extra_defs_types.py`

Adds the wrapped classes that are missing from `generate_defs_libadwaita.cc` and removes those that are gone.
Classes missing from that list get no properties or signals in `libadwaita_signals.defs`, and there is no error message.
With `--check`, it changes nothing and exits with 1 if the list is out of date.

### `generate_defs_and_docs.sh`

Expects the source trees of `glibmm` (for its scripts) and `libadwaita` (for its documentation) next to this repository.
The comment at the top of the script explains how to use other locations.

### `generate_vfuncs_defs.py`

Finds the virtual functions in the class and interface structs of the `libadwaita` headers.
If `gmmproc` rejects one of the types, add it to `TYPE_ALIASES` in the script.

### Helpers

- `adw_paths.py` finds the installed `libadwaita` files for the Python scripts.
- `generate_signals.sh` is what `gen-signals` runs.

## Type-checking

The Python code is checked with [basedpyright](https://docs.basedpyright.com/) in strict mode and should have no errors:

```sh
python3 -m venv .venv
.venv/bin/pip install -r tools/requirements-dev.txt
.venv/bin/basedpyright
```
