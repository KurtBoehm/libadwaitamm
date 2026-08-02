#!/usr/bin/env python3

# libadwaitamm/tools/gir_to_hg.py
#
# Generates libadwaita/src/*.hg + *.ccg files from the Adw-1.gir introspection data.
#
# Every gmmproc construct emitted here follows doc/gmmproc-rules.md, which derives the
# rules from the gmmproc implementation itself (glibmm’s proc/pm/*.pm + proc/m4/*.m4).
# Rule ids (R1.2, R3.4, ...) in the comments below refer to that document; where GIR
# carries the information gmmproc needs, it is used, and where it doesn’t, the generator
# falls back to the conservative choice the rules prescribe rather than guessing.
#
# File layout mirrors the libadwaita headers: one .hg/.ccg pair per C header,
# holding every type GIR's <source-position> attributes to it, in declaration
# order — so adw-view-stack.h becomes viewstack.hg with AdwViewStackPage,
# AdwViewStack and AdwViewStackPages in it. Enums carry no source position, so
# a nested one (see below) goes into its owner's file and a standalone one gets
# a file of its own.
#
# The output is meant to be usable as it stands: it compiles through gmmproc,
# and hand-written bodies are generated for the idioms gmmproc cannot express
# (see below) rather than left as stubs. What it is not is a byte-for-byte
# reproduction of a hand-written binding. In particular:
#   - GIR alphabetizes members and g-ir-scanner does not preserve declaration
#     order, so order is reconstructed: methods and constructors from each
#     member's <source-position line="..."> (the real header line), properties
#     and signals from the installed library itself, which knows both exactly
#     (see GTypeOrderIndex). Blank-line grouping between methods is inferred
#     from the C header's own blank lines.
#   - An enum is nested in a class only when the class name is a prefix of
#     the enum's own name (AdwBannerButtonStyle -> Banner::ButtonStyle),
#     because that is the only case gmmproc can express: _WRAP_ENUM derives
#     the C enumerator prefix to strip from the C type name. An unprefixed
#     enum such as AdwCenteringPolicy is therefore standalone, whichever
#     class happens to use it.
#   - Nothing is silently skipped: every class, interface, boxed/opaque record
#     and member is accounted for, and anything that cannot be wrapped still
#     gets an `_IGNORE`/`_IGNORE_PROPERTY`/`_IGNORE_SIGNAL` so it disappears
#     from gmmproc's "unwrapped" report (R0.5).
#   - Conversely, nothing is *declared* that cannot also be defined. A C++
#     declaration with no body compiles, ships in the installed header as
#     public API and fails only at link time in someone else's build, so where
#     no body can be generated the member is reduced to `_IGNORE` plus a
#     comment carrying the intended signature — a to-do, not an interface
#     (R0.5, checklist step 6).
#   - The idioms that do get a generated body, all of them written to the .ccg
#     and never inline in the .hg (R4.1/R4.3): the `Glib::ArrayHandler`-based
#     array return; a lone `(out, caller-allocates)` parameter of a void C
#     function, which becomes the C++ return value; a C array plus a separate
#     length parameter; a method
#     consuming a reference that a keyed `_CONVERSION` could not compensate
#     for; `GAsyncReadyCallback` pairs; and a callback plus user_data plus
#     GDestroyNotify, which becomes a public `Slot*` alias on the class and an
#     `extern "C"` trampoline in the .ccg, the way gtkmm's
#     Gtk::ListBox::bind_model() does it. Anything with fishier ownership
#     semantics (e.g. a boxed factory that *consumes* another instance of the
#     same boxed type, as `AdwBreakpointCondition`'s `new_and`/`new_or` does)
#     is deliberately left unwrapped instead of risking a silently wrong (e.g.
#     double-freeing) implementation.
#
# Doxygen blocks are only generated for hand-written members. A doc comment
# directly above a `_WRAP_METHOD` would *replace* the documentation gmmproc
# merges in from libadwaita_docs.xml (R3.9), which this GIR-only tool has no
# access to — so ordinary `_WRAP_*` calls intentionally carry none. The blocks
# that are written do the C-to-C++ translation gmmproc's own DocsParser does
# for the docs it merges: gi-docgen links become qualified C++ names, C type
# names become their wrappers, NULL/TRUE/FALSE become the C++ literals, and
# fenced code blocks become @code/@endcode (see clean_doc_text).
#
# Type conversions for Adw's own types and enums are collected during the run
# and written to one generated .m4 file rather than repeated per .hg; only the
# few conversions that must be defined *after* that file, i.e. the signal
# take_copy overrides, stay file-local, at the head of the section that first
# needs them (R0.3).
#
# Usage:
#   tools/gir_to_hg.py [--gir-dir DIR] [--out-dir DIR] [--classes Name,Name,...]
#   tools/gir_to_hg.py --dry-run          # print instead of writing
#
# Needs Adw-1.gir plus Gtk-4.0.gir/Gdk-4.0.gir/Gio-2.0.gir/Pango-1.0.gir/
# GLib-2.0.gir/GObject-2.0.gir (for parent-chain / is-a-Widget resolution) on
# the system gir search path (pkg-config girdir, or common install prefixes),
# the installed libadwaita headers, and the installed libadwaita shared library
# (loaded through ctypes for property/signal order; --no-runtime-order falls
# back to heuristics if it is unavailable).

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import re
import shutil
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable, Sequence, Set as AbstractSet
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

CORE = "http://www.gtk.org/introspection/core/1.0"
C = "http://www.gtk.org/introspection/c/1.0"
GLIB = "http://www.gtk.org/introspection/glib/1.0"
NS = {"core": CORE, "c": C, "glib": GLIB}


def q(tag: str) -> str:
    return f"{{{CORE}}}{tag}"


def qc(attr: str) -> str:
    return f"{{{C}}}{attr}"


def qg(attr: str) -> str:
    return f"{{{GLIB}}}{attr}"


SEARCH_DIRS = [
    "/opt/homebrew/share/gir-1.0",
    "/usr/share/gir-1.0",
    "/usr/local/share/gir-1.0",
]

GIR_FILES = {
    "Adw": "Adw-1.gir",
    "Gtk": "Gtk-4.0.gir",
    "Gdk": "Gdk-4.0.gir",
    "Gio": "Gio-2.0.gir",
    "Pango": "Pango-1.0.gir",
    "GLib": "GLib-2.0.gir",
    "GObject": "GObject-2.0.gir",
}

# libadwaita headers with no .hg of their own: library initialisation and
# the version macros are part of the binding's own plumbing rather than
# wrapped API.
SKIP_HEADERS = {"adw-main.h", "adw-version.h"}

# GIR namespace -> *mm C++ namespace.
NS_TO_MM = {
    "Adw": "Adw",
    "Gtk": "Gtk",
    "Gdk": "Gdk",
    "Gio": "Gio",
    "Pango": "Pango",
    "GLib": "Glib",
    "GObject": "Glib",
    "GdkPixbuf": "Gdk",
    "cairo": "Cairo",
    "Graphene": "Graphene",
}

# GIR namespace -> umbrella *mm include, used only as a defensive fallback
# for namespaces not covered by SPECIFIC_INCLUDE_DIRS below (e.g. cairo,
# Graphene — no hand-written .hg example to confirm their header layout
# against). Every namespace this codebase actually has examples for uses
# specific per-type headers instead (see SPECIFIC_INCLUDE_DIRS), so this
# table should stay small.
NS_TO_INCLUDE = {
    "cairo": "<cairomm/cairomm.h>",
}

PRIMITIVES = {
    "none": "void",
    "gboolean": "bool",
    "gint": "int",
    "gint8": "gint8",
    "guint8": "guint8",
    "gint16": "gint16",
    "guint16": "guint16",
    "gint32": "gint32",
    "guint32": "guint32",
    "gint64": "gint64",
    "guint64": "guint64",
    "guint": "guint",
    "gshort": "short",
    "gushort": "unsigned short",
    "glong": "long",
    "gulong": "unsigned long",
    "gfloat": "float",
    "gdouble": "double",
    "gchar": "char",
    "guchar": "guchar",
    "gunichar": "gunichar",
    "gsize": "gsize",
    "gssize": "gssize",
    "utf8": "Glib::ustring",
    "filename": "std::string",
    "gpointer": "void*",
    "GType": "GType",
}

# C++ types for which glibmm's own convert_glib.m4 already registers a
# `T&' -> `CType*' conversion (`_CONVERSION(`int&',`gint*',`&($3)')' and
# friends). An out-parameter of one of these needs no `{>>}' annotation and
# no `_INITIALIZATION' — gmmproc passes `&param' straight through via the
# ordinary conversion path (R3.2, R9.2).
CONVERTIBLE_OUT_TYPES = {
    "bool",
    "int",
    "guint",
    "guint64",
    "double",
    "float",
    "gunichar",
    "gsize",
}

# Foreign (non-Adw) boxed records whose C++ wrapper is *not* simply
# `<mm namespace>::<GIR name>`. Everything else — Gdk.RGBA, Gdk.Rectangle,
# Pango.FontDescription, Pango.AttrList, ... — follows that general rule and
# needs no entry here (see TypeMapper.map).
BOXED_TYPE_OVERRIDES = {
    "GLib.Variant": "Glib::VariantBase",
    "GObject.Value": "Glib::ValueBase",
}

# Classes whose C++ wrapper is not `<mm namespace>::<GIR name>`. A generic
# `GObject*` is the interesting one: glibmm's Glib::Object is a concrete
# wrapper with its own construction rules, while the type that stands for
# "any GObject wrapper" — and what Glib::wrap_auto() yields — is
# Glib::ObjectBase.
CLASS_NAME_OVERRIDES = {
    # gtkmm/glibmm wrap GtkExpression as a class template; the conversions
    # this project registers are for the ustring instantiation.
    "Gtk.Expression": "Gtk::Expression<Glib::ustring>",
}

# A GListModel says nothing about what it contains, and GIR carries no
# element type, so the ones with a known item type are listed here. Anything
# absent stays an untyped Glib::RefPtr<Gio::ListModel> — which is right for
# adw_combo_row_get_model(), whose model comes from the caller.
LIST_MODEL_ITEM_TYPES = {
    "adw_application_window_get_dialogs": "Dialog",
    "adw_window_get_dialogs": "Dialog",
    "adw_navigation_view_get_navigation_stack": "NavigationPage",
    "adw_sidebar_get_sections": "SidebarSection",
    "adw_sidebar_section_get_items": "SidebarItem",
}


def list_model_conversion(element: str) -> str:
    return (
        f"_CONVERSION(`GListModel*', `ListModelView<{element}>', "
        f"`ListModelView<{element}>(Glib::wrap($3))')"
    )


# Same idea for C callback types: a *mm library that already publishes a slot
# typedef for one is named here, and everything else gets a sigc::slot<>
# synthesised from the callback's own GIR signature (see map_callback).
CALLBACK_TYPE_OVERRIDES = {
    "Gio.AsyncReadyCallback": ("Gio::SlotAsyncReady", "<giomm/asyncresult.h>"),
}

# Fundamental/foreign types glibmm doesn't wrap in a C++ class at all --
# used as the raw C pointer type directly, with no `Glib::`/const-ref
# treatment. Confirmed by AnimationTarget's hand-written PropertyAnimation
# Target ctor/get_pspec()/"pspec" property, all of which use bare
# `GParamSpec*` — there's no "Glib::ParamSpec" wrapper class to reference.
RAW_C_TYPES = {
    "GObject.ParamSpec": "GParamSpec*",
}

# Types that resolve via KNOWN_BOXED but still need a file-local
# `#m4 _CONVERSION` line before their first use (R0.3, R9.1), keyed the same
# way. Adw's own types and enums are covered centrally by
# tools/m4/convert_libadwaita.m4 instead and never appear here.
# Conversions gmmproc needs for types this binding uses but glibmm/gtkmm do
# not register. They are collected during the run and written to one .m4
# file (see --conversions-file) rather than inlined into each .hg: a
# conversion only has to be *defined before use* in the m4 stream (R0.3),
# and the project's convert_libadwaitamm.m4 is included ahead of everything.
# Only conversions that call a file-local helper have to stay file-local.
CONVERSIONS_BY_TYPE: dict[str, list[str]] = {
    "GLib.Variant": [
        "_CONVERSION(`GVariant*', `Glib::VariantBase', `Glib::wrap($3, true)')",
        "_CONVERSION(`const Glib::VariantBase&', `GVariant*', "
        "`const_cast<GVariant*>(($3).gobj())')",
    ],
    "GObject.Value": [
        "_CONVERSION(`GValue*', `Glib::ValueBase', "
        "`*reinterpret_cast<Glib::ValueBase*>($3)')",
        "_CONVERSION(`const Glib::ValueBase&', `const GValue*', `($3).gobj()')",
        "_CONVERSION(`const Glib::ValueBase&', `GValue*', "
        "`const_cast<GValue*>(($3).gobj())')",
    ],
    "GObject.Object": [
        "_CONVERSION(`GObject*', `Glib::RefPtr<Glib::Object>', "
        "`Glib::wrap(G_OBJECT($3), true)')",
        # adw_combo_row_get_selected_item() and friends are typed gpointer.
        "_CONVERSION(`gpointer', `Glib::RefPtr<Glib::Object>', "
        "`Glib::wrap(G_OBJECT($3), true)')",
        "_CONVERSION(`const Glib::RefPtr<Glib::Object>&', `GObject*', "
        "__CONVERT_REFPTR_TO_P)",
    ],
    "Gtk.Expression": [
        "_CONVERSION(`GtkExpression*', "
        "`Glib::RefPtr<Gtk::Expression<Glib::ustring>>', "
        "`Glib::wrap<Glib::ustring>($3)')",
        "_CONVERSION(`const Glib::RefPtr<Gtk::Expression<Glib::ustring>>&', "
        "`GtkExpression*', `(($3) ? ($3)->gobj() : nullptr)')",
    ],
    "Pango.AttrList": [
        "_CONVERSION(`PangoAttrList*', `Pango::AttrList', `Glib::wrap($3, true)')",
        "_CONVERSION(`const Pango::AttrList&', `PangoAttrList*', "
        "`const_cast<PangoAttrList*>(($3).gobj())')",
    ],
}


def vector_conversions(cpp_element: str, c_array_type: str) -> list[str]:
    """`std::vector<T>` <-> a C array, via glibmm's ArrayHandler. The C
    function's length parameter is dropped from the C++ signature, so the
    array must be null-terminated or the length passed separately."""
    if not c_array_type:
        return []
    return [
        f"_CONVERSION(`const std::vector<{cpp_element}>&', `{c_array_type}', "
        f"`Glib::ArrayHandler<{cpp_element}>::vector_to_array($3).data()')",
        f"_CONVERSION(`{c_array_type}', `std::vector<{cpp_element}>', "
        f"`Glib::ArrayHandler<{cpp_element}>::array_to_vector($3, Glib::OWNERSHIP_NONE)')",
    ]


AUTHOR_EMAIL = "kurbo96@gmail.com"
AUTHOR = f"Kurt Böhm <{AUTHOR_EMAIL}>"

LICENSE = """/* Copyright (c) {year} Kurt Böhm <kurbo96@gmail.com>
 *
 * This file is part of libadwaitamm.
 *
 * libadwaitamm is free software: you can redistribute it and/or modify it
 * under the terms of the GNU Lesser General Public License as published
 * by the Free Software Foundation, either version 2.1 of the License,
 * or (at your option) any later version.
 *
 * libadwaitamm is distributed in the hope that it will be useful, but
 * WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this library.  If not, see <http://www.gnu.org/licenses/>.
 */
"""


def find_clang_format(explicit: str | None) -> str | None:
    """clang-format is not always on PATH even when it is installed."""
    candidates = [explicit] if explicit else []
    candidates += [
        shutil.which("clang-format"),
        "/opt/homebrew/opt/llvm/bin/clang-format",
        "/usr/bin/clang-format",
        "/Library/Developer/CommandLineTools/usr/bin/clang-format",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    print(
        "warning: clang-format not found; generated sources will keep the "
        "generator's own line breaking",
        file=sys.stderr,
    )
    return None


def clang_format(formatter: str, style: Path, text: str) -> str:
    """Format generated source the way the project does. The .hg/.ccg files
    are C++ with macros, so clang-format is told to treat them as such; the
    project's .clang-format already lists the whitespace-sensitive gmmproc
    macros."""
    if not text.strip():
        return text
    style_arg = f"--style=file:{style}" if style.is_file() else "--style=file"
    try:
        result = subprocess.run(
            [formatter, "--assume-filename=generated.cc", style_arg],
            input=text,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return text
    return result.stdout if result.returncode == 0 and result.stdout else text


def find_gir_dir() -> Path:
    for d in SEARCH_DIRS:
        p = Path(d)
        if (p / GIR_FILES["Adw"]).is_file():
            return p
    print("error: could not find Adw-1.gir in any of:", SEARCH_DIRS, file=sys.stderr)
    sys.exit(1)


@dataclass
class GirType:
    element: ET.Element
    namespace: str
    kind: str  # 'class', 'interface', 'enumeration', 'bitfield', 'record'


@dataclass
class PropInfo:
    name: str  # canonical, dashed
    type_q: str | None  # qualified GIR type name, e.g. 'Gtk.Application'
    writable: bool
    element: ET.Element


class GirIndex:
    def __init__(self) -> None:
        self.types: dict[str, GirType] = {}  # 'Gtk.Widget' -> GirType
        self.callbacks: dict[str, ET.Element] = {}  # 'Gtk.ListBoxCreateWidgetFunc'
        self.namespace_functions: list[ET.Element] = []

    def load_all(self, gir_dir: Path) -> None:
        for ns_name, filename in GIR_FILES.items():
            path = gir_dir / filename
            if not path.is_file():
                print(
                    f"warning: {path} not found, parent-chain resolution "
                    f"for {ns_name}.* types will be degraded",
                    file=sys.stderr,
                )
                continue
            self._load_file(path)

    def _load_file(self, path: Path) -> None:
        root = ET.parse(path).getroot()
        namespace_el = root.find(f"{{{CORE}}}namespace")
        assert namespace_el is not None
        ns_name = namespace_el.attrib["name"]
        for kind in ("class", "interface", "enumeration", "bitfield", "record"):
            for el in namespace_el.findall(f"{{{CORE}}}{kind}"):
                name = el.attrib.get("name")
                if not name:
                    continue
                self.types[f"{ns_name}.{name}"] = GirType(el, ns_name, kind)
        if ns_name == "Adw":
            self.namespace_functions = list(namespace_el.findall(f"{{{CORE}}}function"))
        for el in namespace_el.findall(f"{{{CORE}}}callback"):
            name = el.attrib.get("name")
            if name:
                self.callbacks[f"{ns_name}.{name}"] = el

    def qualify(self, name: str, default_ns: str) -> str:
        """Namespace-qualify a GIR type name.

        GIR's basic types (`utf8`, `gboolean`, ...) are not namespaced, and
        qualifying them invents types that do not exist. That matters where two
        qualified names are compared: GApplication's "application-id" property
        is qualified against Gio and adw_application_new()'s parameter against
        Adw, so `Gio.utf8` != `Adw.utf8` used to hide the property from
        resolve_ctor_property()."""
        if "." in name or name in PRIMITIVES:
            return name
        return f"{default_ns}.{name}"

    def get(self, qualified: str) -> GirType | None:
        return self.types.get(qualified)

    def ancestor_implements(
        self, qualified: str, _seen: set[str] | None = None
    ) -> set[str]:
        """All interfaces (qualified names) implemented anywhere up this
        class's *parent* chain (not counting `qualified` itself), so callers
        can skip re-declaring interfaces the C++ base class already provides."""
        if _seen is None:
            _seen = set()
        if qualified in _seen:
            return set()
        _seen.add(qualified)
        t = self.get(qualified)
        if t is None or t.kind != "class":
            return set()
        parent = t.element.attrib.get("parent")
        if not parent:
            return set()
        qparent = self.qualify(parent, t.namespace)
        result: set[str] = set()
        pt = self.get(qparent)
        if pt is not None:
            for impl in pt.element.findall(q("implements")):
                result.add(self.qualify(impl.attrib["name"], pt.namespace))
        result |= self.ancestor_implements(qparent, _seen)
        return result

    def descends_from(
        self, qualified: str, ancestor: str, _seen: set[str] | None = None
    ) -> bool:
        if qualified == ancestor:
            return True
        if _seen is None:
            _seen = set()
        if qualified in _seen:
            return False
        _seen.add(qualified)
        t = self.get(qualified)
        if t is None or t.kind != "class":
            return False
        parent = t.element.attrib.get("parent")
        if not parent:
            return False
        return self.descends_from(self.qualify(parent, t.namespace), ancestor, _seen)

    def is_widget(self, qualified: str) -> bool:
        return self.descends_from(qualified, "Gtk.Widget")

    def implements(self, qualified: str, iface: str) -> bool:
        """True when the class, or anything up its parent chain, implements
        `iface` (a qualified interface name)."""
        t = self.get(qualified)
        if t is None or t.kind != "class":
            return False
        own = {
            self.qualify(i.attrib["name"], t.namespace)
            for i in t.element.findall(q("implements"))
        }
        return iface in own or iface in self.ancestor_implements(qualified)

    def all_properties(
        self, qualified: str, _seen: set[str] | None = None
    ) -> dict[str, PropInfo]:
        """Every property settable on this type by g_object_new(): its own,
        its ancestors', and those of the interfaces in play. Keyed by the
        canonical (dashed) name. Constructors need the full set, because
        `_WRAP_CTOR` builds a g_object_new() property list and GObject does
        not care which class in the chain installed the property (R5.2).

        Property types are qualified against the namespace that *declares*
        the property — GIR writes them namespace-relative, so GtkWindow's
        "application" property says `Application`, not `Gtk.Application`."""
        if _seen is None:
            _seen = set()
        if qualified in _seen:
            return {}
        _seen.add(qualified)
        t = self.get(qualified)
        if t is None or t.kind not in ("class", "interface"):
            return {}
        result: dict[str, PropInfo] = {}
        parent = t.element.attrib.get("parent")
        if parent:
            result.update(self.all_properties(self.qualify(parent, t.namespace), _seen))
        for impl in t.element.findall(q("implements")):
            result.update(
                self.all_properties(
                    self.qualify(impl.attrib["name"], t.namespace), _seen
                )
            )
        # Own properties win over inherited ones of the same name.
        for p in t.element.findall(q("property")):
            type_el = p.find(q("type"))
            raw = type_el.attrib.get("name") if type_el is not None else None
            result[p.attrib["name"]] = PropInfo(
                name=p.attrib["name"],
                type_q=self.qualify(raw, t.namespace) if raw else None,
                writable=p.attrib.get("writable") == "1",
                element=p,
            )
        return result


def member_version(el: ET.Element, class_version: str | None) -> str | None:
    """The version to put in ``newin``.

    GIR only carries a member's own ``version`` when the C doc comment said
    ``Since:``, which libadwaita does not do consistently — AdwSidebar is
    tagged 1.9 but its ``drop`` and ``setup-menu`` signals carry nothing. A
    member cannot predate the type that declares it, so the type's version is
    the correct floor, and the checklist wants everything post-1.0 tagged."""
    return gir_version(el) or class_version


def gir_version(el: ET.Element) -> str | None:
    return el.attrib.get("version")


def gir_deprecated(el: ET.Element) -> tuple[bool, str | None]:
    dep = el.attrib.get("deprecated") == "1"
    dep_version = el.attrib.get("deprecated-version")
    return dep, dep_version


def gir_throws(el: ET.Element) -> bool:
    """True when the C function takes a trailing GError** — exactly the
    condition for gmmproc's `errthrow` option (R3.5)."""
    return el.attrib.get("throws") == "1"


class MmHeaderIndex:
    """Where the installed *mm libraries actually declare each C++ type.

    Guessing `<gtkmm/textdirection.h>` from a type name is wrong far more
    often than it is right: gtkmm collects most enums in `gtkmm/enums.h`,
    keeps `Gtk::License` in `gtkmm/aboutdialog.h`, and nests others inside a
    class (`Gtk::StringFilter::MatchMode`). Scanning the headers answers both
    "which header" and "is this enum nested" from the same source of truth."""

    CLASS_RE: re.Pattern[str] = re.compile(r"^\s*class\s+(?:\w+_API\s+)?(\w+)")
    ENUM_RE: re.Pattern[str] = re.compile(r"^\s*enum\s+class\s+(\w+)")

    def __init__(self, roots: list[Path]) -> None:
        # (directory, C++ name possibly with a Class:: prefix) -> header path
        self.by_name: dict[tuple[str, str], str] = {}
        self.roots: list[Path] = list(roots)
        for root in roots:
            if not root.is_dir():
                continue
            for header in root.rglob("*.h"):
                rel = header.relative_to(root).as_posix()
                if "/private/" in rel or "/" not in rel:
                    continue
                directory = rel.split("/")[0]
                try:
                    lines = header.read_text(errors="replace").splitlines()
                except OSError:
                    continue
                current_class = None
                for line in lines:
                    m = self.CLASS_RE.match(line)
                    if m and not line.rstrip().endswith(";"):
                        current_class = m.group(1)
                        self.by_name.setdefault((directory, current_class), rel)
                    e = self.ENUM_RE.match(line)
                    if e:
                        indented = line[: len(line) - len(line.lstrip())]
                        name = e.group(1)
                        key = (
                            f"{current_class}::{name}"
                            if indented and current_class
                            else name
                        )
                        self.by_name.setdefault((directory, key), rel)

    @staticmethod
    def find_roots() -> list[Path]:
        roots: set[Path] = set()
        for pkg in (
            "gtkmm-4.0",
            "glibmm-2.68",
            "giomm-2.68",
            "pangomm-2.48",
            "cairomm-1.16",
        ):
            try:
                out = subprocess.run(
                    ["pkg-config", "--cflags-only-I", pkg],
                    capture_output=True,
                    text=True,
                    check=False,
                ).stdout
            except OSError:
                continue
            for token in out.split():
                if token.startswith("-I"):
                    roots.add(Path(token[2:]))
        return sorted(roots)

    def header_for(self, directory: str, name: str) -> str | None:
        # A header named after the type wins: the scan ignores namespaces, so
        # Gio::DBus::MenuModel in giomm/dbusmenumodel.h would otherwise be
        # taken for Gio::MenuModel.
        own = f"{directory}/{name.lower()}.h"
        if (directory, name) in self.by_name and self.by_name[(directory, name)] != own:
            for root in self.roots:
                if (root / own).is_file():
                    return own
        return self.by_name.get((directory, name))

    def resolve_enum(self, directory: str, name: str) -> tuple[str, str | None]:
        """Map a GIR enum name to the C++ name the binding really uses, which
        may be nested: GtkStringFilterMatchMode is Gtk::StringFilter::MatchMode.
        Returns (C++ name relative to the namespace, header)."""
        for split in range(len(name) - 1, 0, -1):
            outer, rest = name[:split], name[split:]
            if not rest[0].isupper():
                continue
            nested = f"{outer}::{rest}"
            header = self.header_for(directory, nested)
            if header and self.header_for(directory, outer):
                return nested, header
        return name, self.header_for(directory, name)


class GTypeOrderIndex:
    """Declaration order of properties and signals, read from the installed
    libadwaita.

    GIR lists both alphabetically and records no ``<source-position>`` for
    either, so the C order has to come from somewhere else. The library itself
    knows it, and knows it exactly:

    * ``g_object_class_list_properties()`` returns the pspecs sorted by
      ``param_id`` (``g_param_spec_pool_list()``'s comparator), and
      ``param_id`` is the ``PROP_*`` enumerator the class passed to
      ``g_object_class_install_properties()`` — i.e. the order of the
      ``props[]`` enum in the ``.c`` file.
    * signal ids are handed out sequentially by ``g_signal_new()``, so sorting
      ``g_signal_list_ids()`` by id recovers registration order, i.e. the order
      of the ``signals[]`` enum. The unsorted order that
      ``g_signal_list_ids()`` returns is keyed by quark and must not be used.

    ``ctypes`` rather than PyGObject: this needs three symbols, and PyGObject
    additionally requires the whole typelib chain (Adw -> Gtk -> cairo) to be
    installed, which is not the case everywhere. Nothing here initialises GTK,
    so it also works without a display.
    """

    # G_TYPE_INTERFACE, i.e. 2 << G_TYPE_FUNDAMENTAL_SHIFT (glib's gtype.h).
    G_TYPE_INTERFACE: int = 2 << 2

    class _GParamSpec(ctypes.Structure):
        # ctypes' own annotation for this uses the private ctypes._CData, so
        # it is left to be inferred rather than restated here.
        _fields_ = (
            ("g_type_instance", ctypes.c_void_p),
            ("name", ctypes.c_char_p),
            ("flags", ctypes.c_uint),
            ("value_type", ctypes.c_size_t),
            ("owner_type", ctypes.c_size_t),
        )

    def __init__(self, available: bool = True) -> None:
        self.properties: dict[str, list[str]] = {}
        self.signals: dict[str, list[str]] = {}
        self.available: bool = False
        self._adw: ctypes.CDLL
        self._gobject: ctypes.CDLL
        if not available:
            return
        libs = self._load_libraries()
        if libs is None:
            return
        self._adw, self._gobject = libs
        self._bind_prototypes()
        self.available = True

    @staticmethod
    def _find_library(name: str, pkg: str) -> str | None:
        found = ctypes.util.find_library(name)
        if found:
            return found
        # find_library() consults ldconfig/dyld, which can miss a library in a
        # prefix that is only on the compiler's search path.
        try:
            libdir = subprocess.run(
                ["pkg-config", "--variable=libdir", pkg],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
        except OSError:
            return None
        if not libdir:
            return None
        for suffix in (".so.0", ".so", ".dylib", "-0.dll"):
            candidate = Path(libdir) / f"lib{name}{suffix}"
            if candidate.is_file():
                return str(candidate)
        return None

    @classmethod
    def _load_libraries(cls) -> tuple[ctypes.CDLL, ctypes.CDLL] | None:
        adw_path = cls._find_library("adwaita-1", "libadwaita-1")
        gobject_path = cls._find_library("gobject-2.0", "gobject-2.0")
        if not adw_path or not gobject_path:
            return None
        try:
            return ctypes.CDLL(adw_path), ctypes.CDLL(gobject_path)
        except OSError:
            return None

    def _bind_prototypes(self) -> None:
        gobject = self._gobject
        gobject.g_type_class_ref.restype = ctypes.c_void_p
        gobject.g_type_class_ref.argtypes = [ctypes.c_size_t]
        gobject.g_type_default_interface_ref.restype = ctypes.c_void_p
        gobject.g_type_default_interface_ref.argtypes = [ctypes.c_size_t]
        gobject.g_type_fundamental.restype = ctypes.c_size_t
        gobject.g_type_fundamental.argtypes = [ctypes.c_size_t]
        gobject.g_object_interface_list_properties.restype = ctypes.POINTER(
            ctypes.c_void_p
        )
        gobject.g_object_interface_list_properties.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint),
        ]
        gobject.g_signal_list_ids.restype = ctypes.POINTER(ctypes.c_uint)
        gobject.g_signal_list_ids.argtypes = [
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint),
        ]
        gobject.g_signal_name.restype = ctypes.c_char_p
        gobject.g_signal_name.argtypes = [ctypes.c_uint]
        gobject.g_object_class_list_properties.restype = ctypes.POINTER(ctypes.c_void_p)
        gobject.g_object_class_list_properties.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint),
        ]

    def load(self, get_type_function: str) -> None:
        """Record the orders for one type, given its ``*_get_type()`` name."""
        if not self.available or get_type_function in self.properties:
            return
        try:
            get_type = getattr(self._adw, get_type_function)
        except AttributeError:
            # A type the installed libadwaita is too old to have.
            return
        get_type.restype = ctypes.c_size_t
        get_type.argtypes = []
        gtype = get_type()
        if not gtype:
            return
        # Signals and properties only exist once the class (or, for a
        # GInterface, the default interface) has been initialised.
        is_interface = self._gobject.g_type_fundamental(gtype) == self.G_TYPE_INTERFACE
        vtable = (
            self._gobject.g_type_default_interface_ref(gtype)
            if is_interface
            else self._gobject.g_type_class_ref(gtype)
        )
        if not vtable:
            return
        count = ctypes.c_uint()
        ids = self._gobject.g_signal_list_ids(gtype, ctypes.byref(count))
        self.signals[get_type_function] = [
            self._gobject.g_signal_name(sid).decode()
            for sid in sorted(ids[i] for i in range(count.value))
        ]
        count = ctypes.c_uint()
        list_properties = (
            self._gobject.g_object_interface_list_properties
            if is_interface
            else self._gobject.g_object_class_list_properties
        )
        pspecs = list_properties(vtable, ctypes.byref(count))
        own: list[str] = []
        for i in range(count.value):
            pspec = ctypes.cast(pspecs[i], ctypes.POINTER(self._GParamSpec)).contents
            if pspec.owner_type == gtype:
                own.append(pspec.name.decode())
        self.properties[get_type_function] = own

    def sort_key(
        self, table: dict[str, list[str]], get_type_function: str | None
    ) -> Callable[[str], tuple[int, int]]:
        """A key that orders names by the library's own order, keeping
        anything the library does not know about (a member added after the
        installed version) in its original relative position at the end."""
        order = table.get(get_type_function or "", [])
        position = {name: i for i, name in enumerate(order)}

        def key(name: str) -> tuple[int, int]:
            return (0, position[name]) if name in position else (1, 0)

        return key


