dnl Copyright (c) 2019 Roger Ferrer <rofirrim@gmail.com>,
dnl               2026 Kurt Böhm  <kurbo96@gmail.com>
dnl This file is part of libadwaitamm.

dnl ============================================================================
dnl Generic base conversions
dnl ============================================================================

_CONVERSION(`Glib::Object&', `GObject*', `($3).gobj()')

_CONVERSION(`gpointer', `Glib::RefPtr<Glib::ObjectBase>', `Glib::make_refptr_for_instance<Glib::ObjectBase>(Glib::wrap_auto(G_OBJECT($3)))')

_CONVERSION(`const Glib::RefPtr<Gtk::Application>&', `GtkApplication*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`GdkRGBA*', `Gdk::RGBA', `Gdk::RGBA($3)')

_CONVERSION(`const char* const*', `std::vector<Glib::ustring>', `Glib::ArrayHandler<Glib::ustring>::array_to_vector($3, Glib::OWNERSHIP_NONE)')
_CONVERSION(`const std::vector<Glib::ustring>&', `const char**', `Glib::ArrayHandler<Glib::ustring>::vector_to_array($3).data()')

_CONVERSION(`const std::vector<GType>&', `GType*', `Glib::ArrayHandler<GType>::vector_to_array($3).data()')

dnl libadwaita's GValue-carrying signals (e.g. Adw::Sidebar::signal_drop())
dnl declare their "value" parameter as a plain (non-const) GValue*, unlike
dnl the "const GValue*'/`Glib::ValueBase&'" combinations glibmm registers.
_CONVERSION(`GValue*', `const Glib::ValueBase&', `*reinterpret_cast<const Glib::ValueBase*>($3)')

dnl Out-parameters of a fundamental type in a libadwaita signal (e.g.
dnl AdwSpinRow::input's `gdouble *new_value') come through get_defs() typed
dnl as plain "gpointer" rather than "gdouble*" -- unlike gtkmm's own
dnl GtkSpinButton::input, whose signals.defs entry keeps the real "gdouble*"
dnl (already covered by gtkmm's own `double*'/`double&' conversion). Only
dnl `double&' is needed so far; extend with the same pattern (a different
dnl reinterpret_cast target type) if another signal needs a different
dnl fundamental out-parameter type.
_CONVERSION(`gpointer', `double&', `*reinterpret_cast<double*>($3)')

_CONVERSION(`GBindingFlags', `Glib::Binding::Flags', `static_cast<Glib::Binding::Flags>($3)')
_CONVERSION(`Glib::Binding::Flags', `GBindingFlags', `static_cast<GBindingFlags>($3)')


dnl ============================================================================
dnl Gtk expression/factory/model/widgets
dnl ============================================================================

_CONVERSION(`const Glib::RefPtr<Gtk::Expression<Glib::ustring>>&', `GtkExpression*', `(($3) ? ($3)->gobj() : nullptr)')
_CONVERSION(`GtkExpression*', `Glib::RefPtr<Gtk::Expression<Glib::ustring>>', `Glib::wrap<Glib::ustring>($3)')

