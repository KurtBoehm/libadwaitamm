/*
 * Copyright (C) 2026 Jamie Murphy <jmurphy@gnome.org>
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */

#include <memory>

#include <glib.h>
#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init
#include <sigc++/sigc++.h>

using Adw::CssClassBinding;
using Flags = Glib::Binding::Flags;

static void test_adw_css_class_binding_default() {
  Adw::Bin source, target;

  source.set_visible(false);

  Glib::RefPtr<CssClassBinding> binding = CssClassBinding::bind_property_to_css_class(
    source, "visible", target, "test-class");

  g_assert_true(binding->get_source().get() == &source);
  g_assert_true(binding->get_target() == &target);
  g_assert_true(binding->get_flags() == Glib::Binding::Flags::DEFAULT);
  g_assert_true(binding->get_source_property() == "visible");
  g_assert_true(binding->get_target_css_class() == "test-class");

  source.set_visible(true);
  g_assert_true(target.has_css_class("test-class"));

  source.set_visible(false);
  g_assert_false(target.has_css_class("test-class"));

  binding->unbind();

  source.set_visible(true);
  g_assert_false(target.has_css_class("test-class"));
}

static void test_adw_css_class_binding_multiple_bindings_same_property() {
  Adw::Bin source, target;

  source.set_visible(true);

  CssClassBinding::bind_property_to_css_class(source, "visible", target, "test-class",
                                              Flags::SYNC_CREATE);
  CssClassBinding::bind_property_to_css_class(source, "visible", target, "second-class",
                                              Flags::SYNC_CREATE | Flags::INVERT_BOOLEAN);

  g_assert_true(target.has_css_class("test-class"));
  g_assert_false(target.has_css_class("second-class"));

  source.set_visible(false);
  g_assert_false(target.has_css_class("test-class"));
  g_assert_true(target.has_css_class("second-class"));
}

static bool custom_map_to(const Glib::ValueBase& from_value) {
  g_assert_true(G_VALUE_HOLDS(from_value.gobj(), G_TYPE_DOUBLE));

  return g_value_get_double(from_value.gobj()) < 0.5;
}

static void custom_map_from(bool from_value, Glib::ValueBase& to_value) {
  g_value_set_double(to_value.gobj(), from_value ? 1.0 : 0.0);
}

static void test_adw_css_class_binding_custom_map() {
  // The slot owns a copy of this pointer, so it shows whether the slot was destroyed.
  auto data = std::make_shared<int>();

  {
    Adw::Bin source, target;

    CssClassBinding::bind_property_to_css_class_full(
      source, "opacity", target, "test-class", Flags::DEFAULT,
      [data](const Glib::ValueBase& value) { return custom_map_to(value); });
    g_assert_true(data.use_count() > 1);

    source.set_opacity(0.0);
    g_assert_true(target.has_css_class("test-class"));

    source.set_opacity(1.0);
    g_assert_false(target.has_css_class("test-class"));
  }

  g_assert_true(data.use_count() == 1);
}

static void test_adw_css_class_binding_custom_map_bidirectional() {
  Adw::Bin source, target;

  source.set_opacity(0.0);

  CssClassBinding::bind_property_to_css_class_full(source, "opacity", target, "test-class",
                                                   Flags::BIDIRECTIONAL,
                                                   sigc::ptr_fun(custom_map_to),
                                                   sigc::ptr_fun(custom_map_from));

  target.add_css_class("test-class");
  g_assert_cmpfloat_with_epsilon(source.get_opacity(), 1.0, 0.005);

  target.remove_css_class("test-class");
  g_assert_cmpfloat_with_epsilon(source.get_opacity(), 0.0, 0.005);
}

// The C test uses adw_bind_property_to_css_class_with_closures(). In C++, slots take the place of
// closures.
static void test_adw_css_class_binding_closures() {
  auto data_1 = std::make_shared<int>();
  auto data_2 = std::make_shared<int>();

  {
    Adw::Bin source, target;

    CssClassBinding::bind_property_to_css_class_full(
      source, "opacity", target, "test-class", Flags::DEFAULT,
      [data_1](const Glib::ValueBase& value) { return custom_map_to(value); },
      [data_2](bool value, Glib::ValueBase& property) { custom_map_from(value, property); });

    source.set_opacity(0.0);
    g_assert_true(target.has_css_class("test-class"));

    source.set_opacity(1.0);
    g_assert_false(target.has_css_class("test-class"));
  }

  g_assert_true(data_1.use_count() == 1);
  g_assert_true(data_2.use_count() == 1);
}

