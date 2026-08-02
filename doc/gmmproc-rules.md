# gmmproc rules for writing `.hg` / `.ccg` files

Derived from the gmmproc implementation shipped with glibmm 2.88.1
(`<glibmm-prefix>/lib/glibmm-2.68/proc/`: `gmmproc`, `pm/*.pm`, `m4/*.m4`) — i.e. from what the
generator actually does, not from convention. Every rule below is followed by the mechanism that
forces it, so the rules can be re-derived if gmmproc changes.

---

## 0. The machine you are writing for

Understanding the pipeline settles most "where does this go / in what order" questions by itself.

1. `gmmproc [-I m4dir] [--defs defsdir] <source> <srcdir> <destdir>` reads `<srcdir>/<source>.hg`
   and then, if it exists, `<srcdir>/<source>.ccg`, and concatenates them into **one token stream**
   (`WrapParser::read_file`). Between them it injects `_SECTION(SECTION_SRC_CUSTOM)`.
2. `WrapParser::parse_and_build_output` walks that stream. Anything it does not recognise is copied
   through verbatim; recognised `_DEFS`, `_IGNORE*`, `_WRAP_*`, `_CLASS_*`, `namespace`, `#m4`,
   `#m4begin` tokens are consumed and replaced with **m4 macro calls**. It also tracks brace depth,
   so it can emit `_END_CLASS_*` at the closing brace of the class and `_END_NAMESPACE()` at the
   closing brace of a namespace.
3. The result is a `.g1` file, which is run through **m4** with `m4/*.m4` loaded, producing `.g2`.
4. `.g2` is split at `#S 0/1/2` markers into `<destdir>/<source>.h`,
   `<destdir>/private/<source>_p.h` and `<destdir>/<source>.cc` (`Output::write_sections_to_files`).

Two consequences drive everything:

* **m4 diversions decide placement.** Macros do not "declare" and "define" magically; each one
  `_PUSH`es its output into a numbered section (`SECTION_HEADER1`, `SECTION_CLASS2`, `SECTION_CC`,
  `SECTION_PHEADER`, `SECTION_PCC_VFUNCS`, …) and `_END` re-assembles the sections in a fixed order
  (`m4/base.m4`). So a single `_WRAP_METHOD` legitimately emits a declaration in the class body *and*
  a definition in the `.cc`.
* **m4 is strictly serial.** Macro definitions (`_CONVERSION`, `_INITIALIZATION`, `_EQUAL`) only exist
  for text that m4 reads *after* them. Diversion changes *where* text lands, not *when* it is expanded.

### R0.1 — `_DEFS(module, defsbase)` comes first
`WrapParser::on_defs` calls `GtkDefs::read_defs` and `DocsParser::read_defs` **at parse time**. Every
later `_WRAP_*` is a lookup into those tables. Put `_DEFS(...)` at the top of the `.hg`, before any
`_WRAP_*` or `_IGNORE*`. It also reads `<defsbase>_docs.xml` and `<defsbase>_docs_override.xml`.

### R0.2 — `_WRAP_*` macros belong in the `.hg`, never in the `.ccg`
The `.ccg` is appended after `_SECTION(SECTION_SRC_CUSTOM)`, which `_END` imports into the `.cc`
only. A `_WRAP_METHOD` there would push its *declaration* into the class-body section, which has
already been emitted, and produce garbage. The `.ccg` holds only hand-written C++ (plus `#m4`,
`_CC_INCLUDE`, and macros that generate implementation-only code).

### R0.3 — Definition-before-use for conversion macros
`_CONVERSION`, `_EQUAL`, `_INITIALIZATION` and any `#m4begin` helper must appear **textually before**
the `_WRAP_*` that needs them, in the same file. `_CONVERT(...)` is expanded while m4 reads the
`_METHOD(...)` call, i.e. at the point of the `_WRAP_METHOD`, not at the point where the generated
body finally lands. A missing entry is a hard error: `No conversion from X to Y defined (line: N,
parameter name: P)` followed by `m4exit(1)` (`m4/convert_base.m4`).

### R0.4 — Includes go before the first `namespace`
`WrapParser::on_namespace` switches the output to `SECTION_HEADER2` and emits the literal
`namespace X {`. Text after that point lands *inside* the namespace in the generated header. So:
plain `#include` lines belong above the first `namespace` in the `.hg`; anything that must be
included later uses `_CC_INCLUDE` / `_PH_INCLUDE` / `_CONFIGINCLUDE` (§10).

### R0.5 — Everything must be accounted for
At the end of a run gmmproc prints every defs entry (function, signal, property) that no macro
touched. Silencing that list is the *only* purpose of `_IGNORE`, `_IGNORE_SIGNAL`,
`_IGNORE_PROPERTY`, `_IGNORE_CHILD_PROPERTY` — they mark the entry as used and emit nothing.
Conversely, a failed lookup does **not** stop the build: it prints to stderr and injects a literal
`//gtkmmproc error: <name> : <reason>` comment into the generated header
(`Output::output_wrap_failed`). Grep generated headers for `gtkmmproc error` as a build check.

---

## 1. Choosing the class macro

`_CLASS_*` must stand **inside the class body, as its first element**: `WrapParser::on_class` walks
*backwards* through already-emitted output looking for the token `class`, and aborts with
`"_CLASS_… outside of class"` if it does not find one. The matching `_END_CLASS_*` is generated
automatically at the closing brace, so it is never written by hand.