class AdwHeaderIndex:
    """Which libadwaita header declares what.

    GIR records a <source-position> for classes, records and functions, but
    not for enumerations, and the .hg layout follows the C headers. Reading
    the installed headers fills that gap for enums, and doubles as the lookup
    for free functions, whose GIR source positions are present but whose
    grouping must agree with everything else."""

    ENUM_RE: re.Pattern[str] = re.compile(
        r"\btypedef\s+enum\b.*?\}\s*(Adw\w+)\s*;", re.S
    )
    FUNC_RE: re.Pattern[str] = re.compile(r"\b(adw_[a-z0-9_]+)\s*\(")
    FINAL_RE: re.Pattern[str] = re.compile(r"G_DECLARE_FINAL_TYPE\s*\(\s*(\w+)")

    def __init__(self, include_dir: Path | None) -> None:
        self.by_type: dict[str, str] = {}
        self.by_function: dict[str, str] = {}
        self.final_types: set[str] = set()
        self.text: dict[str, list[str]] = {}
        if include_dir is None or not include_dir.is_dir():
            return
        for header in sorted(include_dir.glob("adw-*.h")):
            text = header.read_text(errors="replace")
            self.text[header.name] = text.splitlines()
            for m in self.ENUM_RE.finditer(text):
                self.by_type[m.group(1)] = header.name
            for m in self.FUNC_RE.finditer(text):
                self.by_function.setdefault(m.group(1), header.name)
            # GIR's final="1" is not reliable — AdwWrapLayout is declared
            # with G_DECLARE_FINAL_TYPE yet GIR omits the flag — and getting
            # this wrong produces a "typedef redefinition" build error, so
            # the C header is the source of truth (R1.2).
            for m in self.FINAL_RE.finditer(text):
                self.final_types.add(m.group(1))

    def blank_line_between(self, header: str | None, first: int, second: int) -> bool:
        """Whether the C header separates two declarations by a blank line --
        the grouping the .hg is meant to mirror."""
        lines = self.text.get(header or "")
        if not lines or second <= first:
            return True
        return any(not ln.strip() for ln in lines[first : second - 1])

    @staticmethod
    def find_include_dir() -> Path | None:
        for d in (
            "/opt/homebrew/include/libadwaita-1",
            "/usr/include/libadwaita-1",
            "/usr/local/include/libadwaita-1",
        ):
            p = Path(d)
            if p.is_dir():
                return p
        return None


def copyright_holder(line: str) -> str | None:
    """The `Copyright (c) <year> <holder>` part of a comment line, with the
    comment lead-in (`/*` on the first line of a block, ` *` on the rest)
    removed, so the same entry spells the same whether it opened its block or
    not."""
    index = line.find("Copyright (c)")
    return line[index:].rstrip() if index != -1 else None


def existing_license(hg_dir: Path | None, base: str, year: int) -> str:
    """Reuse the license header of the file being regenerated, so the real
    copyright lines survive, and add a line for the current author when the
    file was written by someone else: the project's rule is to add a line
    rather than replace theirs. The .hg's and the .ccg's copyright lines are
    merged, since the two files of a pair must not drift apart. Falls back to
    the default header for genuinely new files."""
    header: str | None = None
    extra: list[str] = []
    seen: set[str] = set()
    if hg_dir is not None:
        for suffix in (".hg", ".ccg"):
            path = hg_dir / f"{base}{suffix}"
            if not path.is_file():
                continue
            text = path.read_text(errors="replace")
            end = text.find("*/")
            if not text.lstrip().startswith("/*") or end == -1:
                continue
            block = text[: end + 2].strip("\n")
            if header is None:
                header = block
                seen = {
                    holder
                    for line in block.splitlines()
                    if (holder := copyright_holder(line)) is not None
                }
                continue
            for line in block.splitlines():
                holder = copyright_holder(line)
                if holder is not None and holder not in seen:
                    seen.add(holder)
                    # Always in continuation form: it is being inserted into
                    # the middle of a block that is already open.
                    extra.append(f" * {holder}")
    if header is None:
        return LICENSE.format(year=year).rstrip("\n")
    lines = header.splitlines()
    last = max((i for i, ln in enumerate(lines) if "Copyright (c)" in ln), default=None)
    if last is not None:
        for line in extra:
            last += 1
            lines.insert(last, line)
        if not any(AUTHOR_EMAIL in ln for ln in lines):
            lines.insert(last + 1, f" * Copyright (c) {year} {AUTHOR}")
    return "\n".join(lines)


def source_header(el: ET.Element) -> str | None:
    """The C header a type is declared in, from GIR's <source-position>.
    This is what decides which .hg a type goes into: the binding mirrors the
    libadwaita header layout, so `adw-view-stack.h` -> `viewstack.hg` with
    AdwViewStackPage, AdwViewStack and AdwViewStackPages all in it."""
    sp = el.find(q("source-position"))
    if sp is None:
        return None
    return Path(sp.attrib.get("filename", "")).name or None


def header_to_base(header: str) -> str:
    """adw-about-dialog.h -> aboutdialog"""
    stem = header[:-2] if header.endswith(".h") else header
    return stem.removeprefix("adw-").replace("-", "").lower()


def source_line(el: ET.Element) -> int | None:
    sp = el.find(q("source-position"))
    if sp is None:
        return None
    try:
        return int(sp.attrib.get("line", ""))
    except ValueError:
        return None


def order_by_source(elements: list[ET.Element]) -> list[ET.Element]:
    """Sort by header line number (GIR's <source-position>), the best
    available proxy for original declaration order — GIR itself lists
    members alphabetically. Elements without a line number keep their
    relative (GIR) order and sort after all positioned ones."""
    indexed = [(source_line(e), i, e) for i, e in enumerate(elements)]
    indexed.sort(key=lambda t: (t[0] is None, t[0] if t[0] is not None else 0, t[1]))
    return [e for _, _, e in indexed]


def to_snake(name: str) -> str:
    s = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    return s.lower()


def to_caps_macro(class_name: str) -> str:
    return "ADW_" + to_snake(class_name).upper()


# ---------------------------------------------------------------------------
# Doc-comment extraction / Doxygen rendering (used only for hand-written
# members — a doc comment above a `_WRAP_*` would replace gmmproc's merged
# documentation instead of adding to it, see R3.9).
# ---------------------------------------------------------------------------

GTKDOC_LINK_RE = re.compile(
    r"\[(?:class|method|ctor|property|signal|enum|flags|func|const|vfunc|iface|struct)@([^\]]+)\]"
)
# Same links, but keeping the `kind` group separate — used by
# TypeMapper.build_deprecated_message(), which needs to resolve e.g.
# `[method@ActionRow.add_prefix]` to the raw C identifier `adw_action_row_
# add_prefix()` (matching ActionRow::get_icon_name's hand-written deprecated
# message) rather than clean_doc_text()'s generic "keep the bare name" rule.
GTKDOC_LINK_KIND_RE = re.compile(r"\[(\w+)@([^\]]+)\]")


# C type names with a C++ wrapper that isn't `<mm namespace>::<rest>`. The
# CamelCase-prefix rule below handles AdwFoo/GtkFoo/GdkFoo/PangoFoo/GskFoo;
# only glib's own single-G names have to be listed.
DOC_TYPE_NAMES = {
    "GObject": "Glib::Object",
    "GObjectClass": "Glib::Object",
    "GValue": "Glib::ValueBase",
    "GVariant": "Glib::VariantBase",
    "GVariantType": "Glib::VariantType",
    "GError": "Glib::Error",
    "GDateTime": "Glib::DateTime",
    "GListModel": "Gio::ListModel",
    "GListStore": "Gio::ListStore",
    "GMenuModel": "Gio::MenuModel",
    "GMenu": "Gio::Menu",
    "GAction": "Gio::Action",
    "GApplication": "Gio::Application",
    "GApplicationFlags": "Gio::Application::Flags",
    "GCancellable": "Gio::Cancellable",
    "GAsyncResult": "Gio::AsyncResult",
    "GIcon": "Gio::Icon",
    "GFile": "Gio::File",
}

# `AdwFoo` -> `Adw::Foo`, `GtkFoo` -> `Gtk::Foo`, ... The prefixes are exactly
# the GIR namespaces whose C types this binding's documentation mentions.
DOC_TYPE_PREFIX_RE = re.compile(r"\b(Adw|Gtk|Gdk|Gsk|Pango|Graphene)([A-Z]\w+)\b")
DOC_LITERALS = {"NULL": "nullptr", "TRUE": "true", "FALSE": "false"}
DOC_LITERAL_RE = re.compile(r"(?<![\w%#])%?\b(NULL|TRUE|FALSE)\b")
CODE_FENCE_RE = re.compile(r"```(?:\w+)?\n(.*?)```", re.S)


def link_to_cpp(kind: str, target: str) -> str:
    """Render one gi-docgen link (`[method@Adw.Banner.set_title]`) the way the
    C++ API spells it.

    gmmproc's DocsParser does the same substitution for the documentation it
    merges in from `<defs>_docs.xml`; the blocks this generator writes for
    hand-written members bypass that machinery (R3.9), so they have to do it
    themselves or they end up documenting the C API."""
    # `Ns.Type.member`, `Ns.Type:property`, `Ns.Type::signal`, or any of those
    # without the namespace (which then means Adw).
    head, sep, member = (
        target.partition("::") if "::" in target else target.partition(":")
    )
    parts = head.split(".")
    if parts and parts[0] in NS_TO_MM and len(parts) > 1:
        namespace, parts = NS_TO_MM[parts[0]], parts[1:]
    else:
        namespace = "Adw"
    if kind in ("class", "iface", "struct", "enum", "flags"):
        return f"{namespace}::{'.'.join(parts)}"
    if kind == "func":
        # A namespace-scope function: the last component is the function.
        scope = "::".join([namespace] + parts[:-1])
        return f"{scope}::{parts[-1]}()"
    scope = "::".join([namespace] + parts[:-1]) if len(parts) > 1 else namespace
    name = parts[-1] if parts else ""
    if kind == "ctor":
        return f"{scope}::{ctor_to_factory_name(name)}()"
    if kind == "vfunc":
        return f"{scope}::{name}_vfunc()"
    if kind == "const":
        return name
    if sep and member:
        # `[property@Foo:some-prop]` / `[signal@Foo::some-signal]`; here the
        # type name is the whole head and `member` is the property or signal.
        scope = (
            "::".join([namespace] + head.split(".")[1:])
            if "." in head
            else f"{namespace}::{head}"
        )
        prefix = "signal_" if sep == "::" else "property_"
        return f"{scope}::{prefix}{member.replace('-', '_')}()"
    return f"{scope}::{name}()"


def clean_doc_text(text: str) -> str:
    """GTK-doc/gi-docgen -> Doxygen, translating the C API's spelling into the
    C++ one: links become qualified C++ names, C type names become their
    wrappers, `NULL`/`TRUE`/`FALSE` become the C++ literals, and `@word`
    becomes Doxygen's `@a word`. Fenced code blocks are handled before this by
    doc_paragraphs(), which turns them into @code/@endcode."""
    text = GTKDOC_LINK_KIND_RE.sub(lambda m: link_to_cpp(m.group(1), m.group(2)), text)
    text = text.replace("`", "")
    text = DOC_LITERAL_RE.sub(lambda m: f"<tt>{DOC_LITERALS[m.group(1)]}</tt>", text)
    text = re.sub(
        r"\b(" + "|".join(DOC_TYPE_NAMES) + r")\b",
        lambda m: DOC_TYPE_NAMES[m.group(1)],
        text,
    )
    text = DOC_TYPE_PREFIX_RE.sub(lambda m: f"{m.group(1)}::{m.group(2)}", text)
    text = re.sub(r"(?<![\w@])@([A-Za-z_]\w*)", r"@a \1", text)
    return " ".join(text.split())


def m4_safe(text: str) -> str:
    """Strip characters m4 would eat from text that ends up *inside* a
    gmmproc macro argument (a `deprecated "..."` message). The WrapParser
    protects backticks/apostrophes in ordinary text and comments, but not in
    macro arguments, so an apostrophe there silently breaks quoting (R10.1)."""
    return text.replace("`", "'").replace("'", "")


BULLET_RE = re.compile(r"^\s*([*+-]|\d+\.)\s+")
# Marks a paragraph that render_doxygen() must emit verbatim rather than
# reflow. gmmproc's DocsParser does the same for gtk-doc's `|[ ... ]|`.
CODE_BLOCK_MARKER = "\x01"


def split_doc_blocks(text: str) -> list[str]:
    """Split a doc comment into paragraphs, keeping fenced code blocks whole
    and marking them with CODE_BLOCK_MARKER. Without this the fence markers
    are stripped as backticks and the code is reflowed into the prose — which
    is where `Example: c adw_breakpoint_add_setters (breakpoint, ...)` came
    from."""
    blocks: list[str] = []
    position = 0
    for match in CODE_FENCE_RE.finditer(text):
        blocks += re.split(r"\n\s*\n", text[position : match.start()].strip())
        blocks.append(CODE_BLOCK_MARKER + match.group(1).rstrip())
        position = match.end()
    blocks += re.split(r"\n\s*\n", text[position:].strip())
    return [b for b in blocks if b.strip()]


def doc_paragraphs(el: ET.Element) -> list[str]:
    """Split the GTK-doc text into paragraphs, keeping list items as
    paragraphs of their own so that render_doxygen() does not reflow a
    bullet list into one run-on sentence. Items are normalised to Doxygen's
    `-` marker and flagged with a leading \x00 so the renderer can keep the
    hanging indent."""
    d = el.find(q("doc"))
    if d is None or not d.text:
        return []
    out: list[str] = []
    for raw in split_doc_blocks(d.text.strip()):
        if not raw.strip():
            continue
        if raw.startswith(CODE_BLOCK_MARKER):
            out.append(raw)
            continue
        lines = raw.splitlines()
        if not any(BULLET_RE.match(ln) for ln in lines):
            out.append(clean_doc_text(raw))
            continue
        # Re-join wrapped continuation lines onto their bullet, then emit
        # one paragraph per item.
        items: list[str] = []
        for ln in lines:
            if BULLET_RE.match(ln):
                items.append(BULLET_RE.sub("", ln, count=1))
            elif items:
                items[-1] += " " + ln.strip()
            else:
                out.append(clean_doc_text(ln))
        out.extend("\x00" + clean_doc_text(i) for i in items if i.strip())
    return out


def doc_oneline(el: ET.Element) -> str | None:
    """The whole doc collapsed onto one line, for a `@param`/`@return` or a
    plain `//` comment. A fenced code block cannot survive that, so it is
    dropped rather than run together with the prose around it."""
    d = el.find(q("doc"))
    if d is None or not d.text:
        return None
    blocks = split_doc_blocks(d.text)
    prose: list[str] = []
    for block in blocks:
        if block.startswith(CODE_BLOCK_MARKER):
            # The paragraph that introduced it ("Example:") introduces nothing
            # now, so it goes too.
            if prose and prose[-1].rstrip().endswith(":"):
                prose.pop()
            continue
        prose.append(block)
    return clean_doc_text(" ".join(prose)) or None


def render_doxygen(
    indent: str,
    paragraphs: list[str],
    newin: str | None,
    params: list[tuple[str, str | None]],
    return_doc: str | None,
    deprecated: str | None = None,
) -> list[str]:
    """Render a Doxygen block matching CLAUDE.md's hand-written-member
    convention: one-line summary, optional extra paragraph(s), @newin,
    then @param per parameter, then @return."""
    wrapper = textwrap.TextWrapper(
        width=77, break_long_words=False, break_on_hyphens=False
    )
    bullet_wrapper = textwrap.TextWrapper(
        width=77,
        break_long_words=False,
        break_on_hyphens=False,
        initial_indent="- ",
        subsequent_indent="  ",
    )
    content: list[str] = []
    prev_bullet = False
    for i, para in enumerate(paragraphs):
        bullet = para.startswith("\x00")
        # Blank line between paragraphs, but not between consecutive list
        # items — Doxygen would end the list.
        if i > 0 and not (bullet and prev_bullet):
            content.append("")
        if para.startswith(CODE_BLOCK_MARKER):
            # Verbatim, in a Doxygen code block: this is C sample code from
            # the libadwaita docs, and reflowing it destroys it.
            content.append("@code")
            content.extend(para[len(CODE_BLOCK_MARKER) :].splitlines())
            content.append("@endcode")
        elif bullet:
            content.extend(bullet_wrapper.wrap(para[1:]) or ["-"])
        else:
            content.extend(wrapper.wrap(para) or [""])
        prev_bullet = bullet

    # @newin/@deprecated form their own group, separated from the @param/
    # @return group by a blank ` *` line — matches every hand-written
    # example (e.g. CssClassBinding::bind_property_to_css_class_full()'s
    # `@newin{1,10}` followed by a blank line, then `@param source ...`).
    version_tags: list[str] = []
    if newin:
        parts = newin.split(".")[:2]
        version_tags.append(f"@newin{{{','.join(parts)}}}")
    if deprecated:
        version_tags.extend(wrapper.wrap(f"@deprecated {deprecated}"))

    param_tags: list[str] = []
    for pname, pdoc in params:
        text = f"@param {pname} " + (pdoc if pdoc else "TODO(gir_to_hg): undocumented.")
        param_tags.extend(wrapper.wrap(text) or [f"@param {pname}"])
    if return_doc:
        param_tags.extend(wrapper.wrap(f"@return {return_doc}"))

    if version_tags or param_tags:
        if content:
            content.append("")
        content.extend(version_tags)
        if version_tags and param_tags:
            content.append("")
        content.extend(param_tags)
    if not content:
        content = ["TODO(gir_to_hg): undocumented."]

    out = [f"{indent}/** {content[0]}".rstrip()]
    for line in content[1:]:
        out.append(f"{indent} * {line}" if line else f"{indent} *")
    out.append(f"{indent} */")
    return out


@dataclass
class Param:
    name: str
    cpp_type: str | None  # None if unsupported


@dataclass
class TypeResult:
    cpp_type: str | None
    mm_namespaces: set[str] = field(default_factory=set)
    sibling_adw_types: set[str] = field(default_factory=set)
    # Siblings referenced only through a pointer or RefPtr: a forward
    # declaration is enough for the header, which is how an include cycle
    # between two .hg files gets broken.
    soft_sibling_adw_types: set[str] = field(default_factory=set)
    m4_conversions: set[str] = field(default_factory=set)
    # True for `Glib::RefPtr<T>` where T is a plain (non-widget) GObject/
    # interface, or a _CLASS_OPAQUE_REFCOUNTED record (e.g. SpringParams).
    # Whether such a return actually needs `refreturn` is decided by the C
    # transfer-ownership annotation, not by the shape (R3.4) — see
    # map_return().
    plain_gobject_refptr: bool = False
    # True for wrapper *value* types (RefPtr, ustring, boxed value classes,
    # std::vector): passed as `const T&` rather than by value. Decided by the
    # mapper, which is the only place that knows what shape it produced.
    by_const_ref: bool = False
    # A C callback mapped to a slot: gmmproc cannot wrap these itself when a
    # GDestroyNotify is involved (see wrap_method).
    is_slot: bool = False


# Namespaces this codebase includes via a specific per-type header rather
# than the umbrella one — `#include <gdkmm.h>`/`<giomm.h>` never appear in
# any hand-written .hg, only `<gdkmm/paintable.h>`, `<giomm/cancellable.h>`,
# etc. Gtk and Glib do have some umbrella-header holdouts (e.g. banner.hg's
# `<gtkmm.h>`), but the specific-header form (avatar.hg's `<gtkmm/widget.h>`,
# breakpoint.hg's `<glibmm/object.h>`/`<glibmm/ustring.h>`/`<glibmm/value.h>`)
# is preferred, so that's what's generated here too.
SPECIFIC_INCLUDE_DIRS = {
    "Gtk": "gtkmm",
    "Gdk": "gdkmm",
    "GdkPixbuf": "gdkmm",
    "Gio": "giomm",
    "Pango": "pangomm",
    "GLib": "glibmm",
    "GObject": "glibmm",
}


