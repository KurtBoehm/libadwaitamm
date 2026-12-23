# `libadwaitamm`: C++ Binding for `libadwaita`

[![C/C++ CI Fedora 44](https://github.com/KurtBoehm/libadwaitamm/actions/workflows/meson-fedora.yml/badge.svg)](https://github.com/KurtBoehm/libadwaitamm/actions/workflows/meson-fedora.yml)

`libadwaitamm` lets you use [`libadwaita`](https://gnome.pages.gitlab.gnome.org/libadwaita/) from C++ together with `gtkmm`.
It covers the API up to `libadwaita` 1.10. The parts that are new in 1.10 are only available if it is built with 1.10.

It continues the [original binding](https://github.com/rofirrim/libadwaitamm), which covers version 1.2 and appears to have been abandoned at the end of 2022.

## Building

```sh
meson setup builddir
meson compile -C builddir
meson test -C builddir
```

These are the dependencies and the versions used for testing.
Apart from `libadwaita`, somewhat older versions are likely to work as well.

| Package      | Version |
| ------------ | ------- |
| `meson`      | 1.12.0  |
| `glibmm`     | 2.80.1  |
| `pangomm`    | 2.56.2  |
| `gtkmm`      | 4.22.0  |
| `libadwaita` | 1.9.3   |
| `mm-common`  | 1.0.8   |

`mm-common` is only needed in maintainer mode, which is the default unless you build from a tarball.

## Status

- **API:** Complete for `libadwaita` 1.10. It should be stable, but there is no guarantee.
- **Tests:** All tests from `libadwaita` are ported, apart from those that need its private headers. There are also some for the C++ binding itself.
- **Reference documentation:** Generated with Doxygen, but not reviewed in detail.
- **Demo application:** Not updated since version 1.2.

The tests and the tools that generate the `gmmproc` input files were largely written by LLMs, so treat them with some caution.
The generated code has been compared with handwritten code, and the differences appear sensible.

## Contributing

Issues and pull requests are welcome, especially from people who know `gmmproc` well: some design choices may be suboptimal.
Please keep in mind that this is free software developed in people’s spare time and comes without guaranteed support.

- [`tools/README.md`](tools/README.md) explains how to regenerate the binding, for example for a new `libadwaita` version.
- [`doc/gmmproc-rules.md`](doc/gmmproc-rules.md) explains how to write `.hg` and `.ccg` files.