| C type in the library                                                            | Macro                                                            | Generated C++ shape |
|----------------------------------------------------------------------------------|------------------------------------------------------------------|---------------------|
| Instantiable `GObject` subclass                                                   | `_CLASS_GOBJECT(CppName, CName, CCAST, CppParent, CParent[, RealCName, RealCParent][, decoration])` | `Glib::RefPtr`-managed, `gobj()`, `gobj_copy()`, `Glib::wrap()`, `*_Class` in the private header |
| `GtkWidget` subclass (gtkmm layer, see §1a)                                        | `_CLASS_GTKOBJECT(CppName, CName, CCAST, CppParent, CParent[, RealCName, RealCParent][, decoration])` | Raw-pointer lifetime: `Cpp* wrap(CName*)`, `wrap_new()` calls `manage()`, destructor calls `destroy_()` |
| `GInterface`                                                                      | `_CLASS_INTERFACE(CppName, CName, CCAST, CIfaceStruct[, CppParent][, CParent][, decoration])` | Derives `Glib::Interface`, `add_interface()`, `iface_init_function` |
| `G_TYPE_BOXED` with `copy`/`free`                                                 | `_CLASS_BOXEDTYPE(CppName, CName, new_func, copy_func, free_func[, decoration])` | Value type holding `gobject_`, copy/move ctors |
| Plain struct used by value, no copy/free (e.g. an iterator)                        | `_CLASS_BOXEDTYPE_STATIC(CppName, CName[, decoration])`           | Value type embedding the struct |
| Opaque, `ref`/`unref`                                                              | `_CLASS_OPAQUE_REFCOUNTED(CppName, CName, new, ref, unref[, decoration])` | `Glib::RefPtr`, no GType unless `_IS_REFCOUNTED_BOXEDTYPE` |
| Opaque, `copy`/`free`                                                              | `_CLASS_OPAQUE_COPYABLE(CppName, CName, new, copy, free[, decoration])` | Value type with `operator==` support |
| Anything else you wrap entirely by hand but still want `_WRAP_METHOD`/`_CONVERT` for | `_CLASS_GENERIC(CppName, CName)`                                  | Only the typedefs and `SECTION_CC` plumbing |

### R1.1 — `CCAST` is the GType-name source
The third argument of `_CLASS_GOBJECT` / `_CLASS_INTERFACE` is lower-cased by `_LOWER(__CCAST__)` and
suffixed with `_get_type()` (`class_shared.m4`). Pass the C type name whose `*_get_type()` exists
(normally identical to `CName`).

## 1a. The gtkmm macro layer