class TypeMapper:
    def __init__(
        self,
        index: GirIndex,
        enum_owner: dict[str, EnumOwner],
        records: dict[str, RecordClassification],
        mm_headers: MmHeaderIndex | None = None,
    ) -> None:
        self.index: GirIndex = index
        self.mm_headers: MmHeaderIndex | None = mm_headers
        # qualified enum name -> (owning Adw class name or None, local C++ name)
        self.enum_owner: dict[str, EnumOwner] = enum_owner
        # qualified record name -> classification (see classify_records)
        self.records: dict[str, RecordClassification] = records
        # Qualified name -> <callback> element, for mapping C callback types
        # to sigc::slot (see map_callback).
        self.callbacks: dict[str, ET.Element] = index.callbacks
        # The Adw type currently being generated: a nested enum only needs
        # qualifying when it is named from outside its own class.
        self.current_type: str | None = None
        # ... and its GIR `version`, the floor for its members' `newin` tags
        # (see member_version). None while namespace-scope members are built.
        self.class_version: str | None = None
        # Object types a C function consumes but that also appear borrowed,
        # so the reference has to be added per call site rather than by a
        # type-keyed conversion.
        self.consumed_needing_body: set[str] = set()
        # Set while mapping a context that stores the object — a constructor
        # parameter or a callback signature — where the generic GObject base
        # is a RefPtr rather than a reference (see map()).
        self.object_by_refptr: bool = False
        # Every conversion this run turned out to need, written to one .m4.
        self.conversions: set[str] = set()
        # Side-channel accumulator for specific per-type includes seen
        # during the current class/record's generation (see
        # SPECIFIC_INCLUDE_DIRS) — reset per class/record by the caller,
        # since threading one more set through every TypeResult/WrappedMember
        # call site in this file isn't worth the churn for a single-threaded,
        # one-class-at-a-time generator.
        self.specific_includes: set[str] = set()

    def note_specific_include(self, ns: str, local_name: str) -> None:
        """Note the header a foreign C++ type really lives in. Falling back
        to `<dir/name.h>` only happens when the installed headers could not
        be scanned; most of those guesses do not exist (there is no
        `gtkmm/textdirection.h`)."""
        directory = SPECIFIC_INCLUDE_DIRS.get(ns)
        if not directory:
            return
        header = (
            self.mm_headers.header_for(directory, local_name)
            if self.mm_headers
            else None
        )
        self.specific_includes.add(
            f"<{header}>" if header else f"<{directory}/{local_name.lower()}.h>"
        )

    def note_raw_include(self, include: str) -> None:
        self.specific_includes.add(include)

    def note_conversions(self, qualified: str) -> None:
        # The conversions land in the generated .m4, which the module's
        # convert file includes — the .hg needs no include for them.
        lines = CONVERSIONS_BY_TYPE.get(qualified)
        if lines:
            self.conversions.update(lines)

    def _note_enums_include(self, ns: str) -> None:
        directory = SPECIFIC_INCLUDE_DIRS.get(ns)
        if directory:
            self.specific_includes.add(f"<{directory}/enums.h>")

    def foreign_enum(self, ns: str, name: str) -> str:
        """C++ name of a foreign enum, which the binding may nest in a class
        (GtkStringFilterMatchMode -> Gtk::StringFilter::MatchMode), plus the
        header that declares it."""
        directory = SPECIFIC_INCLUDE_DIRS.get(ns)
        mm_ns = NS_TO_MM.get(ns, ns)
        if not directory or self.mm_headers is None:
            self._note_enums_include(ns)
            return f"{mm_ns}::{name}"
        local, header = self.mm_headers.resolve_enum(directory, name)
        if header:
            self.specific_includes.add(f"<{header}>")
        else:
            self._note_enums_include(ns)
        return f"{mm_ns}::{local}"

    def reset_specific_includes(self) -> set[str]:
        taken, self.specific_includes = self.specific_includes, set()
        return taken

    def resolve_gtkdoc_link(
        self, kind: str, target: str, default_ns: str = "Adw"
    ) -> str:
        """Render a single gtk-doc `[kind@target]` reference the way this
        codebase's hand-written `deprecated "..."` strings do: a `[class@
        Foo.Bar]` becomes the fully-qualified C++ type (`Adw::AboutDialog`,
        per AboutWindow's hand-written messages), while a `[method@Foo.bar]`/
        `[ctor@Foo.bar]`/`[func@bar]` becomes the raw C function call (`adw_
        action_row_add_prefix()`, per ActionRow::get_icon_name's)."""
        if kind in ("class", "iface", "interface", "struct"):
            ns = target.split(".")[0] if "." in target else default_ns
            short = target.split(".")[-1]
            return f"{NS_TO_MM.get(ns, ns)}::{short}"
        if kind in ("method", "ctor", "vfunc"):
            # Name the C++ method, not the C function: these strings end up
            # in user-facing `deprecated "..."` messages.
            if "." in target:
                cls_part, member = target.rsplit(".", 1)
                ns = cls_part.split(".")[0] if "." in cls_part else default_ns
                cls = cls_part.split(".")[-1]
                if kind == "ctor":
                    member = ctor_to_factory_name(member)
                return f"{NS_TO_MM.get(ns, ns)}::{cls}::{member}()"
            return f"{target}()"
        if kind == "func":
            return f"{target.split('.')[-1]}()"
        if kind in ("property", "signal"):
            return target.replace(".", "::").replace(":", "::")
        if kind in ("enum", "const", "vfunc"):
            return target.split(".")[-1]
        return target

    def build_deprecated_message(
        self,
        member_el: ET.Element,
        class_name: str,
        class_dep_version: str | None,
        default_ns: str = "Adw",
    ) -> str | None:
        """Build a `deprecated "..."` message the way this codebase's
        hand-written members do: prefer the GIR <doc-deprecated> text (with
        its gtk-doc links resolved — see resolve_gtkdoc_link()) when it's a
        short, self-contained sentence; fall back to the generic "{Class} is
        deprecated in libadwaita {version}." form (matching e.g. Flap's and
        ViewSwitcherTitle's hand-written messages) when the doc text is a
        markdown link to an external migration guide instead, or missing."""
        dep, own_version = gir_deprecated(member_el)
        if not dep:
            return None
        version = own_version or class_dep_version
        dd = member_el.find(q("doc-deprecated"))
        if dd is not None and dd.text and "](" not in dd.text:
            resolved = GTKDOC_LINK_KIND_RE.sub(
                lambda m: self.resolve_gtkdoc_link(m.group(1), m.group(2), default_ns),
                dd.text.strip(),
            )
            resolved = " ".join(resolved.split())
            if resolved and len(resolved) <= 120:
                if not resolved.endswith("."):
                    resolved += "."
                return m4_safe(resolved)
        if version:
            return f"Adw::{class_name} is deprecated in libadwaita {version}."
        return "See the libadwaita documentation."

    def map(
        self,
        type_el: ET.Element | None,
        default_ns: str,
        transfer: str,
        nullable: bool,
        for_param: bool = False,
        for_property: bool = False,
        for_return: bool = False,
    ) -> TypeResult:
        if type_el is None:
            return TypeResult(None)
        if type_el.tag == q("array"):
            # Any array of a mappable element type becomes std::vector<T>;
            # the element is mapped by the same rules as everything else, so
            # arrays of enums, objects or boxed types work as well as arrays
            # of primitives.
            elem_type_el = type_el.find(q("type"))
            if elem_type_el is None:
                return TypeResult(None)
            elem = self.map(elem_type_el, default_ns, transfer, False)
            if elem.cpp_type is None:
                return TypeResult(None)
            vec_type = f"std::vector<{elem.cpp_type}>"
            if for_param:
                vec_type = f"const {vec_type}&"
            c_array_type = type_el.attrib.get(qc("type"), "")
            if elem.cpp_type not in ("Glib::ustring", "std::string"):
                # glibmm registers the string vectors itself.
                self.conversions.update(vector_conversions(elem.cpp_type, c_array_type))
                self.note_raw_include("<glibmm/vectorutils.h>")
            return TypeResult(
                vec_type,
                elem.mm_namespaces,
                elem.sibling_adw_types,
                soft_sibling_adw_types=elem.soft_sibling_adw_types,
                by_const_ref=for_param,
            )
        name = type_el.attrib.get("name")
        if name is None:
            return TypeResult(None)
        if name in PRIMITIVES:
            if name in ("utf8", "filename"):
                self.note_specific_include("GLib", "ustring")
            return TypeResult(
                PRIMITIVES[name],
                by_const_ref=name in ("utf8", "filename"),
            )

        qualified = self.index.qualify(name, default_ns)
        if qualified in self.enum_owner:
            entry = self.enum_owner[qualified]
            owner, local = entry.owner, entry.local
            ns = qualified.split(".")[0]
            mm_ns = {ns} if ns != "Adw" else set()
            siblings: set[str] = set()
            cpp = local
            if owner:
                # A nested enum needs qualifying unless it is named from
                # inside its own class *and* in a position that is looked up
                # in class scope. A parameter type is; a return type is not
                # — in `Banner::ButtonStyle Banner::get_button_style()` the
                # return type precedes the class scope — and neither is the
                # type in _WRAP_PROPERTY, which the macro also emits at
                # namespace scope.
                if owner != self.current_type or for_return or for_property:
                    cpp = f"{owner}::{local}"
                if owner != self.current_type:
                    siblings.add(owner)
            else:
                # A standalone enum lives in whichever file its C header
                # maps to, so referencing it from elsewhere needs that
                # header. `local` is the type name, and the file it lands in
                # is resolved by the caller's include logic.
                if ns != "Adw":
                    cpp = self.foreign_enum(ns, local)
                else:
                    siblings.add(local)
            return TypeResult(cpp, mm_ns, siblings)

        if qualified in RAW_C_TYPES:
            return TypeResult(RAW_C_TYPES[qualified])

        if qualified in BOXED_TYPE_OVERRIDES:
            ns = qualified.split(".")[0]
            self.note_conversions(qualified)
            cpp = BOXED_TYPE_OVERRIDES[qualified]
            self.note_specific_include(ns, cpp.split("::")[-1])
            return TypeResult(
                cpp,
                {ns} if ns != "Adw" else set(),
                by_const_ref=True,
            )

        t = self.index.get(qualified)
        if t is None:
            return TypeResult(None)

        ns = qualified.split(".")[0]
        mm_ns: set[str] = {ns} if ns != "Adw" else set()
        siblings = {t.element.attrib["name"]} if ns == "Adw" else set()
        # Bare name for Adw types: the generated code always lives inside
        # `namespace Adw { ... }` itself, so "Adw::Toggle" would be needless
        # (and inconsistent with e.g. parent_chain_class_args()/the
        # `implements` list, which already omit it).
        self.note_conversions(qualified)
        mm_class = CLASS_NAME_OVERRIDES.get(qualified) or (
            t.element.attrib["name"]
            if ns == "Adw"
            else f"{NS_TO_MM.get(ns, ns)}::{t.element.attrib['name']}"
        )
        if t.kind in ("enumeration", "bitfield"):
            # Resolved separately: a foreign enum may be nested in a class
            # and rarely lives in a header named after itself.
            if ns != "Adw":
                mm_class = self.foreign_enum(ns, t.element.attrib["name"])
            return TypeResult(mm_class, mm_ns, siblings)

        if ns != "Adw":
            # Strip any template arguments: the header is named after the
            # class template (Gtk::Expression<Glib::ustring> -> Expression).
            plain = mm_class.split("<")[0]
            self.note_specific_include(ns, plain.split("::")[-1])

        if t.kind == "record":
            if ns != "Adw":
                # A foreign record with a GType is a boxed type, and glibmm/
                # gtkmm/pangomm wrap it as a value class of the same name
                # (Gdk::RGBA, Gdk::Rectangle, Pango::AttrList, ...). The few
                # whose C++ name differs are in BOXED_TYPE_OVERRIDES above.
                if not t.element.attrib.get(qg("get-type")):
                    return TypeResult(None)
                return TypeResult(mm_class, mm_ns, siblings, by_const_ref=True)
            rec = self.records.get(qualified)
            if rec is None or rec.kind == "unusable":
                return TypeResult(None)
            local_class = t.element.attrib["name"]
            if rec.kind == "refcounted":
                self.note_raw_include("<glibmm/refptr.h>")
                return TypeResult(
                    f"Glib::RefPtr<{local_class}>",
                    mm_ns,
                    siblings,
                    plain_gobject_refptr=True,
                    by_const_ref=True,
                )
            # Boxed: by value, and by value in parameters too — this
            # codebase passes its own boxed records that way (see
            # Breakpoint::set_condition).
            return TypeResult(local_class, mm_ns, siblings)

        if t.kind in ("class", "interface"):
            soft: set[str] = siblings if ns == "Adw" else set()
            if (
                qualified == "GObject.Object"
                and for_param
                and not self.object_by_refptr
            ):
                # The generic base as a plain method parameter: a reference
                # accepts any wrapper directly (add_setter(label, ...)). A
                # constructor parameter keeps the RefPtr form, because it
                # becomes a property the object holds a reference to.
                return TypeResult(f"{mm_class}&", mm_ns, siblings)
            if self.index.is_widget(qualified):
                # Matches every hand-written widget parameter checked
                # (ActionRow::add_prefix, Carousel::append, HeaderBar::
                # pack_start, ...): non-nullable -> reference, nullable
                # (e.g. Leaflet::reorder_child_after's `sibling`) -> pointer.
                # Only applies to parameters — widget-returning getters
                # (get_widget(), get_content(), ...) stay `T*` regardless.
                if for_param and not nullable:
                    return TypeResult(
                        f"{mm_class}&", mm_ns, siblings, soft_sibling_adw_types=soft
                    )
                return TypeResult(
                    f"{mm_class}*", mm_ns, siblings, soft_sibling_adw_types=soft
                )
            self.note_raw_include("<glibmm/refptr.h>")
            return TypeResult(
                f"Glib::RefPtr<{mm_class}>",
                mm_ns,
                siblings,
                soft_sibling_adw_types=soft,
                plain_gobject_refptr=True,
                by_const_ref=True,
            )

        return TypeResult(None)

    def map_callback(self, type_el: ET.Element, default_ns: str) -> TypeResult | None:
        """Map a GIR <callback> type to a `sigc::slot<R(Args...)>`, built from
        the callback's own signature: its user_data parameter disappears into
        the slot's bound state, which is the whole point of the C++ form.
        Returns None when the callback isn't a callback type, or when one of
        its parameters can't be mapped."""
        name = type_el.attrib.get("name")
        if name is None:
            return None
        qualified = self.index.qualify(name, default_ns)
        cb = self.callbacks.get(qualified)
        if cb is None:
            return None
        override = CALLBACK_TYPE_OVERRIDES.get(qualified)
        if override is not None:
            cpp, include = override
            self.note_raw_include(include)
            return TypeResult(cpp, by_const_ref=True, is_slot=True)
        ret = cb.find(q("return-value"))
        ret_type_el = ret.find(q("type")) if ret is not None else None
        ret_res = self.map(ret_type_el, qualified.split(".")[0], "none", False)
        if ret_res.cpp_type is None:
            return None
        mm_ns = set(ret_res.mm_namespaces)
        siblings = set(ret_res.sibling_adw_types)
        arg_types: list[str] = []
        previous, self.object_by_refptr = self.object_by_refptr, True
        for p in collect_params(cb):
            t = p.find(q("type"))
            if t is not None and t.attrib.get("name") == "gpointer":
                continue  # the user_data the slot replaces
            pparam, pres = self.map_param(p, qualified.split(".")[0])
            if pparam.cpp_type is None:
                self.object_by_refptr = previous
                return None
            mm_ns |= pres.mm_namespaces
            siblings |= pres.sibling_adw_types
            arg_types.append(pparam.cpp_type)
        self.object_by_refptr = previous
        self.note_raw_include("<sigc++/slot.h>")
        return TypeResult(
            f"sigc::slot<{ret_res.cpp_type}({', '.join(arg_types)})>",
            mm_ns,
            siblings,
            by_const_ref=True,
            is_slot=True,
        )

    def map_param(
        self, param_el: ET.Element, default_ns: str, for_signal: bool = False
    ) -> tuple[Param, TypeResult]:
        """Map one <parameter>. `for_signal` suppresses the widget-by-
        reference form: a signal parameter is converted C -> C++ through the
        conversion table (R7.2), and the registered conversions for widget
        pointers produce `T*`, not `T&`."""
        name = param_el.attrib.get("name", "")
        type_el = param_el.find(q("type"))
        if type_el is None:
            type_el = param_el.find(q("array"))
        transfer = param_el.attrib.get("transfer-ownership", "none")
        nullable = param_el.attrib.get("nullable") == "1"
        if type_el is not None and type_el.tag == q("type"):
            cb = self.map_callback(type_el, default_ns)
            if cb is not None:
                return Param(name, f"const {cb.cpp_type}&"), cb
        res = self.map(
            type_el, default_ns, transfer, nullable, for_param=not for_signal
        )
        cpp = res.cpp_type
        if cpp is None:
            return Param(name, None), res
        # Wrapper value types go by const&; the mapper flagged which ones
        # those are, so there is no type-name matching to keep in sync here.
        if res.by_const_ref and not cpp.startswith("const "):
            cpp = f"const {cpp}&"
        return Param(name, cpp), res

    def map_return(
        self, method_el: ET.Element, default_ns: str
    ) -> tuple[Param, TypeResult, bool]:
        element = LIST_MODEL_ITEM_TYPES.get(method_el.attrib.get(qc("identifier"), ""))
        if element:
            self.conversions.add(list_model_conversion(element))
            self.note_raw_include("<libadwaitamm/listmodelview.h>")
            return (
                Param("", f"ListModelView<{element}>"),
                TypeResult(f"ListModelView<{element}>", sibling_adw_types={element}),
                False,
            )
        rv = method_el.find(q("return-value"))
        type_el = rv.find(q("type")) if rv is not None else None
        if type_el is None and rv is not None:
            type_el = rv.find(q("array"))
        transfer = (
            rv.attrib.get("transfer-ownership", "none") if rv is not None else "none"
        )
        nullable = rv.attrib.get("nullable") == "1" if rv is not None else False
        res = self.map(type_el, default_ns, transfer, nullable, for_return=True)
        # R3.4: `refreturn` is needed exactly when the C function hands back
        # a *borrowed* reference (transfer none) and the C++ type is a
        # Glib::RefPtr<>. A (transfer full) result — every `*_new()`-style
        # factory, `*_ref()`, ... — already owns its reference, and adding
        # `refreturn` there would leak. The C++ signature alone can't decide
        # this, so it is read off the GIR annotation rather than inferred
        # from staticness.
        refreturn = res.plain_gobject_refptr and transfer == "none"
        # libadwaita annotates its refcounted-record getters (transfer full)
        # as if they handed over a reference, but they return the instance
        # the object keeps — adw_carousel_get_scroll_params() and friends.
        # Believing the annotation drops a reference the caller never owned.
        if not refreturn and res.plain_gobject_refptr and type_el is not None:
            name = method_el.attrib.get("name", "")
            qualified = self.index.qualify(type_el.attrib.get("name", ""), default_ns)
            record = self.records.get(qualified)
            if (
                record is not None
                and record.kind == "refcounted"
                and name.startswith("get_")
            ):
                refreturn = True
        return Param("", res.cpp_type), res, refreturn


def collect_params(method_el: ET.Element) -> list[ET.Element]:
    params_el = method_el.find(q("parameters"))
    if params_el is None:
        return []
    return [p for p in params_el if p.tag == q("parameter")]


@dataclass
class IncludeNeeds:
    """What one rendered chunk of a file needs `#include`d.

    A generated .hg gathers these from every type it declares *and* from the
    free functions that share its header, which have no type of their own —
    hence a class of its own rather than fields on TypeInfo."""

    specific_includes: set[str] = field(default_factory=set)
    mm_namespaces: set[str] = field(default_factory=set)
    sibling_adw_types: set[str] = field(default_factory=set)


@dataclass
class TypeInfo(IncludeNeeds):
    """What render_body() needs about one wrapped Adw type.

    Every field has a default so that the two subclasses can add their own
    (a dataclass may not put a defaulted field before a non-defaulted one),
    and so that the gather_* functions can keep constructing these by keyword.
    """

    name: str = ""
    header: str | None = None
    source_line: int | None = None
    c_type: str = ""
    caps: str = ""
    deprecated: bool = False
    enum_lines: list[str] = field(default_factory=list)
    factory_lines: list[str] = field(default_factory=list)
    method_lines: list[str] = field(default_factory=list)
    # Hand-written bodies for this type, and what only they need included.
    ccg_lines: list[str] = field(default_factory=list)
    ccg_includes: set[str] = field(default_factory=set)
    # Siblings referenced only where a forward declaration would do, so an
    # include cycle can be broken by declaring them instead (see render_hg).
    soft_sibling_adw_types: set[str] = field(default_factory=set)
    # The parent's private header, which the generated `*_p.h` includes (R10).
    # Only classes have one; records leave it unset.
    pinclude: str | None = None


@dataclass
class ClassInfo(TypeInfo):
    """A `_CLASS_GOBJECT`/`_CLASS_GTKOBJECT`/`_CLASS_INTERFACE` type."""

    abstract: bool = False
    is_widget: bool = False
    is_interface: bool = False
    iface_struct: str | None = None
    final: bool = False
    initially_unowned: bool = False
    unmanageable: bool = False
    custom_dtor: bool = False
    needs_create: bool = False
    creates_publicly: bool = False
    has_zero_arg_new: bool = False
    parent_mm: str = ""
    parent_ctype: str = ""
    implements: list[str] = field(default_factory=list)
    class_prologue: list[str] = field(default_factory=list)
    ctor_lines: list[str] = field(default_factory=list)
    create_lines: list[str] = field(default_factory=list)
    func_lines: list[str] = field(default_factory=list)
    prop_lines: list[str] = field(default_factory=list)
    signal_lines: list[str] = field(default_factory=list)
    vfunc_lines: list[str] = field(default_factory=list)


@dataclass
class RecordInfo(TypeInfo):
    """A `_CLASS_BOXEDTYPE` or `_CLASS_OPAQUE_REFCOUNTED` type."""

    kind: str = "boxed"
    copy_fn: str | None = None
    free_fn: str | None = None
    ref_fn: str | None = None
    unref_fn: str | None = None
    refcounted_boxed: bool = False
    ignore_fns: list[str] = field(default_factory=list)
    steal_lines: list[str] = field(default_factory=list)


@dataclass
class EnumOwner:
    """Where one top-level Adw enum ends up: nested in a class or record, or
    standalone. See compute_enum_owners()."""

    local: str
    """The C++ name it gets, relative to its owner (or the file, if none)."""
    owner: str | None = None
    """The Adw type it nests in, or None when it stands alone."""
    owner_kind: str | None = None
    """'class' or 'record'; None when it stands alone."""
    header: str | None = None
    """The libadwaita header that declares it, which decides its .hg file."""


@dataclass
class RecordClassification:
    """How classify_records() sees one Adw `record`: which of the three
    lifetime shapes it has, and the C functions that implement it."""

    element: ET.Element
    kind: str
    copy_fn: str | None = None
    free_fn: str | None = None
    gtype_fn: str | None = None
    ref_fn: str | None = None
    unref_fn: str | None = None


@dataclass
class WrappedMember:
    lines: list[str]  # rendered lines, already indented
    mm_namespaces: set[str] = field(default_factory=set)
    sibling_adw_types: set[str] = field(default_factory=set)
    soft_sibling_adw_types: set[str] = field(default_factory=set)
    m4_conversions: set[str] = field(default_factory=set)
    source_line: int | None = None
    # Hand-written implementation for this member, if any. Hand-written code
    # belongs in the .ccg, never inline in the .hg (R4.1): the .ccg's text is
    # emitted into the generated .cc ahead of all generated bodies (R4.3).
    ccg_lines: list[str] = field(default_factory=list)
    # Includes needed only by the hand-written .ccg body, not by the header.
    ccg_includes: set[str] = field(default_factory=set)
    # Lines this member needs in the class body *before* the first access
    # specifier, i.e. in the private section _CLASS_* opens (R2.1) — only
    # Adw::Application's custom_class_init() so far.
    class_prologue: list[str] = field(default_factory=list)
    # Whether the class must carry _CUSTOM_DTOR because this member's
    # hand-written .ccg defines the destructor (R1.5).
    custom_dtor: bool = False


def render_call(macro: str, args: list[str], indent: str) -> list[str]:
    """Render `_MACRO(arg1, arg2, ...)`, wrapping onto a continuation line
    (aligned under the opening paren) past ~100 columns, roughly matching
    the project's clang-format output for these macro calls."""
    one_line = f"{indent}{macro}(" + ", ".join(args) + ")"
    if len(one_line) <= 100:
        return [one_line]
    cont_indent = indent + " " * (len(macro) + 1)
    lines: list[str] = []
    cur = f"{indent}{macro}("
    first = True
    for i, a in enumerate(args):
        piece = a + ("," if i < len(args) - 1 else ")")
        sep = "" if first else " "
        if first or len(cur) + len(sep) + len(piece) <= 100:
            cur += sep + piece
            first = False
        else:
            lines.append(cur)
            cur = cont_indent + piece
    lines.append(cur)
    return lines


# Name prefixes of methods that only ask the object something. libadwaita
# marks no instance parameter `const`, and GIR records nothing about it, so
# the name is all there is to go on. `calculate_`/`compute_`/`to_` are here
# because gtkmm marks their equivalents const (Gtk::Widget::compute_bounds(),
# Gtk::TreePath::to_string()) and because the hand-written .hg files in this
# project already do — SpringAnimation::calculate_value() is const there.
# Marking a method const is cheap to be wrong about in one direction only:
# gmmproc simply const_casts the instance pointer (R3.3), so the risk is an
# over-promising API, not a miscompile.
QUERY_METHOD_PREFIXES = ("get_", "is_", "has_", "to_", "calculate_", "compute_")


def is_const_method(name: str, static: bool, default_const: bool | None = None) -> bool:
    if static:
        return False
    if default_const is not None:
        return default_const if not name.startswith("set_") else False
    return name.startswith(QUERY_METHOD_PREFIXES)


def is_varargs_param(p: ET.Element) -> bool:
    return p.find(q("varargs")) is not None


def is_out_param(p: ET.Element) -> bool:
    return p.attrib.get("direction") in ("out", "inout")


def redundant_param_indices(method_el: ET.Element) -> set[int]:
    """Indices of parameters with no C++ counterpart:

    * a callback's `user_data` (GIR `closure`) and `GDestroyNotify`
      (`destroy`) — a sigc::slot carries its own bound data and lifetime;
    * an array's length (`<array length="N">`) — std::vector knows its size.
    """
    redundant: set[int] = set()
    for p in collect_params(method_el):
        for attr in ("closure", "destroy"):
            idx = p.attrib.get(attr)
            if idx is not None:
                try:
                    redundant.add(int(idx))
                except ValueError:
                    pass
        arr = p.find(q("array"))
        if arr is not None and arr.attrib.get("length") is not None:
            try:
                redundant.add(int(arr.attrib["length"]))
            except ValueError:
                pass
    return redundant


def apply_trailing_nullable_defaults(
    cpp_params: list[str], param_els: list[ET.Element]
) -> list[str]:
    """Give trailing nullable pointer parameters a `= nullptr` default, so
    callers can omit them (matches SpinnerPaintable::create(Gtk::Widget*
    widget = nullptr), the one hand-written example of this). gmmproc keeps
    default values in the declaration only and calls the C function with the
    full argument list, so a plain C++ default is the right tool here --
    gmmproc's own `{?}` marker instead generates one *overload* per subset
    and passes nullptr for the omitted ones (R3.2), which is a different,
    heavier mechanism than these signatures need. C++ only allows defaults
    on a suffix of the parameter list, so this walks from the end and stops
    at the first parameter that's either non-nullable or not a raw pointer
    (references/RefPtr/value types aren't given `= nullptr`, which wouldn't
    compile for them anyway)."""
    result = list(cpp_params)
    for i in range(len(result) - 1, -1, -1):
        nullable = param_els[i].attrib.get("nullable") == "1"
        type_part = result[i].rsplit(" ", 1)[0]
        if not nullable:
            break
        if type_part.endswith("*"):
            result[i] = f"{result[i]} = nullptr"
        elif "Glib::RefPtr<" in type_part:
            # An empty RefPtr is this type's null, and `{}` spells it
            # without naming the type again.
            result[i] = f"{result[i]} = {{}}"
        else:
            break
    return result


def param_doc_list(
    params: list[ET.Element], skip_names: AbstractSet[str] = frozenset()
) -> list[tuple[str, str | None]]:
    result: list[tuple[str, str | None]] = []
    for p in params:
        if p.tag != q("parameter"):
            continue
        pname = to_snake(p.attrib.get("name", ""))
        if pname in skip_names:
            continue
        result.append((pname, doc_oneline(p)))
    return result


# ---------------------------------------------------------------------------
# Parameter rendering for _WRAP_METHOD / _WRAP_CTOR
# ---------------------------------------------------------------------------


@dataclass
class ParamRender:
    cpp_type: str = ""  # e.g. "const Glib::ustring&"
    name: str = ""  # e.g. "title"
    annotation: str = ""  # gmmproc brace annotation, e.g. "{NULL}" or "{>>}"
    notes: list[str] = field(default_factory=list)
    ok: bool = True
    reason: str | None = None

    @property
    def text(self) -> str:
        return f"{self.cpp_type} {self.name}{self.annotation}"

    def renamed(self, name: str) -> str:
        return f"{self.cpp_type} {name}{self.annotation}"


def render_param(
    mapper: TypeMapper, p: ET.Element, default_ns: str, for_signal: bool = False
) -> tuple[ParamRender, TypeResult]:
    """Render one C++ parameter for a gmmproc prototype, including the brace
    annotations gmmproc understands (R3.2)."""
    pname = to_snake(p.attrib.get("name", ""))
    nullable = p.attrib.get("nullable") == "1"

    if is_out_param(p):
        # NB: an ElementTree element with no children is falsy, so this has
        # to be an explicit `is None` check, not `a or b`.
        type_el = p.find(q("type"))
        if type_el is None:
            type_el = p.find(q("array"))
        res = mapper.map(type_el, default_ns, "none", False)
        if res.cpp_type is None:
            return (
                ParamRender(
                    ok=False,
                    reason=f"output parameter '{pname}' has an unsupported type",
                ),
                res,
            )
        base = res.cpp_type
        caller_allocates = p.attrib.get("caller-allocates") == "1"
        if caller_allocates or base in CONVERTIBLE_OUT_TYPES:
            # The ordinary conversion path applies: gmmproc passes `&param`
            # (or `param.gobj()` for a caller-allocated boxed type) through
            # a registered `T&` -> `CType*` _CONVERSION, so no annotation is
            # needed (R3.2/R9.2).
            return ParamRender(f"{base}&", pname), res
        # A genuine C out-pointer into a wrapper type: gmmproc declares a
        # local C variable, passes its address, and copies the result back
        # via _INITIALIZE — which is a *different* table from _CONVERSION
        # and may need a new _INITIALIZATION entry (R9.2).
        return (
            ParamRender(
                f"{base}&",
                pname,
                "{>>}",
                notes=[
                    f"  // TODO(gir_to_hg): the {{>>}} output parameter '{pname}' needs an "
                    f"_INITIALIZATION(`{base}&', <C type>, ...) entry if glibmm has none.",
                ],
            ),
            res,
        )

    pparam, pres = mapper.map_param(p, default_ns, for_signal=for_signal)
    if pparam.cpp_type is None:
        return (
            ParamRender(
                ok=False, reason=f"parameter '{pname}' has an unsupported type"
            ),
            pres,
        )
    # R3.2: a mandatory string parameter defaults to "an empty string is a
    # pointer to an empty string". Where the C function accepts NULL that is
    # wrong, and the annotation below restores the null-for-empty behaviour;
    # the generated wrapper then passes `nullptr`.
    #
    # `NULL` here is gmmproc's own annotation token, not C++ code:
    # WrapParser::parse_param matches the literal /(!?\bNULL\b)/ and nothing
    # else, so `{nullptr}` is not merely unidiomatic but is misread as a C
    # parameter *name* mapping and fails with "There is no C argument called
    # nullptr". The generated C++ contains no `NULL`.
    annotation = ""
    if nullable and pparam.cpp_type in ("const Glib::ustring&", "const std::string&"):
        annotation = "{NULL}"
    return ParamRender(pparam.cpp_type, pname, annotation), pres


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------


def wrap_array_return(
    mapper: TypeMapper,
    method_el: ET.Element,
    class_name: str,
    c_type: str,
    default_ns: str,
    static: bool,
    class_dep_version: str | None = None,
) -> WrappedMember | None:
    """Best-effort match of the `Glib::ArrayHandler`-based idiom used by the
    hand-written Swipeable::get_snap_points: a C function returning a raw
    array plus an out-parameter giving its length. The .hg gets only the
    declaration plus `_IGNORE`; the body goes to the .ccg (R4.1)."""
    name = method_el.attrib["name"]
    rv = method_el.find(q("return-value"))
    arr = rv.find(q("array")) if rv is not None else None
    if arr is None:
        return None
    length_idx = arr.attrib.get("length")
    elem_type_el = arr.find(q("type"))
    if length_idx is None or elem_type_el is None:
        return None
    try:
        idx = int(length_idx)
    except ValueError:
        return None

    elem_res = mapper.map(elem_type_el, default_ns, "none", False)
    if elem_res.cpp_type is None or elem_res.cpp_type.endswith("*"):
        return None

    params = collect_params(method_el)
    if idx < 0 or idx >= len(params):
        return None
    count_param = params[idx]
    count_type_el = count_param.find(q("type"))
    count_cpp = (
        PRIMITIVES.get(count_type_el.attrib.get("name", ""), "int")
        if count_type_el is not None
        else "int"
    )

    other_params = [p for i, p in enumerate(params) if i != idx]
    cpp_params: list[str] = []
    c_args: list[str] = []
    mm_ns, siblings = set(elem_res.mm_namespaces), set(elem_res.sibling_adw_types)
    for p in other_params:
        pparam, pres = mapper.map_param(p, default_ns)
        if pparam.cpp_type is None:
            return None
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        pname = to_snake(pparam.name)
        cpp_params.append(f"{pparam.cpp_type} {pname}")
        c_args.append(pname)

    c_id = method_el.attrib.get(qc("identifier"))
    is_const = is_const_method(name, static)
    self_arg = f"const_cast<{c_type}*>(gobj())" if is_const else "gobj()"
    call_args = ", ".join([self_arg] + c_args + ["&n"])
    elem_cpp = elem_res.cpp_type
    arr_c_type = arr.attrib.get(qc("type")) or f"{elem_cpp}*"
    const_suffix = " const" if is_const else ""

    v = member_version(method_el, mapper.class_version)
    dep_msg = mapper.build_deprecated_message(
        method_el, class_name, class_dep_version, default_ns
    )
    lines = render_doxygen(
        "  ",
        doc_paragraphs(method_el),
        v,
        param_doc_list(other_params),
        doc_oneline(rv) if rv is not None else None,
        dep_msg,
    )
    decl_params = ", ".join(cpp_params)
    lines.append(f"  std::vector<{elem_cpp}> {name}({decl_params}){const_suffix};")
    lines.append(f"  _IGNORE({c_id})")

    # A deep copy is only meaningful for pointer elements; for a flat array
    # of scalars the vector owns its own copies and only the block itself is
    # freed.
    ownership = (
        "Glib::OWNERSHIP_DEEP"
        if arr_c_type.rstrip("*").endswith("*")
        else "Glib::OWNERSHIP_SHALLOW"
    )
    array_header = (
        mapper.mm_headers.header_for("glibmm", "ArrayHandler")
        if mapper.mm_headers
        else None
    ) or "glibmm/vectorutils.h"
    ccg = [
        f"std::vector<{elem_cpp}> {class_name}::{name}({decl_params}){const_suffix} {{",
        f"  {count_cpp} n = 0;",
        f"  auto* p = {c_id}({call_args});",
        "  if (!p) {",
        "    return {};",
        "  }",
        f"  return Glib::ArrayHandler<{elem_cpp}>::array_to_vector("
        f"p, static_cast<std::size_t>(n), {ownership});",
        "}",
    ]
    return WrappedMember(
        lines,
        mm_ns,
        siblings,
        source_line=source_line(method_el),
        ccg_lines=ccg,
        ccg_includes={f"<{array_header}>"},
    )


