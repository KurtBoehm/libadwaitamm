# Writing `.hg` and `.ccg` files

`gmmproc` turns `.hg` and `.ccg` files into C++ headers and sources.
This document lists the rules for writing them, each with the reason behind it.
[`tools/gir_to_hg.py`](../tools/gir_to_hg.py) follows them too.

- **New to this?** Read [How gmmproc works](#0-how-gmmproc-works) and the [skeleton](#2-file-skeleton), then follow the [checklist](#13-checklist).
- **Looking up a rule id** such as `R3.4`? Search for it. The ids are used in the code and never change.

The rules were derived from the source code of `gmmproc` in glibmm 2.88.1, which is in `lib/glibmm-2.68/proc/`.
“The defs” are the `libadwaita/src/*.defs` files, which describe the C API.

---

## 0. How gmmproc works

1. `gmmproc` reads `x.hg` and then `x.ccg` as one stream of text.
2. It replaces its macros (`_WRAP_METHOD`, `_CLASS_GOBJECT`, …) by m4 macros and copies everything else.
3. m4 expands those and sorts the results into sections.
4. The sections become `x.h`, `private/x_p.h` and `x.cc`.

Two things follow from this:

- One macro can write to several files: `_WRAP_METHOD` declares the method in the header _and_ defines it in the source.
- m4 reads from top to bottom, so a conversion only works _below_ the line that defines it.

### R0.1 — Start with `_DEFS(module, defsbase)`

It loads the defs and the C documentation, which all later macros look things up in.

### R0.2 — `_WRAP_*` macros go into the `.hg`

The text of the `.ccg` ends up in the `.cc` file only, so a macro there could not declare anything.
The `.ccg` is for handwritten C++.

### R0.3 — Define conversions before using them

`_CONVERSION`, `_EQUAL`, `_INITIALIZATION` and `#m4begin` blocks go above the `_WRAP_*` that needs them.
Otherwise, `gmmproc` stops with `No conversion from X to Y defined`.

### R0.4 — `#include` goes above the first `namespace`

Everything after that line lands inside the namespace.
For other places, there are special macros ([§10](#10-includes-and-raw-m4)).

### R0.5 — Account for every C function, property and signal

`gmmproc` lists everything in the defs that no macro mentions.
Use `_IGNORE`, `_IGNORE_PROPERTY` or `_IGNORE_SIGNAL` for what you leave out or write by hand.
They only silence that list.

If a macro names something that the defs do _not_ have, the build continues, and the header gets a `//gtkmmproc error` comment.
Search the generated headers for that.

---

## 1. The class macro

The class macro is the first thing in the class body.

| C type                                  | Macro                                                                  | In C++                             |
| --------------------------------------- | ---------------------------------------------------------------------- | ---------------------------------- |
| `GtkWidget` subclass                    | `_CLASS_GTKOBJECT(Cpp, C, C_CAST, CppParent, CParent)`                 | Raw pointers and `Gtk::manage()`   |
| Other `GObject` subclass                | `_CLASS_GOBJECT(Cpp, C, C_CAST, CppParent, CParent)`                   | `Glib::RefPtr`                     |
| `GInterface`                            | `_CLASS_INTERFACE(Cpp, C, C_CAST, CInterfaceStruct)`                   | Derives from `Glib::Interface`     |
| Boxed type with `copy` and `free`       | `_CLASS_BOXEDTYPE(Cpp, C, new, copy, free)`                            | Value                              |
| Plain struct without `copy` and `free`  | `_CLASS_BOXEDTYPE_STATIC(Cpp, C)`                                      | Value containing the struct        |
| Opaque struct with `ref` and `unref`    | `_CLASS_OPAQUE_REFCOUNTED(Cpp, C, new, ref, unref)`                    | `Glib::RefPtr`                     |
| Opaque struct with `copy` and `free`    | `_CLASS_OPAQUE_COPYABLE(Cpp, C, new, copy, free)`                      | Value                              |
| Anything else                           | `_CLASS_GENERIC(Cpp, C)`                                               | Whatever you write by hand         |

Use `NONE` for a missing `new` function.

### R1.1 — `C_CAST` determines the GType function

It is converted to lower case, followed by `_get_type()`: `ADW_BANNER` becomes `adw_banner_get_type()`.

### R1.1a — Widgets use `_CLASS_GTKOBJECT`

This macro comes from gtkmm, not glibmm.
Widgets belong to their parent widget and are passed as raw pointers, so they have public constructors and no `create()`.
Other objects follow R5.1.

### R1.2 — Final types need `_DO_NOT_DERIVE_GTYPE` and `_STRUCT_NOT_HIDDEN`

This applies to types declared with `G_DECLARE_FINAL_TYPE`.
Normally, `gmmproc` registers a derived GType, but a final type has no class struct to derive from.
Therefore, such a class also

- has no `_WRAP_VFUNC`, and
- needs `no_default_handler` for each signal (R7.1).

`_STRUCT_NOT_HIDDEN` is needed because `G_DECLARE_FINAL_TYPE` already defines the names that `gmmproc` would declare.
Types declared with `GDK_DECLARE_INTERNAL_TYPE` need `_DO_NOT_DERIVE_GTYPE` only.

Do not use `_ABI_AS_WITH_DERIVED_GTYPE`, which is only for keeping the ABI of an existing class.

### R1.2a — Top-level windows need `_UNMANAGEABLE`

A top-level window has no parent that could own it.
These are the widgets that implement `Gtk::Root`; a popover does not.
The macro is not inherited, so repeat it in every such class.
It only has an effect with `_CLASS_GTKOBJECT`.

### R1.3 — `_DERIVES_INITIALLY_UNOWNED` for direct children of `GInitiallyUnowned`

It makes the constructors take ownership of the floating reference.
Do not repeat it in subclasses, whose parent constructor already does this.

### R1.4 — `_IMPLEMENTS_INTERFACE(Iface)` for each interface

Also list the interface as a base class in the `class` line.
Final types need this as well, for their move operations.

### R1.5 — Use `_CUSTOM_*` only if the generated code is wrong

Each of these removes generated code that you then have to write.
If you forget, linking fails.

| Macro                             | Effect                                                                      |
| --------------------------------- | --------------------------------------------------------------------------- |
| `_CUSTOM_DEFAULT_CTOR()`          | No default constructor (boxed and opaque types)                             |
| `_CUSTOM_CTOR_CAST()`             | No constructors from `ConstructParams` and from the C type                  |
| `_CUSTOM_DTOR()`                  | No destructor                                                               |
| `_CUSTOM_MOVE_OPERATIONS()`       | No move constructor and move assignment                                     |
| `_CUSTOM_WRAP_FUNCTION()`         | `Glib::wrap()` is declared, but not defined                                 |
| `_CUSTOM_WRAP_NEW()`              | No `wrap_new()`                                                             |
| `_CUSTOM_STRUCT_PROTOTYPE()`      | No forward declaration of the C struct (boxed types)                        |

These change or add something, and there is nothing to write by hand:

| Macro                                | Effect                                                                   |
| ------------------------------------ | ------------------------------------------------------------------------ |
| `_STRUCT_NOT_HIDDEN`                 | No declaration of the C struct names, if the C header has them (R1.2)    |
| `_IS_REFCOUNTED_BOXEDTYPE([get_type])` | Adds `get_type()` and `Glib::Value<>` to an opaque refcounted type (R6.3) |
| `_GMMPROC_PROTECTED_GCLASS()`        | Makes the static class member protected                                  |
| `_DYNAMIC_GTYPE_REGISTRATION()`      | Adds `get_type(GTypeModule*)`                                            |
| `_DOCUMENT_DTOR("text")`             | Documents the destructor                                                 |

---

## 2. File skeleton

```cpp
/* license */

_DEFS(libadwaitamm, libadwaita)
_CONFIGINCLUDE(libadwaitammconfig.h)
_PINCLUDE(gtkmm/private/widget_p.h)  // private header of the parent class

#include <adwaita.h>
#include <glibmm/ustring.h>
#include <gtkmm/widget.h>

namespace Adw {
class Thing : public Gtk::Widget, public Gtk::Orientable {
  _CLASS_GTKOBJECT(Thing, AdwThing, ADW_THING, Gtk::Widget, GtkWidget)
  _IMPLEMENTS_INTERFACE(Gtk::Orientable)

public:
  // Enumerations
  _WRAP_ENUM(Style, AdwThingStyle)

  // Creation
  _CTOR_DEFAULT
  _WRAP_CTOR(Thing(const Glib::ustring& title), adw_thing_new_with_title)

  // Methods
  _WRAP_METHOD(Glib::ustring get_title() const, adw_thing_get_title)
  _WRAP_METHOD(void set_title(const Glib::ustring& title), adw_thing_set_title)

  // Properties
  _WRAP_PROPERTY("title", Glib::ustring)

  // Signals
  _WRAP_SIGNAL(void activated(), "activated", no_default_handler)
};
} // namespace Adw
```

Within each group, keep the order of the C header.

### R2.1 — Write `public:` after the class macro

The macro leaves the class in its `private:` part.

### R2.2 — Markers for the whole file go near the top

Each needs its own line and must not be in a comment, because a second script searches the file for them.

| Macro                                  | Effect                                              |
| -------------------------------------- | --------------------------------------------------- |
| `_IS_DEPRECATED`                       | The whole file is deprecated                        |
| `_NO_WRAP_INIT_REGISTRATION`           | The types are not registered in `wrap_init()`       |
| `_GMMPROC_WRAP_CONDITIONALLY(ifdef X)` | They are only registered if `X` is defined          |
| `_INCLUDE_IN_WRAP_INIT(file)`          | `wrap_init.cc` includes this file                   |
| `_GMMPROC_EXTRA_NAMESPACE(Ns)`         | The types are in a nested namespace                 |

### R2.3 — Include what the file uses

Include the header of every type and function that the file names, even if another header happens to include it already.
The `.ccg` does not have to repeat what the `.hg` includes.

- `std::vector` needs `<glibmm/vectorutils.h>`, which also has the conversions from and to C arrays.
- `_WRAP_CREATE` needs `<glibmm/refptr.h>`.
- `gir_to_hg.py` has the headers for such names in `NAME_INCLUDES`.

---

## 3. Methods

```cpp
_WRAP_METHOD(<C++ declaration>, <C function>[, <options>])
```

### R3.1 — The parameters have to match in number

Start with the parameters of the C function and leave out

- the object itself, unless the method is `static`;
- the `GError**`, with `errthrow`;
- the `user_data`, with `slot_name`.

Add one for a parameter marked with `{OUT}`.
Otherwise, there is an `Incorrect number of arguments` message, and nothing is generated.

### R3.2 — Parameters are matched by position

An annotation after the name of a C++ parameter changes how it is passed.
Several can be combined in one pair of braces.

| Annotation | Meaning                                                                                                   |
| ---------- | --------------------------------------------------------------------------------------------------------- |
| `{c_name}` | Passed as the C parameter `c_name`                                                                        |
| `{.}`      | Passed as the C parameter with the same name                                                              |
| `{?}`      | Optional: adds an overload without it, which passes `nullptr`                                             |
| `{>>}`     | Output parameter (see R9.2)                                                                               |
| `{OUT}`    | Receives the return value of the C function                                                               |
| `{NULL}`   | An empty string is passed as `nullptr`                                                                    |
| `{!NULL}`  | An empty string is passed as `""`                                                                         |

For strings, `{!NULL}` is the default, and `{NULL}` is if the parameter has `{?}`.
Write it out if the C function treats the two differently.

### R3.3 — `constversion` for a `const` overload

For a pair such as `X* get_x()` and `const X* get_x() const`, wrap the first one normally and give the second one `constversion`.
It then calls the first one.

### R3.4 — `refreturn` if the C function keeps its reference

Use it if the C function is `(transfer none)` _and_ the C++ method returns a `Glib::RefPtr`.
Do not use it with `(transfer full)`.
A conversion to a `Glib::RefPtr` must not add a reference itself, or the object leaks.
Strings need nothing: `gmmproc` frees them if necessary.

Structs that are wrapped by value, such as `BreakpointCondition`, have no `refreturn`: their conversion copies them.
If the C function is `(transfer full)`, that leaks the original, so write the method by hand (R4.1) and return `Glib::wrap(…)`.
Pass `gobj_copy()` to a C function that takes ownership of a struct.

### R3.5 — `errthrow` if the last C parameter is a `GError**`

The method then throws a `Glib::Error`.
`errthrow "Adw::SomeError"` only changes the documentation.

### R3.6 — `newin`, `deprecated` and `ignore_deprecations`

- `newin "1.4"` adds the version to the documentation.
- `deprecated "Use X instead."` hides the method if deprecated API is disabled. For methods, a deprecation in the defs has no effect.
- `ignore_deprecations` is for a method that is not deprecated itself but calls a C function that is.

### R3.7 — `ifdef X` for functions that do not always exist

This applies to functions that only exist on some platforms or in newer versions of the C library.
`libadwaita` defines `ADW_VERSION_1_10` from version 1.10 on, so methods new in 1.10 use `ifdef ADW_VERSION_1_10`.
`_WRAP_PROPERTY` has no such option, but its code also compiles with older versions; it must just not be called there.

### R3.8 — `slot_name` and `slot_callback` for callbacks

Use these for a C function with a callback and `user_data`:

- `slot_name slot` names the `const sigc::slot<…>&` parameter.
- `slot_callback on_slot` names a C callback that you write in the `.ccg`.

The callback receives a copy of the slot and has to `delete` it.
`no_slot_copy` passes the address of the original instead.

They cannot describe a function that also has a `GDestroyNotify`; see R4.2a.

### R3.9 — A `/** … */` block replaces the C documentation

This applies to a block directly above `_WRAP_METHOD`.
Above `_WRAP_SIGNAL` and `_WRAP_GERROR`, it is added to the C documentation instead.

### R3.10 — `_WRAP_METHOD_DOCS_ONLY(c_function)` for a handwritten method

It inserts the C documentation above your own declaration and marks the C function as wrapped.

---

## 4. Handwritten methods

### R4.1 — Declare, `_IGNORE`, implement

```cpp
// thing.hg
void set_pages(const std::vector<Page*>& pages);
_IGNORE(adw_thing_set_pages)

// thing.ccg
void Thing::set_pages(const std::vector<Page*>& pages) { … }
```

### R4.1a — Free functions are always handwritten

`_WRAP_METHOD` only works inside a class.

### R4.2 — When to write a method by hand

- The C function has variable arguments, an array with a separate length, a `GList*` or a `GPtrArray*`.
- It has a callback that `slot_name` cannot describe.
- The method has to call more than one C function.
- A better C++ API replaces it.
- The class uses a `_CUSTOM_*` macro (R1.5).

### R4.2a — How gtkmm writes the common cases

**Callback with `user_data` and `GDestroyNotify`.**
Write an `extern "C"` function that calls the slot, and give the class a public `Slot…` alias, as in `Gtk::ListBox::bind_model()`.
A lambda does not have C linkage.
If the callback returns

- a widget, return `widget->gobj()` as it is: the caller takes the floating reference;
- a `Glib::RefPtr`, add a reference with `g_object_ref()`, because the `RefPtr` releases its own.

**Getter that returns a `GtkSelectionModel`.**
The C class is private, so `Glib::wrap()` cannot create an object for it.
Return a `Glib::RefPtr<Gtk::SelectionModel>` to a class that implements the interfaces, as `Gtk::Stack::get_pages()` does.
Do not use a typed list view here, since it would lose the selection.
That is the solution for a plain `GListModel`.

**C function that lacks a `const`.**
Use `const_cast`, as gtkmm does, instead of making a copy.

**Class that needs its library to be initialized first.**
`_WRAP_CTOR` has no place for that.
Declare a private `const Glib::Class& custom_class_init();`, as in `gtkmm/application.h`, that initializes the library and returns the class.
Use it in the initializer list: `Glib::ConstructParams(custom_class_init(), "property", value, …, nullptr)`.
Do not assign `gobject_` in the constructor body: that creates an object of the C type, and virtual functions of C++ subclasses are then never called.

### R4.3 — Helper functions go into the `.ccg`

The `.ccg` comes before the generated code in the `.cc` file.
Generated methods and conversions can therefore use functions from an anonymous namespace in the `.ccg`.

### R4.4 — Do not declare what you cannot define

It would compile here and fail to link in someone else's project.
Use `_IGNORE` and put the intended declaration in a comment.

### R4.5 — Return a caller-allocated output parameter

If it is the only output of the C function, return it by value: `Gdk::Rectangle get_swipe_area(…)`.
The C++ type contains the C struct, so this costs nothing.
It has to be written by hand, as `gmmproc` can only generate the alternative, a `Gdk::Rectangle&` parameter.

Never use `const Gdk::Rectangle&`: it compiles, but the caller cannot read the result.
A `_WRAP_VFUNC` keeps the parameter, because it has to match the C class struct.

---

## 5. Constructors

### R5.1 — With `_CLASS_GOBJECT`, constructors are protected and `create()` is public

```cpp
protected:
  _CTOR_DEFAULT
  _WRAP_CTOR(Item(const Glib::ustring& title), adw_item_new)

public:
  _WRAP_CREATE()
  _WRAP_CREATE(const Glib::ustring& title)
```

### R5.2 — `_WRAP_CTOR` sets properties and does not call the C function

It uses the _names_ of the C++ parameters as property names and takes only the parameter types from the C function.

- Every parameter has to be named after a property that can be set during construction.
- The number of parameters has to match the C function.
- `{?}` creates overloads.

If the C function does anything else, `_IGNORE` it and write the constructor by hand with `_CONSTRUCT("property", value, …)`.
If the file has several classes, use `_CONSTRUCT_SPECIFIC(Parent, Class, …)`.

### R5.3 — Each `_WRAP_CREATE` needs a constructor with the same parameters

`_WRAP_CREATE()` needs `_CTOR_DEFAULT`.

---

## 6. Properties

```cpp
_WRAP_PROPERTY("some-property", <C++ type>[, newin "1.4"][, deprecated "…"][, no_type_check])
```

### R6.1 — Write the name with dashes

### R6.2 — The defs decide whether a property is writable

If the result is wrong, regenerate the defs.

### R6.3 — The type needs a `Glib::Value<>`

- An enum needs `_WRAP_ENUM` without `NO_GTYPE`.
- An opaque refcounted type needs `_IS_REFCOUNTED_BOXEDTYPE`.

`gmmproc` adds a check for this.
Only use `no_type_check` if you know that the `Glib::Value<>` is defined elsewhere.

### R6.4 — `deprecated` has to agree with the defs

Otherwise, there is a warning.
The same goes for signals, but not for methods (R3.6).

### R6.5 — Do not use `_WRAP_CHILD_PROPERTY`

GTK 4 has no child properties.

### R6.6 — Do not wrap properties of type `GType`

In C++, `GType` is just an integer, so the accessor would ask for a `gulong`, print a warning and return 0.
giomm has this bug in `Gio::ListStoreBase::property_item_type()`.
Use `_IGNORE_PROPERTY` and wrap the getter.

### R6.7 — Take the order from the library

Neither GIR nor the defs have properties and signals in the order of the C source.
The library does:

- `g_object_class_list_properties()` returns properties in that order.
- Signal ids are assigned in that order, so sort `g_signal_list_ids()`.

`GTypeOrderIndex` in `gir_to_hg.py` does this.

---

## 7. Signals

```cpp
_WRAP_SIGNAL(<C++ declaration>, "c-signal-name"[, <options>])
```

This creates `signal_<name>()` and, by default, a virtual method `on_<name>()`.

### R7.1 — Use `no_default_handler` unless the C class struct has a field for the signal

`on_<name>()` is stored in that field.
Interfaces and final types never have one.
The defs do not contain this information, so check the C header.
If in doubt, use `no_default_handler`.

### R7.2 — Leave out the object itself

The parameters are those of the C signal without the first one.
`{c_name}` works as in R3.2.
The C++ name does not have to match the C name.

### R7.3 — Other options

| Option                            | Meaning                                                                        |
| --------------------------------- | ------------------------------------------------------------------------------ |
| `detail_name <parameter>`         | The signal has a detail; has to agree with the defs                            |
| `two_signal_methods`              | With `detail_name`: also creates a version without the detail                  |
| `refreturn`                       | The handler returns an object that needs another reference (R3.4)              |
| `custom_default_handler`          | You write the body of `on_<name>()`                                            |
| `custom_c_callback`               | You write the C callback and the `Glib::SignalProxyInfo`                       |
| `exception_handler <function>`    | Called instead of `Glib::exception_handlers_invoke()`                          |
| `newin`, `deprecated`, `ifdef`    | As for methods; `on_<name>()` remains if deprecated API is disabled            |

---

## 8. Virtual functions

```cpp
_WRAP_VFUNC(<C++ declaration>, <C name>[, <options>])
```

This creates a protected virtual method called `<name>_vfunc()`.

### R8.1 — Only for types that are not final

The C class or interface struct needs a field with that name (R1.2), and the defs need a `define-vfunc` for it.
Without the `define-vfunc`, `gmmproc` only prints a warning and creates nothing.

### R8.2 — Choose the options from the C documentation

A wrong choice leaks or releases an object too early, and the compiler cannot notice.

| Option                         | Meaning                                                             |
| ------------------------------ | ------------------------------------------------------------------- |
| `refreturn`                    | C returns a borrowed reference, so the C++ side adds one            |
| `refreturn_ctype`              | The C caller expects a reference of its own                         |
| `keep_return`                  | The C caller does not get a copy, so the C++ side keeps it          |
| `return_value <value>`         | Returned if there is no implementation                              |
| `err_return_value <value>`     | Returned if the implementation throws                               |
| `errthrow`                     | The C function has a `GError**`                                     |
| `exception_handler <function>` | As for signals                                                      |

### R8.3 — `custom_vfunc` and `custom_vfunc_callback`

You write the C++ method or the C callback yourself.
With both, the C++ signature may differ from the C one.
Use both if:

- the C function returns an array, because the caller frees it and a generated conversion would return freed memory
- there is no conversion for an out parameter
- the interface has a default implementation, because the generated code replaces it without calling it

`Swipeable` has an example of each.
`slot_name`, `slot_callback` and `no_slot_copy` work as in R3.8.

---

## 9. Conversions

### R9.1 — `_CONVERSION(From, To, expression)`

```cpp
#m4 _CONVERSION(`AdwPage*', `Glib::RefPtr<Page>', `Glib::wrap($3)')
```

`$3` is the value to convert.
For several lines, use `#m4begin` and `#m4end`.

- Types are compared as text: `const Glib::ustring&` and `Glib::ustring` are different.
- `_EQUAL(a, b)` makes two spellings equivalent.
- `return-gchar*` is a returned string that has to be freed, and `const-gchar*` is one that must not be.
- Put a conversion directly above the method that needs it. If several classes need it, put it before the first one.
- For anything longer than an expression, call a helper function (R4.3) and document who owns what.
- For enums, use `_CONV_ENUM(Ns, Enum)` or `_CONV_INCLASS_ENUM(Ns, Class, Enum)`.

### R9.2 — Output parameters use `_INITIALIZATION(CppType&, CType, statement)`

This is a separate table for `{>>}` and `{OUT}`.
`$3` is the C++ parameter, and `$4` is the C value.
The C++ type includes the `&`.

---

## 10. Includes and raw m4

| Macro                              | Where the text goes                                                              |
| ---------------------------------- | -------------------------------------------------------------------------------- |
| `#include` above the `namespace`   | Header                                                                           |
| `_CC_INCLUDE(path)`                | Source file                                                                      |
| `_PINCLUDE(path)`                  | Private header; also called `_PH_INCLUDE`                                        |
| `_CONFIGINCLUDE(path)`             | Top of the header, even before the check for deprecated API                      |
| `#m4 …`, `#m4begin … #m4end`       | Passed to m4 unchanged                                                           |
| `_GTKMMPROC_H_AND_CC(text)`        | Header and source file                                                           |
| `_GTKMMPROC_SIGNAL_H_AND_CC(text)` | Everywhere that a signal needs it, for an `#ifdef` around `_WRAP_SIGNAL`         |

### R10.1 — No apostrophes in macro arguments

Backticks and apostrophes are quotes in m4.
`gmmproc` protects them in normal text, but not after `#m4`.
Also avoid them in `deprecated "…"`.

---

## 11. Enums and errors

### R11.1 — `_WRAP_ENUM(CppName, CName[, <options>])`

The common prefix of the values is removed.
Whether it is a set of flags comes from the defs.

| Option                          | Meaning                                                          |
| ------------------------------- | ---------------------------------------------------------------- |
| `NO_GTYPE`                      | The C enum has no GType                                          |
| `gtype_func <function>`         | The name of the GType function, if it is unusual                 |
| `CONV_TO_INT`                   | The values convert to `int`                                      |
| `s#regex#replacement#`          | Renames values, after the prefix is removed                      |
| `decl_prefix`, `newin`, `deprecated` | Prefix for the declaration, version, deprecation            |

Put it in the namespace, or in the public part of a class.

### R11.1a — Write `Class::Enum` in return types and properties

An enum that belongs to one class is nested in it, without the words that both names share: `AdwToolbarStyle` in `ToolbarView` becomes `ToolbarView::Style`.
Parameters can use `Style`.
Return types and `_WRAP_PROPERTY` are repeated outside the class, so they need `ToolbarView::Style`.

### R11.2 — `_WRAP_ENUM_DOCS_ONLY(CppName, CName)`

Adds the documentation to an enum that you declare by hand.

### R11.3 — `_WRAP_GERROR(CppName, CName, DOMAIN_PREFIX)`

Creates an exception class with a nested `enum Code`.
Use it for every C error domain.

---

## 12. Struct fields and comparison

These are for boxed, opaque and generic classes.
The field macros accept `deprecated` as a fifth argument.

| Macro                                                        | Generates                                     |
| ------------------------------------------------------------ | --------------------------------------------- |
| `_MEMBER_GET`, `_MEMBER_SET` `(cpp, c_field, CppType, CType)` | Access to a value                             |
| `_MEMBER_GET_PTR`, `_MEMBER_SET_PTR`                         | Access to a pointer                           |
| `_MEMBER_GET_GOBJECT`, `_MEMBER_SET_GOBJECT`                 | Access to an object, including its references |
| `_MEMBER_SET_STR`                                            | Setter for a string, which is copied          |
| `_WRAP_EQUAL(c_function)`                                    | `==` and `!=`                                 |
| `_WRAP_COMPARE(c_function)`                                  | `<`, `>`, `<=` and `>=`                       |
| `_WRAP_EQUAL_AND_COMPARE(c_equal, c_compare)`                | All of them                                   |

The comparison macros need `unconst` if the C function takes non-`const` pointers.

---

## 13. Checklist

1. Look at the C header: what is the parent, is the type final (R1.2), and which interfaces does it implement (R1.4)?
2. Copy the [skeleton](#2-file-skeleton) and choose the [class macro](#1-the-class-macro).
3. Wrap the enums (R11.1).
4. For each C function, use `_WRAP_METHOD`. If that is not possible, write it by hand (R4.1). If that is not possible either, use `_IGNORE` (R4.4).
5. Do the same for properties and signals. Decide on `no_default_handler` for each signal (R7.1).
6. Add missing conversions (R9.1) and includes (R2.3).
7. Add `newin` and `deprecated`.
8. Build the project and check that
   - no generated header contains `gtkmmproc error`;
   - no `Incorrect number of arguments` or `No conversion from` is printed;
   - nothing in this file is listed as unwrapped (R0.5).