gmmproc takes `-I` macro directories, and each *mm library ships its own on top of
glibmm's. A binding built against gtkmm passes **gtkmm's** `proc/m4` too (that is where
`convert_gtk.m4` / `convert_gtkmm.m4` live), and that directory defines macros glibmm does
not — most importantly `_CLASS_GTKOBJECT` / `_END_CLASS_GTKOBJECT` and `_UNMANAGEABLE`
(gtkmm's `class_gtkobject.m4`). Rules derived from glibmm alone therefore under-describe a
gtkmm-based binding; where gtkmm defines a macro or a convention, it wins.

### R1.1a — Every `GtkWidget` subclass uses `_CLASS_GTKOBJECT`, not `_CLASS_GOBJECT`
The two differ in the generated ownership model, not in style: `_END_CLASS_GTKOBJECT`
generates `Cpp* wrap(CName* object, bool take_copy = false)` and a `wrap_new()` that returns
`manage(new Cpp(...))`, and the destructor calls `destroy_()`. `_CLASS_GOBJECT` instead
generates `Glib::RefPtr<Cpp> wrap(...)`. gtkmm's own generated headers show the split
cleanly: `button.h`/`window.h` declare `Gtk::Button*` / `Gtk::Window*`, while the non-widget
`listitem.h`/`eventcontroller.h` declare `Glib::RefPtr<…>`. Consequently widgets have public
constructors and no `create()`, while `_CLASS_GOBJECT` types follow R5.1's protected-ctor +
`_WRAP_CREATE` pattern.

### R1.2a — `_UNMANAGEABLE` for top-level windows
It suppresses the `manage()` in the generated `wrap_new()`; gtkmm's comment states the
criterion, "Top-level windows can not be manage()ed". A top-level window is exactly a widget
that implements `Gtk::Root` — `GtkWindow` does, and `GtkPopover`, which is a `GtkNative` but
not a root, does not. The flag is file-local m4 state, so it is **not inherited** — each such
class repeats it. It is tested only by `_END_CLASS_GTKOBJECT`, so putting it on a
`_CLASS_GOBJECT` class is a silent no-op.

### R1.2 — `_DO_NOT_DERIVE_GTYPE` for `G_DECLARE_FINAL_TYPE` / `GDK_DECLARE_INTERNAL_TYPE`
By default `_CLASS_GOBJECT` registers a *derived* GType so C++ vfuncs and default signal handlers can
be installed. A final C type has no public class struct, so deriving is impossible.
`_DO_NOT_DERIVE_GTYPE()` makes `init()` use `<c>_get_type()` directly and drops
`class_init_function` (`class_shared.m4`). Consequences you must accept in the same file:
* `_WRAP_VFUNC` is meaningless — do not use it.
* `_WRAP_SIGNAL` must carry `no_default_handler` (§7), because there is no class struct to hook.
* For `G_DECLARE_FINAL_TYPE` specifically, pair it with `_STRUCT_NOT_HIDDEN`. That macro
  suppresses the `using CName = struct _CName; using CNameClass = struct _CNameClass;`
  prototype, and `G_DECLARE_FINAL_TYPE` *defines* the class struct rather than leaving a
  `struct _CNameClass` to alias, so the prototype would dangle. gtkmm pairs them exactly this
  way: its generated `inscription.h`, `alertdialog.h` and `graphicsoffload.h` (all final)
  carry no struct prototype and no `class_init_function`, while `button.h`/`box.h` carry both.
  `GDK_DECLARE_INTERNAL_TYPE` keeps a real `struct _CNameClass`, so it takes
  `_DO_NOT_DERIVE_GTYPE` alone (cf. gtkmm's `columnviewcell.h`, which keeps its prototype).
* Add `_ABI_AS_WITH_DERIVED_GTYPE()` **only** when converting an existing derived class and ABI must
  be preserved; for a new binding, never.

### R1.3 — `_DERIVES_INITIALLY_UNOWNED` when the C type *introduces* `GInitiallyUnowned`
It inserts the `g_object_ref_sink()` in every generated constructor (`_INITIALLY_UNOWNED_SINK`,
`ctor.m4`). Omitting it leaks or double-frees floating references; adding it wrongly sinks a
reference that was never floating. It belongs only in the class that first derives
`GInitiallyUnowned`, not in every descendant — a subclass constructs through its parent's
`ConstructParams` constructor, which has already sunk the reference. gtkmm follows this: it is
not repeated down the `Gtk::Widget` subclass chain.

### R1.4 — `_IMPLEMENTS_INTERFACE(Cpp::Iface[, ifdef …])` for every GInterface the C class implements
It emits `Iface::add_interface(get_type())` into the class-init path plus the move-ctor/move-assign
chaining (`_IMPLEMENTS_INTERFACE_CC`, `class_shared.m4`). Put it in the class body, once per
interface, and also list the interface in the C++ base-class list of the `class` declaration.
Still required under `_DO_NOT_DERIVE_GTYPE`: only the `add_interface()` half is dropped there
(`_PCC_CLASS_IMPLEMENTATION` imports that section in the derived-GType branch alone), while the
move-constructor and move-assignment chaining is emitted unconditionally by
`_END_CLASS_GOBJECT` / `_END_CLASS_GTKOBJECT` and would be missing without it.

### R1.5 — Customisation flags, used only when the generated default is actually wrong
All of these are `_PUSH()`-only flags that a later `_END_CLASS_*` tests:

| Macro | Meaning | You must then hand-write in the `.ccg` |
|---|---|---|
| `_CUSTOM_CTOR_CAST()` | suppress the generated `(ConstructParams&)` and `(CName*)` ctors | both ctors |
| `_CUSTOM_DTOR()` | suppress `~Cpp() noexcept {}` | the destructor |
| `_CUSTOM_MOVE_OPERATIONS()` | suppress move ctor + move assignment | both |
| `_CUSTOM_DEFAULT_CTOR()` | boxed/opaque only: suppress the default ctor | the default ctor |
| `_CUSTOM_WRAP_FUNCTION()` | declare but do not define `Glib::wrap()` | `Glib::wrap()` |
| `_CUSTOM_WRAP_NEW()` | suppress `*_Class::wrap_new()` | `wrap_new()` |
| `_CUSTOM_STRUCT_PROTOTYPE()` | boxed: suppress the `typedef struct _CName CName;` forward decl | the declaration |
| `_GMMPROC_PROTECTED_GCLASS()` | make the static `*_class_` member `protected` | — |
| `_STRUCT_NOT_HIDDEN` | suppress the `using CName = struct _CName;` / `…Class` prototype — required for `G_DECLARE_FINAL_TYPE` (R1.2), and for any C header that already provides those names | — |
| `_DYNAMIC_GTYPE_REGISTRATION()` | additionally generate `get_type(GTypeModule*)` | — |
| `_IS_REFCOUNTED_BOXEDTYPE([gtype_func])` | opaque-refcounted: also generate `get_type()` + `Glib::Value<>` (needed for `_WRAP_PROPERTY`) | — |
| `_DOCUMENT_DTOR("text")` | Doxygen block on the generated destructor | — |

**Rule: do not use any of them speculatively.** Each one removes generated code; if the hand-written
replacement is missing, the failure is a link error, not a gmmproc error.

---

## 2. File skeleton

```
/* license header */

_DEFS(libadwaitamm,libadwaita)                 // R0.1
_PINCLUDE(gtkmm/private/widget_p.h)            // private-header include, if the parent needs it

#include <adwaita.h>                           // C header first
#include <gtkmm/widget.h>                      // other mm libraries
#include <libadwaitamm/…>                      // this library

namespace Adw
{

_WRAP_ENUM(SomeEnum, AdwSomeEnum)              // enums …
… free functions …

class ADWMM_API Thing : public Gtk::Widget
{
  _CLASS_GOBJECT(Thing, AdwThing, ADW_THING, Gtk::Widget, GtkWidget)
  _IMPLEMENTS_INTERFACE(Gtk::Buildable)

public:
  // Creation
  // Methods
  // Properties
  // Signals
  // Virtual functions
};

} // namespace Adw
```

### R2.1 — Order inside the class follows the section order of the generated header
`_CLASS_GOBJECT` splits the body into `SECTION_CLASS1` (text before the macro) and `SECTION_CLASS2`
(text after), and appends the vfunc/signal-handler blocks last (`_H_VFUNCS_AND_SIGNALS`). Everything
you write after `_CLASS_*` lands in `SECTION_CLASS2`, which `_END_CLASS_GOBJECT` emits under
`private:` — so **you must restate access specifiers yourself** (`public:` immediately after the
class macro and its `_IMPLEMENTS_INTERFACE` lines).

### R2.2 — File-level markers
`_IS_DEPRECATED` (whole file inside `#ifndef <MODULE>_DISABLE_DEPRECATED`),
`_NO_WRAP_INIT_REGISTRATION`, `_GMMPROC_WRAP_CONDITIONALLY(ifdef X)`, `_INCLUDE_IN_WRAP_INIT(file)`
and `_GMMPROC_EXTRA_NAMESPACE(Ns)` are read both by m4 *and* by `generate_wrap_init.pl`, which greps
the original `.hg`. They must therefore be on a line of their own in the `.hg`, near the top, and
never inside a comment.

---

## 3. Methods

```
_WRAP_METHOD(<C++ prototype>, <c_function_name> [, options…])
```

The prototype is parsed by `Function::new`; the C function is looked up in the defs. Neither is
optional. Static methods must be written `static R name(...)`.

### R3.1 — Argument counting is mechanical
`Output::convert_args_cpp_to_c` requires

```
#cpp params  ==  #c params
                 − 1 (the self pointer, unless the C++ method is static)
                 − 1 (a trailing GError**, if and only if `errthrow` is given)
                 − 1 (a trailing gpointer user_data, if and only if `slot_name` is given)
                 + 1 (a C++ param marked {OUT}, which is not passed through at all)
```
A mismatch prints `convert_args_cpp_to_c(): Incorrect number of arguments` and emits nothing.

### R3.2 — Parameters map positionally unless annotated
The *n*-th C++ parameter feeds the *n*-th C parameter. Annotations go in braces after the parameter
name (`Function::parse_param`); several may be combined inside one brace group:

| Annotation | Effect |
|---|---|
| `{c_name}` | map this C++ parameter to the C parameter literally called `c_name`. Use for reordering, or when C++ and C names differ and other annotations shift the positions. Checked: an unknown `c_name` is an error. |
| `{.}` | shorthand for "the C parameter has the same name as this C++ parameter" — an explicit positional pin |
| `{?}` | optional: gmmproc generates **one overload per subset** of the optional parameters; the omitted ones are passed as `nullptr`. Give the parameter a default value as well only if you want it in the widest overload. |
| `{>>}` | this C++ reference parameter is an **output** parameter fed by a C `Type*` out-parameter: a local `g_<cname>` is declared, `&g_<cname>` is passed, and `_INITIALIZE` copies it back (§9) |
| `{OUT}` | this C++ reference parameter receives the **C function's return value** via `_INITIALIZE`; the C++ method's own return type is then usually `void` |
| `{NULL}` | an empty `std::string`/`Glib::ustring` is passed as `nullptr` |
| `{!NULL}` | an empty string is passed as a pointer to `""` |

Default for strings: mandatory parameters use `!NULL` semantics, `{?}` parameters use `NULL`
semantics. Annotate explicitly whenever the C function distinguishes `NULL` from `""`.

### R3.3 — `const` and `constversion`
Writing the C++ method `const` makes the generated body call `const_cast<CName*>(gobj())`. For the
classic `X* get_x(); const X* get_x() const;` pair, wrap the non-const one normally and give the
const one the `constversion` option: its body becomes
`return const_cast<Cpp*>(this)->get_x(...);` — no second call to the C function, no second
conversion entry needed.

### R3.4 — `refreturn` exactly when the C function returns a borrowed reference
`refreturn` appends `if (retvalue) retvalue->reference();`. Rule: use it iff the C annotation is
`(transfer none)` **and** the C++ return type is a `Glib::RefPtr<>`. `(transfer full)` returns must
not have it. For `gchar*` returns the machinery is different and automatic: `GtkDefs::Function::
get_return_type_for_methods` rewrites a `gchar*`/`char*` return to the pseudo-type `return-gchar*`,
which selects the freeing conversion (`Glib::convert_return_gchar_ptr_to_ustring`). Do nothing for
those; just make sure the C++ return type is `Glib::ustring`/`std::string`.

### R3.5 — `errthrow`
Use iff the C function's last parameter is `GError**`. gmmproc then appends a synthetic C++
parameter, declares `GError* gerror = nullptr;`, passes `&gerror`, and throws via
`Glib::Error::throw_exception(gerror)`. `errthrow "Adw::SomeError"` only changes the `@throws`
documentation text; the generated code is identical.

### R3.6 — `deprecated` / `newin` / `ignore_deprecations`
* `deprecated "Use X instead."` wraps **both** declaration and definition in
  `#ifndef <MODULE>_DISABLE_DEPRECATED` and adds `@deprecated …` to the docs. Note that
  `WrapParser::on_wrap_method` *clears* the defs-derived deprecation flag first, so for methods the
  option is the only thing that matters — deprecation in the `.defs` alone generates nothing.
* `newin "1.4"` rewrites/adds `@newin{1,4}` in the merged documentation
  (`DocsParser::replace_or_add_newin`).
* `ignore_deprecations` keeps the method visible but brackets its body in
  `G_GNUC_BEGIN/END_IGNORE_DEPRECATIONS`. Use it when a non-deprecated wrapper must call a
  deprecated C function.

### R3.7 — `ifdef X` for conditionally available API
Wraps declaration and definition in `#ifdef X`. Use for platform- or backend-specific functions only.

### R3.8 — Slot parameters
When the C function takes a callback plus `gpointer user_data` (plus, usually, a `GDestroyNotify`):
`slot_name <cpp_param>` names the `const sigc::slot<...>&` parameter, `slot_callback <fn>` names the
static C callback you write in the `.ccg`'s anonymous namespace, `no_slot_copy` passes the address of
the caller's slot instead of a heap copy. Without `no_slot_copy` gmmproc emits
`auto slot_copy = new SlotType(slot);` and passes `slot_copy` — **your callback owns it and must
`delete` it** (once, for a one-shot callback; in the `GDestroyNotify` otherwise).

### R3.9 — Documentation
A Doxygen block immediately preceding a `_WRAP_METHOD` (`/** … */` or `///`/`//!`, with `*/` the last
token of the previous line) is *stolen* by `extract_preceding_documentation` and **replaces** the
documentation extracted from `<defs>_docs.xml`. Write one only when you intend to replace the C docs
wholesale; otherwise rely on the generated docs and use `newin`/`deprecated` to amend them. (For
`_WRAP_SIGNAL` and `_WRAP_GERROR` the preceding block is *merged* instead of replacing.)

### R3.10 — `_WRAP_METHOD_DOCS_ONLY(c_function[, errthrow][, newin "…"][, voidreturn])`
Emits only the Doxygen block. Use it directly above a hand-written declaration whose implementation
lives in the `.ccg`, when the C documentation is worth reusing. It also marks the C function as used.

---

## 4. Hand-written methods

### R4.1 — The pattern
Declare the plain C++ signature in the `.hg`, mark the C function `_IGNORE(c_function)`, implement in
the `.ccg`. Reason: `_IGNORE` is the only thing that keeps the function out of the "unwrapped" report
(R0.5), and the `.ccg` is the only place whose text reaches the `.cc` unmodified (R0.2).

### R4.1a — Free functions are always hand-written
`_WRAP_METHOD` is only valid inside a class (`WrapParser::on_wrap_method` aborts with "_WRAP
macro encountered outside class"). A namespace-scope function is therefore declared plainly in
the `.hg`, `_IGNORE`d so it doesn't count as unwrapped, and implemented in the `.ccg`.

### R4.2 — When a hand-written method is required rather than a choice
* the C API's shape cannot be expressed by argument mapping (varargs, arrays with separate length
  parameters, `GList*`/`GPtrArray*` in or out, callback triples that `slot_name` cannot describe);
* the wrapper needs a different number of C calls than one;
* the C function is superseded by a nicer C++ API (then `_IGNORE` it and say so in the docs);
* the class uses `_CUSTOM_*` (R1.5).

Group related `_IGNORE`s on one line: `_IGNORE(adw_x_format_heading, adw_x_format_heading_markup)`.

### R4.2a — gtkmm's idioms for the four recurring hand-written shapes
These come from gtkmm/glibmm's own sources, not from gmmproc, and they are the answers to the
questions that keep coming back:

* **A C callback + `user_data` + `GDestroyNotify`.** gtkmm writes a named `extern "C"` trampoline
  and a public `Slot…` alias on the class — see the `extern "C"` block at the top of
  `gtkmm/listbox.h` and `Gtk::ListBox::SlotCreateWidget`. Not a lambda: the C parameter is a
  function pointer with C language linkage, which a lambda's conversion operator cannot produce.
  (GCC and Clang accept it anyway; gtkmm still does not rely on that.) A trampoline that returns a
  **widget** must return `widget->gobj()` unchanged — a newly created widget is floating and the C
  caller sinks it, so an added reference leaks. One returning a `Glib::RefPtr<T>` must
  `g_object_ref()`, because the RefPtr drops its own reference when the handler returns. gtkmm's
  `proxy_bind_list_store_create_widget_callback()` is the reference for the first half.
* **A getter returning `GtkSelectionModel`.** The concrete C class is private, so `Glib::wrap()` has
  nothing to build. gtkmm's answer is a public stand-in class implementing the interfaces
  (`Gtk::SelectionListModelImpl`, friended by `Gtk::Notebook`/`Gtk::Stack`) and a hand-written
  getter returning `Glib::RefPtr<Gtk::SelectionModel>` — see `Gtk::Stack::get_pages()`. Do not
  substitute a typed list view: that would drop `is_selected()`, `select_item()`,
  `get_selection()` and `signal_selection_changed()`. A typed view is the right answer for a plain
  `GListModel` return, which is a different case.
* **A C API missing `const`.** `const_cast` is the idiom, not a copy: gtkmm's own `convert_gtk.m4`
  registers `_CONVERSION(`const double*',`gdouble*',`const_cast<gdouble*>($3)')` and
  `_CONVERSION(`const guchar*',`guchar*',…)`, and `__CFR2P` is `const_cast<$2>(($3).gobj())`. So
  `const_cast<GType*>(types.data())` for a `GType*` parameter the C function only reads is correct,
  and routing it through `Glib::ArrayHandler` merely buys a needless copy.
* **A class whose library must be initialised before its GType is used.** `_WRAP_CTOR` calls
  `<class>_class_.init()` with no hook in front of it. gtkmm declares a private
  `const Glib::Class& custom_class_init();` (see `gtkmm/application.h`) that initialises the library
  and returns the Glib::Class, and the constructor chains its parent through
  `Glib::ConstructParams(custom_class_init(), "prop", value, …, nullptr)` **in its initialiser
  list**. Assigning `gobject_ = G_OBJECT(c_new(...))` in the body instead constructs the plain C
  type rather than the derived GType `_CLASS_GOBJECT` registered, which silently disables every
  C++ vfunc and default signal handler in any subclass.

### R4.4 — Do not declare what you cannot define
A declaration with no definition compiles, is installed as public API, and fails only at link time
in someone else's build. When a member cannot be implemented, `_IGNORE` alone is the correct
outcome (R0.5, checklist step 6); put the intended signature in a comment next to it.

### R4.5 — A caller-allocates out parameter is the return value, or a non-const reference
`adw_swipeable_get_swipe_area(…, GdkRectangle *rect)` is `direction="out" caller-allocates="1"`.
`const Gdk::Rectangle&` is simply wrong — the caller can then never read the result back, even
though it compiles, because `convert_gdk.m4` has a `const_cast`ing entry for *input* rectangles.

That leaves two correct shapes:

* **`Gdk::Rectangle&`**, which gmmproc can generate on its own —
  ``_CONVERSION(`Gdk::Rectangle&',`GdkRectangle*',($3).gobj())`` is in `convert_gdk.m4`, and
  `Gdk::Monitor::get_geometry(Rectangle&)` wraps the identical C shape this way;