def hand_written_stub(
    mapper: TypeMapper,
    method_el: ET.Element,
    default_ns: str,
    static: bool = False,
    force_stub_reason: str | None = None,
    return_type_override: str | None = None,
    name_override: str | None = None,
    skip_first_n_params: int = 0,
    default_const: bool | None = None,
) -> WrappedMember:
    """Fallback for any member the automatic mapper can't confidently turn
    into a `_WRAP_METHOD` (or that's flagged as ownership-risky): emit a
    real, documented C++ declaration instead of silently dropping it, plus
    the `_IGNORE` that keeps the C function out of gmmproc's unwrapped
    report (R0.5, R4.1). Types that fail to map fall back to a flagged
    `void*`, and a `// TODO(gir_to_hg): implement in the matching .ccg`
    marker is added since there's no generically-safe way to synthesize the
    body."""
    name = name_override or method_el.attrib["name"]
    c_id = method_el.attrib.get(qc("identifier"), "?")

    if return_type_override is not None:
        ret_cpp, ret_res = return_type_override, TypeResult(None)
        if ret_cpp.startswith("Glib::RefPtr<"):
            mapper.note_raw_include("<glibmm/refptr.h>")
    else:
        ret_param, ret_res, _ = mapper.map_return(method_el, default_ns)
        ret_cpp = ret_param.cpp_type

    mm_ns, siblings = set(ret_res.mm_namespaces), set(ret_res.sibling_adw_types)
    mappable = ret_cpp is not None

    all_params = collect_params(method_el)
    companions = redundant_param_indices(method_el)
    params = [p for i, p in enumerate(all_params) if i not in companions][
        skip_first_n_params:
    ]
    cpp_params: list[str] = []
    for p in params:
        if is_varargs_param(p):
            cpp_params.append("...")
            continue
        pparam, pres = mapper.map_param(p, default_ns)
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        cpp_type = pparam.cpp_type
        if cpp_type is None:
            mappable = False
            continue
        if is_out_param(p):
            cpp_type = f"{cpp_type.removeprefix('const ').removesuffix('&')}&"
        cpp_params.append(f"{cpp_type} {to_snake(pparam.name)}")

    # A declaration whose definition this generator cannot write must not be
    # emitted: it would compile, ship in the installed header as public API,
    # and fail only at link time, in someone else's build, the first time it is
    # called. `_IGNORE` on its own is a legitimate outcome (R0.5, checklist
    # step 6); the signature belongs in the comment, which is what it is — a
    # to-do, not an interface.
    lines: list[str] = []
    summary = doc_oneline(method_el)
    if summary:
        lines += wrap_comment(summary, "  ")
    reason = force_stub_reason or "no body can be generated for this member."
    if mappable:
        static_prefix = "static " if static else ""
        is_const = not static and is_const_method(name, static, default_const)
        const_suffix = " const" if is_const else ""
        sig = (
            f"{static_prefix}{ret_cpp} {name}("
            + ", ".join(cpp_params)
            + f"){const_suffix}"
        )
        reason = f"{reason} Wrap by hand in the .hg/.ccg as: {sig}"
    lines += wrap_comment(f"TODO(gir_to_hg): {reason}", "  ")
    lines.append(f"  _IGNORE({c_id})")
    return WrappedMember(lines, mm_ns, siblings, source_line=source_line(method_el))


def c_argument_expression(
    mapper: TypeMapper, p: ET.Element, cpp_name: str, default_ns: str
) -> str | None:
    """The C expression that passes a C++ parameter to the C function, or
    None when the conversion isn't one of the safe, well-understood ones.

    This is deliberately a small set. gmmproc owns the real conversion table
    (`_CONVERSION`, R9.1) and can express far more; anything outside these
    shapes is left to a hand-written body rather than guessed at."""
    type_el = p.find(q("type"))
    if type_el is None:
        return None
    gir_name = type_el.attrib.get("name", "")
    c_type = type_el.attrib.get(qc("type"), "")
    qualified = mapper.index.qualify(gir_name, default_ns)
    t = mapper.index.get(qualified)

    if is_out_param(p):
        if p.attrib.get("caller-allocates") == "1":
            return f"{cpp_name}.gobj()"
        if gir_name in PRIMITIVES:
            return f"&{cpp_name}"
        return None
    if gir_name in ("utf8", "filename"):
        if p.attrib.get("nullable") == "1":
            return f"{cpp_name}.empty() ? nullptr : {cpp_name}.c_str()"
        return f"{cpp_name}.c_str()"
    if gir_name in PRIMITIVES:
        return cpp_name
    if t is None:
        return None
    if t.kind in ("enumeration", "bitfield"):
        return f"static_cast<{c_type or gir_name}>({cpp_name})"
    if t.kind == "record":
        return f"{cpp_name}.gobj()"
    if t.kind in ("class", "interface"):
        # How the object is passed decides how it is unwrapped: a RefPtr goes
        # through Glib::unwrap(), a reference or pointer through gobj().
        mapped, _ = mapper.map_param(p, default_ns)
        cpp_type = mapped.cpp_type or ""
        if "Glib::RefPtr<" in cpp_type:
            return f"Glib::unwrap({cpp_name})"
        if cpp_type.endswith("*"):
            return f"{cpp_name} ? {cpp_name}->gobj() : nullptr"
        return f"{cpp_name}.gobj()"
    return None


def c_return_expression(
    mapper: TypeMapper, fn_el: ET.Element, call: str, default_ns: str
) -> str | None:
    """The statement that turns the C return value into the C++ one."""
    rv = fn_el.find(q("return-value"))
    type_el = rv.find(q("type")) if rv is not None else None
    if rv is None or type_el is None:
        return None
    gir_name = type_el.attrib.get("name", "")
    transfer = rv.attrib.get("transfer-ownership", "none")
    if gir_name == "none":
        return f"{call};"
    if gir_name in ("utf8", "filename"):
        helper = (
            "Glib::convert_return_gchar_ptr_to_ustring"
            if transfer == "full"
            else "Glib::convert_const_gchar_ptr_to_ustring"
        )
        if gir_name == "filename":
            helper = helper.replace("ustring", "stdstring")
        mapper.note_raw_include("<glibmm/ustring.h>")
        return f"return {helper}({call});"
    if gir_name in PRIMITIVES:
        return f"return {call};"
    qualified = mapper.index.qualify(gir_name, default_ns)
    t = mapper.index.get(qualified)
    if t is None:
        return None
    res = mapper.map(type_el, default_ns, transfer, False, for_return=True)
    if res.cpp_type is None:
        return None
    if t.kind in ("enumeration", "bitfield"):
        return f"return static_cast<{res.cpp_type}>({call});"
    if t.kind in ("class", "interface"):
        mapper.note_raw_include("<glibmm/wrap.h>")
        take_copy = "" if transfer == "full" else ", true"
        return f"return Glib::wrap({call}{take_copy});"
    return None


def sole_caller_allocates_out(el: ET.Element) -> ET.Element | None:
    """The single `(out, caller-allocates)` parameter of a C function that
    returns nothing, or None if that is not the shape.

    Such a function has exactly one result, and C only writes it through a
    pointer because it has no other way to. In C++ it is the return value:
    the wrapper types involved (Gdk::Rectangle, Gdk::RGBA, ...) are
    `_CLASS_BOXEDTYPE`s holding their C struct *by value*, so returning one
    costs a handful of bytes and no allocation. gtkmm moved the same way when
    it modernised: Gtk::Widget::compute_bounds() returns its rectangle (as
    std::optional) where the API it deprecated, get_allocation(), took an
    out-reference."""
    rv = el.find(q("return-value"))
    rv_type = rv.find(q("type")) if rv is not None else None
    if rv_type is None or rv_type.attrib.get("name") != "none":
        return None
    outs = [p for p in collect_params(el) if is_out_param(p)]
    if len(outs) != 1 or outs[0].attrib.get("caller-allocates") != "1":
        return None
    return outs[0]


# "return location for the foo" documents a C out-pointer; once it is the
# return value there is no location, only the foo.
RETURN_LOCATION_RE = re.compile(r"^return location for (?:the |a |an )?", re.I)
POINTER_TO_STORE_RE = re.compile(r"^a pointer to .*? to store (?:the |a |an )?", re.I)


def out_param_return_doc(out_param: ET.Element) -> str | None:
    """`@return` text for an out parameter that became the return value.

    The C phrasing describes the pointer ("return location for the color", "a
    pointer to a rectangle to store the swipe area"); once it is a return value
    there is no pointer, only the thing."""
    doc = doc_oneline(out_param)
    if not doc:
        return None
    doc = POINTER_TO_STORE_RE.sub("", RETURN_LOCATION_RE.sub("", doc))
    return doc[0].lower() + doc[1:] if doc else None


def wrap_free_function(
    mapper: TypeMapper, fn_el: ET.Element, default_ns: str
) -> WrappedMember:
    """A namespace-scope function. gmmproc's `_WRAP_METHOD` only works inside
    a class, so free functions are declared plainly in the .hg, `_IGNORE`d so
    they don't show up as unwrapped (R0.5), and implemented in the .ccg --
    generated here whenever every conversion involved is a safe one."""
    name = fn_el.attrib["name"]
    c_id = fn_el.attrib.get(qc("identifier"), "?")

    if any(is_varargs_param(p) for p in collect_params(fn_el)):
        return ignored_member(
            fn_el,
            "variadic C function, no portable C++ forwarding form; wrap the "
            "va_list variant by hand if it is worth exposing.",
            indent="",
        )

    ret_param, ret_res, _ = mapper.map_return(fn_el, default_ns)
    mm_ns = set(ret_res.mm_namespaces)
    siblings = set(ret_res.sibling_adw_types)
    cpp_params: list[str] = []
    param_docs: list[tuple[str, str | None]] = []
    c_args: list[str] = []
    convertible = ret_param.cpp_type is not None
    # The lone caller-allocated out parameter becomes the return value.
    out_param = sole_caller_allocates_out(fn_el)
    out_name = (
        to_snake(out_param.attrib.get("name", "")) if out_param is not None else ""
    )
    for p in collect_params(fn_el):
        if p is out_param:
            out_rendered, out_res = render_param(mapper, p, default_ns)
            if not out_rendered.ok:
                convertible = False
                continue
            mm_ns |= out_res.mm_namespaces
            siblings |= out_res.sibling_adw_types
            ret_param = Param(out_name, out_rendered.cpp_type.removesuffix("&"))
            c_args.append(f"{out_name}.gobj()")
            continue
        rendered, pres = render_param(mapper, p, default_ns)
        if not rendered.ok:
            convertible = False
            type_el = p.find(q("type"))
            girname = type_el.attrib.get("name", "?") if type_el is not None else "?"
            cpp_params.append(
                f"void* /* TODO(gir_to_hg): unsupported type '{girname}' */ "
                + to_snake(p.attrib.get("name", ""))
            )
            param_docs.append((to_snake(p.attrib.get("name", "")), doc_oneline(p)))
            continue
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        cpp_params.append(f"{rendered.cpp_type} {rendered.name}")
        param_docs.append((rendered.name, doc_oneline(p)))
        expr = c_argument_expression(mapper, p, rendered.name, default_ns)
        if expr is None:
            convertible = False
        else:
            c_args.append(expr)

    ret_cpp = ret_param.cpp_type or "void*"
    rv_el = fn_el.find(q("return-value"))
    return_doc = doc_oneline(rv_el) if rv_el is not None else None
    if out_param is not None:
        return_doc = out_param_return_doc(out_param) or return_doc
    lines = render_doxygen(
        "",
        doc_paragraphs(fn_el),
        member_version(fn_el, mapper.class_version),
        param_docs,
        return_doc,
        mapper.build_deprecated_message(fn_el, "", None, default_ns),
    )
    decl = f"{ret_cpp} {name}(" + ", ".join(cpp_params) + ")"

    ccg: list[str] = []
    if convertible:
        call = f"{c_id}({', '.join(c_args)})"
        if out_param is not None:
            ccg = [
                f"{decl} {{",
                f"  {ret_cpp} {out_name};",
                f"  {call};",
                f"  return {out_name};",
                "}",
            ]
        else:
            body = c_return_expression(mapper, fn_el, call, default_ns)
            if body is not None:
                ccg = [f"{decl} {{", f"  {body}", "}"]
    if not ccg:
        # R4.4: no body, so no declaration either.
        return ignored_member(
            fn_el, "no body can be generated for this function.", indent=""
        )
    lines.append(f"{decl};")
    lines.append(f"_IGNORE({c_id})")
    return WrappedMember(
        lines, mm_ns, siblings, source_line=source_line(fn_el), ccg_lines=ccg
    )


SENTENCE_END_RE = re.compile(r"[.!?][)\"']*$")


def wrap_comment(text: str, indent: str) -> list[str]:
    """Wrap plain `//` comment text to the project's 100-column limit.

    Beyond greedy wrapping this refuses to end a line with the opening word of
    a new sentence: a trailing lone "See" reads as a typo, and it is what a
    reader would move down by hand. clang-format only *breaks* over-long
    comment lines, it never re-joins short ones, so the choice made here
    survives the formatting pass.
    """
    width = 100 - len(indent) - len("// ")
    words = text.split()
    lines: list[str] = []
    start = 0
    while start < len(words):
        end = start + 1
        while end < len(words) and len(" ".join(words[start : end + 1])) <= width:
            end += 1
        if end < len(words):
            # Give back any words that already belong to the next sentence.
            while end - start > 1 and SENTENCE_END_RE.search(words[end - 2]):
                end -= 1
        lines.append(" ".join(words[start:end]))
        start = end
    return [f"{indent}// {line}" for line in lines or [""]]


def ignored_member(
    el: ET.Element, reason: str, doc: bool = True, indent: str = "  "
) -> WrappedMember:
    """Account for a C function that has no C++ counterpart at all: an
    `_IGNORE` plus a one-line explanation. Better than a declaration nobody
    can implement (a variadic C function has no portable C++ forwarding form)
    while still keeping the entry out of gmmproc's unwrapped report (R0.5)."""
    c_id = el.attrib.get(qc("identifier"), "?")
    lines: list[str] = []
    if doc:
        summary = doc_oneline(el)
        if summary:
            lines.extend(wrap_comment(summary, indent))
    lines.extend(wrap_comment(f"TODO(gir_to_hg): {reason}", indent))
    lines.append(f"{indent}_IGNORE({c_id})")
    return WrappedMember(lines, source_line=source_line(el))


def wrap_selection_model_getter(
    mapper: TypeMapper,
    method_el: ET.Element,
    class_name: str,
    c_type: str,
    default_ns: str,
    static: bool,
    name_override: str | None,
    default_const: bool | None,
    class_dep_version: str | None,
) -> WrappedMember | None:
    """A getter returning a GtkSelectionModel.

    The object behind it is a private GTK type with no C++ wrapper, so
    Glib::wrap() has nothing to construct and the generated code would hand
    back a null (or worse) pointer. Adw::SelectionListModelImpl exists to
    stand in for it, and this writes the lookup-or-create dance around it.
    The impl class must declare the calling class as a friend."""
    rv = method_el.find(q("return-value"))
    type_el = rv.find(q("type")) if rv is not None else None
    if type_el is None or type_el.attrib.get("name") != "Gtk.SelectionModel":
        return None
    if collect_params(method_el):
        return None

    name = name_override or method_el.attrib["name"]
    c_id = method_el.attrib.get(qc("identifier"), "?")
    is_const = is_const_method(name, static, default_const)
    const_suffix = " const" if is_const else ""
    cpp_type = "Glib::RefPtr<Gtk::SelectionModel>"
    decl = f"{cpp_type} {name}()"
    lines = render_doxygen(
        "  ",
        doc_paragraphs(method_el),
        member_version(method_el, mapper.class_version),
        [],
        doc_oneline(rv) if rv is not None else None,
        mapper.build_deprecated_message(
            method_el, class_name, class_dep_version, default_ns
        ),
    )
    lines.append(f"  {decl}{const_suffix};")
    lines.append(f"  _IGNORE({c_id})")
    mapper.note_specific_include("Gtk", "SelectionModel")
    self_arg = f"const_cast<{c_type}*>(gobj())" if is_const else "gobj()"
    local = "model"
    ccg = [
        f"{cpp_type} {class_name}::{name}(){const_suffix} {{",
        f"  GtkSelectionModel* {local} = {c_id}({self_arg});",
        f"  g_assert(G_IS_LIST_MODEL({local}));",
        "",
        "  // Look up the current C++ wrapper instance:",
        "  Glib::ObjectBase* pCppObject =",
        f"    Glib::ObjectBase::_get_current_wrapper((GObject*){local});",
        "  if (!pCppObject) {",
        f"    pCppObject = new Adw::SelectionListModelImpl((GObject*){local});",
        "  }",
        f"  return Glib::make_refptr_for_instance<Gtk::SelectionModel>(",
        "    dynamic_cast<Gtk::SelectionModel*>(pCppObject));",
        "}",
    ]
    return WrappedMember(
        lines,
        set(),
        set(),
        source_line=source_line(method_el),
        ccg_lines=ccg,
        ccg_includes={"<libadwaitamm/selectionlistmodelimpl.h>"},
    )


def wrap_out_param_as_return(
    mapper: TypeMapper,
    method_el: ET.Element,
    class_name: str,
    c_type: str,
    default_ns: str,
    static: bool,
    name_override: str | None,
    default_const: bool | None,
    class_dep_version: str | None,
    out_param: ET.Element,
) -> WrappedMember | None:
    """A void C method whose single `(out, caller-allocates)` parameter becomes
    the C++ return value (see sole_caller_allocates_out).

    gmmproc cannot express this: `{>>}` and `{OUT}` both feed a C++ *reference*
    parameter (R3.2/R9.2), and there is no annotation that promotes an out
    parameter to the return. So the method is written out (R4.1)."""
    name = name_override or method_el.attrib["name"]
    c_id = method_el.attrib.get(qc("identifier"), "?")
    out_name = to_snake(out_param.attrib.get("name", "")) or "result"
    out_rendered, out_res = render_param(mapper, out_param, default_ns)
    if not out_rendered.ok or not out_rendered.cpp_type.endswith("&"):
        return None
    ret_cpp = out_rendered.cpp_type.removesuffix("&")

    mm_ns, siblings = set(out_res.mm_namespaces), set(out_res.sibling_adw_types)
    cpp_params: list[str] = []
    param_docs: list[tuple[str, str | None]] = []
    c_args: list[str] = []
    for p in collect_params(method_el):
        if p is out_param:
            c_args.append(f"{out_name}.gobj()")
            continue
        rendered, pres = render_param(mapper, p, default_ns)
        expr = c_argument_expression(mapper, p, rendered.name, default_ns)
        if not rendered.ok or expr is None:
            return None
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        cpp_params.append(rendered.text)
        param_docs.append((rendered.name, doc_oneline(p)))
        c_args.append(expr)

    is_const = is_const_method(name, static, default_const)
    const_suffix = " const" if is_const else ""
    static_prefix = "static " if static else ""
    decl = f"{ret_cpp} {name}(" + ", ".join(cpp_params) + ")"
    lines = render_doxygen(
        "  ",
        doc_paragraphs(method_el),
        member_version(method_el, mapper.class_version),
        param_docs,
        out_param_return_doc(out_param),
        mapper.build_deprecated_message(
            method_el, class_name, class_dep_version, default_ns
        ),
    )
    lines.append(f"  {static_prefix}{decl}{const_suffix};")
    lines.append(f"  _IGNORE({c_id})")

    self_arg = (
        [] if static else [f"const_cast<{c_type}*>(gobj())" if is_const else "gobj()"]
    )
    definition = decl.replace(f" {name}(", f" {class_name}::{name}(", 1)
    ccg = [
        f"{definition}{const_suffix} {{",
        f"  {ret_cpp} {out_name};",
        f"  {c_id}({', '.join(self_arg + c_args)});",
        f"  return {out_name};",
        "}",
    ]
    return WrappedMember(
        lines, mm_ns, siblings, source_line=source_line(method_el), ccg_lines=ccg
    )


def wrap_consuming_method(
    mapper: TypeMapper,
    method_el: ET.Element,
    class_name: str,
    c_type: str,
    default_ns: str,
    static: bool,
    name_override: str | None,
    default_const: bool | None,
    class_dep_version: str | None,
    consuming: set[int],
) -> WrappedMember | None:
    """A method that takes ownership of an object whose type is *also* passed
    borrowed elsewhere.

    A `_CONVERSION` is keyed by type, so it cannot add the compensating
    reference only where it is consumed — it would over-reference every
    other call site. Such a method is therefore written out, taking the
    reference explicitly, exactly where it is needed."""
    name = name_override or method_el.attrib["name"]
    c_id = method_el.attrib.get(qc("identifier"), "?")
    ret_param, ret_res, _ = mapper.map_return(method_el, default_ns)
    if ret_param.cpp_type is None:
        return None

    redundant = redundant_param_indices(method_el)
    mm_ns, siblings = set(ret_res.mm_namespaces), set(ret_res.sibling_adw_types)
    soft = set(ret_res.soft_sibling_adw_types)
    cpp_params: list[str] = []
    param_docs: list[tuple[str, str | None]] = []
    c_args: list[str] = []
    notes: list[str] = []
    for i, p in enumerate(collect_params(method_el)):
        if i in redundant:
            continue
        rendered, pres = render_param(mapper, p, default_ns)
        if not rendered.ok:
            return None
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        soft |= pres.soft_sibling_adw_types
        cpp_params.append(rendered.text)
        param_docs.append((rendered.name, doc_oneline(p)))
        if i in consuming:
            type_el = p.find(q("type"))
            target = (
                mapper.index.get(
                    mapper.index.qualify(type_el.attrib.get("name", ""), default_ns)
                )
                if type_el is not None
                else None
            )
            if target is None:
                return None
            c_elem = target.element.attrib[qc("type")]
            c_args.append(
                f"static_cast<{c_elem}*>(g_object_ref({rendered.name}->gobj()))"
            )
            notes.append(
                f"  // {c_id}() takes ownership of the reference passed to it."
            )
        else:
            expr = c_argument_expression(mapper, p, rendered.name, default_ns)
            if expr is None:
                return None
            c_args.append(expr)

    is_const = is_const_method(name, static, default_const)
    const_suffix = " const" if is_const else ""
    decl = f"{ret_param.cpp_type} {name}(" + ", ".join(cpp_params) + ")"
    rv_el = method_el.find(q("return-value"))
    lines = render_doxygen(
        "  ",
        doc_paragraphs(method_el),
        member_version(method_el, mapper.class_version),
        param_docs,
        doc_oneline(rv_el) if rv_el is not None else None,
        mapper.build_deprecated_message(
            method_el, class_name, class_dep_version, default_ns
        ),
    )
    lines.append(f"  {decl}{const_suffix};")
    lines.append(f"  _IGNORE({c_id})")

    self_arg = (
        [] if static else [f"const_cast<{c_type}*>(gobj())" if is_const else "gobj()"]
    )
    call = f"{c_id}({', '.join(self_arg + c_args)})"
    definition = decl.replace(f" {name}(", f" {class_name}::{name}(", 1)
    ccg = [f"{definition}{const_suffix} {{"] + notes
    ccg.append(f"  {call};" if ret_param.cpp_type == "void" else f"  return {call};")
    ccg.append("}")
    return WrappedMember(
        lines, mm_ns, siblings, soft, source_line=source_line(method_el), ccg_lines=ccg
    )


def wrap_notified_slot_method(
    mapper: TypeMapper,
    method_el: ET.Element,
    class_name: str,
    c_type: str,
    default_ns: str,
    static: bool,
    name_override: str | None,
    default_const: bool | None,
    class_dep_version: str | None,
    slot_index: int,
) -> WrappedMember | None:
    """A method taking a callback plus user_data and a GDestroyNotify: the
    slot is copied to the heap and freed by the destroy notify, and a
    trampoline converts the C arguments. Generated only when every callback
    argument and its return are objects or primitives."""
    params = collect_params(method_el)
    slot_param = params[slot_index]
    type_el = slot_param.find(q("type"))
    if type_el is None:
        return None
    # A callback declared in another namespace writes its own parameter and
    # return types relative to *that* namespace: GtkListBoxCreateWidgetFunc
    # says `Widget`, not `Gtk.Widget`. Resolving those against the calling
    # class's namespace turns them into a nonexistent `Adw.Widget` and loses
    # the method (this is what used to drop PreferencesGroup::bind_model).
    callback_q = mapper.index.qualify(type_el.attrib.get("name", ""), default_ns)
    cb_ns = callback_q.split(".")[0]
    cb = mapper.index.callbacks.get(callback_q)
    slot_res = mapper.map_callback(type_el, default_ns)
    if cb is None or slot_res is None or slot_res.cpp_type is None:
        return None
    ret_param, ret_res, _ = mapper.map_return(method_el, default_ns)
    if ret_param.cpp_type != "void":
        return None

    # The trampoline's own signature and body.
    cb_ret = cb.find(q("return-value"))
    cb_ret_type = cb_ret.find(q("type")) if cb_ret is not None else None
    if cb_ret_type is None:
        return None
    cb_ret_gir = cb_ret_type.attrib.get("name", "")
    cb_ret_c = cb_ret_type.attrib.get(qc("type"), "void")
    c_params: list[str] = []
    call_args: list[str] = []
    for p in collect_params(cb):
        t = p.find(q("type"))
        if t is None:
            return None
        gir_name = t.attrib.get("name", "")
        c_name = t.attrib.get(qc("type"), "")
        pname = to_snake(p.attrib.get("name", ""))
        if gir_name == "gpointer" and pname in ("user_data", "data"):
            c_params.append("gpointer user_data")
            continue
        if gir_name in PRIMITIVES and gir_name != "gpointer":
            c_params.append(f"{c_name or gir_name} {pname}")
            call_args.append(pname)
            continue
        target = mapper.index.get(mapper.index.qualify(gir_name, cb_ns))
        if target is not None and target.kind in ("class", "interface"):
            c_params.append(f"{c_name or 'gpointer'} {pname}")
            call_args.append(f"Glib::wrap(static_cast<GObject*>({pname}), true)")
            continue
        if gir_name == "gpointer":
            # An untyped item, as in a GListModel callback.
            c_params.append(f"gpointer {pname}")
            call_args.append(f"Glib::wrap(static_cast<GObject*>({pname}), true)")
            continue
        return None

    name = name_override or method_el.attrib["name"]
    c_id = method_el.attrib.get(qc("identifier"), "?")
    slot_param_name = slot_param.attrib.get("name", "slot")
    # gtkmm names these slot types rather than spelling the sigc::slot<> out
    # at every mention (Gtk::ListBox::SlotCreateWidget); the alias is what
    # keeps the trampoline, the `new` expression and the declaration readable.
    slot_alias = "Slot" + "".join(
        part.title()
        for part in to_snake(slot_param_name).removesuffix("_func").split("_")
    )
    # The alias is a public member of the wrapping class, as in gtkmm, so the
    # .ccg has to qualify it.
    slot_type = f"{class_name}::{slot_alias}"
    callback = f"{to_snake(class_name)}_{to_snake(slot_param_name)}_callback"
    invoke = f"(*slot)({', '.join(call_args)})"
    # gtkmm declares every C callback `extern "C"` (see the block at the top
    # of gtkmm/listbox.h): the C function pointer these are passed as has C
    # language linkage, and that is also why they cannot be lambdas — a
    # lambda's conversion operator yields a C++-linkage pointer.
    body: list[str] = [
        "namespace {",
        'extern "C" {',
        f"{cb_ret_c} {callback}(" + ", ".join(c_params) + ") {",
        f"  auto* slot = static_cast<{slot_type}*>(user_data);",
        "",
        "  try {",
    ]
    if cb_ret_gir == "none":
        body += [f"    {invoke};"]
    else:
        ret_q = mapper.index.qualify(cb_ret_gir, cb_ns)
        target = mapper.index.get(ret_q)
        if target is None or target.kind not in ("class", "interface"):
            return None
        elem = target.element.attrib[qc("type")]
        if mapper.index.is_widget(ret_q):
            # A widget wrapper holds no reference of its own — the C
            # instance owns it — and a freshly created widget is floating,
            # for the caller of the callback to sink. gtkmm's own
            # ListBox::bind_model trampoline therefore returns widget->gobj()
            # unchanged; adding a reference here would leak the widget.
            body += [
                f"    auto* result = {invoke};",
                "    if (result) {",
                f"      return static_cast<{elem}*>(result->gobj());",
                "    }",
            ]
        else:
            # A RefPtr keeps its own reference and drops it when the handler
            # returns, so the (transfer full) return needs one of its own.
            body += [
                f"    auto result = {invoke};",
                f"    return static_cast<{elem}*>(g_object_ref(result->gobj()));",
            ]
    body += [
        "  } catch (...) {",
        "    Glib::exception_handlers_invoke();",
        "  }",
    ]
    if cb_ret_gir != "none":
        body.append("  return nullptr;")
    body += [
        "}",
        "",
        f"void {callback}_destroy(gpointer data) {{",
        f"  delete static_cast<{slot_type}*>(data);",
        "}",
        '} // extern "C"',
        "} // anonymous namespace",
    ]

    redundant = redundant_param_indices(method_el)
    mm_ns, siblings = set(ret_res.mm_namespaces), set(ret_res.sibling_adw_types)
    cpp_params: list[str] = []
    param_docs: list[tuple[str, str | None]] = []
    c_args: list[str] = []
    for i, p in enumerate(params):
        if i in redundant:
            continue
        pname = to_snake(p.attrib.get("name", ""))
        if i == slot_index:
            cpp_params.append(f"const {slot_alias}& {pname}")
            param_docs.append((pname, doc_oneline(p)))
            c_args += [f"&{callback}", "slot_copy", f"&{callback}_destroy"]
            continue
        rendered, pres = render_param(mapper, p, default_ns)
        expr = c_argument_expression(mapper, p, rendered.name, default_ns)
        if not rendered.ok or expr is None:
            return None
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        cpp_params.append(rendered.text)
        param_docs.append((rendered.name, doc_oneline(p)))
        c_args.append(expr)

    slot_name = to_snake(slot_param_name)
    is_const = is_const_method(name, static, default_const)
    const_suffix = " const" if is_const else ""
    decl = f"void {name}(" + ", ".join(cpp_params) + ")"
    rv_el = method_el.find(q("return-value"))
    lines = [
        f"  /** The type of slot {name}() takes. */",
        f"  using {slot_alias} = {slot_res.cpp_type};",
        "",
    ]
    lines += render_doxygen(
        "  ",
        doc_paragraphs(method_el),
        member_version(method_el, mapper.class_version),
        param_docs,
        doc_oneline(rv_el) if rv_el is not None else None,
        mapper.build_deprecated_message(
            method_el, class_name, class_dep_version, default_ns
        ),
    )
    lines.append(f"  {decl}{const_suffix};")
    lines.append(f"  _IGNORE({c_id})")

    self_arg = (
        [] if static else [f"const_cast<{c_type}*>(gobj())" if is_const else "gobj()"]
    )
    ccg = body + [
        f"{decl.replace(f'void {name}(', f'void {class_name}::{name}(', 1)}{const_suffix} {{",
        f"  auto* slot_copy = new {slot_alias}({slot_name});",
        f"  {c_id}({', '.join(self_arg + c_args)});",
        "}",
    ]
    return WrappedMember(
        lines, mm_ns, siblings, source_line=source_line(method_el), ccg_lines=ccg
    )