static void test_adw_css_class_binding_sync_create() {
  Adw::Bin source, target;

  source.set_visible(true);

  CssClassBinding::bind_property_to_css_class(source, "visible", target, "test-class",
                                              Flags::SYNC_CREATE);

  g_assert_true(target.has_css_class("test-class"));

  source.set_visible(false);
  g_assert_false(target.has_css_class("test-class"));
}

static void test_adw_css_class_binding_invert_boolean() {
  Adw::Bin source, target;

  CssClassBinding::bind_property_to_css_class(source, "visible", target, "test-class",
                                              Flags::INVERT_BOOLEAN);

  g_assert_false(target.has_css_class("test-class"));

  source.set_visible(false);
  g_assert_true(target.has_css_class("test-class"));

  source.set_visible(true);
  g_assert_false(target.has_css_class("test-class"));
}

static void test_adw_css_class_binding_bidirectional() {
  Adw::Bin source, target;

  source.set_visible(false);

  Glib::RefPtr<CssClassBinding> binding = CssClassBinding::bind_property_to_css_class(
    source, "visible", target, "test-class", Flags::BIDIRECTIONAL);

  g_assert_false(target.has_css_class("test-class"));

  source.set_visible(true);
  g_assert_true(target.has_css_class("test-class"));

  target.remove_css_class("test-class");
  g_assert_false(source.get_visible());

  target.add_css_class("test-class");
  g_assert_true(source.get_visible());

  binding->unbind();

  target.remove_css_class("test-class");
  g_assert_true(source.get_visible());
}

// Creates a widget that only C owns. The tests below need this, as gtkmm does not let
// g_object_run_dispose() dispose of widgets that C++ owns.
static Gtk::Widget& make_widget() {
  return *Glib::wrap(GTK_WIDGET(g_object_ref_sink(adw_bin_new())));
}

static void finalize(Gtk::Widget& widget) {
  GtkWidget* object = widget.gobj();
  g_assert_finalize_object(object);
}

// Creates a binding that only C owns, and returns a pointer that is reset once it is finalized.
static std::unique_ptr<gpointer> bind_weak(Gtk::Widget& source, Gtk::Widget& target) {
  auto binding =
    CssClassBinding::bind_property_to_css_class(source, "visible", target, "test-class");
  auto weak = std::make_unique<gpointer>(binding->gobj());
  g_object_add_weak_pointer(G_OBJECT(binding->gobj()), weak.get());
  return weak;
}

static void test_adw_css_class_binding_same_object() {
  Gtk::Widget& source = make_widget();

  source.set_visible(false);

  auto binding = bind_weak(source, source);

  g_assert_false(source.has_css_class("test-class"));

  source.set_visible(true);
  g_assert_true(source.has_css_class("test-class"));

  source.set_visible(false);
  g_assert_false(source.has_css_class("test-class"));

  finalize(source);
  g_assert_null(*binding);
}

static void test_adw_css_class_binding_unbind() {
  Gtk::Widget& source = make_widget();
  Gtk::Widget& target = make_widget();

  source.set_visible(false);

  auto binding = bind_weak(source, target);

  source.set_visible(true);
  g_assert_true(target.has_css_class("test-class"));

  source.set_visible(false);
  g_assert_false(target.has_css_class("test-class"));

  Glib::wrap(ADW_CSS_CLASS_BINDING(*binding), true)->unbind();
  g_assert_null(*binding);

  source.set_visible(true);
  g_assert_false(target.has_css_class("test-class"));

  finalize(source);
  finalize(target);
}

static void test_adw_css_class_binding_unbind_same_object() {
  Gtk::Widget& source = make_widget();

  source.set_visible(false);

  auto binding = bind_weak(source, source);

  source.set_visible(true);
  g_assert_true(source.has_css_class("test-class"));

  source.set_visible(false);
  g_assert_false(source.has_css_class("test-class"));

  Glib::wrap(ADW_CSS_CLASS_BINDING(*binding), true)->unbind();
  g_assert_null(*binding);

  finalize(source);
}