* **returning it**, which is what a C function with exactly one out parameter and no return value
  actually means. The wrapper types involved are `_CLASS_BOXEDTYPE`s holding their C struct *by
  value* (`gdkmm/rectangle.h`: `GdkRectangle gobject_;`), so this costs nothing — there is no heap
  allocation to avoid. gtkmm moved this way as it modernised: `Gtk::Widget::compute_bounds()`
  returns its rectangle where the API it deprecated, `get_allocation()`, took an out-reference.

Prefer the return value. The cost is that it has to be hand-written (R4.1): `{>>}` and `{OUT}` both
feed a C++ *reference* parameter (R3.2, R9.2), and gmmproc has no annotation that promotes an out
parameter to the return. A `_WRAP_VFUNC` for the same function keeps the C shape either way — it
has to match the class-struct slot.

### R4.3 — `.ccg` layout that the pipeline rewards
The `.ccg` is emitted into the `.cc` **after** `#include <module/file.h>` and the private header, and
**before** the generated anonymous namespace and the generated method bodies. Therefore file-private
helpers defined in an anonymous namespace in the `.ccg` are visible to every generated body — which
is exactly what makes helper-based `_CONVERSION` entries (§9) work.

---

## 5. Constructors and `create()`

### R5.1 — For `_CLASS_GOBJECT`, constructors are protected and `create()` is public
`_CLASS_GOBJECT` already declares `explicit Cpp(const Glib::ConstructParams&)` and
`explicit Cpp(CName*)` as protected. Add your own constructors under `protected:` and expose them
with `_WRAP_CREATE`.