def wrap_async_method(
    mapper: TypeMapper,
    method_el: ET.Element,
    class_name: str,
    c_type: str,
    default_ns: str,
    static: bool,
    name_override: str | None,
    default_const: bool | None,
    class_dep_version: str | None,
    slot_index: int,
) -> WrappedMember | None:
    """A GAsyncReadyCallback-style method: the slot is copied to the heap,
    passed as the C user_data, and deleted by the trampoline once it has been
    invoked. Only the standard Gio::SlotAsyncReady shape is generated."""
    params = collect_params(method_el)
    slot_param = params[slot_index]
    type_el = slot_param.find(q("type"))
    if type_el is None:
        return None
    qualified = mapper.index.qualify(type_el.attrib.get("name", ""), default_ns)
    if qualified != "Gio.AsyncReadyCallback":
        return None
    ret_param, ret_res, _ = mapper.map_return(method_el, default_ns)
    if ret_param.cpp_type != "void":
        return None

    name = name_override or method_el.attrib["name"]
    c_id = method_el.attrib.get(qc("identifier"), "?")
    redundant = redundant_param_indices(method_el)
    mm_ns, siblings = set(ret_res.mm_namespaces), set(ret_res.sibling_adw_types)
    cpp_params: list[str] = []
    param_docs: list[tuple[str, str | None]] = []
    c_args: list[str] = []
    slot_type = "Gio::SlotAsyncReady"
    callback = f"{to_snake(class_name)}_{name}_callback"
    for i, p in enumerate(params):
        if i in redundant:
            continue
        if i == slot_index:
            cpp_params.append(f"const {slot_type}& slot")
            param_docs.append(("slot", doc_oneline(p)))
            c_args += [f"&{callback}", "slot_copy"]
            continue
        rendered, pres = render_param(mapper, p, default_ns)
        if not rendered.ok:
            return None
        expr = c_argument_expression(mapper, p, rendered.name, default_ns)
        if expr is None:
            return None
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        cpp_params.append(rendered.text)
        param_docs.append((rendered.name, doc_oneline(p)))
        c_args.append(expr)

    is_const = is_const_method(name, static, default_const)
    const_suffix = " const" if is_const else ""
    decl = f"void {name}(" + ", ".join(cpp_params) + ")"
    rv_el = method_el.find(q("return-value"))
    lines = render_doxygen(
        "  ",
        doc_paragraphs(method_el),
        member_version(method_el, mapper.class_version),
        param_docs,
        doc_oneline(rv_el) if rv_el is not None else None,
        mapper.build_deprecated_message(
            method_el, class_name, class_dep_version, default_ns
        ),
    )
    lines.append(f"  {decl}{const_suffix};")
    lines.append(f"  _IGNORE({c_id})")
    mapper.note_raw_include("<giomm/asyncresult.h>")

    self_arg = (
        [] if static else [f"const_cast<{c_type}*>(gobj())" if is_const else "gobj()"]
    )
    ccg = [
        "namespace {",
        f"void {callback}(GObject* source_object, GAsyncResult* res, void* data) {{",
        f"  auto* slot = static_cast<{slot_type}*>(data);",
        "  auto result = Glib::wrap(res, true);",
        "",
        "  try {",
        "    (*slot)(result);",
        "  } catch (...) {",
        "    Glib::exception_handlers_invoke();",
        "  }",
        "",
        "  delete slot;",
        "}",
        "} // anonymous namespace",
        "",
        f"{decl.replace(f'void {name}(', f'void {class_name}::{name}(', 1)}{const_suffix} {{",
        f"  auto* slot_copy = new {slot_type}(slot);",
        "",
        f"  {c_id}({', '.join(self_arg + c_args)});",
        "}",
    ]
    return WrappedMember(
        lines, mm_ns, siblings, source_line=source_line(method_el), ccg_lines=ccg
    )


def wrap_counted_array_method(
    mapper: TypeMapper,
    method_el: ET.Element,
    class_name: str,
    c_type: str,
    default_ns: str,
    static: bool,
    name_override: str | None,
    default_const: bool | None,
    class_dep_version: str | None,
) -> WrappedMember | None:
    """A method taking `(T *array, gsize n)`: declared with a std::vector and
    implemented in the .ccg, where the C array and its count can both be
    produced. Returns None if any parameter cannot be mapped."""
    name = name_override or method_el.attrib["name"]
    c_id = method_el.attrib.get(qc("identifier"), "?")
    ret_param, ret_res, _ = mapper.map_return(method_el, default_ns)
    if ret_param.cpp_type is None:
        return None

    params = collect_params(method_el)
    arrays = [(p, p.find(q("array"))) for p in params]
    lengths = {
        int(arr.attrib["length"])
        for _, arr in arrays
        if arr is not None and arr.attrib.get("length") is not None
    }
    mm_ns, siblings = set(ret_res.mm_namespaces), set(ret_res.sibling_adw_types)
    cpp_params: list[str] = []
    param_docs: list[tuple[str, str | None]] = []
    body: list[str] = []
    c_args: list[str] = []
    for i, p in enumerate(params):
        pname = to_snake(p.attrib.get("name", ""))
        if i in lengths:
            continue
        arr = p.find(q("array"))
        if arr is None:
            rendered, pres = render_param(mapper, p, default_ns)
            if not rendered.ok:
                return None
            mm_ns |= pres.mm_namespaces
            siblings |= pres.sibling_adw_types
            cpp_params.append(rendered.text)
            param_docs.append((rendered.name, doc_oneline(p)))
            expr = c_argument_expression(mapper, p, rendered.name, default_ns)
            if expr is None:
                return None
            c_args.append(expr)
            continue
        elem_res = mapper.map(arr.find(q("type")), default_ns, "none", False)
        if elem_res.cpp_type is None:
            return None
        mm_ns |= elem_res.mm_namespaces
        siblings |= elem_res.sibling_adw_types
        c_elem = (arr.attrib.get(qc("type")) or "").rstrip("*")
        item = f"{pname[:-1] if pname.endswith('s') else 'item'}"
        cpp_params.append(f"const std::vector<{elem_res.cpp_type}>& {pname}")
        param_docs.append((pname, doc_oneline(p)))
        elem_type_el = arr.find(q("type"))
        elem_gir = (
            elem_type_el.attrib.get("name", "") if elem_type_el is not None else ""
        )
        if elem_gir in PRIMITIVES and elem_gir not in ("utf8", "filename"):
            # Same representation on both sides: the vector's own storage is
            # already the C array. Strings are not — a Glib::ustring is not
            # a char*.
            c_args.append(f"const_cast<{c_elem}*>({pname}.data())")
        else:
            if elem_res.cpp_type.endswith("*"):
                convert = f"{item}->gobj()"
            elif elem_res.cpp_type in ("Glib::ustring", "std::string"):
                convert = f"{item}.c_str()"
                c_elem = "const char"
            else:
                return None
            body.extend(
                [
                    f"  std::vector<{c_elem}*> c_{pname};",
                    f"  c_{pname}.reserve({pname}.size());",
                    f"  for (const auto& {item} : {pname}) {{",
                    f"    c_{pname}.push_back({convert});",
                    "  }",
                ]
            )
            c_args.append(f"c_{pname}.data()")
        # NB: an element with no children is falsy, so this needs `is None`.
        length_el = params[int(arr.attrib["length"])].find(q("type"))
        length_type = PRIMITIVES.get(
            length_el.attrib.get("name", "") if length_el is not None else "", "int"
        )
        c_args.append(f"static_cast<{length_type}>({pname}.size())")

    is_const = is_const_method(name, static, default_const)
    const_suffix = " const" if is_const else ""
    static_prefix = "static " if static else ""
    decl = f"{static_prefix}{ret_param.cpp_type} {name}(" + ", ".join(cpp_params) + ")"
    rv_el = method_el.find(q("return-value"))
    lines = render_doxygen(
        "  ",
        doc_paragraphs(method_el),
        member_version(method_el, mapper.class_version),
        param_docs,
        doc_oneline(rv_el) if rv_el is not None else None,
        mapper.build_deprecated_message(
            method_el, class_name, class_dep_version, default_ns
        ),
    )
    lines.append(f"  {decl}{const_suffix};")
    lines.append(f"  _IGNORE({c_id})")

    self_arg = (
        [] if static else [f"const_cast<{c_type}*>(gobj())" if is_const else "gobj()"]
    )
    call = f"{c_id}({', '.join(self_arg + c_args)})"
    definition = decl.replace(f" {name}(", f" {class_name}::{name}(", 1)
    definition = definition.removeprefix("static ")
    ccg = [f"{definition}{const_suffix} {{", *body]
    ccg.append(f"  {call};" if ret_param.cpp_type == "void" else f"  return {call};")
    ccg.append("}")
    return WrappedMember(
        lines,
        mm_ns,
        siblings,
        source_line=source_line(method_el),
        ccg_lines=ccg,
    )


def wrap_method(
    mapper: TypeMapper,
    method_el: ET.Element,
    c_type: str,
    default_ns: str,
    static: bool = False,
    default_const: bool | None = None,
    name_override: str | None = None,
    class_name: str = "",
    class_dep_version: str | None = None,
) -> WrappedMember:
    name = name_override or method_el.attrib.get("name")
    assert name is not None
    c_id = method_el.attrib.get(qc("identifier"))
    assert c_id is not None
    ret_param, ret_res, refreturn = mapper.map_return(method_el, default_ns)

    def stub(reason: str | None = None) -> WrappedMember:
        return hand_written_stub(
            mapper,
            method_el,
            default_ns,
            static=static,
            force_stub_reason=reason,
            name_override=name_override,
            default_const=default_const,
        )

    # A C function returning an array plus a separate length out-parameter is
    # the Glib::ArrayHandler idiom, whatever the element type: gmmproc has no
    # way to tie the two together, so it is hand-written (R4.1) rather than
    # wrapped with the length leaking into the C++ signature as an out-param.
    rv_el = method_el.find(q("return-value"))
    rv_array = rv_el.find(q("array")) if rv_el is not None else None
    if ret_param.cpp_type is None or (
        rv_array is not None and rv_array.attrib.get("length") is not None
    ):
        arr = wrap_array_return(
            mapper, method_el, class_name, c_type, default_ns, static, class_dep_version
        )
        if arr is not None:
            return arr
        if ret_param.cpp_type is None:
            return stub()

    selection = wrap_selection_model_getter(
        mapper,
        method_el,
        class_name,
        c_type,
        default_ns,
        static,
        name_override,
        default_const,
        class_dep_version,
    )
    if selection is not None:
        return selection

    out_param = sole_caller_allocates_out(method_el)
    if out_param is not None:
        written = wrap_out_param_as_return(
            mapper,
            method_el,
            class_name,
            c_type,
            default_ns,
            static,
            name_override,
            default_const,
            class_dep_version,
            out_param,
        )
        if written is not None:
            return written

    params = collect_params(method_el)
    # Parameters this C function takes ownership of, for types that cannot
    # get a blanket ref-adding conversion (see objects_consumed_by_c).
    consuming = {
        i
        for i, p in enumerate(params)
        if p.attrib.get("transfer-ownership") == "full"
        and (t := p.find(q("type"))) is not None
        and mapper.index.qualify(t.attrib.get("name", ""), default_ns)
        in mapper.consumed_needing_body
    }
    if consuming:
        written = wrap_consuming_method(
            mapper,
            method_el,
            class_name,
            c_type,
            default_ns,
            static,
            name_override,
            default_const,
            class_dep_version,
            consuming,
        )
        if written is not None:
            return written

    companions = redundant_param_indices(method_el)
    cpp_params: list[str] = []
    notes: list[str] = []
    param_els: list[ET.Element] = []
    mm_ns: set[str] = set(ret_res.mm_namespaces)
    siblings: set[str] = set(ret_res.sibling_adw_types)
    soft: set[str] = set(ret_res.soft_sibling_adw_types)
    m4: set[str] = set(ret_res.m4_conversions)
    for i, p in enumerate(params):
        if p.tag == q("instance-parameter") or i in companions:
            continue
        if is_varargs_param(p):
            return ignored_member(
                method_el,
                "variadic C function, no portable C++ forwarding form; wrap the "
                "va_list variant by hand if it is worth exposing.",
            )
        arr = p.find(q("array"))
        if arr is not None and arr.attrib.get("length") is not None:
            # std::vector knows its size, but the C function still wants the
            # count as a separate argument, and a _CONVERSION cannot supply a
            # second argument — so this one is written out (R4.2).
            return wrap_counted_array_method(
                mapper,
                method_el,
                class_name,
                c_type,
                default_ns,
                static,
                name_override,
                default_const,
                class_dep_version,
            ) or stub("takes a counted array, which no _CONVERSION can express (R4.2).")
        rendered, pres = render_param(mapper, p, default_ns)
        if not rendered.ok:
            return stub(f"{rendered.reason}.")
        if pres.is_slot:
            # gmmproc's `slot_name`/`slot_callback` support (R3.8) covers a
            # callback plus a `gpointer user_data`, but not the additional
            # GDestroyNotify these take: convert_args_cpp_to_c() subtracts
            # exactly one C parameter for the slot, so the argument counts
            # would not line up. The method is written out instead.
            written = wrap_async_method(
                mapper,
                method_el,
                class_name,
                c_type,
                default_ns,
                static,
                name_override,
                default_const,
                class_dep_version,
                i,
            )
            if written is not None:
                return written
            written = wrap_notified_slot_method(
                mapper,
                method_el,
                class_name,
                c_type,
                default_ns,
                static,
                name_override,
                default_const,
                class_dep_version,
                i,
            )
            if written is not None:
                return written
            return stub(
                "takes a callback with a GDestroyNotify, which gmmproc's slot_name/"
                "slot_callback options cannot express (R3.8)."
            )
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        soft |= pres.soft_sibling_adw_types
        m4 |= pres.m4_conversions
        cpp_params.append(rendered.text)
        notes.extend(rendered.notes)
        param_els.append(p)

    cpp_params = apply_trailing_nullable_defaults(cpp_params, param_els)
    is_const = is_const_method(name, static, default_const)
    const_suffix = " const" if is_const else ""
    static_prefix = "static " if static else ""

    sig = (
        f"{static_prefix}{ret_param.cpp_type} {name}("
        + ", ".join(cpp_params)
        + f"){const_suffix}"
    )
    args = [sig, c_id]
    # Option order is irrelevant to gmmproc (WrapParser pops the optional
    # arguments and matches each independently), so this is purely for
    # readability.
    if refreturn:
        args.append("refreturn")
    if gir_throws(method_el):
        args.append("errthrow")  # R3.5: trailing GError** in the C function
    v = member_version(method_el, mapper.class_version)
    if v:
        args.append(f'newin "{v}"')
    dep_msg = mapper.build_deprecated_message(
        method_el, class_name, class_dep_version, default_ns
    )
    if dep_msg:
        # R3.6: for methods, the `deprecated` option is the *only* thing that
        # produces the #ifndef LIBADWAITAMM_DISABLE_DEPRECATED guard — the
        # .defs deprecation flag alone generates nothing.
        args.append(f'deprecated "{dep_msg}"')

    lines = notes + render_call("_WRAP_METHOD", args, "  ")
    return WrappedMember(
        lines, mm_ns, siblings, soft, m4, source_line=source_line(method_el)
    )


VARIADIC_CTOR = "the C constructor is variadic"


def resolve_ctor_property(
    param_el: ET.Element,
    param_type_q: str | None,
    props: dict[str, PropInfo],
    used: set[str],
) -> str | None:
    """Find the property a constructor parameter sets, returning its
    canonical name (R5.2: `_WRAP_CTOR` passes the *C++ parameter name* to
    g_object_new(), so the parameter has to be named after the property).

    The C name is often close but not equal to the property name, so three
    rules are tried, narrowest first, always restricted to writable
    properties of the same type that no earlier parameter claimed:
      1. same name  — adw_banner_new(title) -> "title"
      2. name ends in the parameter name
                    — adw_timed_animation_new(from) -> "value-from"
      3. the only candidate of that type
                    — adw_application_window_new(app) -> "application",
                       adw_message_dialog_new(parent) -> "transient-for"
    Rule 3 is what makes the gtkmm-style renames work; it is deliberately
    limited to a *unique* type match so an unrelated parameter cannot be
    bound by accident.
    """
    canonical = param_el.attrib.get("name", "").replace("_", "-")
    candidates = [
        p
        for p in props.values()
        if p.writable and p.name not in used and p.type_q == param_type_q
    ]
    if not candidates:
        return None
    for pick in (
        [p for p in candidates if p.name == canonical],
        [p for p in candidates if p.name.endswith(f"-{canonical}")],
        candidates,
    ):
        if len(pick) == 1:
            return pick[0].name
    return None


def build_ctor_params(
    mapper: TypeMapper,
    ctor_el: ET.Element,
    props: dict[str, PropInfo],
    index: GirIndex,
    default_ns: str,
) -> tuple[list[str], set[str], set[str], set[str], str | None]:
    """Build the C++ parameter list for a `_WRAP_CTOR`, or explain why the
    constructor can't be one.

    R5.2: `_WRAP_CTOR` does *not* call the named C function. gmmproc builds a
    g_object_new() property list in which the **C++ parameter name is used as
    the property name**, and the C function only supplies parameter types.
    So a constructor is expressible as `_WRAP_CTOR` only if every parameter
    can be resolved to a writable property (see resolve_ctor_property, which
    also renames the parameter to match); anything else — a constructor that
    does real work, like adw_callback_animation_target_new() — must be
    hand-written with _CONSTRUCT() in the .ccg instead."""
    cpp_params: list[str] = []
    param_els: list[ET.Element] = []
    mm_ns: set[str] = set()
    siblings: set[str] = set()
    m4: set[str] = set()
    used: set[str] = set()
    mapper.object_by_refptr = True
    # Variadic-ness is a property of the whole constructor, so it is checked
    # before any parameter-by-parameter reasoning.
    if any(is_varargs_param(p) for p in collect_params(ctor_el)):
        return [], mm_ns, siblings, m4, VARIADIC_CTOR
    for p in collect_params(ctor_el):
        if p.tag == q("instance-parameter"):
            continue
        if is_out_param(p):
            mapper.object_by_refptr = False
            return [], mm_ns, siblings, m4, "the C constructor has an out-parameter"
        raw_name = p.attrib.get("name", "")
        type_el = p.find(q("type"))
        type_q = (
            index.qualify(type_el.attrib["name"], default_ns)
            if type_el is not None and type_el.attrib.get("name")
            else None
        )
        prop_name = resolve_ctor_property(p, type_q, props, used)
        if prop_name is None:
            mapper.object_by_refptr = False
            return (
                [],
                mm_ns,
                siblings,
                m4,
                f"parameter '{raw_name}' does not correspond to a writable "
                "property, so g_object_new() cannot set it",
            )
        used.add(prop_name)
        rendered, pres = render_param(mapper, p, default_ns)
        if not rendered.ok:
            mapper.object_by_refptr = False
            return [], mm_ns, siblings, m4, rendered.reason
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        m4 |= pres.m4_conversions
        # The parameter is (re)named after the property, since that name is
        # what gmmproc passes to g_object_new(). GObject canonicalises '_'
        # back to '-' when looking the property up.
        cpp_params.append(rendered.renamed(prop_name.replace("-", "_")))
        param_els.append(p)
    cpp_params = apply_trailing_nullable_defaults(cpp_params, param_els)
    mapper.object_by_refptr = False
    return cpp_params, mm_ns, siblings, m4, None


def wrap_ctor(
    mapper: TypeMapper,
    ctor_el: ET.Element,
    class_name: str,
    props: dict[str, PropInfo],
    index: GirIndex,
    default_ns: str,
    class_dep_version: str | None = None,
    init_first: bool = False,
    parent_mm: str = "Glib::Object",
) -> tuple[WrappedMember, list[str] | None]:
    """Render `_WRAP_CTOR`, returning (member, parameter list) — the caller
    reuses the parameter list for the matching `_WRAP_CREATE` (R5.3). The
    parameter list is None when the constructor had to fall back to a
    hand-written stub."""
    c_id = ctor_el.attrib.get(qc("identifier"))
    cpp_params, mm_ns, siblings, m4, reason = build_ctor_params(
        mapper, ctor_el, props, index, default_ns
    )
    if reason == VARIADIC_CTOR:
        return (
            ignored_member(
                ctor_el,
                "variadic C constructor, no portable C++ forwarding form; wrap "
                "the va_list variant by hand if it is worth exposing.",
            ),
            None,
        )
    if reason is not None:
        # A hand-written constructor still deserves its public create():
        # _WRAP_CREATE only needs a constructor with that signature to exist,
        # not one that gmmproc generated (R5.3).
        return hand_written_ctor_stub(
            mapper,
            ctor_el,
            class_name,
            default_ns,
            class_dep_version,
            reason,
            init_first=init_first,
        )

    if init_first:
        return custom_class_init_ctor(
            mapper, ctor_el, class_name, parent_mm, cpp_params, mm_ns, siblings, m4
        )

    sig = f"{class_name}(" + ", ".join(cpp_params) + ")"
    # R5.2: WrapParser::on_wrap_ctor accepts exactly one option, `errthrow`,
    # and prints "_WRAP_CTOR: Invalid option" for anything else — so no
    # `newin`/`deprecated` here, however the GIR annotates the constructor.
    assert c_id is not None
    args = [sig, c_id]
    if gir_throws(ctor_el):
        args.append("errthrow")
    lines = render_call("_WRAP_CTOR", args, "  ")
    return (
        WrappedMember(
            lines, mm_ns, siblings, m4_conversions=m4, source_line=source_line(ctor_el)
        ),
        cpp_params,
    )


ANNOTATION_RE = re.compile(r"\{[^}]*\}")


def strip_annotations(param: str) -> str:
    """Drop gmmproc's parameter annotations (`{NULL}`, `{?}`, `{c_name}`,
    R3.2) from a rendered parameter: they are macro syntax, meaningless in a
    hand-written declaration."""
    return ANNOTATION_RE.sub("", param)


def custom_class_init_ctor(
    mapper: TypeMapper,
    ctor_el: ET.Element,
    class_name: str,
    parent_mm: str,
    cpp_params: list[str],
    mm_ns: set[str],
    siblings: set[str],
    m4: set[str],
) -> tuple[WrappedMember, list[str]]:
    """The constructor of a class whose library has to be initialised before
    its GType is first used, i.e. Adw::Application.

    `_WRAP_CTOR` would be right in every other respect — the C constructor
    only sets construct properties (R5.2) — but its generated body calls
    `<class>_class_.init()` directly, with nothing to run `adw_init()` first.
    gtkmm has exactly this problem with `gtk_init()` and solves it with a
    private `custom_class_init()` that initialises the library and then
    returns the Glib::Class; the constructor chains its parent through
    `Glib::ConstructParams(custom_class_init(), ...)` in its initialiser list,
    so the object really is constructed as the derived GType. Assigning
    `gobject_` in the body instead would construct a plain Adw type and quietly
    disable every C++ override in a subclass.

    `_CUSTOM_DTOR` follows because gtkmm's Application has an out-of-line
    destructor here too, and a class with a hand-written constructor pair
    wants its destructor in the same translation unit."""
    c_id = ctor_el.attrib.get(qc("identifier"), "?")
    plain_params = [strip_annotations(p) for p in cpp_params]
    construct_args: list[str] = []
    for param in plain_params:
        cpp_type, _, name = param.rpartition(" ")
        prop = name.replace("_", "-")
        if "Glib::ustring" in cpp_type:
            # An empty ustring is how C++ spells "unset" here, and the C
            # constructor documents NULL for it.
            value = f"Glib::c_str_or_nullptr({name})"
        elif "::Flags" in cpp_type or "Flags" == cpp_type:
            value = f"static_cast<GApplicationFlags>({name})"
        else:
            value = name
        construct_args += [f'"{prop}"', value]
    lines = render_doxygen(
        "  ",
        doc_paragraphs(ctor_el),
        member_version(ctor_el, mapper.class_version),
        [
            (p.rpartition(" ")[2], doc_oneline(e))
            for p, e in zip(plain_params, collect_params(ctor_el))
        ],
        None,
    )
    lines.append(f"  explicit {class_name}(" + ", ".join(plain_params) + ");")
    lines.append(f"  _IGNORE({c_id})")
    ccg = [
        f"const Glib::Class& {class_name}::custom_class_init() {{",
        "  Adw::init();",
        f"  return {to_snake(class_name)}_class_.init();",
        "}",
        "",
        "// Marked as non-derived so that C++ vfuncs can be skipped.",
        f"{class_name}::{class_name}(" + ", ".join(plain_params) + ")",
        "    : Glib::ObjectBase(nullptr),",
        f"      {parent_mm}(Glib::ConstructParams(custom_class_init(), "
        + ", ".join(construct_args)
        + ", nullptr)) {}",
        "",
        f"{class_name}::~{class_name}() noexcept {{}}",
    ]
    return (
        WrappedMember(
            lines,
            mm_ns,
            siblings,
            m4_conversions=m4,
            source_line=source_line(ctor_el),
            ccg_lines=ccg,
            ccg_includes={"<libadwaitamm/init.h>"},
            class_prologue=[
                "  // Custom class initialization",
                "  const Glib::Class& custom_class_init();",
            ],
            custom_dtor=True,
        ),
        plain_params,
    )


def wrap_create(cpp_params: list[str], line: int | None) -> WrappedMember:
    """`_WRAP_CREATE(args...)` for non-widget `_CLASS_GOBJECT` classes: the
    public factory that forwards to the protected constructor the matching
    `_WRAP_CTOR` declared (R5.1/R5.3). It takes a bare parameter list — no
    class name, no C identifier, no options — and needs a constructor with
    exactly this signature to exist, which is why it is only emitted from
    the parameter list `wrap_ctor()` actually produced."""
    return WrappedMember(
        render_call("_WRAP_CREATE", cpp_params, "  "), source_line=line
    )


def slot_trampoline(
    mapper: TypeMapper,
    param_el: ET.Element,
    class_name: str,
    slot_name: str,
    default_ns: str,
) -> tuple[str, str, list[str]] | None:
    """The static C callback a slot parameter needs, plus its slot type.
    Only generated when every callback argument is a primitive, which is the
    case that can be forwarded without inventing conversions."""
    type_el = param_el.find(q("type"))
    if type_el is None:
        return None
    cb = mapper.index.callbacks.get(
        mapper.index.qualify(type_el.attrib.get("name", ""), default_ns)
    )
    slot_res = mapper.map_callback(type_el, default_ns) if cb is not None else None
    if cb is None or slot_res is None or slot_res.cpp_type is None:
        return None
    ret = cb.find(q("return-value"))
    ret_type_el = ret.find(q("type")) if ret is not None else None
    if ret_type_el is None or ret_type_el.attrib.get("name") != "none":
        return None
    args: list[tuple[str, str]] = []
    for p in collect_params(cb):
        t = p.find(q("type"))
        if t is None:
            return None
        name = t.attrib.get("name", "")
        if name == "gpointer":
            args.append(("gpointer", "user_data"))
            continue
        if name not in PRIMITIVES:
            return None
        args.append(
            (t.attrib.get(qc("type"), name), to_snake(p.attrib.get("name", "")))
        )
    stem = slot_name.removesuffix("_func").removesuffix("_callback")
    callback_name = f"{to_snake(class_name)}_{stem}_callback".replace("__", "_")
    slot_type = slot_res.cpp_type
    call_args = ", ".join(a for _, a in args if a != "user_data")
    lines = [
        "namespace {",
        f"void {callback_name}(" + ", ".join(f"{t} {a}" for t, a in args) + ") {",
        f"  auto& slot = *static_cast<{slot_type}*>(user_data);",
        "  try {",
        f"    slot({call_args});",
        "  } catch (...) {",
        "    Glib::exception_handlers_invoke();",
        "  }",
        "}",
        "} // anonymous namespace",
        "",
    ]
    return f"&{callback_name}", slot_type, lines


