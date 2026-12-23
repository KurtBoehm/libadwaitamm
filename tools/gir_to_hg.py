#!/usr/bin/env python3
"""Generate libadwaita/src/*.hg and *.ccg from Adw-1.gir.

One .hg/.ccg pair is written per libadwaita header, holding everything that
header declares, in the same order. See tools/README.md for usage.

Rule ids such as R3.4 refer to doc/gmmproc-rules.md.
"""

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
from collections.abc import Callable, Iterable, Iterator, Sequence, Set as AbstractSet
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from adw_paths import PREFIXES, find_header_dir, pkg_config

REPO_ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------

GIR_FILES = {
    "Adw": "Adw-1.gir",
    "Gtk": "Gtk-4.0.gir",
    "Gdk": "Gdk-4.0.gir",
    "Gio": "Gio-2.0.gir",
    "Pango": "Pango-1.0.gir",
    "GLib": "GLib-2.0.gir",
    "GObject": "GObject-2.0.gir",
}

# Headers with nothing to wrap, and cssclassbinding.hg, which is written by hand.
SKIP_HEADERS = ("adw-main.h", "adw-version.h", "adw-css-class-binding.h")

# GIR namespace -> C++ namespace.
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

# GIR namespace -> include directory of its C++ headers.
INCLUDE_DIRS = {
    "Adw": "libadwaitamm",
    "Gtk": "gtkmm",
    "Gdk": "gdkmm",
    "Gio": "giomm",
    "Pango": "pangomm",
    "GLib": "glibmm",
    "GObject": "glibmm",
}

# The order in which a generated .hg lists its includes.
INCLUDE_ORDER = ["glibmm", "giomm", "gdkmm", "pangomm", "gtkmm", "libadwaitamm"]