### R5.2 — `_WRAP_CTOR(Cpp(args…), c_new_function[, errthrow])` sets **properties**, it does not call the C function
`Output::get_ctor_properties` builds a `g_object_new`-style property list in which **the name of each
C++ parameter is used as the property name**, and the value is the parameter converted to the
corresponding C parameter's type. The named C function is used only for its parameter types and to
mark it as wrapped. Rules that follow:
* every `_WRAP_CTOR` parameter name **must be a construct property** of the C type (`-`/`_` are
  interchangeable in GObject property lookup);
* the parameter list must match the C function's (minus a trailing `GError**` with `errthrow`);
* `{?}` works here too and produces one constructor per subset;
* if the C constructor does more than set properties, do **not** use `_WRAP_CTOR` — hand-write the
  constructor with `_CONSTRUCT("prop", value, …)` (or `_CONSTRUCT_SPECIFIC(Parent, Cpp, …)` when the
  file declares several classes) in the `.ccg`, and `_IGNORE` the C function.

### R5.3 — `_CTOR_DEFAULT()` and `_WRAP_CREATE()`
`_CTOR_DEFAULT()` declares and defines the no-argument constructor. `_WRAP_CREATE(args…)` generates
`static Glib::RefPtr<Cpp> create(args…)` returning
`Glib::make_refptr_for_instance<Cpp>(new Cpp(args…))`; it therefore requires a constructor with a
matching signature — `_WRAP_CREATE()` with no arguments requires `_CTOR_DEFAULT()`. `{?}` in the
argument list produces the corresponding `create()` overloads.