def hand_written_ctor_stub(
    mapper: TypeMapper,
    ctor_el: ET.Element,
    class_name: str,
    default_ns: str,
    class_dep_version: str | None = None,
    reason: str | None = None,
    init_first: bool = False,
) -> tuple[WrappedMember, list[str]]:
    """Constructor equivalent of hand_written_stub(): emitted whenever
    `_WRAP_CTOR`'s property-list mechanism doesn't apply (R5.2). The
    replacement is a hand-written constructor using `_CONSTRUCT(...)` in the
    .ccg, so the declaration goes in the protected section and the C function
    is `_IGNORE`d.

    :return: the member, and its C++ parameter list, which the caller needs to
        build the matching `_WRAP_CREATE` (R5.3).
    """
    ccg_prologue: list[str] = []
    mapper.object_by_refptr = True
    c_id = ctor_el.attrib.get(qc("identifier"), "?")
    redundant = redundant_param_indices(ctor_el)
    params = [p for i, p in enumerate(collect_params(ctor_el)) if i not in redundant]
    cpp_params: list[str] = []
    param_docs: list[tuple[str, str | None]] = []
    mm_ns: set[str] = set()
    siblings: set[str] = set()
    for p in params:
        if is_varargs_param(p):
            cpp_params.append("...")
            param_docs.append(("...", doc_oneline(p)))
            continue
        pparam, pres = mapper.map_param(p, default_ns)
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        pname = to_snake(pparam.name)
        cpp_type = pparam.cpp_type
        if cpp_type is None:
            type_el = p.find(q("type"))
            girname = type_el.attrib.get("name", "?") if type_el is not None else "?"
            cpp_type = f"void* /* TODO(gir_to_hg): unsupported type '{girname}' */"
        cpp_params.append(f"{cpp_type} {pname}")
        param_docs.append((pname, doc_oneline(p)))

    # The body: a constructor that g_object_new() cannot express instead
    # adopts what the C constructor returns, which is what a hand-written
    # gtkmm-style constructor does (`gobject_ = G_OBJECT(...)`).
    c_args: list[str] = []
    prologue: list[str] = []
    generatable = True
    slot_index = {
        int(p.attrib[a])
        for p in collect_params(ctor_el)
        for a in ("closure", "destroy")
        if p.attrib.get(a) is not None
    }
    for i, p in enumerate(collect_params(ctor_el)):
        if i in slot_index:
            continue
        pname = to_snake(p.attrib.get("name", ""))
        _, pres = mapper.map_param(p, default_ns)
        if pres.is_slot:
            trampoline = slot_trampoline(mapper, p, class_name, pname, default_ns)
            if trampoline is None:
                generatable = False
                break
            callback_name, slot_type, lines = trampoline
            ccg_prologue.extend(lines)
            prologue.append(f"  auto* slot_copy = new {slot_type}({pname});")
            c_args += [
                callback_name,
                "slot_copy",
                f"Glib::destroy_notify_delete<{slot_type}>",
            ]
            continue
        expr = c_argument_expression(mapper, p, pname, default_ns)
        if expr is None:
            generatable = False
            break
        c_args.append(expr)

    ccg: list[str] = []
    if generatable:
        call = f"{c_id}({', '.join(c_args)})"
        signature = f"{class_name}::{class_name}(" + ", ".join(cpp_params) + ")"
        is_widget = mapper.index.is_widget(f"{default_ns}.{class_name}")
        if is_widget and not prologue and not init_first:
            # A _CLASS_GTKOBJECT wrapper cannot simply be handed a GObject:
            # Gtk::Object's bookkeeping is set up by the generated cast
            # constructor, so the C constructor's result goes through that.
            own = mapper.index.get(f"{default_ns}.{class_name}")
            assert own is not None
            c_class = own.element.attrib[qc("type")]
            body = [
                signature,
                f"    : {class_name}(reinterpret_cast<{c_class}*>({call})) {{",
            ]
        else:
            body = [signature, "    : Glib::ObjectBase(nullptr) {"]
            if init_first:
                # Adw::Application must initialise libadwaita before anything
                # else touches it.
                body.append("  adw_init();")
            body.extend(prologue)
            body.append(f"  gobject_ = G_OBJECT({call});")
        if mapper.index.descends_from(
            f"{default_ns}.{class_name}", "GObject.InitiallyUnowned"
        ):
            # The C constructor of an initially-unowned type hands back a
            # floating reference; the wrapper has to take ownership of it,
            # exactly as gmmproc's own _INITIALLY_UNOWNED_SINK does.
            body += [
                "  if (gobject_ && g_object_is_floating(gobject_)) {",
                "    g_object_ref_sink(gobject_);",
                "  }",
            ]
        body.append("}")
        ccg = body

    rv_el = ctor_el.find(q("return-value"))
    v = member_version(ctor_el, mapper.class_version)
    dep_msg = mapper.build_deprecated_message(
        ctor_el, class_name, class_dep_version, default_ns
    )
    lines = render_doxygen(
        "  ",
        doc_paragraphs(ctor_el),
        v,
        param_docs,
        doc_oneline(rv_el) if rv_el is not None else None,
        dep_msg,
    )
    lines.append(f"  explicit {class_name}(" + ", ".join(cpp_params) + ");")
    # R4.1: the C constructor is wrapped by hand, so it still needs the
    # `_IGNORE` that keeps it out of gmmproc's unwrapped report (R0.5) --
    # whether or not a body could be generated for it.
    lines.append(f"  _IGNORE({c_id})")
    mapper.object_by_refptr = False
    if ccg:
        return (
            WrappedMember(
                lines,
                mm_ns,
                siblings,
                source_line=source_line(ctor_el),
                ccg_lines=ccg_prologue + ccg,
            ),
            cpp_params,
        )
    lines.append("  // TODO(gir_to_hg): not expressible as _WRAP_CTOR:")
    if reason:
        for chunk in textwrap.wrap(reason, width=72):
            lines.append(f"  // {chunk}")
    lines.append(
        '  // Implement in the matching .ccg using _CONSTRUCT("prop", value, ...).'
    )
    return (
        WrappedMember(lines, mm_ns, siblings, source_line=source_line(ctor_el)),
        cpp_params,
    )


def wrap_vfunc(
    mapper: TypeMapper,
    vfunc_el: ET.Element,
    default_ns: str,
    class_name: str = "",
    class_dep_version: str | None = None,
) -> WrappedMember:
    """`_WRAP_VFUNC(<C++ prototype>, <vfunc name>)`. The C++ name gets a
    `_vfunc` suffix from gmmproc itself, so the prototype carries the plain
    name (R8.x). Only emitted for classes whose GType is derived — a final
    type has no class struct to hook (R1.2/R8.1), which the caller checks."""
    name = vfunc_el.attrib["name"]

    def ignored(reason: str) -> WrappedMember:
        return WrappedMember(
            [
                f"  // TODO(gir_to_hg): virtual function '{name}' {reason}",
                f"  // _WRAP_VFUNC({name}) needs a hand-written prototype.",
            ]
        )

    ret_param, ret_res, _ = mapper.map_return(vfunc_el, default_ns)
    if ret_param.cpp_type is None:
        return ignored("has an unsupported return type.")

    cpp_params: list[str] = []
    mm_ns = set(ret_res.mm_namespaces)
    siblings = set(ret_res.sibling_adw_types)
    for p in collect_params(vfunc_el):
        if p.tag == q("instance-parameter"):
            continue
        rendered, pres = render_param(mapper, p, default_ns)
        if not rendered.ok:
            return ignored("has an unsupported parameter type.")
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        cpp_params.append(rendered.text)

    sig = f"{ret_param.cpp_type} {name}(" + ", ".join(cpp_params) + ")"
    args = [sig, name]
    dep_msg = mapper.build_deprecated_message(
        vfunc_el, class_name, class_dep_version, default_ns
    )
    if dep_msg:
        args.append(f'deprecated "{dep_msg}"')
    return WrappedMember(
        render_call("_WRAP_VFUNC", args, "  "),
        mm_ns,
        siblings,
        source_line=source_line(vfunc_el),
    )


def wrap_property(
    mapper: TypeMapper,
    prop_el: ET.Element,
    index: GirIndex,
    default_ns: str,
    getter_el: ET.Element | None = None,
    class_name: str = "",
    class_dep_version: str | None = None,
) -> WrappedMember:
    # R6.1: GIR already gives the canonical dashed name, which is what
    # GObject stores and what the .defs contain.
    name = prop_el.attrib["name"]
    type_el = prop_el.find(q("type"))
    if type_el is None:
        type_el = prop_el.find(q("array"))
    # A property is often declared with a base type while its getter returns
    # the real one — AdwPreferencesDialog:visible-page is a GtkWidget whose
    # getter returns AdwPreferencesPage. The getter is the more precise
    # description, and _WRAP_PROPERTY has to name a type the property proxy
    # can actually hold, so prefer it when it is a subtype.
    if getter_el is not None:
        rv = getter_el.find(q("return-value"))
        getter_type_el = rv.find(q("type")) if rv is not None else None
        if getter_type_el is not None and type_el is not None:
            prop_q = index.qualify(type_el.attrib.get("name", ""), default_ns)
            getter_q = index.qualify(getter_type_el.attrib.get("name", ""), default_ns)
            if prop_q != getter_q and index.descends_from(getter_q, prop_q):
                type_el = getter_type_el
    transfer = prop_el.attrib.get("transfer-ownership", "none")
    res = mapper.map(type_el, default_ns, transfer, False, for_property=True)
    if res.cpp_type is None:
        girname = type_el.attrib.get("name", "?") if type_el is not None else "array"
        doc = doc_paragraphs(prop_el)
        lines = (
            render_doxygen(
                "  ", doc, member_version(prop_el, mapper.class_version), [], None
            )
            if doc
            else []
        )
        lines.append(
            f"  // TODO(gir_to_hg): property \u201c{name}\u201d has an "
            f"unsupported type "
            f"('{girname}'); needs a hand-written Glib::PropertyProxy accessor."
        )
        # R0.5: keep it out of gmmproc's unwrapped report even while it is
        # unimplemented.
        lines.append(f'  _IGNORE_PROPERTY("{name}")')
        return WrappedMember(lines)
    if res.cpp_type == "GType":
        # R6.3: the C++ type of a _WRAP_PROPERTY must have a Glib::Value<>
        # specialization that matches the property's GType, and GType has
        # none: it is a typedef for gsize, so Glib::Value<GType> resolves to
        # Glib::Value<unsigned long> with value_type() == G_TYPE_ULONG, while
        # the property is G_TYPE_GTYPE. G_TYPE_GTYPE is not transformable to
        # G_TYPE_ULONG, so the generated accessor makes g_object_get_property()
        # emit "can't retrieve property 'x' of type 'GType' as value of type
        # 'gulong'" and hand back 0. (giomm's own
        # Gio::ListStoreBase::property_item_type() has exactly this bug.)
        # Nothing is lost: every such property here has a real getter.
        if getter_el is not None:
            getter_hint = f"{to_snake(getter_el.attrib['name'])}()"
        elif name == "item-type":
            getter_hint = "Gio::ListModel::get_item_type()"
        else:
            getter_hint = "the corresponding getter"
        return WrappedMember(
            wrap_comment(
                f"\u201c{name}\u201d is GType-valued: Glib::Value<GType> is "
                f"Glib::Value<gulong>, which g_object_get_property() refuses to "
                f"fill from a G_TYPE_GTYPE property. Use {getter_hint} instead.",
                "  ",
            )
            + [f'  _IGNORE_PROPERTY("{name}")']
        )
    # R6.2: read-only/write-only/construct-only is decided by gmmproc from
    # the .defs, so nothing about the proxy kind is expressed here.
    args = [f'"{name}"', res.cpp_type]
    v = member_version(prop_el, mapper.class_version)
    if v:
        args.append(f'newin "{v}"')
    dep_msg = mapper.build_deprecated_message(
        prop_el, class_name, class_dep_version, default_ns
    )
    if dep_msg:
        # R6.4: gmmproc warns when this disagrees with the .defs, in both
        # directions — unlike methods, where only the option counts.
        args.append(f'deprecated "{dep_msg}"')
    lines = render_call("_WRAP_PROPERTY", args, "  ")
    return WrappedMember(
        lines, res.mm_namespaces, res.sibling_adw_types, res.m4_conversions
    )


def wrap_signal(
    mapper: TypeMapper,
    sig_el: ET.Element,
    default_ns: str,
    class_name: str = "",
    class_dep_version: str | None = None,
) -> WrappedMember:
    name = sig_el.attrib["name"]

    def ignored(reason: str) -> WrappedMember:
        doc = doc_paragraphs(sig_el)
        lines = (
            render_doxygen(
                "  ", doc, member_version(sig_el, mapper.class_version), [], None
            )
            if doc
            else []
        )
        lines.append(f"  // TODO(gir_to_hg): signal \u201c{name}\u201d {reason}")
        lines.append(f'  _IGNORE_SIGNAL("{name}")')  # R0.5
        return WrappedMember(lines)

    ret_param, ret_res, _ = mapper.map_return(sig_el, default_ns)
    if ret_param.cpp_type is None:
        return ignored(
            "has an unsupported return type; needs a hand-written _WRAP_SIGNAL."
        )

    params = collect_params(sig_el)
    cpp_params: list[str] = []
    local_m4: set[str] = set()
    mm_ns = set(ret_res.mm_namespaces)
    siblings = set(ret_res.sibling_adw_types)
    for p in params:
        if p.tag == q("instance-parameter"):
            continue
        # R7.2: signal parameters are converted C -> C++, so they are mapped
        # in the signal flavour (widgets as pointers, not references).
        rendered, pres = render_param(mapper, p, default_ns, for_signal=True)
        if rendered.ok and "Glib::RefPtr<" in rendered.cpp_type:
            # The signal hands over a borrowed object; without take_copy the
            # RefPtr would adopt a reference it was never given and drop it
            # when the handler returns.
            type_el = p.find(q("type"))
            target = (
                mapper.index.get(
                    mapper.index.qualify(type_el.attrib.get("name", ""), default_ns)
                )
                if type_el is not None
                else None
            )
            if target is not None:
                c_name = target.element.attrib.get(qc("type"))
                if c_name:
                    # File-local on purpose: the module's own convert file
                    # registers the same pair without take_copy, and m4 lets
                    # the last definition win — so this has to be defined
                    # after it, which only the .hg can guarantee (R0.3).
                    local_m4.add(
                        f"#m4 _CONVERSION(`{c_name}*', `{rendered.cpp_type}', "
                        f"`Glib::wrap($3, true)')"
                    )
        if not rendered.ok:
            return ignored(
                "has an unsupported parameter type; needs a hand-written "
                "_WRAP_SIGNAL."
            )
        mm_ns |= pres.mm_namespaces
        siblings |= pres.sibling_adw_types
        cpp_params.append(rendered.text)

    method_name = to_snake(name.replace("-", "_"))
    sig = f"{ret_param.cpp_type} {method_name}(" + ", ".join(cpp_params) + ")"
    # R7.1: generating a default handler installs a function pointer into a
    # field of the derived class struct. Whether the C signal has such a
    # field is not in the GIR, it is mandatory to omit the handler for final
    # types (which carry _DO_NOT_DERIVE_GTYPE, R1.2), and adding a handler
    # later would break ABI — so `no_default_handler` is the standing choice.
    args = [sig, f'"{name}"', "no_default_handler"]
    v = member_version(sig_el, mapper.class_version)
    if v:
        args.append(f'newin "{v}"')
    dep_msg = mapper.build_deprecated_message(
        sig_el, class_name, class_dep_version, default_ns
    )
    if dep_msg:
        args.append(f'deprecated "{dep_msg}"')
    lines = render_call("_WRAP_SIGNAL", args, "  ")
    return WrappedMember(lines, mm_ns, siblings, m4_conversions=local_m4)


def wrap_enum(
    mapper: TypeMapper,
    enum_el: ET.Element,
    local_name: str,
    owner_name: str,
    owner_dep_version: str | None,
    indent: str = "  ",
) -> list[str]:
    """`_WRAP_ENUM(CppName, CName, ...)`. Flags-ness comes from the .defs,
    the common enumerator prefix is stripped by gmmproc itself, and the
    Glib::Value specialization it generates is what lets the enum be used in
    `_WRAP_PROPERTY` (R6.3/R11.1) — so no NO_GTYPE, gtype_func or s#...#
    options are emitted."""
    args = [local_name, enum_el.attrib[qc("type")]]
    v = gir_version(enum_el)
    if v:
        args.append(f'newin "{v}"')
    dep_msg = mapper.build_deprecated_message(
        enum_el, owner_name, owner_dep_version, "Adw"
    )
    if dep_msg:
        args.append(f'deprecated "{dep_msg}"')
    return render_call("_WRAP_ENUM", args, indent)


CAMEL_WORDS_RE = re.compile(r"[A-Z][a-z0-9]*")


def strip_common_prefix(enum_short: str, owner_short: str) -> str:
    """Local name for an enum nested in `owner_short`, obtained by dropping
    the CamelCase words the two names share:

        Banner      + BannerButtonStyle  -> ButtonStyle
        ToolbarView + ToolbarStyle       -> Style
        Sidebar     + SidebarMode        -> Mode
        AlertDialog + ResponseAppearance -> ResponseAppearance (unchanged)

    Returning the name unchanged means the two are unrelated, and the caller
    treats the enum as standalone. Whole words are compared so that e.g.
    `Toast` does not swallow the `To` of an unrelated `ToolbarStyle`."""
    enum_words = CAMEL_WORDS_RE.findall(enum_short)
    owner_words = CAMEL_WORDS_RE.findall(owner_short)
    shared = 0
    while (
        shared < len(enum_words)
        and shared < len(owner_words)
        and enum_words[shared] == owner_words[shared]
    ):
        shared += 1
    # Never strip everything: an enum named exactly like its owner keeps its
    # name and stays standalone.
    if shared == 0 or shared == len(enum_words):
        return enum_short
    return "".join(enum_words[shared:])


def compute_enum_owners(
    index: GirIndex,
    headers: AdwHeaderIndex,
    adw_classes: list[ET.Element],
    adw_records: list[ET.Element],
) -> dict[str, EnumOwner]:
    """Decide, for every top-level Adw enum/bitfield, which class or record
    (if any) it should be nested in, keyed by qualified GIR name.

    An enum can only be nested in a type whose name is a prefix of the enum's
    own name: nesting is expressed by declaring `_WRAP_ENUM(Local, CName)`
    inside the class, and the C enumerator prefix gmmproc strips is derived
    from the C type name, so AdwBannerButtonStyle can become
    Banner::ButtonStyle but AdwCenteringPolicy cannot become
    HeaderBar::CenteringPolicy. Anything unprefixed is therefore a
    standalone enum in its own file."""
    class_names = [c.attrib["name"] for c in adw_classes]
    record_names = [r.attrib["name"] for r in adw_records]
    all_names = {n: "class" for n in class_names}
    all_names.update(
        {n: "record" for n in record_names}
    )  # records win name clashes (rare)
    owners: dict[str, EnumOwner] = {}

    enum_types = [
        (qn, t)
        for qn, t in index.types.items()
        if t.namespace == "Adw" and t.kind in ("enumeration", "bitfield")
    ]

    # Types declared in each header, so an enum can be nested in a class from
    # its own header even when the names only partly overlap.
    by_header: dict[str, list[str]] = {}
    for el in list(adw_classes) + list(adw_records):
        header = source_header(el)
        if header:
            by_header.setdefault(header, []).append(el.attrib["name"])

    # Which Adw types mention each enum: an enum shared by several classes
    # belongs to none of them.
    users: dict[str, set[str]] = {}
    for owner_el in list(adw_classes) + list(adw_records):
        for type_el in owner_el.iter(q("type")):
            name = type_el.attrib.get("name", "")
            if name and "." not in name:
                users.setdefault(name, set()).add(owner_el.attrib["name"])

    for qn, t in enum_types:
        short = t.element.attrib["name"]
        header = headers.by_type.get(t.element.attrib.get(qc("type"), ""))
        # Candidates are the types declared in the same C header: an enum
        # belongs to the class it was declared next to, if to anything.
        candidates = by_header.get(header, []) if header else list(all_names)
        best, best_local = None, short
        for cand in candidates:
            local = strip_common_prefix(short, cand)
            if local == short:
                continue
            # A full class-name prefix is conclusive (AdwSidebarMode ->
            # Sidebar::Mode). Sharing only part of a name is not: it nests
            # only when that class is the enum's sole user, which separates
            # AdwToolbarStyle (only ToolbarView) from AdwWrapPolicy (both
            # WrapBox and WrapLayout, so it belongs to neither).
            full_prefix = short.startswith(cand)
            if not full_prefix and users.get(short, set()) - {cand}:
                continue
            if best is None or len(local) < len(best_local):
                best, best_local = cand, local
        owners[qn] = EnumOwner(
            local=best_local if best else short,
            owner=best,
            owner_kind=all_names.get(best) if best else None,
            header=header,
        )
    return owners


def classify_records(index: GirIndex) -> dict[str, RecordClassification]:
    """Classify every Adw boxed/opaque `record` as 'refcounted' (ref/unref
    pair matching copy-function/free-function, e.g. AdwSpringParams; mapped
    to Glib::RefPtr<T>), 'boxed' (copy/free by value, e.g.
    AdwBreakpointCondition; mapped to T by value), or 'unusable' (a plain
    struct or a `FooClass` vtable struct — glib:is-gtype-struct-for --
    with no bindable API, so there's genuinely nothing to generate)."""
    result: dict[str, RecordClassification] = {}
    for qn, t in index.types.items():
        if t.namespace != "Adw" or t.kind != "record":
            continue
        el = t.element
        if el.attrib.get(qg("is-gtype-struct-for")):
            continue  # implementation-detail *Class struct, not a real type
        copy_fn = el.attrib.get("copy-function")
        free_fn = el.attrib.get("free-function")
        ref_m = next(
            (m for m in el.findall(q("method")) if m.attrib.get("name") == "ref"), None
        )
        unref_m = next(
            (m for m in el.findall(q("method")) if m.attrib.get("name") == "unref"),
            None,
        )
        has_api = bool(
            el.findall(q("method"))
            or el.findall(q("constructor"))
            or el.findall(q("function"))
        )
        if copy_fn and free_fn and ref_m is not None and unref_m is not None:
            kind = "refcounted"
        elif copy_fn and free_fn:
            kind = "boxed"
        elif has_api:
            kind = "boxed"
        else:
            kind = "unusable"
        result[qn] = RecordClassification(
            element=el,
            kind=kind,
            copy_fn=copy_fn,
            free_fn=free_fn,
            gtype_fn=el.attrib.get(qg("get-type")),
            ref_fn=ref_m.attrib.get(qc("identifier")) if ref_m is not None else None,
            unref_fn=unref_m.attrib.get(qc("identifier"))
            if unref_m is not None
            else None,
        )
    return result


def objects_consumed_by_c(index: GirIndex) -> tuple[set[str], set[str]]:
    """Adw GObject types that some C function takes ownership of.

    `adw_shortcuts_section_add(section, item)` is annotated (transfer full):
    it consumes the caller's reference. The C++ wrapper holds a RefPtr that
    will also unref, so one extra reference has to be taken somewhere. The
    precise place is the *call site* — a conversion that refs while passing
    — rather than `refreturn` on whatever produced the object, which would
    make every other caller leak.

    A conversion is keyed by type, not by function, so this is only safe when
    *every* C function taking that type consumes it. Returns
    (blanket-convertible, needs-a-written-out-body): the second set is the
    types taken both ways, where the reference has to be added at the one
    call site that consumes it."""
    consumed: set[str] = set()
    borrowed: set[str] = set()
    for t in index.types.values():
        if t.namespace != "Adw":
            continue
        for fn in t.element.iter():
            if fn.tag not in (q("method"), q("constructor"), q("function")):
                continue
            params_el = fn.find(q("parameters"))
            if params_el is None:
                continue
            for p in params_el.findall(q("parameter")):
                type_el = p.find(q("type"))
                if type_el is None:
                    continue
                qualified = index.qualify(type_el.attrib.get("name", ""), "Adw")
                target = index.get(qualified)
                if target is None or target.kind != "class":
                    continue
                if p.attrib.get("transfer-ownership") == "full":
                    consumed.add(qualified)
                else:
                    borrowed.add(qualified)
    return consumed - borrowed, consumed & borrowed


def records_consumed_by_value(
    index: GirIndex, records: dict[str, RecordClassification]
) -> set[str]:
    """Boxed records that some C function takes with transfer-ownership=full.

    Passing such a value means handing over the instance: the C++ wrapper has
    to release it rather than let its destructor free it too, which is what
    the generated `steal()` and the matching `_CONVERSION` below implement.
    adw_breakpoint_new()/adw_breakpoint_set_condition() are the examples."""
    consumed: set[str] = set()
    for t in index.types.values():
        if t.namespace != "Adw":
            continue
        for fn in t.element.iter():
            if fn.tag not in (q("method"), q("constructor"), q("function")):
                continue
            params_el = fn.find(q("parameters"))
            if params_el is None:
                continue
            for p in params_el.findall(q("parameter")):
                if p.attrib.get("transfer-ownership") != "full":
                    continue
                type_el = p.find(q("type"))
                if type_el is None:
                    continue
                qualified = index.qualify(type_el.attrib.get("name", ""), "Adw")
                rec = records.get(qualified)
                if rec is not None and rec.kind == "boxed":
                    consumed.add(qualified)
    return consumed


def steal_member(name: str, c_type: str) -> tuple[list[str], list[str]]:
    """`steal()` for a boxed type that C functions take ownership of."""
    lines = [
        "  /** Relinquishes ownership of the underlying instance.",
        "   *",
        "   * The wrapper is left empty, so its destructor will not free the",
        "   * instance: use this when handing it to a C function that takes",
        "   * ownership of it.",
        "   *",
        "   * @return The underlying instance, now owned by the caller.",
        "   */",
        f"  {c_type}* steal();",
    ]
    body = [
        f"{c_type}* {name}::steal() {{",
        "  auto* result = gobj();",
        "  gobject_ = nullptr;",
        "  return result;",
        "}",
    ]
    return lines, body


def record_property_users(
    index: GirIndex, records: dict[str, RecordClassification]
) -> set[str]:
    """Qualified names of records that appear as a <property> type somewhere.
    Such a record must provide a Glib::Value specialization for
    `_WRAP_PROPERTY` to compile (R6.3), which for an opaque-refcounted class
    means adding `_IS_REFCOUNTED_BOXEDTYPE()` (R1.5)."""
    used: set[str] = set()
    for _qn, t in index.types.items():
        if t.kind not in ("class", "interface"):
            continue
        for prop in t.element.findall(q("property")):
            type_el = prop.find(q("type"))
            if type_el is None:
                continue
            qualified = index.qualify(type_el.attrib.get("name", ""), t.namespace)
            if qualified in records:
                used.add(qualified)
    return used


def ctor_to_factory_name(ctor_name: str) -> str:
    """adw_x_new -> create, adw_x_new_full -> create_full (matches the
    naming already used by the hand-written SpringParams::create[_full])."""
    if ctor_name == "new":
        return "create"
    if ctor_name.startswith("new_"):
        return "create_" + ctor_name[len("new_") :]
    return ctor_name


# Directory prefix for a class's `_PINCLUDE(.../private/<parent>_p.h)`,
# keyed by the *parent* class's namespace — confirmed by grepping every
# hand-written .hg's _PINCLUDE against its _CLASS_GOBJECT parent arg:
# it's always "<dir>/private/<parent-name-lowercased-no-separators>_p.h",
# e.g. parent Adw::PreferencesRow -> libadwaitamm/private/preferencesrow_p.h,
# parent Gtk::Window -> gtkmm/private/window_p.h, parent Glib::Object (i.e.
# GObject.Object, the base-case parent) -> glibmm/private/object_p.h.
PINCLUDE_DIRS = {
    "Adw": "libadwaitamm",
    "Gtk": "gtkmm",
    "Gdk": "gdkmm",
    "Gio": "giomm",
    "GObject": "glibmm",
    "GLib": "glibmm",
    "Pango": "pangomm",
}


def parent_chain_class_args(
    index: GirIndex, mapper: TypeMapper, cls_el: ET.Element, ns: str
) -> tuple[str, str, str | None, str | None]:
    """Returns (parent C++ type, parent C type, _PINCLUDE path, parent's
    sibling Adw type name or None). The 4th element lets the caller add
    the parent to `siblings` — e.g. SwitchRow needs `<libadwaitamm/
    actionrow.h>` for its `Adw::ActionRow` base, exactly like a foreign
    (Gtk/Gdk/...) parent needs its own specific include noted below.

    The _PINCLUDE is not decoration: the generated private header declares
    `Foo_Class : public <Parent>_Class`, so the parent's `_p.h` has to be
    included there (R10)."""
    parent = cls_el.attrib.get("parent")
    if not parent:
        mapper.note_specific_include("GObject", "Object")
        return "Glib::Object", "GObject", "glibmm/private/object_p.h", None
    qparent = index.qualify(parent, ns)
    pt = index.get(qparent)
    pns = qparent.split(".")[0]
    pname = qparent.split(".")[-1]
    mm = f"{NS_TO_MM.get(pns, pns)}::{pname}" if pns != "Adw" else pname
    if pt is not None:
        c_type = pt.element.attrib.get(qc("type"), f"{pname}").rstrip("*")
    else:
        c_type = f"{pns}{pname}"
    parent_sibling = None
    if pns != "Adw":
        mapper.note_specific_include(pns, pname)
    else:
        parent_sibling = pname
    pinclude_dir = PINCLUDE_DIRS.get(pns, "glibmm")
    pinclude = f"{pinclude_dir}/private/{pname.lower()}_p.h"
    return mm, c_type, pinclude, parent_sibling


def derives_initially_unowned(index: GirIndex, cls_el: ET.Element, ns: str) -> bool:
    """R1.3: `_DERIVES_INITIALLY_UNOWNED` inserts the g_object_ref_sink()
    into this class's generated constructors. It is needed only in the class
    that *introduces* GInitiallyUnowned — which is also how gtkmm uses it:
    it is not repeated down the Gtk::Widget subclass chain, where the
    floating reference is already accounted for by the base. Sinking twice
    would drop a reference that was never taken, so this triggers on the
    direct parent only (for Adw that means never: every Adw class descends
    from GtkWidget or GObject, not GInitiallyUnowned directly)."""
    parent = cls_el.attrib.get("parent")
    if not parent:
        return False
    return index.qualify(parent, ns) == "GObject.InitiallyUnowned"