_CONVERSION(`const Glib::RefPtr<Gtk::ListItemFactory>&', `GtkListItemFactory*', __CONVERT_REFPTR_TO_P)
_CONVERSION(`GtkListItemFactory*', `Glib::RefPtr<Gtk::ListItemFactory>', `Glib::wrap($3)')

_CONVERSION(`GtkAdjustment*', `Glib::RefPtr<Gtk::Adjustment>', __RP2P)
_CONVERSION(`const Glib::RefPtr<Gtk::Adjustment>&', `GtkAdjustment*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`GtkFilter*', `Glib::RefPtr<Gtk::Filter>', __RP2P)
_CONVERSION(`const Glib::RefPtr<Gtk::Filter>&', `GtkFilter*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`GtkPopover*', `Gtk::Popover*', __RP2P)
_CONVERSION(`Gtk::Popover*', `GtkPopover*', __FP2P)

_CONVERSION(`GtkSelectionModel*', `Glib::RefPtr<Gtk::SelectionModel>', __RP2P)
_CONVERSION(`const Glib::RefPtr<Gtk::SelectionModel>&', `GtkSelectionModel*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`GtkWindow*', `Gtk::Window*', __RP2P)
_CONVERSION(`Gtk::Window*', `GtkWindow*', __FP2P)


dnl ============================================================================
dnl Adw core objects & basic wrappers
dnl ============================================================================

_CONVERSION(`AdwCssClassBinding*', `Glib::RefPtr<CssClassBinding>', __RP2P)

_CONVERSION(`AdwAnimationTarget*', `Glib::RefPtr<AnimationTarget>', __RP2P)
_CONVERSION(`Glib::RefPtr<AnimationTarget>', `AdwAnimationTarget*', __FP2P)
_CONVERSION(`const Glib::RefPtr<AnimationTarget>&', `AdwAnimationTarget*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwBreakpointCondition*', `BreakpointCondition*', __RP2P)
_CONVERSION(`BreakpointCondition*', `AdwBreakpointCondition*', __FP2P)
_CONVERSION(`BreakpointCondition', `AdwBreakpointCondition*', `($3).steal()')
_CONVERSION(`AdwBreakpointCondition*', `BreakpointCondition', `Glib::wrap($3, true)')

_CONVERSION(`AdwBreakpoint*', `Glib::RefPtr<Breakpoint>', __RP2P)
_CONVERSION(`const Glib::RefPtr<Breakpoint>&', `AdwBreakpoint*', __CONVERT_REFPTR_TO_P($3))
_CONVERSION(`Adw::Breakpoint*', `AdwBreakpoint*', __FP2P)
_CONVERSION(`Adw::Breakpoint&', `AdwBreakpoint*', `($3).gobj()')


dnl ============================================================================
dnl Adw widgets and pages
dnl ============================================================================

_CONVERSION(`AdwBanner*', `Banner*', __RP2P)
_CONVERSION(`Banner*', `AdwBanner*', __FP2P)
_CONVERSION(`AdwBanner*', `Banner&', `*Glib::wrap($3)')
_CONVERSION(`AdwBanner*', `const Banner&', `*Glib::wrap($3)')

_CONVERSION(`AdwCarousel*', `Carousel*', __RP2P)
_CONVERSION(`Carousel*', `AdwCarousel*', __FP2P)
_CONVERSION(`AdwCarousel*', `Carousel&', `*Glib::wrap($3)')
_CONVERSION(`AdwCarousel*', `const Carousel&', `*Glib::wrap($3)')

_CONVERSION(`AdwDialog*', `Dialog*', __RP2P)
_CONVERSION(`Dialog*', `AdwDialog*', __FP2P)
_CONVERSION(`AdwDialog*', `Dialog&', `*Glib::wrap($3)')
_CONVERSION(`AdwDialog*', `const Dialog&', `*Glib::wrap($3)')

_CONVERSION(`AdwLayout*', `Layout*', __RP2P)
_CONVERSION(`Layout*', `AdwLayout*', __FP2P)
_CONVERSION(`AdwLayout*', `Glib::RefPtr<Layout>', __RP2P)
_CONVERSION(`const Glib::RefPtr<Layout>&', `AdwLayout*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwLeafletPage*', `Glib::RefPtr<LeafletPage>', __RP2P)
_CONVERSION(`const Glib::RefPtr<LeafletPage>&', `AdwLeafletPage*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwNavigationPage*', `NavigationPage*', __RP2P)
_CONVERSION(`NavigationPage*', `AdwNavigationPage*', __FP2P)
_CONVERSION(`AdwNavigationPage*', `NavigationPage&', `*Glib::wrap($3)')
_CONVERSION(`AdwNavigationPage*', `const NavigationPage&', `*Glib::wrap($3)')
_CONVERSION(`NavigationPage&', `AdwNavigationPage*', `($3).gobj()')

_CONVERSION(`AdwPreferencesGroup*', `PreferencesGroup*', __RP2P)
_CONVERSION(`PreferencesGroup*', `AdwPreferencesGroup*', __FP2P)
_CONVERSION(`AdwPreferencesGroup*', `PreferencesGroup&', `*Glib::wrap($3)')
_CONVERSION(`AdwPreferencesGroup*', `const PreferencesGroup&', `*Glib::wrap($3)')
_CONVERSION(`PreferencesGroup&', `AdwPreferencesGroup*', `($3).gobj()')

_CONVERSION(`AdwPreferencesPage*', `PreferencesPage*', __RP2P)
_CONVERSION(`PreferencesPage*', `AdwPreferencesPage*', __FP2P)
_CONVERSION(`AdwPreferencesPage*', `PreferencesPage&', `*Glib::wrap($3)')
_CONVERSION(`AdwPreferencesPage*', `const PreferencesPage&', `*Glib::wrap($3)')
_CONVERSION(`PreferencesPage&', `AdwPreferencesPage*', `($3).gobj()')

_CONVERSION(`AdwShortcutsItem*', `Glib::RefPtr<ShortcutsItem>', __RP2P)
_CONVERSION(`const Glib::RefPtr<ShortcutsItem>&', `AdwShortcutsItem*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwShortcutsSection*', `Glib::RefPtr<ShortcutsSection>', __RP2P)
_CONVERSION(`const Glib::RefPtr<ShortcutsSection>&', `AdwShortcutsSection*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwSidebar*', `Sidebar*', __RP2P)
_CONVERSION(`AdwSidebar*', `Sidebar&', `*Glib::wrap($3)')
_CONVERSION(`AdwSidebar*', `const Sidebar&', `*Glib::wrap($3)')

_CONVERSION(`AdwSidebarItem*', `Glib::RefPtr<SidebarItem>', __RP2P)
_CONVERSION(`AdwSidebarItem*', `const Glib::RefPtr<SidebarItem>&', __RP2P)
_CONVERSION(`const Glib::RefPtr<SidebarItem>&', `AdwSidebarItem*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwSidebarSection*', `Glib::RefPtr<SidebarSection>', __RP2P)
_CONVERSION(`const Glib::RefPtr<SidebarSection>&', `AdwSidebarSection*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwSpringParams*', `Glib::RefPtr<SpringParams>', __RP2P)
_CONVERSION(`const Glib::RefPtr<SpringParams>&', `AdwSpringParams*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwSqueezerPage*', `Glib::RefPtr<SqueezerPage>', __RP2P)
_CONVERSION(`const Glib::RefPtr<SqueezerPage>&', `AdwSqueezerPage*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwStyleManager*', `Glib::RefPtr<StyleManager>', __RP2P)

_CONVERSION(`AdwSwipeable*', `Glib::RefPtr<Swipeable>', __RP2P)
_CONVERSION(`const Glib::RefPtr<Swipeable>&', `AdwSwipeable*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`TabPage*', `AdwTabPage*', __FP2P)
_CONVERSION(`AdwTabPage*', `Glib::RefPtr<TabPage>', __RP2P)
_CONVERSION(`AdwTabPage*', `const Glib::RefPtr<TabPage>&', __RP2P)
_CONVERSION(`Glib::RefPtr<TabPage>', `AdwTabPage*', __CONVERT_REFPTR_TO_P($3))
_CONVERSION(`const Glib::RefPtr<TabPage>&', `AdwTabPage*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwTabView*', `TabView*', __RP2P)
_CONVERSION(`TabView*', `AdwTabView*', __FP2P)
_CONVERSION(`const TabView*', `AdwTabView*', __FP2P)
_CONVERSION(`AdwTabView*', `TabView&', `*Glib::wrap($3)')
_CONVERSION(`AdwTabView*', `const TabView&', `*Glib::wrap($3)')
_CONVERSION(`TabView&', `AdwTabView*', `($3).gobj()')

_CONVERSION(`AdwToast*', `Toast*', __RP2P)
_CONVERSION(`Toast*', `AdwToast*', __FP2P)
dnl All current wrappers of `AdwToast*'-taking functions (add_toast() on
dnl ToastOverlay, PreferencesWindow and PreferencesDialog) consume the
dnl reference they're passed, unlike the usual transfer-none C functions
dnl this conversion would otherwise imply. Add a reference here so the
dnl Glib::RefPtr<Toast> keeps its own, instead of the two later racing to
dnl unref the same object.
_CONVERSION(`const Glib::RefPtr<Toast>&', `AdwToast*', `static_cast<AdwToast*>(g_object_ref(($3)->gobj()))')

_CONVERSION(`AdwToggle*', `Glib::RefPtr<Toggle>', __RP2P)
_CONVERSION(`Toggle*', `AdwToggle*', __FP2P)
_CONVERSION(`const Glib::RefPtr<Toggle>&', `AdwToggle*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwViewStack*', `ViewStack*', __RP2P)
_CONVERSION(`ViewStack*', `AdwViewStack*', __FP2P)
_CONVERSION(`AdwViewStack*', `Glib::RefPtr<ViewStack>', __RP2P)
_CONVERSION(`const Glib::RefPtr<ViewStack>&', `AdwViewStack*', __CONVERT_REFPTR_TO_P($3))
_CONVERSION(`AdwViewStack*', `ViewStack&', `*Glib::wrap($3)')
_CONVERSION(`AdwViewStack*', `const ViewStack&', `*Glib::wrap($3)')

_CONVERSION(`AdwViewStackPage*', `Glib::RefPtr<ViewStackPage>', __RP2P)
_CONVERSION(`const Glib::RefPtr<ViewStackPage>&', `AdwViewStackPage*', __CONVERT_REFPTR_TO_P($3))

_CONVERSION(`AdwWindow*', `Glib::RefPtr<Window>', __RP2P)


dnl ============================================================================
dnl Enum conversions
dnl ============================================================================

_CONV_ENUM(Adw, AccentColor)
_CONV_ENUM(Adw, CenteringPolicy)
_CONV_ENUM(Adw, ColorScheme)
_CONV_ENUM(Adw, Easing)
_CONV_ENUM(Adw, FoldThresholdPolicy)
_CONV_ENUM(Adw, JustifyMode)
_CONV_ENUM(Adw, LengthUnit)
_CONV_ENUM(Adw, NavigationDirection)
_CONV_ENUM(Adw, PackDirection)
_CONV_ENUM(Adw, ResponseAppearance)
_CONV_ENUM(Adw, WrapPolicy)

_CONV_INCLASS_ENUM(Adw, Animation, State)
_CONV_INCLASS_ENUM(Adw, AlertDialog, ResponseAppearance, AdwResponseAppearance)
_CONV_INCLASS_ENUM(Adw, Banner, ButtonStyle, AdwBannerButtonStyle)
_CONV_INCLASS_ENUM(Adw, BreakpointCondition, LengthType)
_CONV_INCLASS_ENUM(Adw, BreakpointCondition, RatioType)
_CONV_INCLASS_ENUM(Adw, Dialog, PresentationMode)
_CONV_INCLASS_ENUM(Adw, Flap, FoldPolicy)
_CONV_INCLASS_ENUM(Adw, Flap, TransitionType)
_CONV_INCLASS_ENUM(Adw, InlineViewSwitcher, DisplayMode)
_CONV_INCLASS_ENUM(Adw, Leaflet, TransitionType)
_CONV_INCLASS_ENUM(Adw, Sidebar, Mode)
_CONV_INCLASS_ENUM(Adw, Squeezer, TransitionType)
_CONV_INCLASS_ENUM(Adw, TabView, Shortcuts)
_CONV_INCLASS_ENUM(Adw, Toast, Priority)
_CONV_INCLASS_ENUM(Adw, ToolbarView, Style, AdwToolbarStyle)
_CONV_INCLASS_ENUM(Adw, ViewSwitcher, Policy)

dnl ============================================================================
dnl Generated conversions
dnl ============================================================================

dnl Written by tools/gir_to_hg.py. Included last on purpose: m4 lets the last
dnl definition of a conversion win, and where the generator and this file
dnl disagree about a type it is the generator that has the ownership
dnl annotation in front of it. Included by name, not by path: m4 resolves
dnl includes against its -I directories, of which this one is the first.
m4_include(`convert_libadwaitamm_generated.m4')