---

## 6. Properties

```
_WRAP_PROPERTY("some-prop", CppType [, newin "X.Y"] [, deprecated "…"] [, no_type_check])
```

### R6.1 — Use the canonical, dashed name
`on_wrap_any_property` translates `_` to `-` anyway, but the dashed form is what GObject stores and
what the defs contain; write it that way.

### R6.2 — Read/write-ness is taken from the defs, not from you
`Output::output_wrap_any_property` picks `Glib::PropertyProxy`, `_ReadOnly` or `_WriteOnly` from the
property's `readable`/`writable`/`construct-only` flags, and additionally emits the `const`
`_ReadOnly` accessor for every readable read/write property. A write-only *and* construct-only
property is rejected. So: never try to force a proxy kind — fix the defs if it is wrong.

### R6.3 — `CppType` must have a `Glib::Value<>` specialization
Unless the type is one of the known-good ones (`bool int guint float double std::string
Glib::ustring Widget* Gtk::Widget*`, `unsigned int`), gmmproc plants a
`Glib::Traits::ValueCompatibleWithWrapProperty` static assertion. For a wrapped enum this means the
enum must have been produced by `_WRAP_ENUM` *without* `NO_GTYPE`; for a boxed type it means
`_IS_REFCOUNTED_BOXEDTYPE` or a real `G_TYPE_BOXED`. `no_type_check` suppresses the assertion — use
it only when you have verified the specialization exists in another translation unit.

### R6.4 — `deprecated`/`newin` must agree with the defs
`Output::check_deprecation` warns in *both* directions for properties and signals (unlike methods,
R3.6). Keep them in sync.

### R6.5 — `_WRAP_CHILD_PROPERTY` only for container child properties
Same options; looks up a different defs table. GTK 4 has no child properties, so in an
Adwaita binding this should not appear.

### R6.6 — Never `_WRAP_PROPERTY` a `GType`-valued property
`GType` is a typedef for `gsize`, so `Glib::Value<GType>` *is* `Glib::Value<unsigned long>`, whose
`value_type()` is `G_TYPE_ULONG`. The property is `G_TYPE_GTYPE`, and glib registers no transform
between the two, so the generated accessor makes `g_object_get_property()` print
`can't retrieve property 'x' of type 'GType' as value of type 'gulong'` and return 0. Verified
against glibmm 2.88.1/giomm: `Gio::ListStoreBase::property_item_type()` is generated exactly this
way and is broken in exactly this way — so giomm's precedent here is a bug, not a licence. R6.3's
static assertion does not catch it, because the *C++* type is a known-good integer. Use
`_IGNORE_PROPERTY` plus the corresponding getter (`get_item_type()`,
`Gio::ListModel::get_item_type()`, …).

### R6.7 — Declaration order comes from the library, not from GIR or the defs
GIR lists properties and signals alphabetically and gives neither a `<source-position>`, and
`libadwaita_signals.defs` records `g_signal_list_ids()`'s raw order, which is keyed by quark and so
does not match the C source. The installed library knows the real order exactly:

* `g_object_class_list_properties()` sorts by `param_id` (`g_param_spec_pool_list()`'s comparator),
  and `param_id` is the `PROP_*` enumerator, i.e. the order of the `props[]` enum in the `.c` file;
* signal ids are handed out sequentially by `g_signal_new()`, so *sorting* `g_signal_list_ids()` by
  id recovers the order of the `signals[]` enum.

Both are reachable with three `ctypes` calls and without initialising GTK; `tools/gir_to_hg.py`'s
`GTypeOrderIndex` does this.

---

## 7. Signals

```
_WRAP_SIGNAL(<C++ prototype>, "c-signal-name" [, options…])
```

Generates `signal_<name>()` returning `Glib::SignalProxy<R(Args…)>` **and**, by default, a
`virtual R on_<name>(Args…)` default handler plus the class-struct hook that calls it
(`_SIGNAL_H`, `_SIGNAL_PH`, `_SIGNAL_CC`, `_SIGNAL_PCC`).

### R7.1 — `no_default_handler` unless the C signal has a class-struct handler slot
This is the single most consequential option. Generating a default handler installs a function
pointer into a field of the derived class struct; if the C class struct has no such field (typical
for `g_signal_new` calls with `class_offset == 0`, for interfaces, and for everything under
`_DO_NOT_DERIVE_GTYPE`), the generated code is wrong. The defs cannot express this, so it is a
decision you make by reading the C header. Adding the handler later also breaks ABI, so when in
doubt for a *new* signal in a *stable* class, prefer `no_default_handler`.

### R7.2 — Prototype rules
The C++ prototype's parameters correspond to the C signal's parameters **after** the instance
pointer (`convert_args_c_to_cpp`), and `{c_name}` mappings work as in R3.2. The C++ method name
determines `signal_<name>()` and `on_<name>()`; it need not equal the C signal name (which is given
as the second argument and is the string used at connect time).

### R7.3 — Other options
* `custom_default_handler` — declare `on_<name>()` but do not generate its body (you write it in the
  `.ccg`);
* `custom_c_callback` — do not generate the static C callback (you write it, and the
  `Glib::SignalProxyInfo`, in the `.ccg`);
* `refreturn` — the handler must `reference()` the returned object (same criterion as R3.4);
* `exception_handler <fn>` — use `<fn>` instead of `Glib::exception_handlers_invoke()`;
* `detail_name <param>` — the signal is detailed; produces
  `SignalProxyDetailed<…> signal_x(const Glib::ustring& <param> = {})`. gmmproc warns if this
  disagrees with the `detailed` flag in the defs, in either direction.
* `two_signal_methods` — with `detail_name`, emit both the plain and the detailed overload (needed
  when adding a detail parameter to an existing signal without breaking ABI);
* `deprecated`, `newin`, `ifdef` as in §3. Note the default handler is deliberately *not* hidden by
  deprecation (ABI), only the proxy and the callback are.

---

## 8. Virtual functions

```
_WRAP_VFUNC(<C++ prototype>, <vfunc_name_in_defs> [, options…])
```

gmmproc appends `_vfunc` to the C++ name, declares it `protected` in the class, declares the static
callback in the private `*_Class`, and installs it in `class_init_function`.

### R8.1 — Only for classes whose GType is derived
Requires the C class struct field of that name, and therefore is incompatible with
`_DO_NOT_DERIVE_GTYPE` (R1.2). The vfunc must exist in the defs as a `define-vfunc`.

### R8.2 — Return-value options are not interchangeable
* `refreturn` — the C++ vfunc returns a borrowed reference that the caller must ref;
* `refreturn_ctype` — the *C* return needs the extra ref instead;
* `keep_return` — the callee keeps its own copy because the caller does not get one;
* `return_value X` — what to return when neither the C class nor a C++ override implements it;
* `err_return_value X` — what to return when the C++ override throws (defaults to `return_value`);
* `errthrow` — the C vfunc has a trailing `GError**`;
* `exception_handler <fn>` — as in §7.
Pick by reading the C documentation's transfer annotations; a wrong choice here is a refcount bug,
not a compile error.

### R8.3 — `custom_vfunc` / `custom_vfunc_callback`
Suppress the generated C++ body / the generated C callback respectively; you then write the missing
half in the `.ccg`. `slot_name` / `slot_callback` / `no_slot_copy` behave as in R3.8.

---

## 9. Conversions and initializations

### R9.1 — `_CONVERSION(FromType, ToType, expression)`
Registers a rule in an m4 table keyed by a hash of the two type strings. In the expression, `$3` is
the value, `$1`/`$2` the from/to types. Written as `#m4 _CONVERSION(…)` on one line, or inside
`#m4begin … #m4end` for several lines.

* **Matching is textual.** `const Glib::ustring&` and `Glib::ustring` are different keys.
  `Function::parse_param` normalises only ` &` → `&` and ` *` → `*`.
* `_EQUAL(a, b)` declares two type spellings equivalent so one entry serves both (`gchar*` ≡ `char*`).
* Pseudo-types exist for ownership: `return-gchar*` (returned string that must be freed) and
  `const-gchar*` (borrowed). Only the return-type machinery produces `return-…` (R3.4).
* Placement: class-local rules go immediately above the method(s) that need them; rules shared by
  several classes in the file go just inside the namespace, before the first class. Both satisfy
  R0.3 and keep the reason for the rule visible.
* Conversions that need more than an expression (ownership transfer, container conversion) call a
  helper defined in the `.ccg`'s anonymous namespace (R4.3); document the ownership contract in a
  comment on the helper, because the `_CONVERSION` entry itself cannot express it.
* For wrapped enums use the shorthands rather than four hand-written entries:
  `_CONV_ENUM(Ns, EnumName[, CEnumName])` and `_CONV_INCLASS_ENUM(Ns, Class, EnumName[, CEnumName])`.

### R9.2 — `_INITIALIZATION(CppRefType, CType, statement)` is a *different* table
`{>>}` and `{OUT}` parameters do not use `_CONVERSION`; they use `_INITIALIZE`, whose table is filled
by `_INITIALIZATION`. In the statement, `$3` is the C++ output parameter and `$4` the C expression;
the key's first component is the C++ type **with the `&`** (e.g. `Glib::ustring&`). A missing entry
gives `No initialization for type X from type Y defined`. So: adding a `{>>}` parameter usually means
adding an `_INITIALIZATION`, not a `_CONVERSION`.

---

## 10. Includes, sections, escapes

| Macro | Emits into |
|---|---|
| plain `#include` before the first `namespace` | public header, top |
| `_CC_INCLUDE(<path>)` | the generated `.cc`, after the standard includes; idempotent |
| `_PH_INCLUDE(<path>)` (alias `_PINCLUDE`) | the private `_p.h`; idempotent |
| `_CONFIGINCLUDE(<path>)` | before *everything*, incl. the deprecation `#ifndef` — for the module config header |
| `#m4 …` (to end of line) / `#m4begin … #m4end` | raw m4, no backtick/quote protection applied |
| `_GTKMMPROC_H_AND_CC(text)` / `_GTKMMPROC_SIGNAL_H_AND_CC(text)` | the same raw text into both header and source (and, for the signal variant, all five signal sections) — for `#ifdef` brackets around a `_WRAP_SIGNAL` |

### R10.1 — Backticks and apostrophes
The parser rewrites `` ` `` and `'` in ordinary text and comments to `__BT__`/`__FT__` so m4 does not
eat them — but **not** inside `#m4` / `#m4begin`. Avoid apostrophes in m4 arguments; that includes
documentation text passed to `deprecated "…"`.

---

## 11. Enums, flags, exceptions

### R11.1 — `_WRAP_ENUM(CppName, CName [, options…])`
Options: `NO_GTYPE` (no `Glib::Value<>` specialization — only when the C enum is not registered as a
GType), `gtype_func <fn>` (when `_GET_TYPE_FUNC()` cannot derive the name from `CName`),
`CONV_TO_INT` (emit a scoped-but-int-convertible enum inside a wrapper class instead of an
`enum class`), `s#regex#replacement#` (zero or more edits to the enumerator names, applied after the
common prefix is stripped automatically), `decl_prefix …`, `newin`, `deprecated`.

Flags-ness is *not* an option: it comes from the defs (`define-flags`), and it is what makes gmmproc
emit the bitwise operators.

### R11.1a — Qualify a nested enum in every position that is not class scope
`_WRAP_ENUM(Style, AdwToolbarStyle)` inside `ToolbarView` declares `ToolbarView::Style`. Inside
the class body a parameter may name it bare, but two positions may not:
* **return types** — the out-of-class definition gmmproc generates reads
  `ToolbarView::Style Adw::ToolbarView::get_top_bar_style()`, and the return type is looked up
  *before* the class scope is entered, so a bare `Style` does not resolve;
* **`_WRAP_PROPERTY`** — the proxy and the `Glib::Value` machinery are also emitted at namespace
  scope.

Nesting itself only requires the C enumerator prefix to be strippable, not that the enum's type
name start with the class name: `AdwToolbarStyle` nests in `ToolbarView` as `Style` perfectly
well. What the class name does decide is the *local* name, by dropping the CamelCase words the
two share.

Placement: at namespace scope, or in the **public** part of a class *after* its `_CLASS_*` macro
(the `Glib::Value` specialization and the operators need `__CPPNAME__`). Enumerators lose the C
prefix automatically; use `s#…#…#` only for the residue.

### R11.2 — `_WRAP_ENUM_DOCS_ONLY(CppName, CName, …)`
For an enum you declare by hand (or that lives in another header) but whose documentation should
still be generated and put in the module's Doxygen enum group.

### R11.3 — `_WRAP_GERROR(CppName, CName, DOMAIN_QUARK_PREFIX [, options…])`
Generates a `Glib::Error` subclass with a nested `enum Code`. Use it for every C error domain; do not
hand-write exception classes. A preceding Doxygen block documents the *class*, not the enum.

---

## 12. Struct members and operators (boxed / opaque / generic classes)

* `_MEMBER_GET(cpp, c_field, CppType, CType)` / `_MEMBER_SET(…)` — value fields;
* `_MEMBER_GET_PTR` / `_MEMBER_SET_PTR` — pointer fields (the getter pair is const/non-const);
* `_MEMBER_GET_GOBJECT` / `_MEMBER_SET_GOBJECT` — fields holding a GObject, with the reference
  handling written for you;
* `_MEMBER_SET_STR` — `char*` fields (frees the old value, `g_strdup`s the new one); pair it with
  `_MEMBER_GET` plus a suitable `_CONVERSION`.
Each takes an optional 5th argument `deprecated`.

* `_WRAP_EQUAL(c_equal_func[, unconst][, decoration])`,
  `_WRAP_COMPARE(c_compare_func[, unconst][, decoration])`,
  `_WRAP_EQUAL_AND_COMPARE(c_equal, c_compare[, unconst][, decoration])` generate the free
  comparison operators. `unconst` is required when the C function takes non-const pointers.

---

## 13. Checklist for a new `.hg`/`.ccg` pair

1. Regenerate/inspect the defs; confirm the C type, its parent, its GType registration macro
   (`G_DECLARE_FINAL_TYPE` ⇒ R1.2), whether it derives `GInitiallyUnowned` (R1.3), and which
   interfaces it implements (R1.4).
2. Copy the license header; write `_DEFS`, includes, namespace (R0.1, R0.4).
3. Pick the `_CLASS_*` macro from the table in §1; add only the `_CUSTOM_*` flags you will actually
   implement (R1.5).
4. Enums first, then free functions, then the class (project convention), each `_WRAP_ENUM` before
   any `_CONVERSION` that mentions it.
5. Inside the class: `public:` right after the class macro, then Creation / Methods / Properties /
   Signals / Virtual functions, preserving the order and grouping of the C header.
6. For each C function decide: `_WRAP_METHOD` (§3) → hand-written + `_IGNORE` (§4) → `_IGNORE` alone.
   For each property: `_WRAP_PROPERTY` or `_IGNORE_PROPERTY`. For each signal: `_WRAP_SIGNAL` with a
   deliberate `no_default_handler` decision (R7.1) or `_IGNORE_SIGNAL`.
7. Add `_CONVERSION`/`_INITIALIZATION` entries as needed, placed before their first use (R0.3, §9).
8. Tag everything post-1.0 with `newin "X.Y"`; tag deprecated API with `deprecated "Use X instead."`
   and keep it consistent with the defs for properties and signals (R6.4).
9. Build, then check: no `gtkmmproc error` in the generated header, no "unwrapped" entries left for
   this file, no `Incorrect number of arguments` or `No conversion from` on stderr.