def pair_accessors(
    blocks: list[tuple[int | None, list[str], str]],
) -> list[tuple[int | None, list[str]]]:
    """Put each getter immediately before its setter, as one group.

    The project convention is "pair getters and setters and declare the
    getter before the setter", which the C header does not always do — in
    adw-combo-row.h the setter comes first and a blank line separates it
    from the getter, purely because the setter's parameters wrap."""
    by_name = {name: (line, lines) for line, lines, name in blocks}
    consumed: set[str] = set()
    out: list[tuple[int | None, list[str]]] = []
    for line, lines, name in blocks:
        if name in consumed:
            continue
        base = None
        for prefix in ("get_", "is_", "has_"):
            if name.startswith(prefix):
                base = name[len(prefix) :]
                break
        setter = f"set_{base}" if base else None
        if setter and setter in by_name:
            setter_line, setter_lines = by_name[setter]
            consumed.add(setter)
            out.append(
                (
                    min(x for x in (line, setter_line) if x is not None)
                    if (line or setter_line)
                    else None,
                    lines + setter_lines,
                )
            )
            continue
        # A setter whose getter comes later: emit it with the getter instead.
        if name.startswith("set_"):
            getter = next(
                (
                    f"{prefix}{name[4:]}"
                    for prefix in ("get_", "is_", "has_")
                    if f"{prefix}{name[4:]}" in by_name
                ),
                None,
            )
            if getter:
                continue
        out.append((line, lines))
    return out


def merge_grouped(
    items: list[tuple[int | None, list[str]]],
    headers: AdwHeaderIndex | None = None,
    header: str | None = None,
) -> list[str]:
    """Concatenate rendered member blocks, reproducing the blank-line
    grouping of the C header: two declarations stay in one group exactly
    when the header has no blank line between them. Without the header text
    it falls back to a line-distance guess."""
    out: list[str] = []
    prev_line = None
    for line, block in items:
        if out:
            documented = any(ln.lstrip().startswith("/**") for ln in block[:1])
            if documented or prev_line is None or line is None:
                # A member carrying its own Doxygen block always stands apart:
                # run into the previous declaration and the comment reads as if
                # it belonged to it.
                separate = True
            elif headers is not None and header is not None:
                separate = headers.blank_line_between(header, prev_line, line)
            else:
                separate = (line - prev_line) > 2
            if separate:
                out.append("")
        out.extend(block)
        if line is not None:
            prev_line = line
    return out


ANONYMOUS_NAMESPACE_END = "} // anonymous namespace"


def assemble_ccg(blocks: Iterable[list[str]]) -> list[str]:
    """Lay out one type's hand-written .ccg bodies.

    File-private helpers — the callback trampolines — are collected into the
    front of the file rather than left wherever the member that needed them
    happened to land: they are what the *following* bodies call, and R4.3's
    whole point is that anything defined in the .ccg is visible to everything
    after it. Bodies are then separated by blank lines, as functions are
    everywhere else in this codebase."""
    helpers: list[list[str]] = []
    bodies: list[list[str]] = []
    for block in blocks:
        if not block:
            continue
        if ANONYMOUS_NAMESPACE_END in block:
            end = block.index(ANONYMOUS_NAMESPACE_END) + 1
            helper, rest = block[:end], [ln for ln in block[end:] if ln.strip()]
            if helper not in helpers:
                helpers.append(helper)
            if rest:
                bodies.append(rest)
            continue
        bodies.append(block)
    out: list[str] = []
    for block in helpers + bodies:
        if out:
            out.append("")
        out.extend(block)
    return out


def returns_own_type(member: WrappedMember, class_name: str) -> bool:
    """Whether a static member hands back an instance of its own class, i.e.
    whether it is a factory rather than a utility function."""
    return any(
        re.search(rf"\bstatic\s+(?:Glib::RefPtr<)?{re.escape(class_name)}[>*]", line)
        for line in member.lines
    )


def hoist_m4(blocks: Iterable[list[str]]) -> list[str]:
    """Concatenate member blocks without blank lines between them, with every
    ``#m4`` line pulled to the top of the section.

    A section of one-line macro calls reads as a table, so a stray ``#m4
    _CONVERSION`` in the middle of it breaks the run for no reason: R0.3 only
    requires a conversion to be defined *before* its first use, and the head of
    the section satisfies that for every member in it."""
    m4: list[str] = []
    body: list[str] = []
    for block in blocks:
        for line in block:
            (m4 if line.startswith("#m4") else body).append(line)
    return m4 + body


def with_m4(wm: WrappedMember, emitted_m4: set[str]) -> list[str]:
    """Conversions are collected centrally and written to one .m4 file, so a
    member contributes only its own lines here. A conversion that needed a
    file-local helper would still have to be emitted inline (R0.3/R9.1);
    none of the generated ones do."""
    new_m4 = sorted(wm.m4_conversions - emitted_m4)
    emitted_m4 |= wm.m4_conversions
    return new_m4 + wm.lines


def collect_used_record_names(cls_el: ET.Element, index: GirIndex) -> set[str]:
    """Collect all Adw record (boxed/opaque) type names used by this class's
    properties, methods, and signals."""
    used: set[str] = set()
    # Check properties
    for prop in cls_el.findall(q("property")):
        type_el = prop.find(q("type"))
        if type_el is None:
            type_el = prop.find(q("array"))
        if type_el is not None:
            name = type_el.attrib.get("name")
            if name:
                qualified = index.qualify(name, "Adw")
                if qualified in index.types and index.types[qualified].kind == "record":
                    used.add(name)
    # Check method parameters and return values
    for method in cls_el.findall(q("method")):
        rv = method.find(q("return-value"))
        if rv is not None:
            type_el = rv.find(q("type"))
            if type_el is None:
                type_el = rv.find(q("array"))
            if type_el is not None:
                name = type_el.attrib.get("name")
                if name:
                    qualified = index.qualify(name, "Adw")
                    if (
                        qualified in index.types
                        and index.types[qualified].kind == "record"
                    ):
                        used.add(name)
        params_el = method.find(q("parameters"))
        if params_el is not None:
            for p in params_el.findall(q("parameter")):
                type_el = p.find(q("type"))
                if type_el is None:
                    type_el = p.find(q("array"))
                if type_el is not None:
                    name = type_el.attrib.get("name")
                    if name:
                        qualified = index.qualify(name, "Adw")
                        if (
                            qualified in index.types
                            and index.types[qualified].kind == "record"
                        ):
                            used.add(name)
    # Check signal parameters
    for sig in cls_el.findall(f"{{{GLIB}}}signal"):
        params_el = sig.find(q("parameters"))
        if params_el is not None:
            for p in params_el.findall(q("parameter")):
                type_el = p.find(q("type"))
                if type_el is not None:
                    name = type_el.attrib.get("name")
                    if name:
                        qualified = index.qualify(name, "Adw")
                        if (
                            qualified in index.types
                            and index.types[qualified].kind == "record"
                        ):
                            used.add(name)
    return used


def gather_hg_for_class(
    index: GirIndex,
    mapper: TypeMapper,
    headers: AdwHeaderIndex,
    order: GTypeOrderIndex,
    cls_el: ET.Element,
    enum_owners: dict[str, EnumOwner],
    is_interface: bool = False,
) -> ClassInfo:
    mapper.reset_specific_includes()
    name = cls_el.attrib["name"]
    mapper.current_type = name
    mapper.class_version = cls_el.attrib.get("version")
    class_deprecated = cls_el.attrib.get("deprecated") == "1"
    class_dep_version = cls_el.attrib.get("deprecated-version")
    c_type = cls_el.attrib[qc("type")].rstrip("*")
    caps = to_caps_macro(name)
    abstract = is_interface or cls_el.attrib.get("abstract") == "1"
    is_widget = False if is_interface else index.is_widget(f"Adw.{name}")
    # R1.2: a G_DECLARE_FINAL_TYPE class has no public class struct, so
    # gmmproc must not derive a GType for it. GIR records exactly that as
    # final="1".
    # R1.2: G_DECLARE_FINAL_TYPE in the C header is what decides this. GIR's
    # own final="1" is missing for some types (AdwWrapLayout), and guessing
    # wrong yields "typedef redefinition" errors from the struct prototype.
    final = (not is_interface) and c_type in headers.final_types
    initially_unowned = (not is_interface) and derives_initially_unowned(
        index, cls_el, "Adw"
    )
    # R1.2a: gtkmm's criterion for _UNMANAGEABLE is "top-level windows", and
    # a top-level window is exactly a widget implementing Gtk.Root (GtkWindow
    # does; GtkPopover, which is also a GtkNative, does not). The flag is
    # meaningful only for _CLASS_GTKOBJECT, i.e. for widgets.
    unmanageable = is_widget and index.implements(f"Adw.{name}", "Gtk.Root")
    if is_interface:
        # The private header of an interface declares
        # `Foo_Class : public Glib::Interface_Class` (R10).
        parent_mm, parent_ctype, pinclude, parent_sibling = (
            "Glib::Interface",
            "GTypeInterface",
            "glibmm/private/interface_p.h",
            None,
        )
        mapper.note_specific_include("GObject", "Interface")
        # The 4th _CLASS_INTERFACE argument is the C interface struct; GIR
        # knows its real name, which is not always <CName>Interface.
        iface_struct = cls_el.attrib.get(qg("type-struct"))
        iface_struct = f"Adw{iface_struct}" if iface_struct else f"Adw{name}Interface"
    else:
        iface_struct = None
        parent_mm, parent_ctype, pinclude, parent_sibling = parent_chain_class_args(
            index, mapper, cls_el, "Adw"
        )

    mm_ns: set[str] = set()
    siblings: set[str] = set()
    soft_siblings: set[str] = set()
    if parent_sibling:
        siblings.add(parent_sibling)  # a base class needs the real header
    emitted_m4: set[str] = set()
    ccg_blocks: list[list[str]] = []
    ccg_includes: set[str] = set()
    class_header = source_header(cls_el)

    inherited_implements: set[str] = (
        set() if is_interface else index.ancestor_implements(f"Adw.{name}")
    )
    implements: list[str] = []
    for impl in cls_el.findall(q("implements")):
        iname = impl.attrib["name"]
        qi = index.qualify(iname, "Adw")
        if qi in inherited_implements:
            continue
        ins = qi.split(".")[0]
        short = qi.split(".")[-1]
        mm_impl = f"{NS_TO_MM.get(ins, ins)}::{short}" if ins != "Adw" else short
        implements.append(mm_impl)
        if ins != "Adw":
            mm_ns.add(ins)
            mapper.note_specific_include(ins, short)
        else:
            siblings.add(short)

    # NOTE: sections are gathered in the same order render_hg() emits them,
    # so that with_m4() attaches each `#m4 _CONVERSION` to the first member
    # that needs it *in the output* (R0.3).

    # 1. Enums nested in this class (public, after the class macro: R11.1).
    enum_lines: list[str] = []
    for qn, entry in enum_owners.items():
        if entry.owner != name or entry.owner_kind != "class":
            continue
        owned = index.get(qn)
        assert owned is not None
        enum_lines.extend(
            wrap_enum(mapper, owned.element, entry.local, name, class_dep_version)
        )

    # 2. Constructors, in header order. Non-widget, non-interface,
    # non-abstract classes are _CLASS_GOBJECT and therefore RefPtr-managed,
    # so they follow R5.1's protected-ctor + public `_WRAP_CREATE` pattern.
    # Widgets are _CLASS_GTKOBJECT: gtkmm gives them public constructors,
    # since their lifetime is the parent container's (or Gtk::manage()'s),
    # not a RefPtr's.
    needs_create = (not is_interface) and (not is_widget)
    # An abstract class still needs a protected default constructor: derived
    # classes chain to it. It gets no public create().
    creates_publicly = needs_create and not abstract
    ctor_props = index.all_properties(f"Adw.{name}")
    ctor_blocks: list[tuple[int | None, list[str]]] = []
    create_blocks: list[tuple[int | None, list[str]]] = []
    class_prologue: list[str] = []
    custom_dtor = False
    has_zero_arg_new = False
    seen_ctor_signatures: set[str] = set()
    factory_from_ctor: list[tuple[int | None, list[str]]] = []
    for ctor in order_by_source(cls_el.findall(q("constructor"))):
        params = collect_params(ctor)
        if not params:
            has_zero_arg_new = True
            continue
        wm, ctor_params = wrap_ctor(
            mapper,
            ctor,
            name,
            ctor_props,
            index,
            "Adw",
            class_dep_version,
            # The application class has to initialise libadwaita before
            # anything else runs.
            init_first=index.descends_from(f"Adw.{name}", "Gtk.Application"),
            parent_mm=parent_mm,
        )
        ccg_blocks.append(wm.ccg_lines)
        # Two C constructors can map onto the same C++ signature once their
        # parameters are renamed after the properties they set (an overload
        # set cannot tell them apart), so only the first is wrapped.
        if ctor_params is not None:
            signature = ", ".join(p.rsplit(" ", 1)[0] for p in ctor_params)
            if signature in seen_ctor_signatures:
                # Two C constructors can share a C++ signature once their
                # parameters are named after the properties they set, and an
                # overload set cannot tell them apart. The later one becomes a
                # named static factory instead — which is what it reads like
                # anyway (adw_shortcuts_item_new_from_action -> create_from_action).
                wf = wrap_method(
                    mapper,
                    ctor,
                    c_type,
                    "Adw",
                    static=True,
                    name_override=ctor_to_factory_name(ctor.attrib["name"]),
                    class_name=name,
                    class_dep_version=class_dep_version,
                )
                mm_ns |= wf.mm_namespaces
                siblings |= wf.sibling_adw_types
                soft_siblings |= wf.soft_sibling_adw_types
                factory_from_ctor.append((source_line(ctor), with_m4(wf, emitted_m4)))
                continue
            seen_ctor_signatures.add(signature)
        mm_ns |= wm.mm_namespaces
        siblings |= wm.sibling_adw_types
        soft_siblings |= wm.soft_sibling_adw_types
        class_prologue.extend(wm.class_prologue)
        custom_dtor = custom_dtor or wm.custom_dtor
        ccg_includes |= wm.ccg_includes
        ctor_blocks.append((source_line(ctor), with_m4(wm, emitted_m4)))
        if creates_publicly and ctor_params is not None:
            wc = wrap_create(ctor_params, source_line(ctor))
            create_blocks.append((source_line(ctor), wc.lines))
    ctor_blocks.sort(key=lambda t: (t[0] is None, t[0] if t[0] is not None else 0))
    ctor_lines = merge_grouped(ctor_blocks, headers, class_header)
    create_blocks.sort(key=lambda t: (t[0] is None, t[0] if t[0] is not None else 0))
    create_lines = merge_grouped(create_blocks, headers, class_header)

    # 3. Methods, ordered by header line; merge_grouped()'s line-delta
    # heuristic keeps get/set pairs (and unrelated-but-adjacent action
    # methods, e.g. play()/pause()/...) together the way the original header
    # does.
    method_blocks: list[tuple[int | None, list[str], str]] = []
    for m in order_by_source(cls_el.findall(q("method"))):
        wm = wrap_method(
            mapper,
            m,
            c_type,
            "Adw",
            class_name=name,
            class_dep_version=class_dep_version,
        )
        mm_ns |= wm.mm_namespaces
        siblings |= wm.sibling_adw_types
        soft_siblings |= wm.soft_sibling_adw_types
        ccg_blocks.append(wm.ccg_lines)
        ccg_includes |= wm.ccg_includes
        method_blocks.append(
            (wm.source_line, with_m4(wm, emitted_m4), m.attrib["name"])
        )
    method_lines = merge_grouped(pair_accessors(method_blocks), headers, class_header)

    # 4. Static (non-constructor) functions. A static that hands back an
    # instance of its own class is a factory, and belongs next to the
    # constructors it stands in for — which is where gtkmm puts
    # Gtk::Application::create(), and what render_record_body() already calls
    # this group for boxed types. The rest are ordinary members of the class:
    # calling them "functions" would suggest namespace scope, which is where
    # this file puts real free functions.
    factory_blocks: list[tuple[int | None, list[str]]] = list(factory_from_ctor)
    func_blocks: list[tuple[int | None, list[str]]] = []
    for fn in order_by_source(cls_el.findall(q("function"))):
        wm = wrap_method(
            mapper,
            fn,
            c_type,
            "Adw",
            static=True,
            class_name=name,
            class_dep_version=class_dep_version,
        )
        mm_ns |= wm.mm_namespaces
        siblings |= wm.sibling_adw_types
        soft_siblings |= wm.soft_sibling_adw_types
        ccg_blocks.append(wm.ccg_lines)
        ccg_includes |= wm.ccg_includes
        block = with_m4(wm, emitted_m4)
        target = factory_blocks if returns_own_type(wm, name) else func_blocks
        target.append((wm.source_line, block))
    factory_blocks.sort(key=lambda t: (t[0] is None, t[0] if t[0] is not None else 0))
    factory_lines = merge_grouped(factory_blocks, headers, class_header)
    func_lines = merge_grouped(func_blocks, headers, class_header)

    # 5. Properties, in the order the C class installs them (GTypeOrderIndex).
    # Where the installed library cannot say — it is older than the GIR, or
    # could not be loaded at all — the position of the property's getter in
    # the C header is the next best proxy. Unlike glib:type-name/glib:get-type
    # etc., getter/setter are plain unprefixed attributes on <property>.
    get_type_function = cls_el.attrib.get(qg("get-type"))
    order.load(get_type_function or "")
    prop_order = order.sort_key(order.properties, get_type_function)
    methods_by_name = {m.attrib["name"]: m for m in cls_el.findall(q("method"))}
    prop_lines_blocks: list[tuple[tuple[int, int], int | None, list[str]]] = []
    for prop in cls_el.findall(q("property")):
        getter = prop.attrib.get("getter")
        setter = prop.attrib.get("setter")
        key_line = None
        for mname in (getter, setter):
            if mname and mname in methods_by_name:
                key_line = source_line(methods_by_name[mname])
                if key_line is not None:
                    break
        wp = wrap_property(
            mapper,
            prop,
            index,
            "Adw",
            getter_el=methods_by_name.get(getter) if getter else None,
            class_name=name,
            class_dep_version=class_dep_version,
        )
        mm_ns |= wp.mm_namespaces
        siblings |= wp.sibling_adw_types
        soft_siblings |= wp.soft_sibling_adw_types
        prop_lines_blocks.append(
            (prop_order(prop.attrib["name"]), key_line, with_m4(wp, emitted_m4))
        )
    # Stable sort: properties the library did not report keep their relative
    # order among themselves and sort by header position, after the known ones.
    prop_lines_blocks.sort(
        key=lambda t: (t[0], t[1] is None, t[1] if t[1] is not None else 0)
    )
    prop_lines = hoist_m4(block for _, _, block in prop_lines_blocks)

    # 6. Signals, in registration order (GTypeOrderIndex); GIR has neither a
    # source-position nor a meaningful list order for these.
    signal_order = order.sort_key(order.signals, get_type_function)
    signal_blocks: list[tuple[tuple[int, int], list[str]]] = []
    for sig in cls_el.findall(f"{{{GLIB}}}signal"):
        ws = wrap_signal(
            mapper, sig, "Adw", class_name=name, class_dep_version=class_dep_version
        )
        mm_ns |= ws.mm_namespaces
        siblings |= ws.sibling_adw_types
        soft_siblings |= ws.soft_sibling_adw_types
        signal_blocks.append(
            (signal_order(sig.attrib["name"]), with_m4(ws, emitted_m4))
        )
    signal_blocks.sort(key=lambda t: t[0])
    signal_lines = hoist_m4(block for _, block in signal_blocks)

    # 7. Virtual functions. Only meaningful when the GType is derived: a
    # final type has no class struct for gmmproc to install them in (R8.1).
    vfunc_lines: list[str] = []
    if not final:
        vfunc_blocks: list[list[str]] = []
        for vf in order_by_source(cls_el.findall(q("virtual-method"))):
            wv = wrap_vfunc(
                mapper, vf, "Adw", class_name=name, class_dep_version=class_dep_version
            )
            mm_ns |= wv.mm_namespaces
            siblings |= wv.sibling_adw_types
            soft_siblings |= wv.soft_sibling_adw_types
            vfunc_blocks.append(with_m4(wv, emitted_m4))
        vfunc_lines = hoist_m4(vfunc_blocks)

    siblings.discard(name)

    return ClassInfo(
        name=name,
        vfunc_lines=vfunc_lines,
        header=source_header(cls_el),
        source_line=source_line(cls_el),
        c_type=c_type,
        caps=caps,
        abstract=abstract,
        is_widget=is_widget,
        is_interface=is_interface,
        iface_struct=iface_struct,
        final=final,
        initially_unowned=initially_unowned,
        unmanageable=unmanageable,
        deprecated=class_deprecated,
        pinclude=pinclude,
        needs_create=needs_create,
        creates_publicly=creates_publicly,
        parent_mm=parent_mm,
        parent_ctype=parent_ctype,
        implements=implements,
        enum_lines=enum_lines,
        ctor_lines=ctor_lines,
        has_zero_arg_new=has_zero_arg_new,
        create_lines=create_lines,
        method_lines=method_lines,
        factory_lines=factory_lines,
        func_lines=func_lines,
        prop_lines=prop_lines,
        signal_lines=signal_lines,
        mm_namespaces=mm_ns,
        sibling_adw_types=siblings,
        ccg_lines=assemble_ccg(ccg_blocks),
        ccg_includes=ccg_includes,
        class_prologue=class_prologue,
        custom_dtor=custom_dtor,
        soft_sibling_adw_types=soft_siblings - {name},
        specific_includes=mapper.reset_specific_includes(),
    )


def gather_hg_for_record(
    index: GirIndex,
    mapper: TypeMapper,
    headers: AdwHeaderIndex,
    qn: str,
    rec_info: RecordClassification,
    enum_owners: dict[str, EnumOwner],
    property_used_records: set[str],
    consumed_records: AbstractSet[str] = frozenset(),
) -> RecordInfo | None:
    el = rec_info.element
    name = el.attrib["name"]
    kind = rec_info.kind
    if kind == "unusable":
        return None
    mapper.reset_specific_includes()
    mapper.current_type = name
    mapper.class_version = el.attrib.get("version")
    class_dep_version = el.attrib.get("deprecated-version")
    c_type = el.attrib[qc("type")]
    caps = to_caps_macro(name)
    mm_ns: set[str] = set()
    siblings: set[str] = set()
    soft_siblings: set[str] = set()
    emitted_m4: set[str] = set()
    ccg_blocks: list[list[str]] = []

    excluded_method_names = {"ref", "unref", "copy", "free"}

    # Enums nested in this record (e.g. BreakpointCondition::LengthType /
    # ::RatioType, both top-level AdwBreakpointCondition{Length,Ratio}Type
    # enums in the GIR).
    enum_lines: list[str] = []
    for enum_qn, entry in enum_owners.items():
        if entry.owner != name or entry.owner_kind != "record":
            continue
        owned = index.get(enum_qn)
        assert owned is not None
        enum_lines.extend(
            wrap_enum(mapper, owned.element, entry.local, name, class_dep_version)
        )

    def is_self_consuming(el_param: ET.Element) -> bool:
        """True when a parameter is another instance of *this* record type
        taken with transfer-ownership="full" — the C function consumes
        (steals) it, as with adw_breakpoint_condition_new_and(). Blindly
        `_WRAP_METHOD`-ing that would double-free the caller's copy, so
        these are deliberately left as declaration-only stubs instead of a
        guessed (and likely wrong) inline implementation."""
        type_el = el_param.find(q("type"))
        if type_el is None:
            return False
        pname = type_el.attrib.get("name", "")
        return (
            index.qualify(pname, "Adw") == qn
            and el_param.attrib.get("transfer-ownership") == "full"
        )

    # Records are not _CLASS_GOBJECT, so they have no ConstructParams
    # machinery and cannot use _WRAP_CTOR/_WRAP_CREATE (R5.2 applies to
    # GObject classes only): their constructors are wrapped as static
    # factory methods instead.
    prefix = f"adw_{to_snake(name)}_"
    already = {
        fn.attrib.get(qc("identifier"))
        for tag in ("function", "constructor", "method")
        for fn in el.findall(q(tag))
    }
    own_functions = [
        fn
        for fn in index.namespace_functions
        if fn.attrib.get(qc("identifier"), "").startswith(prefix)
        and fn.attrib.get(qc("identifier")) not in already
    ]
    factory_blocks: list[tuple[int | None, list[str]]] = []
    for ctor in order_by_source(
        list(el.findall(q("constructor")))
        + list(el.findall(q("function")))
        + own_functions
    ):
        params = collect_params(ctor)
        # With steal() and its conversion generated, a factory that consumes
        # its own type is no longer a hazard: the conversion hands over
        # ownership instead of copying.
        risky = qn not in consumed_records and any(is_self_consuming(p) for p in params)
        factory_name = ctor_to_factory_name(ctor.attrib["name"])
        if risky:
            wm = hand_written_stub(
                mapper,
                ctor,
                "Adw",
                static=True,
                name_override=factory_name,
                force_stub_reason=(
                    "this factory consumes ('steals') its own-type argument(s); "
                    "implement by hand (see BreakpointCondition::create_and/create_or "
                    "for the steal() pattern this needs) rather than trusting a naive copy."
                ),
                return_type_override=(
                    f"Glib::RefPtr<{name}>" if kind == "refcounted" else name
                ),
            )
        else:
            wm = wrap_method(
                mapper,
                ctor,
                c_type,
                "Adw",
                static=True,
                name_override=factory_name,
                class_name=name,
                class_dep_version=class_dep_version,
            )
        mm_ns |= wm.mm_namespaces
        siblings |= wm.sibling_adw_types
        soft_siblings |= wm.soft_sibling_adw_types
        ccg_blocks.append(wm.ccg_lines)
        factory_blocks.append((source_line(ctor), with_m4(wm, emitted_m4)))
    factory_blocks.sort(key=lambda t: (t[0] is None, t[0] if t[0] is not None else 0))
    factory_lines = merge_grouped(factory_blocks, headers, source_header(el))

    method_blocks: list[tuple[int | None, list[str], str]] = []
    for m in order_by_source(el.findall(q("method"))):
        if m.attrib.get("name") in excluded_method_names:
            continue
        # Boxed/opaque records in this codebase are pure value types: every
        # non-ref/copy/free method is a plain query except set_-prefixed
        # ones, so default to const rather than requiring a get_/is_/has_
        # name prefix (e.g. BreakpointCondition::to_string()).
        wm = wrap_method(
            mapper,
            m,
            c_type,
            "Adw",
            default_const=True,
            class_name=name,
            class_dep_version=class_dep_version,
        )
        mm_ns |= wm.mm_namespaces
        siblings |= wm.sibling_adw_types
        soft_siblings |= wm.soft_sibling_adw_types
        ccg_blocks.append(wm.ccg_lines)
        method_blocks.append(
            (wm.source_line, with_m4(wm, emitted_m4), m.attrib["name"])
        )
    method_lines = merge_grouped(
        pair_accessors(method_blocks), headers, source_header(el)
    )

    steal_lines: list[str] = []
    if qn in consumed_records:
        steal_lines, steal_body = steal_member(name, c_type)
        ccg_blocks.append(steal_body)
        mapper.conversions.update(
            [
                f"_CONVERSION(`{name}', `{c_type}*', `($3).steal()')",
                f"_CONVERSION(`{c_type}*', `{name}', `Glib::wrap($3, true)')",
            ]
        )

    # copy_fn/free_fn and ref_fn/unref_fn coincide for 'refcounted' records
    # (e.g. SpringParams' copy-function *is* adw_spring_params_ref) — so
    # this dedupes via a dict while still preferring the ref/unref spelling
    # for refcounted kinds, matching the hand-written SpringParams file.
    if kind == "refcounted":
        ignore_fns = [
            f for f in (rec_info.ref_fn, rec_info.unref_fn) if f
        ]
    else:
        ignore_fns = [
            f for f in (rec_info.copy_fn, rec_info.free_fn) if f
        ]

    # R1.5/R6.3: _CLASS_OPAQUE_REFCOUNTED generates no GType and no
    # Glib::Value specialization by itself, but _WRAP_PROPERTY needs one.
    # _IS_REFCOUNTED_BOXEDTYPE() supplies both, and is valid exactly when
    # the C type really is registered as a boxed GType.
    refcounted_boxed = (
        kind == "refcounted"
        and bool(rec_info.gtype_fn)
        and qn in property_used_records
    )

    siblings.discard(name)
    return RecordInfo(
        name=name,
        header=source_header(el),
        source_line=source_line(el),
        c_type=c_type,
        caps=caps,
        kind=kind,
        copy_fn=rec_info.copy_fn,
        free_fn=rec_info.free_fn,
        ref_fn=rec_info.ref_fn,
        unref_fn=rec_info.unref_fn,
        refcounted_boxed=refcounted_boxed,
        deprecated=el.attrib.get("deprecated") == "1",
        ignore_fns=ignore_fns,
        enum_lines=enum_lines,
        factory_lines=factory_lines,
        method_lines=method_lines,
        steal_lines=steal_lines,
        mm_namespaces=mm_ns,
        sibling_adw_types=siblings,
        ccg_lines=assemble_ccg(ccg_blocks),
        specific_includes=mapper.reset_specific_includes(),
    )


# Adw type name -> the .hg/.h base name it ends up in. Types are grouped by
# declaring header, so a sibling include is not simply the type name
# lowercased (ViewStackPage lives in viewstack.h). Filled in once per run,
# before anything is rendered.
FILE_OF_TYPE: dict[str, str] = {}


def sibling_include(type_name: str) -> str:
    return f"<libadwaitamm/{FILE_OF_TYPE.get(type_name, type_name.lower())}.h>"


INCLUDE_GROUP_ORDER = [
    "glibmm",
    "giomm",
    "gdkmm",
    "pangomm",
    "gtkmm",
    "libadwaitamm",
    "other",
]


def group_includes(includes: set[str]) -> list[str]:
    """`<adwaita.h>` first, then other mm headers grouped by library:
    GLib, GIO, GDK, Pango, GTK, libadwaitamm — matching hand-written style.
    All of these are plain `#include`s and therefore must sit *above* the
    first `namespace` in the .hg, or they would be emitted inside it (R0.4)."""
    groups: dict[str, list[str]] = {key: [] for key in INCLUDE_GROUP_ORDER}
    for inc in includes:
        for key in INCLUDE_GROUP_ORDER[:-1]:
            if inc.startswith(f"<{key}/"):
                groups[key].append(inc)
                break
        else:
            groups["other"].append(inc)

    ordered: list[str] = ["<adwaita.h>"]
    for key in INCLUDE_GROUP_ORDER:
        ordered.extend(sorted(groups[key]))
    return ordered