# Names that generated code uses -> the header to include for them. The headers
# of wrapped types are looked up instead.
NAME_INCLUDES = {
    "std::size_t": "<cstddef>",
    "std::string": "<string>",
    "std::vector": "<glibmm/vectorutils.h>",
    "Glib::ArrayHandler": "<glibmm/vectorutils.h>",
    "Glib::Class": "<glibmm/class.h>",
    "Glib::ConstructParams": "<glibmm/object.h>",
    "Glib::ObjectBase": "<glibmm/objectbase.h>",
    "Glib::RefPtr": "<glibmm/refptr.h>",
    "Glib::c_str_or_nullptr": "<glibmm/utility.h>",
    "Glib::convert_const_gchar_ptr_to_stdstring": "<glibmm/utility.h>",
    "Glib::convert_const_gchar_ptr_to_ustring": "<glibmm/utility.h>",
    "Glib::convert_return_gchar_ptr_to_stdstring": "<glibmm/utility.h>",
    "Glib::convert_return_gchar_ptr_to_ustring": "<glibmm/utility.h>",
    "Glib::destroy_notify_delete": "<glibmm/utility.h>",
    "Glib::exception_handlers_invoke": "<glibmm/exceptionhandler.h>",
    "Glib::make_refptr_for_instance": "<glibmm/refptr.h>",
    "Glib::unwrap": "<glibmm/wrap.h>",
    "Glib::ustring": "<glibmm/ustring.h>",
    "Glib::wrap": "<glibmm/wrap.h>",
    "sigc::slot": "<sigc++/slot.h>",
    "_WRAP_CREATE": "<glibmm/refptr.h>",  # It returns a Glib::RefPtr.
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
STRINGS = ("utf8", "filename")
STRING_CLASSES = ("Glib::ustring", "std::string")

ENUM_KINDS = ("enumeration", "bitfield")
OBJECT_KINDS = ("class", "interface")

# Types for which glibmm already registers a `T&` -> `CType*` conversion, so an
# out parameter needs neither `{>>}` nor an _INITIALIZATION (R3.2, R9.2).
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

# Types whose C++ wrapper is not `<C++ namespace>::<GIR name>`.
BOXED_TYPE_OVERRIDES = {
    "GLib.Variant": "Glib::VariantBase",
    "GObject.Value": "Glib::ValueBase",
}
CLASS_NAME_OVERRIDES = {
    "Gtk.Expression": "Gtk::Expression<Glib::ustring>",
}
CALLBACK_TYPE_OVERRIDES = {
    "Gio.AsyncReadyCallback": ("Gio::SlotAsyncReady", "<giomm/asyncresult.h>"),
}
# glibmm has no wrapper for these.
RAW_C_TYPES = {
    "GObject.ParamSpec": "GParamSpec*",
}

# GIR does not say what a GListModel contains, so known item types are listed
# here. Any other GListModel stays a Glib::RefPtr<Gio::ListModel>.
LIST_MODEL_ITEM_TYPES = {
    "adw_application_window_get_dialogs": "Dialog",
    "adw_window_get_dialogs": "Dialog",
    "adw_navigation_view_get_navigation_stack": "NavigationPage",
    "adw_sidebar_get_sections": "SidebarSection",
    "adw_sidebar_section_get_items": "SidebarItem",
}

# Conversions that neither glibmm nor gtkmm registers, by the type needing them.
CONVERSIONS_BY_TYPE = {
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
        # adw_combo_row_get_selected_item() and others return a gpointer. This
        # adds no reference, as that is what refreturn is for (R3.4).
        "_CONVERSION(`gpointer', `Glib::RefPtr<Glib::Object>', "
        "`Glib::wrap(G_OBJECT($3))')",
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

# The newest libadwaita version whose API is wrapped without a version check.
# gmmproc puts newer methods in an #ifdef (R3.7).
UNCHECKED_VERSION = (1, 9)

# Method name prefixes that mark a query. The C API has no `const` to go by.
QUERY_PREFIXES = ("get_", "is_", "has_", "to_", "calculate_", "compute_")

VARIADIC = (
    "variadic C function, no portable C++ forwarding form; wrap the "
    "va_list variant by hand if it is worth exposing."
)

AUTHOR_EMAIL = "kurbo96@gmail.com"
COPYRIGHT = f"Copyright (c) {{year}} Kurt Böhm <{AUTHOR_EMAIL}>"
LICENSE = f"""/* {COPYRIGHT}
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
 */"""


def warn(message: str) -> None:
    print(f"warning: {message}", file=sys.stderr)


# ---------------------------------------------------------------------------
# GIR elements
#
# An ElementTree element without children is falsy, so missing elements are
# always detected with `is None`.
# ---------------------------------------------------------------------------


def q(tag: str) -> str:
    return f"{{http://www.gtk.org/introspection/core/1.0}}{tag}"


def qc(attr: str) -> str:
    return f"{{http://www.gtk.org/introspection/c/1.0}}{attr}"


def qg(attr: str) -> str:
    return f"{{http://www.gtk.org/introspection/glib/1.0}}{attr}"


def c_identifier(el: ET.Element) -> str:
    return el.get(qc("identifier"), "")


def type_of(el: ET.Element | None) -> ET.Element | None:
    """The <type> or <array> of a parameter, property or return value."""
    if el is None:
        return None
    plain = el.find(q("type"))
    return plain if plain is not None else el.find(q("array"))


def type_name(el: ET.Element | None) -> str:
    """The name in the <type> of a parameter, property or return value."""
    plain = el.find(q("type")) if el is not None else None
    return plain.get("name", "") if plain is not None else ""


def return_value(el: ET.Element) -> ET.Element | None:
    return el.find(q("return-value"))


def collect_params(el: ET.Element) -> list[ET.Element]:
    """The parameters without the instance parameter."""
    return el.findall(f"{q('parameters')}/{q('parameter')}")


def param_name(p: ET.Element) -> str:
    return to_snake(p.get("name", ""))


def is_out_param(p: ET.Element) -> bool:
    return p.get("direction") in ("out", "inout")


def is_nullable(p: ET.Element) -> bool:
    return p.get("nullable") == "1"


def is_variadic(el: ET.Element) -> bool:
    return any(p.find(q("varargs")) is not None for p in collect_params(el))


def array_length_index(el: ET.Element | None) -> int | None:
    """The index of the parameter with the length of this value's array."""
    array = el.find(q("array")) if el is not None else None
    length = array.get("length") if array is not None else None
    return int(length) if length is not None else None


def redundant_param_indices(el: ET.Element) -> set[int]:
    """Indices of parameters without a C++ counterpart: a callback's user_data
    and GDestroyNotify, and the length of an array."""
    indices: set[int] = set()
    for p in collect_params(el):
        links = (p.get("closure"), p.get("destroy"))
        indices.update(int(link) for link in links if link is not None)
        if (length := array_length_index(p)) is not None:
            indices.add(length)
    return indices


def source_header(el: ET.Element) -> str | None:
    """The name of the C header that declares this element."""
    position = el.find(q("source-position"))
    if position is None:
        return None
    return Path(position.get("filename", "")).name or None


def source_line(el: ET.Element) -> int | None:
    position = el.find(q("source-position"))
    return int(position.get("line", "0")) if position is not None else None


def line_key(line: int | None) -> tuple[bool, int]:
    """Sort key that puts unknown lines last."""
    return line is None, line or 0


def children_in_source_order(el: ET.Element, *tags: str) -> list[ET.Element]:
    """GIR lists members alphabetically; the header line has the real order."""
    children = [child for tag in tags for child in el.findall(q(tag))]
    return sorted(children, key=lambda child: line_key(source_line(child)))


def to_snake(name: str) -> str:
    name = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()


def header_to_base(header: str) -> str:
    """adw-about-dialog.h -> aboutdialog"""
    return header.removesuffix(".h").removeprefix("adw-").replace("-", "").lower()


def ctor_to_factory_name(name: str) -> str:
    """new -> create, new_full -> create_full"""
    return re.sub(r"^new(?=_|$)", "create", name)


# ---------------------------------------------------------------------------
# Input: GIR, C and C++ headers, and the libadwaita library
# ---------------------------------------------------------------------------


@dataclass
class GirType:
    element: ET.Element
    namespace: str
    kind: str  # "class", "interface", "enumeration", "bitfield" or "record"


@dataclass
class PropInfo:
    name: str
    type_q: str | None
    writable: bool


class GirIndex:
    """All types of the loaded GIR files, by qualified name (`Gtk.Widget`)."""

    def __init__(self, gir_dir: Path) -> None:
        self.types: dict[str, GirType] = {}
        self.callbacks: dict[str, ET.Element] = {}
        self.adw_functions: list[ET.Element] = []
        for ns, filename in GIR_FILES.items():
            path = gir_dir / filename
            if path.is_file():
                self._load(ns, path)
            elif ns == "Adw":
                sys.exit(f"error: {path} not found")
            else:
                warn(f"{path} not found; {ns} types cannot be resolved")

    def _load(self, ns: str, path: Path) -> None:
        namespace = ET.parse(path).getroot().find(q("namespace"))
        if namespace is None:
            sys.exit(f"error: {path} has no <namespace> element")
        for kind in (*OBJECT_KINDS, *ENUM_KINDS, "record"):
            for el in namespace.findall(q(kind)):
                if name := el.get("name"):
                    self.types[f"{ns}.{name}"] = GirType(el, ns, kind)
        for el in namespace.findall(q("callback")):
            self.callbacks[f"{ns}.{el.attrib['name']}"] = el
        if ns == "Adw":
            self.adw_functions = namespace.findall(q("function"))

    def adw(self, *kinds: str) -> list[ET.Element]:
        """The Adw types of the given kinds."""
        return [
            t.element
            for t in self.types.values()
            if t.namespace == "Adw" and t.kind in kinds
        ]

    def adw_params(self) -> Iterator[tuple[str, bool]]:
        """The qualified type of every parameter of every function of an Adw
        type, and whether the function takes ownership of it."""
        for el in self.adw(*OBJECT_KINDS, *ENUM_KINDS, "record"):
            for tag in ("method", "constructor", "function"):
                for fn in el.findall(q(tag)):
                    for p in collect_params(fn):
                        qualified = self.qualify(type_name(p))
                        yield qualified, p.get("transfer-ownership") == "full"

    def qualify(self, name: str, ns: str = "Adw") -> str:
        """Add the namespace to a type name, unless it is a basic type."""
        return name if "." in name or name in PRIMITIVES else f"{ns}.{name}"

    def _implemented(self, t: GirType) -> list[str]:
        return [
            self.qualify(el.attrib["name"], t.namespace)
            for el in t.element.findall(q("implements"))
        ]

    def ancestry(self, qualified: str) -> list[str]:
        """The class and its ancestors, closest first."""
        chain: list[str] = []
        while qualified not in chain:
            chain.append(qualified)
            t = self.types.get(qualified)
            if t is None or not (parent := t.element.get("parent")):
                break
            qualified = self.qualify(parent, t.namespace)
        return chain

    def descends_from(self, qualified: str, ancestor: str) -> bool:
        return ancestor in self.ancestry(qualified)

    def is_widget(self, qualified: str) -> bool:
        return self.descends_from(qualified, "Gtk.Widget")

    def interfaces(self, classes: Iterable[str]) -> set[str]:
        """The interfaces that any of the classes implements directly."""
        found = [self.types[name] for name in classes if name in self.types]
        return {interface for t in found for interface in self._implemented(t)}

    def all_properties(self, qualified: str) -> dict[str, PropInfo]:
        """Every property of a type, including inherited ones."""
        result: dict[str, PropInfo] = {}
        for name in reversed(self.ancestry(qualified)):
            t = self.types.get(name)
            if t is None:
                continue
            for interface in self._implemented(t):
                result.update(self.all_properties(interface))
            for p in t.element.findall(q("property")):
                raw = type_name(p)
                result[p.attrib["name"]] = PropInfo(
                    name=p.attrib["name"],
                    type_q=self.qualify(raw, t.namespace) if raw else None,
                    writable=p.get("writable") == "1",
                )
        return result


class MmHeaderIndex:
    """Which installed C++ header declares a type.

    This cannot be guessed from the type name: gtkmm collects most enums in
    <gtkmm/enums.h> and nests others in a class."""

    CLASS_RE: re.Pattern[str] = re.compile(r"^\s*class\s+(?:\w+_API\s+)?(\w+)")
    ENUM_RE: re.Pattern[str] = re.compile(r"^(\s*)enum\s+class\s+(\w+)")

    def __init__(self) -> None:
        packages = "gtkmm-4.0 glibmm-2.68 giomm-2.68 pangomm-2.48 cairomm-1.16"
        self.roots: list[Path] = sorted(
            {
                Path(flag[2:])
                for package in packages.split()
                for flag in pkg_config("--cflags-only-I", package).split()
                if flag.startswith("-I")
            }
        )
        # (directory, C++ name) -> header, both relative to the root.
        self.by_name: dict[tuple[str, str], str] = {}
        for root in self.roots:
            for header in root.rglob("*.h"):
                path = header.relative_to(root).as_posix()
                if "/" in path and "/private/" not in path:
                    self._scan(header, path)

    def _scan(self, header: Path, path: str) -> None:
        directory = path.split("/")[0]
        current_class = None
        for line in header.read_text(errors="replace").splitlines():
            if (m := self.CLASS_RE.match(line)) and not line.rstrip().endswith(";"):
                current_class = m.group(1)
                self.by_name.setdefault((directory, current_class), path)
            elif m := self.ENUM_RE.match(line):
                nested = m.group(1) and current_class
                name = f"{current_class}::{m.group(2)}" if nested else m.group(2)
                self.by_name.setdefault((directory, name), path)

    def header_for(self, directory: str, name: str) -> str | None:
        found = self.by_name.get((directory, name))
        # A header named after the type wins: the scan ignores namespaces, and
        # giomm/dbusmenumodel.h declares a MenuModel as well.
        own = f"{directory}/{name.lower()}.h"
        if found and any((root / own).is_file() for root in self.roots):
            return own
        return found

    def resolve_enum(self, directory: str, name: str) -> tuple[str, str | None]:
        """The C++ name of a GIR enum, which may be nested in a class
        (StringFilterMatchMode -> StringFilter::MatchMode), and its header."""
        for split in range(len(name) - 1, 0, -1):
            outer, inner = name[:split], name[split:]
            if inner[0].isupper() and self.header_for(directory, outer):
                if header := self.header_for(directory, f"{outer}::{inner}"):
                    return f"{outer}::{inner}", header
        return name, self.header_for(directory, name)


class AdwHeaderIndex:
    """What the installed C headers know and GIR does not: where enums are
    declared, which types are final, and how declarations are grouped."""

    ENUM_RE: re.Pattern[str] = re.compile(
        r"\btypedef\s+enum\b.*?\}\s*(Adw\w+)\s*;", re.S
    )
    FUNC_RE: re.Pattern[str] = re.compile(r"\b(adw_[a-z0-9_]+)\s*\(")
    FINAL_RE: re.Pattern[str] = re.compile(r"G_DECLARE_FINAL_TYPE\s*\(\s*(\w+)")

    def __init__(self, include_dir: Path | None) -> None:
        self.by_type: dict[str, str] = {}
        self.by_function: dict[str, str] = {}
        self.final_types: set[str] = set()
        self.lines: dict[str, list[str]] = {}
        for header in sorted(include_dir.glob("adw-*.h")) if include_dir else []:
            text = header.read_text(errors="replace")
            self.lines[header.name] = text.splitlines()
            for name in self.ENUM_RE.findall(text):
                self.by_type[name] = header.name
            for name in self.FUNC_RE.findall(text):
                self.by_function.setdefault(name, header.name)
            # GIR has final="1", but omits it for some types (AdwWrapLayout).
            self.final_types.update(self.FINAL_RE.findall(text))

    def blank_line_between(self, header: str | None, first: int, second: int) -> bool:
        """Whether a blank line separates two declarations of a header."""
        lines = self.lines.get(header or "")
        if not lines or second <= first:
            return True
        return any(not line.strip() for line in lines[first : second - 1])


class _GParamSpec(ctypes.Structure):
    _fields_ = (
        ("g_type_instance", ctypes.c_void_p),
        ("name", ctypes.c_char_p),
        ("flags", ctypes.c_uint),
        ("value_type", ctypes.c_size_t),
        ("owner_type", ctypes.c_size_t),
    )


class GTypeOrderIndex:
    """The declaration order of properties and signals, read from the installed
    library because GIR sorts both alphabetically (R6.7).

    This needs neither PyGObject nor a display."""

    G_TYPE_INTERFACE: int = 2 << 2

    def __init__(self, enabled: bool = True) -> None:
        self.adw: ctypes.CDLL | None = None
        self.gobject: ctypes.CDLL
        if not enabled:
            return
        adw = self._find_library("adwaita-1", "libadwaita-1")
        gobject = self._find_library("gobject-2.0", "gobject-2.0")
        if adw and gobject:
            try:
                self.adw, self.gobject = ctypes.CDLL(adw), ctypes.CDLL(gobject)
            except OSError:
                return
            self._declare_prototypes()

    @staticmethod
    def _find_library(name: str, package: str) -> str | None:
        if found := ctypes.util.find_library(name):
            return found
        if libdir := pkg_config("--variable=libdir", package):
            for suffix in (".so.0", ".so", ".dylib", "-0.dll"):
                if (path := Path(libdir, f"lib{name}{suffix}")).is_file():
                    return str(path)
        return None

    def _declare_prototypes(self) -> None:
        gtype, pointer, uint = ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint
        count = ctypes.POINTER(uint)
        pspecs = ctypes.POINTER(ctypes.POINTER(_GParamSpec))
        for name, restype, *argtypes in (
            ("g_type_class_ref", pointer, gtype),
            ("g_type_default_interface_ref", pointer, gtype),
            ("g_type_fundamental", gtype, gtype),
            ("g_object_class_list_properties", pspecs, pointer, count),
            ("g_object_interface_list_properties", pspecs, pointer, count),
            ("g_signal_list_ids", count, gtype, count),
            ("g_signal_name", ctypes.c_char_p, uint),
        ):
            function = getattr(self.gobject, name)
            function.restype, function.argtypes = restype, argtypes

    def load(self, get_type_name: str) -> tuple[list[str], list[str]]:
        """The properties and signals of a type, given the name of its
        *_get_type() function. Both are empty if the type is not available."""
        get_type = getattr(self.adw, get_type_name, None) if self.adw else None
        if get_type is None:
            return [], []
        get_type.restype, get_type.argtypes = ctypes.c_size_t, []
        gtype = get_type()
        # Properties and signals only exist once the class is initialized.
        if self.gobject.g_type_fundamental(gtype) == self.G_TYPE_INTERFACE:
            vtable = self.gobject.g_type_default_interface_ref(gtype)
            list_properties = self.gobject.g_object_interface_list_properties
        else:
            vtable = self.gobject.g_type_class_ref(gtype)
            list_properties = self.gobject.g_object_class_list_properties
        if not vtable:
            return [], []
        count = ctypes.c_uint()
        pspecs = list_properties(vtable, ctypes.byref(count))
        own = [pspecs[i].contents for i in range(count.value)]
        properties = [p.name.decode() for p in own if p.owner_type == gtype]
        ids = self.gobject.g_signal_list_ids(gtype, ctypes.byref(count))
        signals = [
            self.gobject.g_signal_name(signal_id).decode()
            for signal_id in sorted(ids[i] for i in range(count.value))
        ]
        return properties, signals


def position_key(order: list[str]) -> Callable[[str], int]:
    """Sort key that follows `order` and puts unknown names last."""
    positions = {name: i for i, name in enumerate(order)}
    return lambda name: positions.get(name, len(order))


# ---------------------------------------------------------------------------
# Documentation
#
# Only hand-written members get a Doxygen block. One above a _WRAP_* macro would
# replace the documentation that gmmproc merges in from the C sources (R3.9).
# ---------------------------------------------------------------------------

LINK_RE = re.compile(r"\[(\w+)@([^\]]+)\]")
CODE_FENCE_RE = re.compile(r"```(?:\w+)?\n(.*?)```", re.S)
BULLET_RE = re.compile(r"^\s*([*+-]|\d+\.)\s+")
SENTENCE_END_RE = re.compile(r"[.!?][)\"']*$")

# C types whose C++ name does not follow from the prefix.
DOC_TYPES = {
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
DOC_TYPE_RE = re.compile(r"\b(" + "|".join(DOC_TYPES) + r")\b")
DOC_PREFIX_RE = re.compile(r"\b(Adw|Gtk|Gdk|Gsk|Pango|Graphene)([A-Z]\w+)\b")
DOC_LITERALS = {"NULL": "nullptr", "TRUE": "true", "FALSE": "false"}
DOC_LITERAL_RE = re.compile(r"(?<![\w%#])%?\b(NULL|TRUE|FALSE)\b")


def link_to_cpp(link: re.Match[str]) -> str:
    """The C++ name for a gi-docgen link such as [method@Adw.Banner.set_title],
    [property@Banner:title] or [signal@Banner::button-clicked]."""
    kind, target = link.groups()
    head, *member = re.split("::?", target, maxsplit=1)
    parts = head.split(".")
    namespace = "Adw"
    if len(parts) > 1 and parts[0] in NS_TO_MM:
        namespace = NS_TO_MM[parts.pop(0)]
    if kind in ("class", "iface", "struct", "enum", "flags"):
        return f"{namespace}::{'.'.join(parts)}"
    if kind == "const":
        return parts[-1]
    if member:
        prefix = "signal" if "::" in target else "property"
        parts.append(f"{prefix}_{member[0].replace('-', '_')}")
    elif kind == "ctor":
        parts[-1] = ctor_to_factory_name(parts[-1])
    elif kind == "vfunc":
        parts[-1] += "_vfunc"
    return "::".join([namespace, *parts]) + "()"


def clean_doc_text(text: str) -> str:
    """Translate gi-docgen markup and C names to Doxygen and C++."""
    # Doxygen would take `<type>` for an HTML tag.
    text = re.sub(r"`[^`]*`", lambda m: m.group().replace("<", r"\<"), text)
    text = LINK_RE.sub(link_to_cpp, text).replace("`", "")
    text = DOC_LITERAL_RE.sub(lambda m: f"<tt>{DOC_LITERALS[m.group(1)]}</tt>", text)
    text = DOC_TYPE_RE.sub(lambda m: DOC_TYPES[m.group(1)], text)
    text = DOC_PREFIX_RE.sub(r"\1::\2", text)
    text = re.sub(r"(?<![\w@])@([A-Za-z_]\w*)", r"@a \1", text)
    return " ".join(text.split())


@dataclass
class Paragraph:
    text: str
    kind: str = "text"  # "text", "bullet" or "code"


def raw_paragraphs(el: ET.Element | None) -> list[Paragraph]:
    """The documentation of an element, split at blank lines and code blocks."""
    text = el.findtext(q("doc")) if el is not None else None
    result: list[Paragraph] = []
    # Splitting at a pattern with one group alternates between text and code.
    for i, part in enumerate(CODE_FENCE_RE.split(text or "")):
        if i % 2:
            result.append(Paragraph(part.rstrip(), "code"))
        else:
            blocks = re.split(r"\n\s*\n", part.strip())
            result += [Paragraph(block) for block in blocks if block.strip()]
    return result


def doc_paragraphs(el: ET.Element) -> list[Paragraph]:
    """Like raw_paragraphs(), with C++ names and one paragraph per list item."""
    result: list[Paragraph] = []
    for paragraph in raw_paragraphs(el):
        lines = paragraph.text.splitlines()
        if paragraph.kind == "code":
            result.append(paragraph)
        elif not any(BULLET_RE.match(line) for line in lines):
            result.append(Paragraph(clean_doc_text(paragraph.text)))
        else:
            items: list[str] = []
            for line in lines:
                if BULLET_RE.match(line):
                    items.append(BULLET_RE.sub("", line, count=1))
                elif items:
                    items[-1] += " " + line.strip()
                else:
                    result.append(Paragraph(clean_doc_text(line)))
            result += [
                Paragraph(clean_doc_text(item), "bullet")
                for item in items
                if item.strip()
            ]
    return result


def doc_oneline(el: ET.Element | None) -> str | None:
    """The documentation as a single line, without code blocks."""
    prose: list[str] = []
    for paragraph in raw_paragraphs(el):
        if paragraph.kind != "code":
            prose.append(paragraph.text)
        elif prose and prose[-1].rstrip().endswith(":"):
            prose.pop()  # "Example:" introduces nothing without the code.
    return clean_doc_text(" ".join(prose)) or None


def wrap_doc(text: str, bullet: bool = False) -> list[str]:
    return textwrap.wrap(
        text,
        width=77,
        break_long_words=False,
        break_on_hyphens=False,
        initial_indent="- " if bullet else "",
        subsequent_indent="  " if bullet else "",
    )


def render_doxygen(
    indent: str,
    paragraphs: list[Paragraph],
    newin: str | None,
    deprecated: str | None,
    params: Sequence[tuple[str, str | None]],
    return_doc: str | None,
) -> list[str]:
    """A Doxygen block: description, version tags, then @param and @return."""
    groups: list[list[str]] = []
    previous = ""
    for paragraph in paragraphs:
        if paragraph.kind == "code":
            group = ["@code", *paragraph.text.splitlines(), "@endcode"]
        else:
            group = wrap_doc(paragraph.text, paragraph.kind == "bullet")
        # A blank line between two list items would end the list.
        if paragraph.kind == previous == "bullet":
            groups[-1] += group
        else:
            groups.append(group)
        previous = paragraph.kind

    versions: list[str] = []
    if newin:
        versions.append(f"@newin{{{','.join(newin.split('.')[:2])}}}")
    if deprecated:
        versions += wrap_doc(f"@deprecated {deprecated}")
    tags: list[str] = []
    for name, doc in params:
        tags += wrap_doc(f"@param {name} {doc or 'TODO(gir_to_hg): undocumented.'}")
    if return_doc:
        tags += wrap_doc(f"@return {return_doc}")

    content: list[str] = []
    for group in [*groups, versions, tags]:
        if group:
            content += ["", *group] if content else group
    content = content or ["TODO(gir_to_hg): undocumented."]
    return [
        f"{indent}/** {content[0]}",
        *(f"{indent} * {line}".rstrip() for line in content[1:]),
        f"{indent} */",
    ]


def wrap_comment(text: str, indent: str) -> list[str]:
    """Wrap a // comment to 100 columns, without leaving the first word of a
    sentence alone at the end of a line."""
    width = 100 - len(f"{indent}// ")
    words = text.split()
    lines: list[str] = []
    while words:
        end = 1
        while end < len(words) and len(" ".join(words[: end + 1])) <= width:
            end += 1
        if end < len(words):
            while end > 1 and SENTENCE_END_RE.search(words[end - 2]):
                end -= 1
        lines.append(f"{indent}// {' '.join(words[:end])}")
        words = words[end:]
    return lines


# ---------------------------------------------------------------------------
# Type mapping
# ---------------------------------------------------------------------------


@dataclass
class CppType:
    name: str
    by_const_ref: bool = False
    is_refptr: bool = False
    is_slot: bool = False
    borrowed: bool = False
    """The C function keeps the reference it returns: needs `refreturn`."""


@dataclass
class EnumOwner:
    """Where an Adw enum is declared."""

    local: str
    """The C++ name, relative to the owner."""
    owner: str | None
    """The class it is nested in, or None for an enum at namespace scope."""
    header: str | None


@dataclass
class Record:
    """An Adw struct with a lifetime of its own."""

    element: ET.Element
    refcounted: bool
    """Wrapped as a Glib::RefPtr<> rather than by value."""
    copy: str | None
    """The C function that copies it, or takes a reference."""
    free: str | None
    """The C function that frees it, or drops a reference."""


@dataclass
class Scope:
    """The class whose members are being generated. Empty at namespace scope."""

    name: str = ""
    c_type: str = ""
    version: str | None = None
    deprecated_version: str | None = None

    @property
    def indent(self) -> str:
        return "  " if self.name else ""


@dataclass
class Needs:
    """What generated code refers to and its file therefore has to include."""

    complete: set[str] = field(default_factory=set)
    """Adw types that have to be complete."""
    by_pointer: set[str] = field(default_factory=set)
    """Adw types that may be forward-declared."""
    includes: set[str] = field(default_factory=set)
    ccg_includes: set[str] = field(default_factory=set)


class TypeMapper:
    """Maps GIR types to C++ types.

    As a side effect, this collects what the mapped types need: includes in
    `needs`, which is reset for every scope, and _CONVERSIONs in `conversions`."""

    def __init__(
        self,
        index: GirIndex,
        mm_headers: MmHeaderIndex,
        enum_owners: dict[str, EnumOwner],
        records: dict[str, Record],
    ) -> None:
        self.index: GirIndex = index
        self.mm_headers: MmHeaderIndex = mm_headers
        self.enum_owners: dict[str, EnumOwner] = enum_owners
        self.records: dict[str, Record] = records
        self.conversions: set[str] = set()
        self.scope: Scope = Scope()
        self.needs: Needs = Needs()
        self._stores_objects: bool = False

    def enter(self, scope: Scope) -> Needs:
        """Start generating the members of a scope."""
        self.scope, self.needs = scope, Needs()
        return self.needs

    @contextmanager
    def storing_objects(self) -> Iterator[None]:
        """Map a plain GObject parameter to a RefPtr instead of a reference,
        for constructors and callbacks, which hold on to the object."""
        previous, self._stores_objects = self._stores_objects, True
        try:
            yield
        finally:
            self._stores_objects = previous

    def include_type(self, ns: str, name: str) -> None:
        directory = INCLUDE_DIRS[ns]
        header = self.mm_headers.header_for(directory, name)
        self.needs.includes.add(f"<{header or f'{directory}/{name.lower()}.h'}>")

    def map(
        self,
        type_el: ET.Element | None,
        ns: str = "Adw",
        *,
        nullable: bool = False,
        for_param: bool = False,
        outside_class: bool = False,
    ) -> CppType | None:
        """The C++ type for a <type> or <array>, or None if there is none.

        `outside_class` is for positions where gmmproc repeats the type outside
        the class body, so that a nested enum has to be qualified (R11.1a)."""
        if type_el is None:
            return None
        if type_el.tag == q("array"):
            return self._map_array(type_el, ns, by_const_ref=for_param)
        name = type_el.get("name", "")
        if name in PRIMITIVES:
            return CppType(PRIMITIVES[name], by_const_ref=name in STRINGS)

        qualified = self.index.qualify(name, ns)
        if qualified in self.enum_owners:
            return CppType(self._map_adw_enum(qualified, outside_class))
        if qualified in RAW_C_TYPES:
            return CppType(RAW_C_TYPES[qualified])
        t = self.index.types.get(qualified)
        if t is None:
            return None
        self.conversions.update(CONVERSIONS_BY_TYPE.get(qualified, ()))
        if qualified in BOXED_TYPE_OVERRIDES:
            cpp = BOXED_TYPE_OVERRIDES[qualified]
            self.include_type(t.namespace, cpp.split("::")[-1])
            return CppType(cpp, by_const_ref=True)

        local = t.element.attrib["name"]
        if t.kind in ENUM_KINDS:
            return CppType(self._map_foreign_enum(t.namespace, local))
        if t.namespace == "Adw":
            cpp = local
        else:
            cpp = CLASS_NAME_OVERRIDES.get(
                qualified, f"{NS_TO_MM[t.namespace]}::{local}"
            )
            self.include_type(t.namespace, local)
        if t.kind == "record":
            return self._map_record(qualified, t, cpp)

        if t.namespace == "Adw":
            self.needs.by_pointer.add(local)
        if qualified == "GObject.Object" and for_param and not self._stores_objects:
            return CppType(f"{cpp}&")
        if self.index.is_widget(qualified):
            return CppType(f"{cpp}&" if for_param and not nullable else f"{cpp}*")
        return CppType(f"Glib::RefPtr<{cpp}>", by_const_ref=True, is_refptr=True)

    def _map_array(
        self, array: ET.Element, ns: str, by_const_ref: bool
    ) -> CppType | None:
        element = self.map(array.find(q("type")), ns)
        if element is None:
            return None
        vector = f"std::vector<{element.name}>"
        c_type = array.get(qc("type"))
        # glibmm handles strings itself.
        if c_type and element.name not in STRING_CLASSES:
            handler = f"Glib::ArrayHandler<{element.name}>"
            self.conversions |= {
                f"_CONVERSION(`const {vector}&', `{c_type}', "
                f"`{handler}::vector_to_array($3).data()')",
                f"_CONVERSION(`{c_type}', `{vector}', "
                f"`{handler}::array_to_vector($3, Glib::OWNERSHIP_NONE)')",
            }
        return CppType(vector, by_const_ref=by_const_ref)

    def _map_adw_enum(self, qualified: str, outside_class: bool) -> str:
        entry = self.enum_owners[qualified]
        if entry.owner == self.scope.name:
            return f"{entry.owner}::{entry.local}" if outside_class else entry.local
        self.needs.complete.add(entry.owner or entry.local)
        return f"{entry.owner}::{entry.local}" if entry.owner else entry.local

    def _map_foreign_enum(self, ns: str, name: str) -> str:
        directory = INCLUDE_DIRS[ns]
        local, header = self.mm_headers.resolve_enum(directory, name)
        self.needs.includes.add(f"<{header or f'{directory}/enums.h'}>")
        return f"{NS_TO_MM[ns]}::{local}"

    def _map_record(self, qualified: str, t: GirType, cpp: str) -> CppType | None:
        if t.namespace != "Adw":
            # A record with a GType is a boxed type, which has a C++ class.
            is_boxed = bool(t.element.get(qg("get-type")))
            return CppType(cpp, by_const_ref=True) if is_boxed else None
        record = self.records.get(qualified)
        if record is None:
            return None
        self.needs.complete.add(cpp)
        if not record.refcounted:
            c_type = t.element.attrib[qc("type")]
            self.conversions |= {
                f"_CONVERSION(`{c_type}*', `{cpp}', `Glib::wrap($3, true)')",
                f"_CONVERSION(`const {cpp}&', `{c_type}*', "
                f"`const_cast<{c_type}*>(($3).gobj())')",
            }
            return CppType(cpp, by_const_ref=True)
        return CppType(f"Glib::RefPtr<{cpp}>", by_const_ref=True, is_refptr=True)

    def map_callback(self, name: str, ns: str = "Adw") -> CppType | None:
        """The slot type for a C callback type. The user_data parameter is
        dropped, since a slot carries its own data."""
        qualified = self.index.qualify(name, ns)
        callback = self.index.callbacks.get(qualified)
        if callback is None:
            return None
        if qualified in CALLBACK_TYPE_OVERRIDES:
            cpp, include = CALLBACK_TYPE_OVERRIDES[qualified]
            self.needs.includes.add(include)
            return CppType(cpp, by_const_ref=True, is_slot=True)
        # GIR names the types relative to the namespace of the callback.
        ns = qualified.split(".")[0]
        result = self.map(type_of(return_value(callback)), ns)
        args: list[str] = []
        with self.storing_objects():
            for p in collect_params(callback):
                if type_name(p) == "gpointer":
                    continue
                arg = self.map_param(p, ns)
                if arg is None:
                    return None
                args.append(arg.name)
        if result is None:
            return None
        slot = f"sigc::slot<{result.name}({', '.join(args)})>"
        return CppType(slot, by_const_ref=True, is_slot=True)

    def is_value(self, gir_name: str) -> bool:
        """Whether a type is an Adw struct that is wrapped by value."""
        record = self.records.get(self.index.qualify(gir_name))
        return record is not None and not record.refcounted

    def map_param(
        self, p: ET.Element, ns: str = "Adw", for_signal: bool = False
    ) -> CppType | None:
        """The C++ type for a parameter. Signals pass widgets as pointers, as
        there is no conversion from a C pointer to a reference (R7.2)."""
        result = self.map_callback(type_name(p), ns) or self.map(
            type_of(p), ns, nullable=is_nullable(p), for_param=not for_signal
        )
        if result and result.by_const_ref:
            return replace(result, name=f"const {result.name}&")
        return result

    def map_return(self, el: ET.Element) -> CppType | None:
        if item := LIST_MODEL_ITEM_TYPES.get(c_identifier(el)):
            view = f"ListModelView<{item}>"
            self.conversions.add(
                f"_CONVERSION(`GListModel*', `{view}', `{view}(Glib::wrap($3))')"
            )
            self.needs.includes.add("<libadwaitamm/listmodelview.h>")
            self.needs.by_pointer.add(item)
            return CppType(view)
        rv = return_value(el)
        result = self.map(type_of(rv), outside_class=True)
        if rv is None or result is None or not result.is_refptr:
            return result
        # libadwaita annotates getters of refcounted records as (transfer full),
        # although they return the instance that the object keeps.
        record = self.records.get(self.index.qualify(type_name(rv)))
        is_getter = record is not None and el.attrib["name"].startswith("get_")
        borrowed = is_getter or rv.get("transfer-ownership", "none") == "none"
        return replace(result, borrowed=borrowed)

    def version(self, el: ET.Element) -> str | None:
        """The version that added a member. Not every member has one in GIR, but
        none can be older than its class."""
        return el.get("version") or self.scope.version

    def deprecation(self, el: ET.Element) -> str | None:
        """The message for a `deprecated` option, or None if not deprecated."""
        if el.get("deprecated") != "1":
            return None
        text = el.findtext(q("doc-deprecated"), "")
        # Skip messages that only link to a migration guide.
        if "](" not in text:
            message = " ".join(LINK_RE.sub(link_to_cpp, text).split())
            if message and len(message) <= 120:
                message = message.removesuffix(".") + "."
                # Quotes would end the m4 argument (R10.1).
                return message.replace("`", "").replace("'", "")
        version = el.get("deprecated-version") or self.scope.deprecated_version
        if version:
            name = self.scope.name or el.attrib["name"]
            return f"Adw::{name} is deprecated in libadwaita {version}."
        return "See the libadwaita documentation."

    def options(self, el: ET.Element, version: str | None) -> list[str]:
        """The `newin` and `deprecated` options of a _WRAP_* macro."""
        options = [f'newin "{version}"'] if version else []
        if message := self.deprecation(el):
            options.append(f'deprecated "{message}"')
        return options


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------


@dataclass
class Member:
    lines: list[str]
    """What goes into the .hg."""
    ccg: list[str] = field(default_factory=list)
    """The hand-written implementation, if there is one."""
    helpers: list[str] = field(default_factory=list)
    """File-private functions that the implementation uses."""


@dataclass
class CppParam:
    type: CppType
    name: str
    annotation: str = ""
    """How gmmproc should treat the parameter, e.g. `{NULL}` (R3.2)."""

    @property
    def text(self) -> str:
        return f"{self.type.name} {self.name}{self.annotation}"


@dataclass
class Function:
    """A C function and how it is spelled in C++."""

    mapper: TypeMapper
    el: ET.Element
    static: bool = False
    name: str = ""
    const_by_default: bool = False

    def __post_init__(self) -> None:
        self.name = self.name or self.el.attrib["name"]
        self.c_id: str = c_identifier(self.el)
        self.params: list[ET.Element] = collect_params(self.el)

    @property
    def is_const(self) -> bool:
        if self.static:
            return False
        if self.const_by_default:
            return not self.name.startswith("set_")
        return self.name.startswith(QUERY_PREFIXES)

    def declaration(self, returns: str, params: list[str]) -> str:
        static = "static " if self.static and self.mapper.scope.name else ""
        return static + self.definition(returns, params, qualified=False)

    def definition(
        self, returns: str, params: list[str], qualified: bool = True
    ) -> str:
        scope = self.mapper.scope.name
        name = f"{scope}::{self.name}" if qualified and scope else self.name
        const = " const" if self.is_const else ""
        return f"{returns} {name}({', '.join(params)}){const}"


def render_call(macro: str, args: list[str], indent: str = "  ") -> list[str]:
    """`_MACRO(args...)`, wrapped at 100 columns."""
    lines = [f"{indent}{macro}({args[0] if args else ''}"]
    for arg in args[1:]:
        lines[-1] += ","
        # +2 for the space and for the comma or parenthesis that follows.
        if len(lines[-1]) + len(arg) + 2 <= 100:
            lines[-1] += f" {arg}"
        else:
            lines.append(" " * len(f"{indent}{macro}(") + arg)
    lines[-1] += ")"
    return lines


def render_param(
    mapper: TypeMapper, p: ET.Element, for_signal: bool = False
) -> CppParam | None:
    """A parameter of a gmmproc prototype, or None if it has no C++ type."""
    name = param_name(p)
    if is_out_param(p):
        cpp = mapper.map(type_of(p))
        if cpp is None:
            return None
        converts = p.get("caller-allocates") == "1" or cpp.name in CONVERTIBLE_OUT_TYPES
        annotation = "" if converts else "{>>}"
        return CppParam(replace(cpp, name=f"{cpp.name}&"), name, annotation)
    cpp = mapper.map_param(p, for_signal=for_signal)
    if cpp is None:
        return None
    # The token is `NULL`; gmmproc would take `{nullptr}` for a C parameter name.
    is_string = cpp.name in [f"const {string}&" for string in STRING_CLASSES]
    return CppParam(cpp, name, "{NULL}" if is_string and is_nullable(p) else "")


def ignored(
    mapper: TypeMapper, el: ET.Element, reason: str, macro: str = "_IGNORE"
) -> Member:
    """A member that has to be wrapped by hand, or not at all.

    Such a member is not declared, as that would only fail at link time (R4.4),
    but gmmproc has to be told about it (R0.5)."""
    indent = mapper.scope.indent
    target = c_identifier(el) or f'"{el.attrib["name"]}"'
    return Member(
        [
            *wrap_comment(doc_oneline(el) or "", indent),
            *wrap_comment(f"TODO(gir_to_hg): {reason}", indent),
            f"{indent}{macro}({target})",
        ]
    )


@dataclass
class Replacement:
    """The C++ counterpart of a variadic function."""

    example: str
    params: list[tuple[str, str | None]]
    declaration: str
    includes: tuple[str, ...]
    ccg: str = ""

    def member(self, mapper: TypeMapper, el: ET.Element) -> Member:
        mapper.needs.includes.update(self.includes)
        noun = el.attrib["name"].removeprefix("add_")
        doc = render_doxygen(
            "  ",
            [
                Paragraph(f"Adds multiple {noun} at once."),
                Paragraph(textwrap.dedent(self.example).strip(), "code"),
            ],
            mapper.version(el),
            mapper.deprecation(el),
            self.params,
            None,
        )
        declaration = textwrap.indent(textwrap.dedent(self.declaration).strip(), "  ")
        ccg = textwrap.dedent(self.ccg).strip()
        ccg = ccg.replace("CLASS", mapper.scope.name or "")
        return Member(
            [*doc, *declaration.splitlines(), f"  _IGNORE({c_identifier(el)})"],
            ccg.splitlines(),
        )


ADD_RESPONSES = Replacement(
    'dialog.add_responses({{"cancel", "_Cancel"}, {"save", "_Save"}});',
    [("responses", "the IDs and labels of the responses")],
    """
    void add_responses(
      const std::vector<std::pair<Glib::ustring, Glib::ustring>>& responses);
    """,
    ("<glibmm/ustring.h>", "<utility>", "<vector>"),
    """
    void CLASS::add_responses(
      const std::vector<std::pair<Glib::ustring, Glib::ustring>>& responses) {
      for (const auto& [id, label] : responses) {
        add_response(id, label);
      }
    }
    """,
)

# Variadic functions that are worth having in C++, by C function.
REPLACEMENTS = {
    "adw_alert_dialog_add_responses": ADD_RESPONSES,
    "adw_message_dialog_add_responses": ADD_RESPONSES,
    "adw_breakpoint_add_setters": Replacement(
        """
        breakpoint->add_setters(box, "orientation", Gtk::Orientation::VERTICAL,
                                button, "halign", Gtk::Align::FILL);
        """,
        [
            ("object", "the object whose property to set"),
            ("property", "the name of the property"),
            ("value", "the value to set, whose type has to match the property"),
            ("rest", "the object, property and value of each further setter"),
        ],
        """
        template<typename T, typename... Rest>
        void add_setters(Glib::Object& object, const Glib::ustring& property,
                         const T& value, Rest&&... rest) {
          static_assert(sizeof...(Rest) % 3 == 0,
                        "Each setter needs an object, a property and a value");
          using ValueType =
            std::conditional_t<std::is_convertible_v<const T&, Glib::ustring>,
                               Glib::ustring, T>;
          Glib::Value<ValueType> gvalue;
          gvalue.init(Glib::Value<ValueType>::value_type());
          gvalue.set(value);
          add_setter(object, property, gvalue);
          if constexpr (sizeof...(Rest) > 0) {
            add_setters(std::forward<Rest>(rest)...);
          }
        }
        """,
        ("<glibmm/value.h>", "<type_traits>", "<utility>"),
    ),
}


def stub(fn: Function, reason: str) -> Member:
    """An ignored method, with the signature to use if there is one."""
    mapper = fn.mapper
    returns = mapper.map_return(fn.el)
    redundant = redundant_param_indices(fn.el)
    params: list[str] = []
    for i, p in enumerate(fn.params):
        if i in redundant:
            continue
        cpp = mapper.map_param(p)
        if cpp is None:
            returns = None
            continue
        name = cpp.name
        if is_out_param(p):
            name = f"{name.removeprefix('const ').removesuffix('&')}&"
        params.append(f"{name} {param_name(p)}")
    if returns:
        signature = fn.declaration(returns.name, params)
        reason += f" Wrap by hand in the .hg/.ccg as: {signature}"
    return ignored(mapper, fn.el, reason)


# --- Hand-written members ---


def c_argument(mapper: TypeMapper, p: ET.Element) -> str | None:
    """The C expression that passes a C++ parameter to a C function, or None if
    that takes more than a simple conversion."""
    plain = p.find(q("type"))
    if plain is None:
        return None
    name, gir_name = param_name(p), type_name(p)
    if is_out_param(p):
        if p.get("caller-allocates") == "1":
            return f"{name}.gobj()"
        return f"&{name}" if gir_name in PRIMITIVES else None
    if gir_name in STRINGS:
        if is_nullable(p):
            return f"{name}.empty() ? nullptr : {name}.c_str()"
        return f"{name}.c_str()"
    if gir_name in PRIMITIVES:
        return name
    t = mapper.index.types.get(mapper.index.qualify(gir_name))
    if t is None:
        return None
    if t.kind in ENUM_KINDS:
        return f"static_cast<{plain.get(qc('type'), gir_name)}>({name})"
    if t.kind in OBJECT_KINDS and (cpp := mapper.map_param(p)):
        if cpp.is_refptr:
            return f"Glib::unwrap({name})"
        if cpp.name.endswith("*"):
            return f"{name} ? {name}->gobj() : nullptr"
    return f"{name}.gobj()"


def c_return_statement(mapper: TypeMapper, el: ET.Element, call: str) -> str | None:
    """The statement that calls a C function and returns its result, or None if
    that takes more than a simple conversion."""
    rv = return_value(el)
    gir_name = type_name(rv)
    if rv is None or not gir_name:
        return None
    is_owned = rv.get("transfer-ownership") == "full"
    if gir_name == "none":
        return f"{call};"
    if gir_name in STRINGS:
        source = "return_gchar" if is_owned else "const_gchar"
        string = "ustring" if gir_name == "utf8" else "stdstring"
        return f"return Glib::convert_{source}_ptr_to_{string}({call});"
    if gir_name in PRIMITIVES:
        return f"return {call};"
    t = mapper.index.types.get(mapper.index.qualify(gir_name))
    cpp = mapper.map(type_of(rv), outside_class=True)
    if t is None or cpp is None:
        return None
    if t.kind in ENUM_KINDS:
        return f"return static_cast<{cpp.name}>({call});"
    if t.kind in OBJECT_KINDS or mapper.is_value(gir_name):
        return f"return Glib::wrap({call}{'' if is_owned else ', true'});"
    return None


def catching(*lines: str) -> list[str]:
    """Code in a C callback, which must not let exceptions escape."""
    return [
        "  try {",
        *lines,
        "  } catch (...) {",
        "    Glib::exception_handlers_invoke();",
        "  }",
    ]


class HandWritten:
    """Collects the parameters of a member that is declared in the .hg and
    implemented in the .ccg because gmmproc cannot express it (R4.1)."""

    def __init__(self, fn: Function) -> None:
        self.fn: Function = fn
        self.params: list[str] = []
        self.docs: list[tuple[str, str | None]] = []
        self.setup: list[str] = []
        self.c_args: list[str] = []
        if not fn.static:
            c_type = fn.mapper.scope.c_type
            self.c_args.append(
                f"const_cast<{c_type}*>(gobj())" if fn.is_const else "gobj()"
            )

    @property
    def call(self) -> str:
        return f"{self.fn.c_id}({', '.join(self.c_args)})"

    def add_as(self, p: ET.Element, cpp_type: str, name: str, *c_args: str) -> None:
        self.params.append(f"{cpp_type} {name}")
        self.docs.append((name, doc_oneline(p)))
        self.c_args += c_args

    def add(self, p: ET.Element) -> bool:
        """Add a parameter, or return False if it cannot be converted."""
        if array_length_index(p) is not None:
            return self._add_array(p)
        param = render_param(self.fn.mapper, p)
        arg = c_argument(self.fn.mapper, p)
        if param is None or arg is None:
            return False
        self.add_as(p, param.type.name, param.name, arg)
        return True

    def add_consumed(self, p: ET.Element) -> bool:
        """Add an object or a value that the C function takes ownership of."""
        cpp = self.fn.mapper.map_param(p)
        t = self.fn.mapper.index.types.get(self.fn.mapper.index.qualify(type_name(p)))
        if cpp is None or t is None:
            return False
        name, c_type = param_name(p), t.element.attrib[qc("type")]
        if self.fn.mapper.is_value(type_name(p)):
            note = f"  // {self.fn.c_id}() takes ownership of its arguments."
            if note not in self.setup:
                self.setup.append(note)
            self.add_as(p, cpp.name, name, f"{name}.gobj_copy()")
            return True
        self.setup.append(
            f"  // {self.fn.c_id}() takes ownership of the reference passed to it."
        )
        is_pointer = cpp.is_refptr or cpp.name.endswith("*")
        access = "->" if is_pointer else "."
        arg = f"static_cast<{c_type}*>(g_object_ref({name}{access}gobj()))"
        if is_pointer and is_nullable(p):
            arg = f"{name} ? {arg} : nullptr"
        self.add_as(p, cpp.name, name, arg)
        return True

    def _add_array(self, p: ET.Element) -> bool:
        """Add a std::vector for a C array and its separate length."""
        name, array, length = param_name(p), p.find(q("array")), array_length_index(p)
        item_type = array.find(q("type")) if array is not None else None
        element = self.fn.mapper.map(item_type)
        if array is None or length is None or element is None:
            return False
        c_element = array.get(qc("type"), "").rstrip("*")
        gir_element = type_name(array)
        if gir_element in PRIMITIVES and gir_element not in STRINGS:
            data = f"const_cast<{c_element}*>({name}.data())"
        else:
            item = name.removesuffix("s") if name.endswith("s") else "item"
            if element.name.endswith("*"):
                pointer = f"{item}->gobj()"
            elif element.name in STRING_CLASSES:
                pointer, c_element = f"{item}.c_str()", "const char"
            else:
                return False
            data = f"c_{name}.data()"
            self.setup += [
                f"  std::vector<{c_element}*> c_{name};",
                f"  c_{name}.reserve({name}.size());",
                f"  for (const auto& {item} : {name}) {{",
                f"    c_{name}.push_back({pointer});",
                "  }",
            ]
        length_type = PRIMITIVES.get(type_name(self.fn.params[length]), "int")
        self.add_as(
            p,
            f"const std::vector<{element.name}>&",
            name,
            data,
            f"static_cast<{length_type}>({name}.size())",
        )
        return True

    def member(
        self, returns: str, body: list[str], return_doc: str | None = None
    ) -> Member:
        fn, mapper = self.fn, self.fn.mapper
        indent = mapper.scope.indent
        doc = render_doxygen(
            indent,
            doc_paragraphs(fn.el),
            mapper.version(fn.el),
            mapper.deprecation(fn.el),
            self.docs,
            return_doc or doc_oneline(return_value(fn.el)),
        )
        return Member(
            [
                *doc,
                f"{indent}{fn.declaration(returns, self.params)};",
                f"{indent}_IGNORE({fn.c_id})",
            ],
            [f"{fn.definition(returns, self.params)} {{", *self.setup, *body, "}"],
        )


def sole_caller_allocated_out(el: ET.Element) -> ET.Element | None:
    """The out parameter that is the actual result of a void function (R4.5)."""
    outs = [p for p in collect_params(el) if is_out_param(p)]
    if type_name(return_value(el)) != "none" or len(outs) != 1:
        return None
    return outs[0] if outs[0].get("caller-allocates") == "1" else None


def out_param_return_doc(p: ET.Element) -> str | None:
    """Turn "return location for the color" into "color"."""
    doc = doc_oneline(p) or ""
    for lead in (r"return location for", r"a pointer to .*? to store"):
        doc = re.sub(rf"^{lead} (?:the |a |an )?", "", doc, flags=re.I)
    return doc[:1].lower() + doc[1:] or None


def write_forwarder(
    fn: Function, consumed: AbstractSet[int] = frozenset()
) -> Member | None:
    """A function that converts its arguments and calls the C function.

    `consumed` has the indices of the parameters the C function takes ownership
    of and that need a reference of their own."""
    out = sole_caller_allocated_out(fn.el)
    out_name = param_name(out) if out is not None else ""
    redundant = redundant_param_indices(fn.el)
    written = HandWritten(fn)
    for i, p in enumerate(fn.params):
        if i in redundant:
            continue
        if p is out:
            written.c_args.append(f"{out_name}.gobj()")
        elif not (written.add_consumed(p) if i in consumed else written.add(p)):
            return None

    if out is not None:
        cpp = fn.mapper.map(type_of(out))
        if cpp is None:
            return None
        body = [
            f"  {cpp.name} {out_name};",
            f"  {written.call};",
            f"  return {out_name};",
        ]
        return written.member(cpp.name, body, out_param_return_doc(out))
    returns = fn.mapper.map_return(fn.el)
    statement = c_return_statement(fn.mapper, fn.el, written.call)
    if returns is None or statement is None:
        return None
    return written.member(returns.name, [f"  {statement}"])


def write_array_getter(fn: Function) -> Member | None:
    """A function returning a C array, with its length in an out parameter."""
    rv = return_value(fn.el)
    array, length = type_of(rv), array_length_index(rv)
    element = fn.mapper.map(array.find(q("type")) if array is not None else None)
    if array is None or length is None or element is None or element.name[-1] == "*":
        return None
    written = HandWritten(fn)
    if not all(written.add(p) for i, p in enumerate(fn.params) if i != length):
        return None
    written.c_args.append("&n")
    # Pointer elements have to be freed as well as the array itself.
    is_deep = array.get(qc("type"), "").count("*") > 1
    ownership = "Glib::OWNERSHIP_DEEP" if is_deep else "Glib::OWNERSHIP_SHALLOW"
    body = [
        f"  {PRIMITIVES.get(type_name(fn.params[length]), 'int')} n = 0;",
        f"  auto* p = {written.call};",
        "  if (!p) {",
        "    return {};",
        "  }",
        f"  return Glib::ArrayHandler<{element.name}>::array_to_vector("
        f"p, static_cast<std::size_t>(n), {ownership});",
    ]
    return written.member(f"std::vector<{element.name}>", body)


def write_selection_model_getter(fn: Function) -> Member | None:
    """A getter returning a GtkSelectionModel. The class of that object is
    private to GTK, so a stand-in is used as its wrapper (R4.2a)."""
    if type_name(return_value(fn.el)) != "Gtk.SelectionModel" or fn.params:
        return None
    fn.mapper.include_type("Gtk", "SelectionModel")
    fn.mapper.needs.ccg_includes.add("<libadwaitamm/selectionlistmodelimpl.h>")
    written = HandWritten(fn)
    body = [
        f"  GtkSelectionModel* model = {written.call};",
        "  g_assert(G_IS_LIST_MODEL(model));",
        "",
        "  // Look up the current C++ wrapper instance:",
        "  Glib::ObjectBase* pCppObject =",
        "    Glib::ObjectBase::_get_current_wrapper((GObject*)model);",
        "  if (!pCppObject) {",
        "    pCppObject = new Adw::SelectionListModelImpl((GObject*)model);",
        "  }",
        "  return Glib::make_refptr_for_instance<Gtk::SelectionModel>(",
        "    dynamic_cast<Gtk::SelectionModel*>(pCppObject));",
    ]
    return written.member("Glib::RefPtr<Gtk::SelectionModel>", body)


def collect_slot_params(
    fn: Function, slot_index: int, slot_type: str, slot_name: str, c_args: list[str]
) -> HandWritten | None:
    """The parameters of a void method that takes a slot, or None if there is
    one that cannot be converted."""
    if type_name(return_value(fn.el)) != "none":
        return None
    redundant = redundant_param_indices(fn.el)
    written = HandWritten(fn)
    for i, p in enumerate(fn.params):
        if i == slot_index:
            written.add_as(p, f"const {slot_type}&", slot_name, *c_args)
        elif i not in redundant and not written.add(p):
            return None
    return written


def write_async_method(fn: Function, slot_index: int) -> Member | None:
    """A method taking a GAsyncReadyCallback, which deletes the slot after
    calling it."""
    qualified = fn.mapper.index.qualify(type_name(fn.params[slot_index]))
    if qualified != "Gio.AsyncReadyCallback":
        return None
    callback = f"{to_snake(fn.mapper.scope.name)}_{fn.name}_callback"
    slot_type = "Gio::SlotAsyncReady"
    c_args = [f"&{callback}", "slot_copy"]
    written = collect_slot_params(fn, slot_index, slot_type, "slot", c_args)
    if written is None:
        return None
    body = [f"  auto* slot_copy = new {slot_type}(slot);", f"  {written.call};"]
    member = written.member("void", body)
    member.helpers = [
        "namespace {",
        f"void {callback}(GObject* source_object, GAsyncResult* res, void* data) {{",
        f"  auto* slot = static_cast<{slot_type}*>(data);",
        "  auto result = Glib::wrap(res, true);",
        "",
        *catching("    (*slot)(result);"),
        "",
        "  delete slot;",
        "}",
        "} // anonymous namespace",
    ]
    return member


def write_slot_method(fn: Function, slot_index: int) -> Member | None:
    """A method taking a callback with user_data and a GDestroyNotify, written
    the way Gtk::ListBox::bind_model() is (R4.2a)."""
    index, scope = fn.mapper.index, fn.mapper.scope
    slot_param = fn.params[slot_index]
    slot_name = param_name(slot_param)
    qualified = index.qualify(type_name(slot_param))
    slot = fn.mapper.map_callback(qualified)
    if slot is None:
        return None
    words = slot_name.removesuffix("_func").split("_")
    alias = "Slot" + "".join(word.title() for word in words)
    callback = f"{to_snake(scope.name)}_{slot_name}_callback"
    c_args = [f"&{callback}", "slot_copy", f"&{callback}_destroy"]
    written = collect_slot_params(fn, slot_index, alias, slot_name, c_args)
    trampoline = slot_trampoline(index, qualified, callback, f"{scope.name}::{alias}")
    if written is None or trampoline is None:
        return None
    member = written.member(
        "void", [f"  auto* slot_copy = new {alias}({slot_name});", f"  {written.call};"]
    )
    member.lines = [
        f"  /** The type of slot {fn.name}() takes. */",
        f"  using {alias} = {slot.name};",
        "",
        *member.lines,
    ]
    member.helpers = trampoline
    return member


def slot_trampoline(
    index: GirIndex, qualified: str, callback: str, slot_type: str
) -> list[str] | None:
    """The C functions that call and delete a slot, or None if an argument
    cannot be converted. Every argument has to be a primitive or an object."""
    ns = qualified.split(".")[0]
    c_callback = index.callbacks[qualified]
    c_params: list[str] = []
    args: list[str] = []
    for p in collect_params(c_callback):
        plain, name, gir_name = p.find(q("type")), param_name(p), type_name(p)
        c_type = plain.get(qc("type")) if plain is not None else None
        target = index.types.get(index.qualify(gir_name, ns))
        if gir_name == "gpointer" and name in ("user_data", "data"):
            c_params.append("gpointer user_data")
        elif gir_name == "gpointer" or (target and target.kind in OBJECT_KINDS):
            c_params.append(f"{c_type or 'gpointer'} {name}")
            args.append(f"Glib::wrap(static_cast<GObject*>({name}), true)")
        elif gir_name in PRIMITIVES:
            c_params.append(f"{c_type or gir_name} {name}")
            args.append(name)
        else:
            return None

    result = f"(*slot)({', '.join(args)})"
    rv = return_value(c_callback)
    returns, c_return = type_name(rv), "void"
    if returns == "none":
        body = catching(f"    {result};")
    else:
        returned = index.qualify(returns, ns)
        t = index.types.get(returned)
        if t is None or t.kind not in OBJECT_KINDS:
            return None
        c_type = t.element.attrib[qc("type")]
        plain = type_of(rv)
        c_return = plain.get(qc("type"), "void") if plain is not None else "void"
        if index.is_widget(returned):
            # A new widget is floating, and the caller sinks it. Adding a
            # reference here would leak it.
            lines = [
                f"    auto* result = {result};",
                "    if (result) {",
                f"      return static_cast<{c_type}*>(result->gobj());",
                "    }",
            ]
        else:
            # The RefPtr drops its reference when this function returns.
            lines = [
                f"    auto result = {result};",
                f"    return static_cast<{c_type}*>(g_object_ref(result->gobj()));",
            ]
        body = [*catching(*lines), "  return nullptr;"]
    return [
        "namespace {",
        'extern "C" {',
        f"{c_return} {callback}({', '.join(c_params)}) {{",
        f"  auto* slot = static_cast<{slot_type}*>(user_data);",
        "",
        *body,
        "}",
        "",
        f"void {callback}_destroy(gpointer data) {{",
        f"  delete static_cast<{slot_type}*>(data);",
        "}",
        '} // extern "C"',
        "} // anonymous namespace",
    ]


# --- Methods and functions ---


def add_nullptr_defaults(params: list[str], elements: list[ET.Element]) -> list[str]:
    """Make trailing nullable pointer parameters optional."""
    result = list(params)
    for i in reversed(range(len(result))):
        cpp_type = result[i].rsplit(" ", 1)[0]
        if not is_nullable(elements[i]):
            break
        if cpp_type.endswith("*"):
            result[i] += " = nullptr"
        elif "Glib::RefPtr<" in cpp_type:
            result[i] += " = {}"
        else:
            break
    return result


def version_guard(version: str | None) -> str | None:
    """The macro that only libadwaita versions with this API define."""
    if version is None or tuple(map(int, version.split("."))) <= UNCHECKED_VERSION:
        return None
    return f"ADW_VERSION_{version.replace('.', '_')}"


def wrap_method(fn: Function, consumed_types: AbstractSet[str] = frozenset()) -> Member:
    """A method or static function of a class: a _WRAP_METHOD if gmmproc can
    express it, else a hand-written one, else an _IGNORE."""
    mapper, el = fn.mapper, fn.el
    if replacement := REPLACEMENTS.get(fn.c_id):
        return replacement.member(mapper, el)
    if is_variadic(el):
        return ignored(mapper, el, VARIADIC)
    returns = mapper.map_return(el)
    if array_length_index(return_value(el)) is not None:
        if member := write_array_getter(fn):
            return member
    if returns is None:
        return stub(fn, "no body can be generated for this member.")
    if member := write_selection_model_getter(fn):
        return member
    consumed = {
        i
        for i, p in enumerate(fn.params)
        if p.get("transfer-ownership") == "full"
        and mapper.index.qualify(type_name(p)) in consumed_types
    }
    # A conversion copies a struct, which would leak one that the caller owns.
    rv = return_value(el)
    owns_value = (
        rv is not None
        and rv.get("transfer-ownership") == "full"
        and mapper.is_value(type_name(rv))
    )
    if consumed or owns_value or sole_caller_allocated_out(el) is not None:
        if member := write_forwarder(fn, consumed):
            return member

    redundant = redundant_param_indices(el)
    params: list[str] = []
    elements: list[ET.Element] = []
    notes: list[str] = []
    for i, p in enumerate(fn.params):
        if i in redundant:
            continue
        if array_length_index(p) is not None:
            return write_forwarder(fn) or stub(
                fn, "takes a counted array, which no _CONVERSION can express (R4.2)."
            )
        param = render_param(mapper, p)
        if param is None:
            kind = "output parameter" if is_out_param(p) else "parameter"
            return stub(fn, f"{kind} '{param_name(p)}' has an unsupported type.")
        if param.type.is_slot:
            return (
                write_async_method(fn, i)
                or write_slot_method(fn, i)
                or stub(
                    fn,
                    "takes a callback with a GDestroyNotify, which gmmproc's "
                    "slot_name/slot_callback options cannot express (R3.8).",
                )
            )
        if param.annotation == "{>>}":
            notes.append(
                f"  // TODO(gir_to_hg): the {{>>}} output parameter '{param.name}' "
                f"needs an _INITIALIZATION(`{param.type.name}', <C type>, ...) entry "
                "if glibmm has none."
            )
        params.append(param.text)
        elements.append(p)

    params = add_nullptr_defaults(params, elements)
    args = [fn.declaration(returns.name, params), fn.c_id]
    if returns.borrowed:
        args.append("refreturn")  # R3.4
    if el.get("throws") == "1":
        args.append("errthrow")  # R3.5
    version = mapper.version(el)
    args += mapper.options(el, version)
    if guard := version_guard(version):
        args.append(f"ifdef {guard}")  # R3.7
    return Member(notes + render_call("_WRAP_METHOD", args))


def wrap_free_function(mapper: TypeMapper, el: ET.Element) -> Member:
    """A function at namespace scope, where _WRAP_METHOD does not work (R4.1a)."""
    if is_variadic(el):
        return ignored(mapper, el, VARIADIC)
    return write_forwarder(Function(mapper, el, static=True)) or ignored(
        mapper, el, "no body can be generated for this function."
    )


# --- Constructors ---


def find_ctor_property(
    p: ET.Element, type_q: str | None, props: dict[str, PropInfo], used: set[str]
) -> str | None:
    """The property that a constructor parameter sets. _WRAP_CTOR requires the
    parameter to have the name of the property (R5.2), but the C name can differ:

      1. same name:              adw_banner_new(title) -> title
      2. same ending:            adw_timed_animation_new(from) -> value-from
      3. only one of that type:  adw_message_dialog_new(parent) -> transient-for
    """
    name = p.get("name", "").replace("_", "-")
    candidates = [
        prop.name
        for prop in props.values()
        if prop.writable and prop.name not in used and prop.type_q == type_q
    ]
    for matches in (
        [c for c in candidates if c == name],
        [c for c in candidates if c.endswith(f"-{name}")],
        candidates,
    ):
        if len(matches) == 1:
            return matches[0]
    return None


def ctor_property_params(
    mapper: TypeMapper, ctor: ET.Element, props: dict[str, PropInfo]
) -> list[str] | None:
    """The parameters for a _WRAP_CTOR, or None if one of them does not set a
    property."""
    elements = collect_params(ctor)
    params: list[str] = []
    used: set[str] = set()
    with mapper.storing_objects():
        for p in elements:
            type_q = mapper.index.qualify(type_name(p)) if type_name(p) else None
            prop = find_ctor_property(p, type_q, props, used)
            param = render_param(mapper, p)
            if is_out_param(p) or prop is None or param is None:
                return None
            used.add(prop)
            params.append(replace(param, name=prop.replace("-", "_")).text)
    return add_nullptr_defaults(params, elements)


def wrap_ctor(
    mapper: TypeMapper, ctor: ET.Element, props: dict[str, PropInfo]
) -> tuple[Member, list[str] | None]:
    """A constructor and its parameters, which are None if it is ignored."""
    if is_variadic(ctor):
        reason = VARIADIC.replace("function", "constructor")
        return ignored(mapper, ctor, reason), None
    params = ctor_property_params(mapper, ctor, props)
    if params is None:
        return write_ctor(mapper, ctor)
    # _WRAP_CTOR accepts no other option than errthrow (R5.2).
    args = [f"{mapper.scope.name}({', '.join(params)})", c_identifier(ctor)]
    if ctor.get("throws") == "1":
        args.append("errthrow")
    return Member(render_call("_WRAP_CTOR", args)), params


def ctor_declaration(
    mapper: TypeMapper,
    ctor: ET.Element,
    params: list[str],
    return_doc: str | None = None,
) -> list[str]:
    names = [param.rpartition(" ")[2] for param in params]
    docs = [doc_oneline(p) for p in ctor_params(ctor)]
    return [
        *render_doxygen(
            "  ",
            doc_paragraphs(ctor),
            mapper.version(ctor),
            mapper.deprecation(ctor),
            list(zip(names, docs)),
            return_doc,
        ),
        f"  explicit {mapper.scope.name}({', '.join(params)});",
        f"  _IGNORE({c_identifier(ctor)})",
    ]


def ctor_params(ctor: ET.Element) -> list[ET.Element]:
    redundant = redundant_param_indices(ctor)
    return [p for i, p in enumerate(collect_params(ctor)) if i not in redundant]


def write_ctor(
    mapper: TypeMapper, ctor: ET.Element
) -> tuple[Member, list[str] | None]:
    """A constructor that adopts the object returned by the C constructor, for
    one that does more than set properties (R5.2)."""
    index, scope = mapper.index, mapper.scope
    qualified = f"Adw.{scope.name}"
    failure = ignored(mapper, ctor, "no body can be generated for this constructor.")
    params: list[str] = []
    c_args: list[str] = []
    setup: list[str] = []
    helpers: list[str] = []
    with mapper.storing_objects():
        for p in ctor_params(ctor):
            name = param_name(p)
            cpp = mapper.map_param(p)
            if cpp is None:
                return failure, None
            params.append(f"{cpp.name} {name}")
            if not cpp.is_slot:
                arg = c_argument(mapper, p)
                if arg is None:
                    return failure, None
                c_args.append(arg)
                continue
            slot_type = cpp.name.removeprefix("const ").removesuffix("&")
            stem = name.removesuffix("_func").removesuffix("_callback")
            callback = f"{to_snake(scope.name)}_{stem}_callback".replace("__", "_")
            trampoline = primitive_trampoline(index, p, callback, slot_type)
            if trampoline is None:
                return failure, None
            helpers += trampoline
            setup.append(f"  auto* slot_copy = new {slot_type}({name});")
            c_args += [
                f"&{callback}",
                "slot_copy",
                f"Glib::destroy_notify_delete<{slot_type}>",
            ]

    call = f"{c_identifier(ctor)}({', '.join(c_args)})"
    if index.is_widget(qualified) and not setup:
        # Gtk::Object sets itself up in the generated cast constructor.
        body = [
            f"    : {scope.name}(reinterpret_cast<{scope.c_type}*>({call})) {{",
        ]
    else:
        body = [
            "    : Glib::ObjectBase(nullptr) {",
            *setup,
            f"  gobject_ = G_OBJECT({call});",
        ]
    if index.descends_from(qualified, "GObject.InitiallyUnowned"):
        body += [
            "  if (gobject_ && g_object_is_floating(gobject_)) {",
            "    g_object_ref_sink(gobject_);",
            "  }",
        ]
    signature = f"{scope.name}::{scope.name}({', '.join(params)})"
    return_doc = doc_oneline(return_value(ctor))
    return (
        Member(
            ctor_declaration(mapper, ctor, params, return_doc),
            [signature, *body, "}"],
            helpers,
        ),
        params,
    )


def primitive_trampoline(
    index: GirIndex, p: ET.Element, callback: str, slot_type: str
) -> list[str] | None:
    """The C function that calls a slot returning nothing and taking only
    primitives, or None for any other slot."""
    c_callback = index.callbacks[index.qualify(type_name(p))]
    if type_name(return_value(c_callback)) != "none":
        return None
    params: list[str] = []
    args: list[str] = []
    for arg in collect_params(c_callback):
        plain, gir_name = arg.find(q("type")), type_name(arg)
        if plain is None or gir_name not in PRIMITIVES:
            return None
        if gir_name == "gpointer":
            params.append("gpointer user_data")
        else:
            params.append(f"{plain.get(qc('type'), gir_name)} {param_name(arg)}")
            args.append(param_name(arg))
    return [
        "namespace {",
        f"void {callback}({', '.join(params)}) {{",
        f"  auto& slot = *static_cast<{slot_type}*>(user_data);",
        *catching(f"    slot({', '.join(args)});"),
        "}",
        "} // anonymous namespace",
    ]


CUSTOM_CLASS_INIT = [
    "",
    "  // Custom class initialization",
    "  const Glib::Class& custom_class_init();",
]


def write_application_ctor(
    mapper: TypeMapper, ctor: ET.Element, parent: str, params: list[str]
) -> tuple[Member, list[str]]:
    """The constructor of Adw::Application, which has to initialize libadwaita
    before its GType is used. This follows Gtk::Application (R4.2a)."""
    name = mapper.scope.name
    params = [re.sub(r"\{[^}]*\}", "", param) for param in params]
    properties: list[str] = []
    for param in params:
        cpp_type, _, param_id = param.rpartition(" ")
        if "Glib::ustring" in cpp_type:
            value = f"Glib::c_str_or_nullptr({param_id})"
        elif cpp_type.endswith("Flags"):
            value = f"static_cast<GApplicationFlags>({param_id})"
        else:
            value = param_id
        properties += [f'"{param_id.replace("_", "-")}"', value]
    mapper.needs.ccg_includes.add("<libadwaitamm/init.h>")
    ccg = [
        f"const Glib::Class& {name}::custom_class_init() {{",
        "  Adw::init();",
        f"  return {to_snake(name)}_class_.init();",
        "}",
        "",
        "// Marked as non-derived so that C++ vfuncs can be skipped.",
        f"{name}::{name}({', '.join(params)})",
        "    : Glib::ObjectBase(nullptr),",
        f"      {parent}(Glib::ConstructParams(custom_class_init(), "
        f"{', '.join(properties)}, nullptr)) {{}}",
        "",
        f"{name}::~{name}() noexcept {{}}",
    ]
    return Member(ctor_declaration(mapper, ctor, params), ccg), params


# --- Virtual functions, properties, signals and enums ---


def code_lines(text: str) -> list[str]:
    return textwrap.dedent(text).strip().splitlines()


SWIPEABLE_HELPERS = code_lines(
    """
    namespace {
    // The implementation that the C++ class replaces, or the default one of the
    // interface.
    const AdwSwipeableInterface* get_base_interface(AdwSwipeable* self) {
      gpointer iface =
        g_type_interface_peek(G_OBJECT_GET_CLASS(self), ADW_TYPE_SWIPEABLE);
      gpointer base = g_type_interface_peek_parent(iface);
      if (!base) {
        base = g_type_default_interface_peek(ADW_TYPE_SWIPEABLE);
      }
      return static_cast<const AdwSwipeableInterface*>(base);
    }
    } // anonymous namespace
    """
)

SNAP_POINTS_VFUNC = code_lines(
    """
    std::vector<double> Swipeable::get_snap_points_vfunc() const {
      auto* self = const_cast<AdwSwipeable*>(gobj());
      const auto* base = get_base_interface(self);
      if (!base->get_snap_points) {
        return {};
      }
      int n = 0;
      auto* p = base->get_snap_points(self, &n);
      if (!p) {
        return {};
      }
      return Glib::ArrayHandler<double>::array_to_vector(
        p, static_cast<std::size_t>(n), Glib::OWNERSHIP_SHALLOW);
    }

    double* Swipeable_Class::get_snap_points_vfunc_callback(AdwSwipeable* self,
                                                            int* n_snap_points) {
      auto* obj_base = Glib::ObjectBase::_get_current_wrapper(G_OBJECT(self));
      if (obj_base && obj_base->is_derived_()) {
        // This can be null during destruction.
        if (const auto* obj = dynamic_cast<const CppObjectType*>(obj_base)) {
          try {
            const std::vector<double> snap_points = obj->get_snap_points_vfunc();
            *n_snap_points = static_cast<int>(snap_points.size());
            // The caller frees the array.
            return static_cast<double*>(
              g_memdup2(snap_points.data(), snap_points.size() * sizeof(double)));
          } catch (...) {
            Glib::exception_handlers_invoke();
          }
        }
      }

      *n_snap_points = 0;
      const auto* base = get_base_interface(self);
      return base->get_snap_points ? base->get_snap_points(self, n_snap_points)
                                   : nullptr;
    }
    """
)

SWIPE_AREA_VFUNC = code_lines(
    """
    Gdk::Rectangle Swipeable::get_swipe_area_vfunc(
      NavigationDirection navigation_direction, bool is_drag) const {
      auto* self = const_cast<AdwSwipeable*>(gobj());
      Gdk::Rectangle rect;
      get_base_interface(self)->get_swipe_area(
        self, static_cast<AdwNavigationDirection>(navigation_direction), is_drag,
        rect.gobj());
      return rect;
    }

    void Swipeable_Class::get_swipe_area_vfunc_callback(
      AdwSwipeable* self, AdwNavigationDirection navigation_direction, gboolean is_drag,
      GdkRectangle* rect) {
      auto* obj_base = Glib::ObjectBase::_get_current_wrapper(G_OBJECT(self));
      if (obj_base && obj_base->is_derived_()) {
        // This can be null during destruction.
        if (const auto* obj = dynamic_cast<const CppObjectType*>(obj_base)) {
          try {
            const Gdk::Rectangle area = obj->get_swipe_area_vfunc(
              static_cast<NavigationDirection>(navigation_direction), is_drag);
            *rect = *area.gobj();
            return;
          } catch (...) {
            Glib::exception_handlers_invoke();
          }
        }
      }

      get_base_interface(self)->get_swipe_area(self, navigation_direction, is_drag,
                                               rect);
    }
    """
)

# Virtual functions that gmmproc cannot convert (R8.3), by C++ class and name.
CUSTOM_VFUNCS: dict[tuple[str | None, str], Member] = {
    ("Swipeable", "get_snap_points"): Member(
        [
            "",
            "  /** Gets the snap points for Adw::Swipeable::get_snap_points().",
            "   *",
            "   * Overrides have to return at least one snap point.",
            "   */",
            "  _WRAP_VFUNC(std::vector<double> get_snap_points() const, "
            "get_snap_points, custom_vfunc,",
            "              custom_vfunc_callback)",
        ],
        SNAP_POINTS_VFUNC,
        SWIPEABLE_HELPERS,
    ),
    ("Swipeable", "get_swipe_area"): Member(
        [
            "",
            "  /** Gets the swipe area for Adw::Swipeable::get_swipe_area().",
            "   *",
            "   * By default, this is the allocation of the widget.",
            "   */",
            "  _WRAP_VFUNC(Gdk::Rectangle get_swipe_area("
            "NavigationDirection navigation_direction,",
            "                                            bool is_drag) const,",
            "              get_swipe_area, custom_vfunc, custom_vfunc_callback)",
        ],
        SWIPE_AREA_VFUNC,
        SWIPEABLE_HELPERS,
    ),
}


def wrap_vfunc(mapper: TypeMapper, el: ET.Element) -> Member:
    name = el.attrib["name"]
    if custom := CUSTOM_VFUNCS.get((mapper.scope.name, name)):
        return custom
    returns = mapper.map_return(el)
    params = [render_param(mapper, p) for p in collect_params(el)]
    if returns is None or None in params:
        reason = f"virtual function '{name}' has an unsupported type."
        return Member(wrap_comment(f"TODO(gir_to_hg): {reason}", "  "))
    signature = ", ".join(param.text for param in params if param)
    const = " const" if name.startswith(QUERY_PREFIXES) else ""
    args = [f"{returns.name} {name}({signature}){const}", name]
    options = mapper.options(el, version=None)
    return Member(render_call("_WRAP_VFUNC", args + options))


def wrap_property(
    mapper: TypeMapper, el: ET.Element, getter: ET.Element | None
) -> list[str]:
    name = el.attrib["name"]
    source = el
    if getter is not None:
        # The getter can be more precise: AdwPreferencesDialog:visible-page is a
        # GtkWidget, but its getter returns an AdwPreferencesPage.
        returned = return_value(getter)
        base, derived = (mapper.index.qualify(type_name(e)) for e in (el, returned))
        if returned is not None and base and mapper.index.descends_from(derived, base):
            source = returned
    cpp = mapper.map(type_of(source), outside_class=True)
    if cpp is None:
        reason = "unsupported type; needs a hand-written Glib::PropertyProxy accessor."
        return ignored(mapper, el, reason, "_IGNORE_PROPERTY").lines
    if cpp.name == "GType":  # R6.6
        if getter is not None:
            accessor = f"{getter.attrib['name']}()"
        elif name == "item-type":
            accessor = "Gio::ListModel::get_item_type()"
        else:
            accessor = "the corresponding getter"
        reason = (
            f"“{name}” is GType-valued: Glib::Value<GType> is Glib::Value<gulong>, "
            "which g_object_get_property() refuses to fill from a G_TYPE_GTYPE "
            f"property. Use {accessor} instead."
        )
        return [*wrap_comment(reason, "  "), f'  _IGNORE_PROPERTY("{name}")']
    args = [f'"{name}"', cpp.name, *mapper.options(el, mapper.version(el))]
    return render_call("_WRAP_PROPERTY", args)


def wrap_signal(
    mapper: TypeMapper, el: ET.Element, conversions: dict[str, None]
) -> list[str]:
    """Adds the file-local conversions the signal needs to `conversions`."""
    name = el.attrib["name"]
    returns = mapper.map_return(el)
    params: list[str] = []
    new_conversions: set[str] = set()
    for p in collect_params(el):
        param = render_param(mapper, p, for_signal=True)
        if param is None:
            returns = None
            break
        params.append(param.text)
        t = mapper.index.types.get(mapper.index.qualify(type_name(p)))
        if param.type.is_refptr and t is not None:
            # A signal lends its objects, so the RefPtr needs a reference of its
            # own. This overrides a conversion of the module, so it has to be in
            # the .hg (R0.3).
            new_conversions.add(
                f"#m4 _CONVERSION(`{t.element.attrib[qc('type')]}*', "
                f"`{param.type.name}', `Glib::wrap($3, true)')"
            )
    if returns is None:
        reason = "unsupported type; needs a hand-written _WRAP_SIGNAL."
        return ignored(mapper, el, reason, "_IGNORE_SIGNAL").lines
    conversions.update(dict.fromkeys(sorted(new_conversions)))
    # GIR does not say whether the class struct has a slot for a default
    # handler, and adding one later would break the ABI (R7.1).
    args = [
        f"{returns.name} {name.replace('-', '_')}({', '.join(params)})",
        f'"{name}"',
        "no_default_handler",
        *mapper.options(el, mapper.version(el)),
    ]
    return render_call("_WRAP_SIGNAL", args)


def wrap_enum(mapper: TypeMapper, el: ET.Element, local: str) -> list[str]:
    args = [local, el.attrib[qc("type")], *mapper.options(el, el.get("version"))]
    return render_call("_WRAP_ENUM", args, mapper.scope.indent)


# ---------------------------------------------------------------------------
# Decisions that depend on more than one type
# ---------------------------------------------------------------------------


def strip_common_words(name: str, owner: str) -> str:
    """The name of an enum nested in `owner`, without the words they share:

        BannerButtonStyle in Banner           -> ButtonStyle
        ToolbarStyle in ToolbarView           -> Style
        ResponseAppearance in AlertDialog     -> ResponseAppearance
    """
    words = re.findall(r"[A-Z][a-z0-9]*", name)
    shared = 0
    for word, other in zip(words, re.findall(r"[A-Z][a-z0-9]*", owner)):
        if word != other:
            break
        shared += 1
    return "".join(words[shared:]) or name


def find_enum_owners(
    index: GirIndex, headers: AdwHeaderIndex, records: dict[str, Record]
) -> dict[str, EnumOwner]:
    """Decide for each Adw enum whether it is nested in a class.

    It is if a class from the same header shares the first words of its name and
    either the enum starts with the full class name, or no other class uses it."""
    types = index.adw("class") + [record.element for record in records.values()]
    users: dict[str, set[str]] = {}
    for el in types:
        for used in el.iter(q("type")):
            users.setdefault(used.get("name", ""), set()).add(el.attrib["name"])

    owners: dict[str, EnumOwner] = {}
    for enum in index.adw(*ENUM_KINDS):
        name = enum.attrib["name"]
        header = headers.by_type.get(enum.attrib[qc("type")])
        best = EnumOwner(name, None, header)
        for el in types:
            owner = el.attrib["name"]
            if header and source_header(el) != header:
                continue
            local = strip_common_words(name, owner)
            is_shared = bool(users.get(name, set()) - {owner})
            if local == name or (is_shared and not name.startswith(owner)):
                continue
            if len(local) < len(best.local):
                best = EnumOwner(local, owner, header)
        owners[f"Adw.{name}"] = best
    return owners


def find_records(index: GirIndex) -> dict[str, Record]:
    """The Adw structs to wrap, by qualified name. This excludes class structs
    and plain structs without functions."""
    records: dict[str, Record] = {}
    for el in index.adw("record"):
        if el.get(qg("is-gtype-struct-for")):
            continue
        methods = {m.attrib["name"]: c_identifier(m) for m in el.findall(q("method"))}
        copy, free = el.get("copy-function"), el.get("free-function")
        refcounted = bool(copy and free and {"ref", "unref"} <= methods.keys())
        if refcounted:
            copy, free = methods["ref"], methods["unref"]
        has_functions = methods or any(
            el.find(q(tag)) is not None for tag in ("constructor", "function")
        )
        if (copy and free) or has_functions:
            records[f"Adw.{el.attrib['name']}"] = Record(el, refcounted, copy, free)
    return records


def pair_accessors(
    methods: list[tuple[str, int | None, list[str]]],
) -> list[tuple[int | None, list[str]]]:
    """Put each setter right after its getter."""
    prefixes = ("get", "is", "has")
    by_name = {name: (line, lines) for name, line, lines in methods}
    result: list[tuple[int | None, list[str]]] = []
    for name, line, lines in methods:
        prefix, _, stem = name.partition("_")
        if prefix == "set" and any(f"{p}_{stem}" in by_name for p in prefixes):
            continue
        if prefix in prefixes and (setter := by_name.pop(f"set_{stem}", None)):
            line = min((n for n in (line, setter[0]) if n is not None), default=None)
            lines = lines + setter[1]
        result.append((line, lines))
    return result


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


@dataclass
class TypeInfo:
    """A wrapped class, ready to be written."""

    name: str
    line: int | None
    deprecated: bool
    needs: Needs
    head: list[str] = field(default_factory=list)
    """The class declaration and the macros at its start."""
    sections: list[tuple[str, str, list[str]]] = field(default_factory=list)
    """Access specifier, title and lines."""
    helpers: list[list[str]] = field(default_factory=list)
    ccg: list[list[str]] = field(default_factory=list)
    private_include: str | None = None

    def add(self, member: Member) -> list[str]:
        """Register the implementation of a member and return its .hg lines."""
        if member.helpers and member.helpers not in self.helpers:
            self.helpers.append(member.helpers)
        if member.ccg:
            self.ccg.append(member.ccg)
        return member.lines

    def render(self) -> list[str]:
        out = [*self.head, ""]
        current = ""
        for access, title, lines in self.sections:
            if not lines:
                continue
            if access != current:
                out.append(f"{access}:")
                current = access
            out += [f"  // {title}"] if title else []
            out += [*lines, ""]
        return [*out[:-1], "};"]


class Generator:
    """Turns GIR types into TypeInfos."""

    def __init__(
        self, index: GirIndex, headers: AdwHeaderIndex, order: GTypeOrderIndex
    ) -> None:
        self.index: GirIndex = index
        self.headers: AdwHeaderIndex = headers
        self.order: GTypeOrderIndex = order
        self.records: dict[str, Record] = find_records(index)
        self.enum_owners: dict[str, EnumOwner] = find_enum_owners(
            index, headers, self.records
        )
        self.mapper: TypeMapper = TypeMapper(
            index, MmHeaderIndex(), self.enum_owners, self.records
        )
        if not self.mapper.mm_headers.by_name:
            warn("no C++ headers found; includes will be guessed from type names")

        # Object types that some C function takes ownership of. If every function
        # taking an Adw class does, a conversion can add the reference that the
        # RefPtr needs. Otherwise, the methods that do are written by hand.
        params = list(index.adw_params())
        consumed = {name for name, is_consumed in params if is_consumed}
        borrowed = {name for name, is_consumed in params if not is_consumed}
        classes = {f"Adw.{el.attrib['name']}" for el in index.adw("class")}
        converted = (consumed - borrowed) & classes
        self.consumed_types: set[str] = {
            name
            for name in consumed - converted
            if name in index.types
            and (index.types[name].kind in OBJECT_KINDS or self.mapper.is_value(name))
        }
        for name in sorted(converted):
            self._add_consuming_conversion(name)

        self.property_types: set[str] = {
            index.qualify(type_name(p), t.namespace)
            for t in index.types.values()
            for p in t.element.findall(q("property"))
        }

    def _add_consuming_conversion(self, qualified: str) -> None:
        cpp = qualified.removeprefix("Adw.")
        c_type = self.index.types[qualified].element.attrib[qc("type")]
        self.mapper.conversions.add(
            f"dnl Every C function taking {c_type}* consumes the reference it is\n"
            f"dnl given, so one is added here for the RefPtr that keeps its own.\n"
            f"_CONVERSION(`const Glib::RefPtr<{cpp}>&', `{c_type}*', "
            f"`static_cast<{c_type}*>(g_object_ref(($3)->gobj()))')"
        )

    def _start(self, el: ET.Element) -> TypeInfo:
        scope = Scope(
            name=el.attrib["name"],
            c_type=el.attrib[qc("type")],
            version=el.get("version"),
            deprecated_version=el.get("deprecated-version"),
        )
        needs = self.mapper.enter(scope)
        is_deprecated = el.get("deprecated") == "1"
        return TypeInfo(scope.name, source_line(el), is_deprecated, needs)

    def _finish(self, info: TypeInfo) -> TypeInfo:
        info.needs.complete.discard(info.name)
        info.needs.by_pointer.discard(info.name)
        return info

    def _nested_enums(self, name: str) -> list[str]:
        return [
            line
            for qualified, entry in self.enum_owners.items()
            if entry.owner == name
            for line in wrap_enum(
                self.mapper, self.index.types[qualified].element, entry.local
            )
        ]

    def _join(
        self, el: ET.Element, blocks: list[tuple[int | None, list[str]]]
    ) -> list[str]:
        """Concatenate members, with blank lines where the C header has them
        and before every Doxygen block."""
        header = source_header(el)
        out: list[str] = []
        previous: int | None = None
        for line, lines in blocks:
            if out and (
                lines[0].lstrip().startswith("/**")
                or previous is None
                or line is None
                or self.headers.blank_line_between(header, previous, line)
            ):
                out.append("")
            out += lines
            previous = line if line is not None else previous
        return out

    # --- Classes and interfaces ---

    def wrap_class(self, el: ET.Element, is_interface: bool) -> TypeInfo:
        info = self._start(el)
        name, qualified = info.name, f"Adw.{info.name}"
        is_widget = self.index.is_widget(qualified)
        is_abstract = el.get("abstract") == "1"
        is_final = el.attrib[qc("type")] in self.headers.final_types
        is_application = self.index.descends_from(qualified, "Gtk.Application")
        parent = "Glib::Interface" if is_interface else self._parent(el)[0]
        enums = self._nested_enums(name)

        # Constructors. Two C constructors can end up with the same C++
        # signature. The second one then becomes a static factory method.
        props = self.index.all_properties(qualified)
        signatures: set[tuple[str, ...]] = set()
        ctors: list[tuple[int | None, list[str]]] = []
        creates: list[tuple[int | None, list[str]]] = []
        factories: list[tuple[int | None, list[str]]] = []
        has_custom_init = has_plain_create = False
        for ctor in children_in_source_order(el, "constructor"):
            if not collect_params(ctor):
                has_plain_create = True
                continue
            line = source_line(ctor)
            member, params = wrap_ctor(self.mapper, ctor, props)
            if params is not None and is_application:
                has_custom_init = True
                member, params = write_application_ctor(
                    self.mapper, ctor, parent, params
                )
            if params is not None:
                signature = tuple(param.rsplit(" ", 1)[0] for param in params)
                if signature in signatures:
                    factory_name = ctor_to_factory_name(ctor.attrib["name"])
                    fn = Function(self.mapper, ctor, static=True, name=factory_name)
                    factories.append((line, info.add(self._wrap_method(fn))))
                    continue
                signatures.add(signature)
                creates.append((line, render_call("_WRAP_CREATE", params)))
            ctors.append((line, info.add(member)))

        methods = [
            (
                m.attrib["name"],
                source_line(m),
                info.add(self._wrap_method(Function(self.mapper, m))),
            )
            for m in children_in_source_order(el, "method")
        ]
        functions: list[tuple[int | None, list[str]]] = []
        for f in children_in_source_order(el, "function"):
            lines = info.add(self._wrap_method(Function(self.mapper, f, static=True)))
            own_type = rf"\bstatic (?:Glib::RefPtr<)?{name}[>*]"
            is_factory = any(re.search(own_type, line) for line in lines)
            (factories if is_factory else functions).append((source_line(f), lines))
        factories.sort(key=lambda block: line_key(block[0]))

        properties, signals = self._properties_and_signals(el)
        # A final type has no class struct to install virtual functions in.
        vfuncs = [] if is_final else children_in_source_order(el, "virtual-method")

        ctor_lines = self._join(el, ctors)
        if ctor_lines and ctor_lines[0].startswith("  /**"):
            ctor_lines.insert(0, "")
        ctor_lines.insert(0, "  _CTOR_DEFAULT")
        create_lines = self._join(el, creates)
        if has_plain_create or not create_lines:
            create_lines.insert(0, "  _WRAP_CREATE()")
        if is_interface:
            creation = []
        elif is_abstract:
            creation = [("protected", "Creation", ["  _CTOR_DEFAULT"])]
        elif is_widget:
            creation = [("public", "Creation", ctor_lines)]
        else:  # R5.1
            creation = [
                ("protected", "Creation", ctor_lines),
                ("public", "Creation", create_lines),
            ]
        info.sections = [
            ("public", "Enumerations", enums),
            *creation,
            ("public", "Factory methods", self._join(el, factories)),
            ("public", "Methods", self._join(el, pair_accessors(methods))),
            ("public", "Functions", self._join(el, functions)),
            ("public", "Properties", properties),
            ("public", "Signals", signals),
            (
                "protected",
                "Virtual functions",
                [line for v in vfuncs for line in info.add(wrap_vfunc(self.mapper, v))],
            ),
        ]
        info.head = self._class_head(info, el, is_interface, is_widget, is_final)
        if has_custom_init:
            info.head += ["  _CUSTOM_DTOR", *CUSTOM_CLASS_INIT]
        return self._finish(info)

    def _wrap_method(self, fn: Function) -> Member:
        return wrap_method(fn, self.consumed_types)

    def _parent(self, el: ET.Element) -> tuple[str, str, str]:
        """The C++ type, C type and qualified name of the parent class."""
        qualified = self.index.qualify(el.get("parent", "GObject.Object"))
        ns, local = qualified.split(".")
        c_type = self.index.types[qualified].element.attrib[qc("type")]
        return local if ns == "Adw" else f"{NS_TO_MM[ns]}::{local}", c_type, qualified

    def _class_head(
        self,
        info: TypeInfo,
        el: ET.Element,
        is_interface: bool,
        is_widget: bool,
        is_final: bool,
    ) -> list[str]:
        name, qualified = info.name, f"Adw.{info.name}"
        args = [name, f"Adw{name}", f"ADW_{to_snake(name).upper()}"]
        if is_interface:
            parent = "Glib::Interface"
            macro = "_CLASS_INTERFACE"
            args.append(f"Adw{el.get(qg('type-struct'), f'{name}Interface')}")
            bases = ["GObject.Interface"]
        else:
            parent, c_parent, parent_q = self._parent(el)
            macro = "_CLASS_GTKOBJECT" if is_widget else "_CLASS_GOBJECT"  # R1.1a
            args += [parent, c_parent]
            bases = [parent_q]
        parent_ns, parent_local = bases[0].split(".")
        directory = INCLUDE_DIRS[parent_ns]
        info.private_include = f"{directory}/private/{parent_local.lower()}_p.h"

        # Skip interfaces that the parent class already implements.
        ancestors = self.index.ancestry(qualified)
        inherited = self.index.interfaces(ancestors[1:])
        own = [
            self.index.qualify(implemented.attrib["name"])
            for implemented in el.findall(q("implements"))
        ]
        bases += [interface for interface in own if interface not in inherited]
        interfaces: list[str] = []
        for base in bases:
            ns, local = base.split(".")
            if ns == "Adw":
                info.needs.complete.add(local)
            else:
                self.mapper.include_type(ns, local)
            interfaces.append(local if ns == "Adw" else f"{NS_TO_MM[ns]}::{local}")
        interfaces[0] = parent

        head = [
            f"class {name} : {', '.join(f'public {base}' for base in interfaces)} {{",
            f"  {macro}({', '.join(args)})",
            *(f"  _IMPLEMENTS_INTERFACE({interface})" for interface in interfaces[1:]),
        ]
        if is_final:  # R1.2
            head += ["  _STRUCT_NOT_HIDDEN", "  _DO_NOT_DERIVE_GTYPE"]
        if is_widget and "Gtk.Root" in inherited | set(own):  # R1.2a
            head.append("  _UNMANAGEABLE")
        if bases[0] == "GObject.InitiallyUnowned":  # R1.3
            head.append("  _DERIVES_INITIALLY_UNOWNED")
        return head

    def _properties_and_signals(self, el: ET.Element) -> tuple[list[str], list[str]]:
        """The lines of both sections, in the order of the C source. Properties
        the library does not know are ordered by their accessors."""
        property_order, signal_order = self.order.load(el.get(qg("get-type"), ""))
        methods = {m.attrib["name"]: m for m in el.findall(q("method"))}

        def accessor_line(p: ET.Element) -> int | None:
            accessors = (methods.get(p.get(a, "")) for a in ("getter", "setter"))
            lines = (source_line(m) for m in accessors if m is not None)
            return next((line for line in lines if line is not None), None)

        position = position_key(property_order)
        properties = sorted(
            el.findall(q("property")),
            key=lambda p: (position(p.attrib["name"]), line_key(accessor_line(p))),
        )
        property_lines = [
            line
            for p in properties
            for line in wrap_property(self.mapper, p, methods.get(p.get("getter", "")))
        ]
        position = position_key(signal_order)
        signals = sorted(
            el.findall(qg("signal")), key=lambda s: position(s.attrib["name"])
        )
        conversions: dict[str, None] = {}
        signal_lines = [
            line for s in signals for line in wrap_signal(self.mapper, s, conversions)
        ]
        return property_lines, [*conversions, *signal_lines]

    # --- Records ---

    def wrap_record(self, qualified: str) -> TypeInfo:
        record = self.records[qualified]
        el = record.element
        info = self._start(el)
        name, c_type = info.name, el.attrib[qc("type")]
        enums = self._nested_enums(name)

        # _WRAP_CTOR only works for GObjects, so constructors become static
        # factory methods. GIR lists some of them at namespace scope.
        prefix = f"adw_{to_snake(name)}_"
        members = {c_identifier(child) for child in el}
        functions = children_in_source_order(el, "constructor", "function") + [
            f
            for f in self.index.adw_functions
            if c_identifier(f).startswith(prefix) and c_identifier(f) not in members
        ]
        functions.sort(key=lambda f: line_key(source_line(f)))
        factories: list[tuple[int | None, list[str]]] = []
        for f in functions:
            factory_name = ctor_to_factory_name(f.attrib["name"])
            fn = Function(self.mapper, f, static=True, name=factory_name)
            factories.append((source_line(f), info.add(self._wrap_method(fn))))

        methods: list[tuple[str, int | None, list[str]]] = []
        for m in children_in_source_order(el, "method"):
            if m.attrib["name"] not in ("ref", "unref", "copy", "free"):
                # Records are values: only a set_*() method changes them.
                fn = Function(self.mapper, m, const_by_default=True)
                lines = info.add(self._wrap_method(fn))
                methods.append((m.attrib["name"], source_line(m), lines))
        method_lines = self._join(el, pair_accessors(methods))

        lifetime = [name, c_type, "NONE", str(record.copy), str(record.free)]
        info.head = [f"class {name} {{"]
        if record.refcounted:
            info.head.append(f"  _CLASS_OPAQUE_REFCOUNTED({', '.join(lifetime)})")
            if el.get(qg("get-type")) and qualified in self.property_types:  # R6.3
                info.head.append("  _IS_REFCOUNTED_BOXEDTYPE()")
        else:
            info.head.append(f"  _CLASS_BOXEDTYPE({', '.join(lifetime)})")
        ignores = [f"  _IGNORE({f})" for f in (record.copy, record.free) if f]
        info.sections = [
            ("public", "Enumerations", enums),
            ("public", "Factory methods", self._join(el, factories)),
            ("public", "Methods", method_lines),
            ("public", "", ignores),
        ]
        return self._finish(info)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------


@dataclass
class SourceFile:
    """One .hg/.ccg pair: everything declared in one libadwaita header."""

    base: str
    types: list[TypeInfo] = field(default_factory=list)
    enums: list[str] = field(default_factory=list)
    functions: list[Member] = field(default_factory=list)
    function_needs: list[Needs] = field(default_factory=list)
    forward_declarations: set[str] = field(default_factory=set)

    @property
    def needs(self) -> list[Needs]:
        return [*(info.needs for info in self.types), *self.function_needs]

    def hg_blocks(self) -> list[list[str]]:
        types = [info.render() for info in self.types]
        functions = join_blocks(member.lines for member in self.functions)
        # Functions come first, unless they need a type from this file.
        names = "|".join(info.name for info in self.types)
        if names and re.search(rf"\b(?:{names})\b", "\n".join(functions)):
            return [*types, functions]
        return [functions, *types]

    def ccg_blocks(self) -> list[list[str]]:
        blocks = [member.ccg for member in self.functions]
        for info in self.types:
            blocks += [*info.helpers, *info.ccg]
        return blocks


class Layout:
    """Which file each type goes into."""

    def __init__(self) -> None:
        self.files: dict[str, SourceFile] = {}
        self.base_of_type: dict[str, str] = {}

    def file(self, header: str | None, fallback: str) -> SourceFile:
        base = header_to_base(header) if header else fallback
        return self.files.setdefault(base, SourceFile(base))

    def include(self, type_name: str) -> str:
        return f"<libadwaitamm/{self.base_of_type.get(type_name, type_name.lower())}.h>"

    def break_cycles(self) -> None:
        """Replace includes that would be circular by forward declarations. The
        .ccg then includes the real header."""

        def bases(names: set[str], own: str) -> dict[str, str]:
            known = {name: self.base_of_type.get(name, own) for name in names}
            return {name: base for name, base in known.items() if base != own}

        edges = {
            base: {
                target
                for needs in file.needs
                for target in bases(needs.complete, base).values()
            }
            for base, file in self.files.items()
        }

        def reaches(start: str, goal: str) -> bool:
            seen: set[str] = set()
            pending = {start}
            while pending:
                seen |= pending
                pending = {t for base in pending for t in edges.get(base, ())} - seen
            return goal in seen

        for base, file in self.files.items():
            by_pointer = {name for needs in file.needs for name in needs.by_pointer}
            complete = {name for needs in file.needs for name in needs.complete}
            for name, target in sorted(bases(by_pointer - complete, base).items()):
                if reaches(target, base):
                    file.forward_declarations.add(name)
                else:
                    edges[base].add(target)


def license_header(hg_dir: Path, base: str) -> str:
    """The license comment of the existing files, with the copyright lines of
    both and one for the current author. New files get the default."""

    def holder(line: str) -> str:
        return line[line.index("Copyright (c)") :] if "Copyright (c)" in line else ""

    comments: list[list[str]] = []
    for path in (hg_dir / f"{base}.hg", hg_dir / f"{base}.ccg"):
        text = path.read_text(errors="replace").strip() if path.is_file() else ""
        if text.startswith("/*") and "*/" in text:
            comments.append(text[: text.index("*/") + 2].splitlines())
    year = date.today().year
    if not comments:
        return LICENSE.format(year=year)
    lines = comments[0]
    holders = list(filter(None, map(holder, lines)))
    for line in map(holder, comments[-1]):
        if line and line not in holders:
            holders.append(line)
    if not any(AUTHOR_EMAIL in line for line in holders):
        holders.append(COPYRIGHT.format(year=year))
    first = next((i for i, line in enumerate(lines) if holder(line)), None)
    if first is None:
        return "\n".join(lines)
    lead = lines[first][: lines[first].index("Copyright")]
    copyrights = [lead + holders[0], *(f" * {line}" for line in holders[1:])]
    rest = [line for line in lines[first:] if not holder(line)]
    return "\n".join([*lines[:first], *copyrights, *rest])


def join_blocks(blocks: Iterable[list[str]]) -> list[str]:
    """Concatenate blocks, separated by blank lines."""
    out: list[str] = []
    for block in filter(None, blocks):
        out += ["", *block] if out else block
    return out


def includes_for(lines: Iterable[str]) -> set[str]:
    """The headers for the NAME_INCLUDES that some lines of code use."""
    code = "\n".join(line for line in lines if not line.startswith("#m4"))
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", code, flags=re.DOTALL)
    names = set(re.findall(r"\b(?:(?:std|sigc|Glib)::\w+|_WRAP_CREATE\b)", code))
    return {NAME_INCLUDES[name] for name in names & NAME_INCLUDES.keys()}


def include_key(include: str) -> tuple[int, str]:
    library = include[1:].split("/")[0]
    known = library in INCLUDE_ORDER
    return INCLUDE_ORDER.index(library) if known else len(INCLUDE_ORDER), include


def render_hg(file: SourceFile, layout: Layout, hg_dir: Path) -> str:
    includes = {include for needs in file.needs for include in needs.includes}
    for name in {n for needs in file.needs for n in needs.complete | needs.by_pointer}:
        is_own = layout.base_of_type.get(name) == file.base
        if not is_own and name not in file.forward_declarations:
            includes.add(layout.include(name))
    blocks = file.hg_blocks()
    includes |= includes_for(join_blocks(blocks))
    private = [info.private_include for info in file.types if info.private_include]
    is_deprecated = file.types and all(info.deprecated for info in file.types)
    enums = ["// Enumerations", *file.enums] if file.enums else []
    declarations = [f"class {name};" for name in sorted(file.forward_declarations)]
    return "\n".join(
        [
            license_header(hg_dir, file.base),
            "",
            "_DEFS(libadwaitamm, libadwaita)",
            "_CONFIGINCLUDE(libadwaitammconfig.h)",
            *(["_IS_DEPRECATED"] if is_deprecated else []),  # R2.2
            *(f"_PINCLUDE({path})" for path in dict.fromkeys(private)),
            "",
            "#include <adwaita.h>",
            *(f"#include {path}" for path in sorted(includes, key=include_key)),
            "",
            "namespace Adw {",
            *join_blocks([declarations, enums, *blocks]),
            "} // namespace Adw",
            "",
        ]
    )


def render_ccg(file: SourceFile, layout: Layout, hg_dir: Path) -> str:
    """The hand-written implementations; empty if there are none."""
    includes = {layout.include(name) for name in file.forward_declarations}
    includes |= {include for needs in file.needs for include in needs.ccg_includes}
    body = join_blocks(file.ccg_blocks())
    # gmmproc puts both files into one .cc file.
    includes |= includes_for(body) - includes_for(join_blocks(file.hg_blocks()))
    if not body and not includes:
        return ""
    include_lines = [f"#include {include}" for include in sorted(includes)]
    namespace = ["namespace Adw {", *body, "} // namespace Adw"] if body else []
    header = license_header(hg_dir, file.base)
    return "\n".join([header, "", *join_blocks([include_lines, namespace]), ""])


def build_layout(generator: Generator, selected: set[str]) -> Layout:
    """Generate everything, or only the selected types if there are any."""
    index, mapper, headers = generator.index, generator.mapper, generator.headers
    layout = Layout()

    def add_type(el: ET.Element, info: TypeInfo) -> None:
        layout.file(source_header(el), info.name.lower()).types.append(info)

    # A record that a selected type uses is generated as well.
    used = {
        used.get("name")
        for el in index.adw(*OBJECT_KINDS)
        if el.attrib["name"] in selected
        for used in el.iter(q("type"))
    }
    for kind in OBJECT_KINDS:
        for el in index.adw(kind):
            if not selected or el.attrib["name"] in selected:
                add_type(el, generator.wrap_class(el, kind == "interface"))
    for qualified, record in sorted(generator.records.items()):
        if not selected or record.element.attrib["name"] in selected | used:
            add_type(record.element, generator.wrap_record(qualified))
    for file in layout.files.values():
        file.types.sort(key=lambda info: (line_key(info.line), info.name))

    mapper.enter(Scope())
    for qualified, entry in sorted(generator.enum_owners.items()):
        if entry.owner is None and (not selected or entry.local in selected):
            lines = wrap_enum(mapper, index.types[qualified].element, entry.local)
            layout.file(entry.header, entry.local.lower()).enums += lines

    # GIR lists the functions of an enum at namespace scope as well. The first
    # one is kept, because it has the shorter name. Functions with the prefix of
    # a class or record are static methods of that type.
    functions = [f for el in index.adw(*ENUM_KINDS) for f in el.findall(q("function"))]
    unique: dict[str, ET.Element] = {}
    for f in functions + index.adw_functions:
        unique.setdefault(c_identifier(f), f)
    prefixes = tuple(
        f"adw_{to_snake(el.attrib['name'])}_" for el in index.adw("class", "record")
    )
    for c_id, f in unique.items() if not selected else ():
        if not c_id.startswith(prefixes):
            file = layout.file(headers.by_function.get(c_id) or source_header(f), c_id)
            file.function_needs.append(mapper.enter(Scope()))
            file.functions.append(wrap_free_function(mapper, f))

    for header in SKIP_HEADERS:
        layout.files.pop(header_to_base(header), None)
    for base, file in layout.files.items():
        layout.base_of_type.update({info.name: base for info in file.types})
    for entry in generator.enum_owners.values():
        if entry.owner is None:
            base = header_to_base(entry.header or entry.local)
            layout.base_of_type[entry.local] = base
    layout.break_cycles()
    return layout


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------


def find_gir_dir() -> Path:
    candidates = [prefix / "share" / "gir-1.0" for prefix in PREFIXES]
    for candidate in candidates:
        if (candidate / GIR_FILES["Adw"]).is_file():
            return candidate
    sys.exit(f"error: no {GIR_FILES['Adw']} in {', '.join(map(str, candidates))}")


def find_clang_format() -> str | None:
    """clang-format can be installed without being on PATH."""
    candidates = [
        shutil.which("clang-format"),
        "/opt/homebrew/opt/llvm/bin/clang-format",
        "/Library/Developer/CommandLineTools/usr/bin/clang-format",
    ]
    return next((path for path in candidates if path and Path(path).is_file()), None)


def clang_format(program: str, text: str) -> str:
    """Format a .hg or .ccg file, or return it unchanged if that fails."""
    style = REPO_ROOT / ".clang-format"
    result = subprocess.run(
        [program, "--assume-filename=generated.cc", f"--style=file:{style}"],
        input=text,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout if result.returncode == 0 and result.stdout else text


class Options(argparse.Namespace):
    gir_dir: Path | None
    adw_include_dir: Path | None
    project_dir: Path
    hg_dir: Path | None
    out_dir: Path | None
    classes: str
    conversions_file: str
    clang_format: str | None
    no_format: bool
    no_runtime_order: bool
    dry_run: bool


def parse_options() -> Options:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    output = parser.add_argument_group("output")
    output.add_argument("--dry-run", action="store_true", help="print, do not write")
    output.add_argument(
        "--out-dir", type=Path, help="write all files to this directory instead"
    )
    output.add_argument(
        "--classes", default="", help="comma-separated types to generate (default: all)"
    )
    output.add_argument("--no-format", action="store_true", help="skip clang-format")
    output.add_argument("--clang-format", help="path of clang-format")
    output.add_argument(
        "--project-dir",
        type=Path,
        default=REPO_ROOT,
        help="checkout to write to (default: this one)",
    )
    output.add_argument(
        "--conversions-file",
        default="convert_libadwaitamm_generated.m4",
        help="name of the generated file with the _CONVERSIONs",
    )
    inputs = parser.add_argument_group("input")
    inputs.add_argument("--gir-dir", type=Path, help="directory with the .gir files")
    inputs.add_argument(
        "--adw-include-dir", type=Path, help="directory with the adw-*.h headers"
    )
    inputs.add_argument(
        "--hg-dir",
        type=Path,
        help="existing .hg files to take license headers from",
    )
    inputs.add_argument(
        "--no-runtime-order",
        action="store_true",
        help="do not load libadwaita to find the order of properties and signals",
    )
    return parser.parse_args(namespace=Options())


def main() -> None:
    args = parse_options()
    index = GirIndex(args.gir_dir or find_gir_dir())
    headers = AdwHeaderIndex(args.adw_include_dir or find_header_dir())
    if not headers.lines:
        warn("no libadwaita headers found; enums will get a file each")
    order = GTypeOrderIndex(enabled=not args.no_runtime_order)
    if order.adw is None and not args.no_runtime_order:
        warn("libadwaita cannot be loaded; signals will be in alphabetical order")
    formatter = None if args.no_format else args.clang_format or find_clang_format()
    if formatter is None and not args.no_format:
        warn("clang-format not found; the output will not be formatted")

    generator = Generator(index, headers, order)
    layout = build_layout(generator, set(filter(None, args.classes.split(","))))

    source_dir = args.out_dir or args.project_dir / "libadwaita" / "src"
    m4_dir = args.out_dir or args.project_dir / "tools" / "m4"
    hg_dir = args.hg_dir or REPO_ROOT / "libadwaita" / "src"
    outputs: dict[Path, str] = {}
    for base, file in sorted(layout.files.items()):
        for suffix, render in ((".hg", render_hg), (".ccg", render_ccg)):
            text = render(file, layout, hg_dir)
            if formatter and text:
                text = clang_format(formatter, text)
            outputs[source_dir / f"{base}{suffix}"] = text
    if generator.mapper.conversions:
        outputs[m4_dir / args.conversions_file] = "\n".join(
            [
                "dnl Generated by tools/gir_to_hg.py: conversions gmmproc needs",
                "dnl for types this binding uses that glibmm/gtkmm do not register.",
                "dnl Include this from tools/m4/convert_libadwaita.m4.",
                "",
                *sorted(generator.mapper.conversions),
                "",
            ]
        )

    for path, text in outputs.items():
        if args.dry_run:
            print(f"===== {path.name} =====\n{text}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    if not args.dry_run:
        print(f"Wrote {len(layout.files)} file pairs to {source_dir}/")


if __name__ == "__main__":
    main()