static void test_adw_css_class_binding_unbind_weak_ref() {
  // Source, then target
  {
    Gtk::Widget& source = make_widget();
    Gtk::Widget& target = make_widget();
    auto binding = bind_weak(source, target);

    g_assert_nonnull(*binding);
    finalize(source);
    g_assert_null(*binding);
    finalize(target);
    g_assert_null(*binding);
  }

  // Target, then source
  {
    Gtk::Widget& source = make_widget();
    Gtk::Widget& target = make_widget();
    auto binding = bind_weak(source, target);

    g_assert_nonnull(*binding);
    finalize(target);
    g_assert_null(*binding);
    finalize(source);
    g_assert_null(*binding);
  }

  // Same object
  {
    Gtk::Widget& source = make_widget();
    auto binding = bind_weak(source, source);

    g_assert_nonnull(*binding);
    finalize(source);
    g_assert_null(*binding);
  }
}

static void test_adw_css_class_binding_unbind_multiple_calls() {
  Gtk::Widget& source = make_widget();
  Gtk::Widget& target = make_widget();

  source.set_visible(false);

  auto weak = bind_weak(source, target);
  Glib::RefPtr<CssClassBinding> binding = Glib::wrap(ADW_CSS_CLASS_BINDING(*weak), true);
  g_assert_nonnull(*weak);

  for (int i = 0; i < 50; i++) {
    binding->unbind();
    g_assert_nonnull(*weak);
  }

  source.set_visible(true);
  g_assert_false(target.has_css_class("test-class"));

  binding->unbind();
  binding.reset();
  g_assert_null(*weak);

  finalize(source);
  finalize(target);
}

static void test_adw_css_class_binding_dispose_source() {
  Gtk::Widget& source = make_widget();
  Gtk::Widget& target = make_widget();
  auto binding = bind_weak(source, target);

  g_object_run_dispose(G_OBJECT(source.gobj()));
  g_assert_null(*binding);

  finalize(target);
  finalize(source);
}

static void test_adw_css_class_binding_dispose_target() {
  Gtk::Widget& source = make_widget();
  Gtk::Widget& target = make_widget();
  auto binding = bind_weak(source, target);

  g_object_run_dispose(G_OBJECT(target.gobj()));
  g_assert_null(*binding);

  finalize(target);
  finalize(source);
}

static void test_adw_css_class_binding_invalid_property_type() {
  Adw::Bin source, target;

  g_test_expect_message(ADW_LOG_DOMAIN, G_LOG_LEVEL_CRITICAL,
                        "*default mapping functions*boolean*double*");

  Glib::RefPtr<CssClassBinding> binding =
    CssClassBinding::bind_property_to_css_class(source, "opacity", target, "test-class");

  g_assert_true(binding == nullptr);

  g_test_assert_expected_messages();
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/CssClassBinding/default", test_adw_css_class_binding_default);
  g_test_add_func("/Adwaita/CssClassBinding/multiple-bindings-same-property",
                  test_adw_css_class_binding_multiple_bindings_same_property);
  g_test_add_func("/Adwaita/CssClassBinding/custom-map", test_adw_css_class_binding_custom_map);
  g_test_add_func("/Adwaita/CssClassBinding/custom-map-bidirectional",
                  test_adw_css_class_binding_custom_map_bidirectional);
  g_test_add_func("/Adwaita/CssClassBinding/closures", test_adw_css_class_binding_closures);
  g_test_add_func("/Adwaita/CssClassBinding/sync-create", test_adw_css_class_binding_sync_create);
  g_test_add_func("/Adwaita/CssClassBinding/invert-boolean",
                  test_adw_css_class_binding_invert_boolean);
  g_test_add_func("/Adwaita/CssClassBinding/bidirectional",
                  test_adw_css_class_binding_bidirectional);
  g_test_add_func("/Adwaita/CssClassBinding/same-object", test_adw_css_class_binding_same_object);
  g_test_add_func("/Adwaita/CssClassBinding/unbind", test_adw_css_class_binding_unbind);
  g_test_add_func("/Adwaita/CssClassBinding/unbind-same-object",
                  test_adw_css_class_binding_unbind_same_object);
  g_test_add_func("/Adwaita/CssClassBinding/unbind-weak-ref",
                  test_adw_css_class_binding_unbind_weak_ref);
  g_test_add_func("/Adwaita/CssClassBinding/unbind-multiple-calls",
                  test_adw_css_class_binding_unbind_multiple_calls);
  g_test_add_func("/Adwaita/CssClassBinding/dispose-source",
                  test_adw_css_class_binding_dispose_source);
  g_test_add_func("/Adwaita/CssClassBinding/dispose-target",
                  test_adw_css_class_binding_dispose_target);
  g_test_add_func("/Adwaita/CssClassBinding/invalid-property-type",
                  test_adw_css_class_binding_invalid_property_type);

  return g_test_run();
}