def build_includes(
    needs: Sequence[IncludeNeeds],
    own: set[str],
    base: str | None = None,
    skip: set[str] | None = None,
) -> list[str]:
    rest: set[str] = set()
    # Types declared in this very file need no include of their own — which
    # matters for the grouped files, where e.g. Breakpoint references
    # BreakpointCondition from the same .hg, and for a standalone enum
    # referenced by the class it shares a header with.
    for info in needs:
        rest |= set(info.specific_includes)
        for ns in info.mm_namespaces:
            if ns in SPECIFIC_INCLUDE_DIRS:
                continue  # covered by specific_includes instead
            inc = NS_TO_INCLUDE.get(ns)
            if inc:
                rest.add(inc)
        for sib in info.sibling_adw_types:
            if sib in own or (base is not None and FILE_OF_TYPE.get(sib) == base):
                continue
            if skip and sib in skip:
                continue  # forward-declared instead, to break an include cycle
            rest.add(sibling_include(sib))
    return group_includes(rest)


def render_file_preamble(
    infos: list[TypeInfo],
    extra: Sequence[IncludeNeeds],
    year: int,
    base: str,
    hg_dir: Path | None,
    skip_includes: set[str] | None = None,
) -> list[str]:
    """The fixed head of every generated .hg: license, `_DEFS` before any
    `_WRAP_*` (R0.1), the config include, the whole-file deprecation marker,
    the parents' private headers, and finally the plain includes — all of
    it above the first `namespace` (R0.4, R2.2)."""
    out = [existing_license(hg_dir, base, year), ""]
    out.append("_DEFS(libadwaitamm, libadwaita)")
    out.append("_CONFIGINCLUDE(libadwaitammconfig.h)")
    # R2.2: _IS_DEPRECATED ifdefs out the entire file, so it is only correct
    # when every type in it is deprecated.
    if infos and all(info.deprecated for info in infos):
        out.append("_IS_DEPRECATED")
    seen: set[str] = set()
    for info in infos:
        pinclude = info.pinclude
        if pinclude and pinclude not in seen:
            seen.add(pinclude)
            out.append(f"_PINCLUDE({pinclude})")
    out.append("")
    own = {info.name for info in infos}
    out.append(
        "\n".join(
            f"#include {i}"
            for i in build_includes([*infos, *extra], own, base, skip_includes)
        )
    )
    out.append("")
    return out


def prepend_ctor_default(ctor_lines: list[str]) -> list[str]:
    """`_CTOR_DEFAULT` followed by the wrapped constructors, with the blank
    line merge_grouped() would have inserted before a documented one."""
    if ctor_lines and ctor_lines[0].lstrip().startswith("/**"):
        return ["  _CTOR_DEFAULT", ""] + ctor_lines
    return ["  _CTOR_DEFAULT"] + ctor_lines


def render_class_body(info: ClassInfo) -> list[str]:
    """The `class Foo : ... { ... };` block, without the file preamble or the
    surrounding namespace."""
    name = info.name
    out: list[str] = []

    bases = [info.parent_mm] + info.implements
    out.append(f"class {name} : " + ", ".join(f"public {b}" for b in bases) + " {")
    if info.is_interface:
        out.append(
            f"  _CLASS_INTERFACE({name}, Adw{name}, {info.caps}, "
            f"{info.iface_struct})"
        )
    elif info.is_widget:
        # gtkmm ships its own class_gtkobject.m4 (in gtkmm's proc/m4, which
        # this project already puts on gmmproc's -I path for
        # convert_gtkmm.m4), and every Gtk::Widget subclass uses it: its
        # _END_CLASS_GTKOBJECT generates `Gtk::Foo* wrap(GtkFoo*)` and a
        # `manage()`ing wrap_new(), i.e. the parent-owned raw-pointer
        # lifetime widgets have. _CLASS_GOBJECT would instead generate
        # `Glib::RefPtr<Gtk::Foo> wrap(...)` — confirmed in gtkmm's own
        # generated headers: button.h/window.h return `Gtk::Button*`/
        # `Gtk::Window*`, while the non-widget listitem.h/eventcontroller.h
        # return `Glib::RefPtr<...>`.
        out.append(
            f"  _CLASS_GTKOBJECT({name}, Adw{name}, {info.caps}, "
            f"{info.parent_mm}, {info.parent_ctype})"
        )
    else:
        out.append(
            f"  _CLASS_GOBJECT({name}, Adw{name}, {info.caps}, "
            f"{info.parent_mm}, {info.parent_ctype})"
        )
    for impl in info.implements:
        # R1.4: besides registering the interface on the derived GType, this
        # is what chains the interface bases in the generated move
        # constructor and move assignment operator, so it is emitted even
        # for final types.
        out.append(f"  _IMPLEMENTS_INTERFACE({impl})")
    if info.final:
        # R1.2: G_DECLARE_FINAL_TYPE — no public class struct to derive
        # from, hence no derived GType, no _WRAP_VFUNC, and signals without
        # default handlers. G_DECLARE_FINAL_TYPE also *defines* the class
        # struct rather than leaving a `struct _AdwFooClass` to alias, so the
        # `using AdwFooClass = struct _AdwFooClass;` prototype has to be
        # suppressed as well. gtkmm pairs the two macros exactly this way:
        # its generated inscription.h/alertdialog.h/graphicsoffload.h (all
        # G_DECLARE_FINAL_TYPE) carry no struct prototype and no
        # class_init_function, while button.h/box.h carry both.
        out.append("  _STRUCT_NOT_HIDDEN")
        out.append("  _DO_NOT_DERIVE_GTYPE")
    if info.unmanageable:
        # gtkmm's _UNMANAGEABLE: wrap_new() must not Gtk::manage() the new
        # wrapper. It is a _CLASS_GTKOBJECT-only flag, and it is not
        # inherited — the m4 flag is file-local, so each such class repeats
        # it.
        out.append("  _UNMANAGEABLE")
    if info.initially_unowned:
        out.append("  _DERIVES_INITIALLY_UNOWNED")
    if info.custom_dtor:
        # R1.5: the destructor is written out in the .ccg.
        out.append("  _CUSTOM_DTOR")
    if info.class_prologue:
        # Text right after the class macro lands in the generated header's
        # private section (R2.1), which is where these belong.
        out.append("")
        out.extend(info.class_prologue)
    out.append("")

    wrote_public = [False]  # list so the nested closure can mutate it

    def ensure_public() -> None:
        # Everything after the class macro lands in a `private:` section of
        # the generated header (R2.1), so the access specifier has to be
        # restated here.
        if not wrote_public[0]:
            out.append("public:")
            wrote_public[0] = True

    def section(title: str, lines: list[str] | None) -> None:
        if not lines:
            return
        ensure_public()
        out.append(f"  // {title}")
        out.extend(lines)
        out.append("")

    section("Enumerations", info.enum_lines)

    if info.needs_create and not info.abstract:
        # RefPtr-managed classes: protected constructors, public create()
        # (R5.1). _CTOR_DEFAULT is unconditional — it declares and defines
        # the no-argument constructor that a bare _WRAP_CREATE() needs
        # (R5.3) — and takes no arguments at all, so unlike _WRAP_METHOD/
        # _WRAP_PROPERTY it cannot carry `newin`/`deprecated`.
        protected_creation = prepend_ctor_default(info.ctor_lines)
        out.append("protected:")
        out.append("  // Creation")
        out.extend(protected_creation)
        out.append("")
        public_creation: list[str] = []
        if info.has_zero_arg_new or not info.create_lines:
            public_creation.append("  _WRAP_CREATE()")
        public_creation.extend(info.create_lines)
        out.append("public:")
        wrote_public[0] = True
        out.append("  // Creation")
        out.extend(public_creation)
        out.append("")
    else:
        creation: list[str] = []
        if info.is_interface:
            pass  # Interfaces have no constructors.
        elif info.abstract:
            out.append("protected:")
            out.append("  // Creation")
            out.append("  _CTOR_DEFAULT")
            out.append("")
            # Whatever follows has to re-open the public section.
            wrote_public[0] = False
        else:
            # Widgets are not RefPtr-managed, so their constructors stay
            # public. _CTOR_DEFAULT is emitted even when the C header has no
            # bare `adw_x_new()`: it is always valid for an instantiable
            # GObject (it just calls g_object_new() with no properties).
            creation.extend(prepend_ctor_default(info.ctor_lines))
        section("Creation", creation)

    section("Factory methods", info.factory_lines)
    section("Methods", info.method_lines)
    section("Functions", info.func_lines)
    section("Properties", info.prop_lines)
    section("Signals", info.signal_lines)

    if info.vfunc_lines:
        out.append("protected:")
        out.append("  // Virtual functions")
        out.extend(info.vfunc_lines)
        out.append("")

    while out and out[-1] == "":
        out.pop()
    out.append("};")
    return out


def render_record_body(info: RecordInfo) -> list[str]:
    name = info.name
    out = [f"class {name} {{"]
    if info.kind == "refcounted":
        # NONE is gmmproc's sentinel for "this type has no zero-argument
        # *_new() to build a default constructor from"; the real factories
        # are wrapped explicitly below.
        out.append(
            f"  _CLASS_OPAQUE_REFCOUNTED({name}, {info.c_type}, NONE, "
            f"{info.ref_fn}, {info.unref_fn})"
        )
        if info.refcounted_boxed:
            out.append("  _IS_REFCOUNTED_BOXEDTYPE()")
    else:
        out.append(
            f"  _CLASS_BOXEDTYPE({name}, {info.c_type}, NONE, "
            f"{info.copy_fn}, {info.free_fn})"
        )
    out.append("")
    out.append("public:")

    def section(title: str, lines: list[str] | None) -> None:
        if not lines:
            return
        out.append(f"  // {title}")
        out.extend(lines)
        out.append("")

    steal_lines = info.steal_lines
    methods = info.method_lines + (
        # steal() carries its own Doxygen block, so it stands apart from
        # whatever precedes it (as merge_grouped() would have arranged).
        ([""] if info.method_lines and steal_lines else []) + steal_lines
    )
    section("Enumerations", info.enum_lines)
    section("Factory methods", info.factory_lines)
    section("Methods", methods)

    for fn in info.ignore_fns:
        out.append(f"  _IGNORE({fn})")
    while out and out[-1] == "":
        out.pop()
    out.append("};")
    return out


def render_body(info: TypeInfo) -> list[str]:
    if isinstance(info, RecordInfo):
        return render_record_body(info)
    assert isinstance(info, ClassInfo)
    return render_class_body(info)


@dataclass
class FileEntry:
    """Everything that ends up in one .hg/.ccg pair: the types declared in a
    single libadwaita header, plus the namespace-scope enums and free
    functions that header declares."""

    base: str
    infos: list[TypeInfo] = field(default_factory=list)
    enum_lines: list[str] = field(default_factory=list)
    func_lines: list[str] = field(default_factory=list)
    extra_includes: list[IncludeNeeds] = field(default_factory=list)
    ccg_lines: list[str] = field(default_factory=list)
    ccg_includes: set[str] = field(default_factory=set)
    forward_declarations: set[str] = field(default_factory=set)

    def sort_types(self) -> None:
        self.infos.sort(
            key=lambda i: (i.source_line is None, i.source_line or 0, i.name)
        )


def render_hg(entry: FileEntry, year: int, hg_dir: Path | None = None) -> str:
    # The namespace hugs its contents: no blank line after `namespace Adw {`
    # or before the closing brace, one blank line between sections/types.
    out = render_file_preamble(
        entry.infos,
        entry.extra_includes,
        year,
        entry.base,
        hg_dir,
        entry.forward_declarations,
    )
    out.append("namespace Adw {")
    if entry.forward_declarations:
        # These types reference this file back, so including their headers
        # would be circular; a declaration is enough for the pointer and
        # RefPtr uses here, and the .ccg includes the real header.
        out.extend(f"class {name};" for name in sorted(entry.forward_declarations))
        out.append("")
    # Enumerations, then free functions, then the classes (CLAUDE.md).
    blocks: list[list[str]] = []
    if entry.enum_lines:
        blocks.append(["// Enumerations"] + entry.enum_lines)
    bodies = [render_body(info) for info in entry.infos]
    # Free functions come before the classes (CLAUDE.md), unless one of them
    # names a type declared in this very file — adw_breakpoint_condition_parse()
    # returns a BreakpointCondition, which has to be declared first.
    own_types = {info.name for info in entry.infos}
    func_text = "\n".join(entry.func_lines)
    needs_types = any(
        re.search(rf"\b{re.escape(name)}\b", func_text) for name in own_types
    )
    if entry.func_lines and not needs_types:
        blocks.append(entry.func_lines)
    blocks.extend(bodies)
    if entry.func_lines and needs_types:
        blocks.append(entry.func_lines)
    for i, block in enumerate(blocks):
        if i:
            out.append("")
        out.extend(block)
    out.append("} // namespace Adw")
    out.append("")
    return "\n".join(out)


def render_ccg(entry: FileEntry, year: int, hg_dir: Path | None = None) -> str:
    """The .ccg holding hand-written implementations. Its text is emitted
    into the generated .cc at file scope, after the class's own header and
    before every generated body (R4.3), so it must open its own namespace.
    When there is nothing to implement the file stays empty, per the project
    convention."""
    bodies: list[str] = []
    if entry.ccg_lines:
        bodies.extend(entry.ccg_lines)
        bodies.append("")
    includes = set(entry.ccg_includes)
    for info in entry.infos:
        includes |= set(info.ccg_includes)
        for line in info.ccg_lines:
            bodies.append(line)
        if info.ccg_lines:
            bodies.append("")
    while bodies and bodies[-1] == "":
        bodies.pop()
    if not bodies and not includes:
        return ""
    out = [existing_license(hg_dir, entry.base, year), ""]
    if includes:
        # The .ccg text lands at file scope in the generated .cc, so an
        # include only the hand-written body needs belongs here rather than
        # in the .hg (R4.3).
        out.extend(f"#include {i}" for i in sorted(includes))
        out.append("")
    if bodies:
        out.append("namespace Adw {")
        out.extend(bodies)
        out.append("} // namespace Adw")
    out.append("")
    return "\n".join(out)


NO_GIR_DATA_NOTE = """// NOTE(gir_to_hg): {name} has no counterpart in Adw-1.gir at all (not a
// class, interface, or record: grep found zero occurrences of its C
// identifiers). It's likely hand-implemented in libadwaitamm on top of
// lower-level Adw/Gtk API rather than wrapping a single Adw{name}-shaped
// type, so there's nothing for this generator to derive a declaration
// from; this file intentionally has no generated content.
"""


def checkout_dir() -> Path:
    """The libadwaitamm checkout this script lives in."""
    return Path(__file__).resolve().parent.parent


@dataclass
class Options:
    """The command line. argparse hands back an untyped Namespace, so it fills
    one of these instead (`parse_args(namespace=...)`), which is what makes the
    option names and types checkable.

    The defaults live *here* rather than in `add_argument(default=...)`:
    argparse only applies its own default when the namespace does not already
    have the attribute, and a dataclass always does."""

    gir_dir: str | None = None
    project_dir: str = field(default_factory=lambda: str(checkout_dir()))
    out_dir: str | None = None
    no_format: bool = False
    clang_format: str | None = None
    classes: str | None = None
    dry_run: bool = False
    no_runtime_order: bool = False
    conversions_file: str = "convert_libadwaitamm_generated.m4"
    adw_include_dir: str | None = None
    hg_dir: str = field(
        default_factory=lambda: str(checkout_dir() / "libadwaita" / "src")
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gir-dir")
    parser.add_argument(
        "--project-dir",
        help="libadwaitamm checkout to write into: sources go to "
        "libadwaita/src/ and the generated conversions to tools/m4/ "
        "(default: the checkout this script lives in)",
    )
    parser.add_argument(
        "--out-dir",
        help="write everything to one flat directory instead of into the "
        "project layout; for inspecting a run without touching the tree",
    )
    parser.add_argument(
        "--no-format",
        action="store_true",
        help="skip running clang-format over the generated sources",
    )
    parser.add_argument(
        "--clang-format",
        help="path to clang-format (autodetected by default)",
    )
    parser.add_argument(
        "--classes", help="comma-separated class/record names to limit to"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--no-runtime-order",
        action="store_true",
        help="do not dlopen libadwaita to read the declaration order of "
        "properties and signals; use the GIR/header heuristics instead",
    )
    parser.add_argument(
        "--conversions-file",
        help="name of the generated m4 file holding all _CONVERSION entries",
    )
    parser.add_argument(
        "--adw-include-dir",
        help="installed libadwaita headers, used to decide which .hg each "
        "enum and free function belongs in (autodetected by default)",
    )
    parser.add_argument(
        "--hg-dir",
        help="existing .hg tree to cross-check for hand-only types "
        "(ones with zero GIR footprint, e.g. CssClassBinding)",
    )
    args = parser.parse_args(namespace=Options())

    gir_dir = Path(args.gir_dir) if args.gir_dir else find_gir_dir()
    index = GirIndex()
    index.load_all(gir_dir)
    headers = AdwHeaderIndex(
        Path(args.adw_include_dir)
        if args.adw_include_dir
        else AdwHeaderIndex.find_include_dir()
    )
    if not headers.by_type:
        print(
            "warning: no libadwaita headers found; enums and free functions "
            "will fall back to one file each",
            file=sys.stderr,
        )
    order = GTypeOrderIndex(available=not args.no_runtime_order)
    if not order.available and not args.no_runtime_order:
        print(
            "warning: libadwaita could not be loaded; property and signal "
            "order will fall back to the C header position of each "
            "property's getter, and to GIR's (alphabetical) order for signals",
            file=sys.stderr,
        )
    hg_dir_path = Path(args.hg_dir) if args.hg_dir else None
    if hg_dir_path is not None and not hg_dir_path.is_dir():
        hg_dir_path = None

    adw_ns_el = (
        ET.parse(gir_dir / GIR_FILES["Adw"]).getroot().find(f"{{{CORE}}}namespace")
    )
    if adw_ns_el is None:
        sys.exit(f"error: {gir_dir / GIR_FILES['Adw']} has no <namespace> element")
    all_adw_classes = list(adw_ns_el.findall(q("class")))
    adw_classes = all_adw_classes
    adw_interfaces = list(adw_ns_el.findall(q("interface")))
    records = classify_records(index)
    all_adw_records = [r.element for r in records.values()]
    property_used_records = record_property_users(index, records)
    consumed_records = records_consumed_by_value(index, records)

    if args.classes:
        wanted = set(args.classes.split(","))
        adw_classes = [c for c in adw_classes if c.attrib["name"] in wanted]
        adw_interfaces = [c for c in adw_interfaces if c.attrib["name"] in wanted]
        # Also keep records the selected classes use (e.g. BreakpointCondition,
        # which Breakpoint needs).
        used_record_names: set[str] = set()
        for cls_el in adw_classes + adw_interfaces:
            used_record_names.update(collect_used_record_names(cls_el, index))
        # Keep all records that are either wanted or used by wanted classes
        records = {
            qn: r
            for qn, r in records.items()
            if r.element.attrib["name"] in wanted
            or r.element.attrib["name"] in used_record_names
        }

    enum_owners = compute_enum_owners(index, headers, all_adw_classes, all_adw_records)
    mm_headers = MmHeaderIndex(MmHeaderIndex.find_roots())
    if not mm_headers.by_name:
        print(
            "warning: no *mm headers found; includes for foreign types will "
            "be guessed from type names",
            file=sys.stderr,
        )
    mapper = TypeMapper(index, enum_owners, records, mm_headers)
    blanket_consumed, consumed_needing_body = objects_consumed_by_c(index)
    mapper.consumed_needing_body = consumed_needing_body
    for qualified in sorted(blanket_consumed):
        consumed = index.get(qualified)
        assert consumed is not None
        cpp = qualified.split(".")[-1]
        c_type = consumed.element.attrib[qc("type")]
        mapper.conversions.add(
            f"dnl Every C function taking {c_type}* consumes the reference it is\n"
            f"dnl given, so one is added here for the RefPtr that keeps its own.\n"
            f"_CONVERSION(`const Glib::RefPtr<{cpp}>&', `{c_type}*', "
            f"`static_cast<{c_type}*>(g_object_ref(($3)->gobj()))')"
        )

    project_dir = Path(args.project_dir)
    if args.out_dir:
        source_dir = m4_dir = Path(args.out_dir)
    else:
        source_dir = project_dir / "libadwaita" / "src"
        m4_dir = project_dir / "tools" / "m4"
    if not args.dry_run:
        source_dir.mkdir(parents=True, exist_ok=True)
        m4_dir.mkdir(parents=True, exist_ok=True)
    formatter = None if args.no_format else find_clang_format(args.clang_format)
    style = project_dir / ".clang-format"
    year = date.today().year
    written: list[str] = []

    def emit(base: str, text: str, ccg_text: str = "", with_ccg: bool = True) -> None:
        if formatter is not None:
            text = clang_format(formatter, style, text)
            ccg_text = clang_format(formatter, style, ccg_text)
        if args.dry_run:
            print(f"===== {base}.hg =====")
            print(text)
            if ccg_text:
                print(f"===== {base}.ccg =====")
                print(ccg_text)
        else:
            (source_dir / f"{base}.hg").write_text(text)
            if with_ccg:
                # Per the project convention the .ccg always exists, empty
                # when there's no hand-written code to put in it.
                (source_dir / f"{base}.ccg").write_text(ccg_text)
            written.append(base)

    # Gather all class infos first
    class_infos: list[ClassInfo] = []
    for cls_el, is_iface in [(c, False) for c in adw_classes] + [
        (c, True) for c in adw_interfaces
    ]:
        info = gather_hg_for_class(
            index, mapper, headers, order, cls_el, enum_owners, is_interface=is_iface
        )
        class_infos.append(info)

    # Also gather record infos for grouping
    record_infos: list[RecordInfo] = []
    for qn, rec_info in sorted(records.items()):
        info = gather_hg_for_record(
            index,
            mapper,
            headers,
            qn,
            rec_info,
            enum_owners,
            property_used_records,
            consumed_records,
        )
        if info is not None:
            record_infos.append(info)

    # One .hg per libadwaita header: the binding mirrors the C header layout,
    # so every type declared in adw-view-stack.h goes into viewstack.hg, in
    # declaration order, and an enum or free function joins the file its own
    # header maps to. GIR's <source-position> answers that for types and
    # functions, the installed headers answer it for enums, so no
    # hand-maintained grouping table is needed.
    entries: dict[str, FileEntry] = {}

    def entry_for(header: str | None, fallback: str) -> FileEntry:
        base = header_to_base(header) if header else fallback
        return entries.setdefault(base, FileEntry(base))

    for info in [*class_infos, *record_infos]:
        entry_for(info.header, info.name.lower()).infos.append(info)

    # Standalone enums sit at namespace scope in their header's file.
    for qn, owner_entry in sorted(enum_owners.items()):
        local = owner_entry.local
        if owner_entry.owner:
            continue  # nested: rendered inside its owning class
        if args.classes and local not in set(args.classes.split(",")):
            continue
        t = index.get(qn)
        assert t is not None
        entry = entry_for(owner_entry.header, local.lower())
        # No blank line between _WRAP_ENUMs: like properties, signals and
        # vfuncs, a run of one-line macro calls reads as a table.
        entry.enum_lines.extend(
            wrap_enum(mapper, t.element, local, local, None, indent="")
        )

    # Free functions, likewise — including the ones GIR attaches to an enum
    # (adw_accent_color_to_rgba and friends).
    # Enum-scoped functions first: GIR lists adw_easing_ease both here and at
    # namespace scope, and the enum's own entry has the better name (`ease`
    # rather than `easing_ease`).
    free_functions: list[ET.Element] = []
    for t in index.types.values():
        if t.namespace == "Adw" and t.kind in ("enumeration", "bitfield"):
            free_functions.extend(t.element.findall(q("function")))
    free_functions.extend(adw_ns_el.findall(q("function")))
    # A namespace-level function whose C name starts with a type's own prefix
    # is that type's static method: adw_breakpoint_condition_parse() is
    # BreakpointCondition::parse(), not a free function.
    type_prefixes = {
        f"adw_{to_snake(t.element.attrib['name'])}_": t.element.attrib["name"]
        for t in index.types.values()
        if t.namespace == "Adw" and t.kind in ("class", "record")
    }
    seen_functions: set[str] = set()
    for fn in free_functions:
        c_id = fn.attrib.get(qc("identifier"), "")
        if args.classes:
            continue  # --classes selects types, not free functions
        # GIR lists an enum's functions both at namespace scope and under the
        # enum, so the same C function shows up twice.
        if c_id in seen_functions:
            continue
        seen_functions.add(c_id)
        if any(c_id.startswith(prefix) for prefix in type_prefixes):
            continue  # wrapped as a static method of that type
        mapper.current_type = None
        mapper.class_version = None
        mapper.reset_specific_includes()
        wm = wrap_free_function(mapper, fn, "Adw")
        entry = entry_for(
            headers.by_function.get(c_id) or source_header(fn), to_snake(c_id)
        )
        if entry.func_lines:
            entry.func_lines.append("")
        entry.func_lines.extend(wm.lines)
        if entry.ccg_lines and wm.ccg_lines:
            entry.ccg_lines.append("")
        entry.ccg_lines.extend(wm.ccg_lines)
        entry.extra_includes.append(
            IncludeNeeds(
                specific_includes=mapper.reset_specific_includes(),
                mm_namespaces=wm.mm_namespaces,
                sibling_adw_types=wm.sibling_adw_types,
            )
        )

    # Where every Adw type ends up, so cross-file includes name the right
    # header (ViewStackPage lives in viewstack.h).
    for base, entry in entries.items():
        for info in entry.infos:
            FILE_OF_TYPE[info.name] = base
    for owner_entry in enum_owners.values():
        if not owner_entry.owner:
            FILE_OF_TYPE[owner_entry.local] = (
                header_to_base(owner_entry.header)
                if owner_entry.header
                else owner_entry.local.lower()
            )

    for header_name in SKIP_HEADERS:
        entries.pop(header_to_base(header_name), None)

    # Break include cycles between generated headers. Two .hg files can only
    # reference each other if at least one of the references is through a
    # pointer or RefPtr, which a forward declaration satisfies; the real
    # include moves to that file's .ccg, where the complete type is needed.
    def hard_targets(entry: FileEntry) -> set[str]:
        out: set[str] = set()
        for info in entry.infos:
            soft = info.soft_sibling_adw_types
            for sib in info.sibling_adw_types:
                target = FILE_OF_TYPE.get(sib)
                if target and target != entry.base and sib not in soft:
                    out.add(target)
        return out

    def soft_refs(entry: FileEntry) -> dict[str, str]:
        out: dict[str, str] = {}
        for info in entry.infos:
            hard = info.sibling_adw_types - info.soft_sibling_adw_types
            for sib in info.soft_sibling_adw_types:
                target = FILE_OF_TYPE.get(sib)
                if target and target != entry.base and sib not in hard:
                    out[sib] = target
        return out

    edges = {base: hard_targets(entry) for base, entry in entries.items()}
    for base, entry in entries.items():
        for sib, target in sorted(soft_refs(entry).items()):
            if target not in entries:
                continue
            # Would keeping this include close a loop back to this file?
            seen: set[str] = set()
            stack = [target]
            while stack:
                node = stack.pop()
                if node == base:
                    entry.forward_declarations.add(sib)
                    entry.ccg_includes.add(sibling_include(sib))
                    break
                if node in seen:
                    continue
                seen.add(node)
                stack.extend(edges.get(node, ()))
            else:
                edges.setdefault(base, set()).add(target)

    for base, entry in sorted(entries.items()):
        entry.sort_types()
        emit(
            base,
            render_hg(entry, year, hg_dir_path),
            render_ccg(entry, year, hg_dir_path),
        )

    # Types that exist in libadwaita/src/*.hg but have zero footprint in the
    # GIR (grep for their C identifier prefix finds nothing at all) --
    # there's no data to generate from, but per "don't skip", still emit a
    # placeholder explaining why, instead of silently having no output.
    hg_dir = Path(args.hg_dir)
    if hg_dir.is_dir():
        class_macro_re = re.compile(
            r"_CLASS_(?:GOBJECT|GTKOBJECT|INTERFACE|BOXEDTYPE|OPAQUE_REFCOUNTED)\s*\(\s*(\w+)\s*,\s*(\w+)"
        )
        for hg_file in sorted(hg_dir.glob("*.hg")):
            text = hg_file.read_text()
            m = class_macro_re.search(text)
            if not m:
                continue
            cpp_name = m.group(1)
            if args.classes and cpp_name not in set(args.classes.split(",")):
                continue
            if f"Adw.{cpp_name}" in index.types:
                continue
            c_id_prefix = to_snake(cpp_name)
            if re.search(rf"\badw_{re.escape(c_id_prefix)}\b", str(index.types.keys())):
                continue  # heuristic false positive guard; shouldn't normally trigger
            base = cpp_name.lower()
            text = (
                LICENSE.format(year=year).rstrip("\n")
                + "\n\n"
                + NO_GIR_DATA_NOTE.format(name=cpp_name)
                + "\nnamespace Adw {\n} // namespace Adw\n"
            )
            emit(base + ".no-gir-data", text, with_ccg=False)

    if mapper.conversions:
        text = (
            "dnl Generated by tools/gir_to_hg.py: conversions gmmproc needs\n"
            "dnl for types this binding uses that glibmm/gtkmm do not register.\n"
            "dnl Include this from tools/m4/convert_libadwaitamm.m4.\n\n"
            + "\n".join(sorted(mapper.conversions))
            + "\n"
        )
        if args.dry_run:
            print(f"===== {args.conversions_file} =====")
            print(text)
        else:
            (m4_dir / args.conversions_file).write_text(text)

    if not args.dry_run:
        print(f"Wrote {len(written)} file pairs to {source_dir}/")
        if mapper.conversions:
            print(f"Wrote {args.conversions_file} to {m4_dir}/")


if __name__ == "__main__":
    main()
