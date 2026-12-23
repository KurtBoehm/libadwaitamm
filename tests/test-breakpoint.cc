/*
 * Copyright (C) 2023 Purism SPC
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * Author: Alice Mikhaylenko <alice.mikhaylenko@puri.sm>
 * Author: Kurt Böhm <kurbo96@gmail.com>
 */

#include <glib-object.h>
#include <glib.h>
#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init
#include <sigc++/sigc++.h>

int notified;
static void notify_cb() {
  ++notified;
}

int apply_count;
static void on_apply() {
  apply_count++;
}

int unapply_count;
static void on_unapply() {
  unapply_count++;
}

static void test_adw_breakpoint_condition_property() {
  auto condition = Adw::BreakpointCondition::parse("max-width: 400px");
  auto breakpoint = Adw::Breakpoint::create(condition);

  notified = 0;
  breakpoint->property_condition().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(breakpoint->get_condition().to_string() == condition.to_string());

  auto new_condition = Adw::BreakpointCondition::parse("max-width: 200px");
  breakpoint->set_condition(new_condition);
  g_assert_true(notified == 1);
  g_assert_true(breakpoint->get_condition().to_string() == new_condition.to_string());
}

static void test_adw_breakpoint_add_setter() {
  auto condition = Adw::BreakpointCondition::parse("max-width: 400px");
  auto breakpoint = Adw::Breakpoint::create(condition);
  Gtk::Label label;

  Glib::Value<bool> value;
  value.init(Glib::Value<bool>::value_type());
  value.set(false);

  // Just verify this doesn't crash; the setter only takes effect once the
  // breakpoint is added to an AdwBreakpointBin/window and actually applies.
  breakpoint->add_setter(label, "visible", value);
}

static void test_adw_breakpoint_add_setters() {
  auto condition = Adw::BreakpointCondition::parse("max-width: 400px");
  auto breakpoint = Adw::Breakpoint::create(condition);
  Gtk::Label label;
  Gtk::Box box;

  // libadwaita aborts if a value does not match the type of its property.
  breakpoint->add_setters(label, "label", "Text", label, "opacity", 0.5, box, "orientation",
                          Gtk::Orientation::VERTICAL);
  breakpoint->add_setters(label, "visible", false);
}

static void test_adw_breakpoint_signals() {
  auto condition = Adw::BreakpointCondition::parse("max-width: 400px");
  auto breakpoint = Adw::Breakpoint::create(condition);

  apply_count = 0;
  unapply_count = 0;
  breakpoint->signal_apply().connect(sigc::ptr_fun(on_apply));
  breakpoint->signal_unapply().connect(sigc::ptr_fun(on_unapply));

  g_signal_emit_by_name(breakpoint->gobj(), "apply");
  g_assert_true(apply_count == 1);
  g_assert_true(unapply_count == 0);

  g_signal_emit_by_name(breakpoint->gobj(), "unapply");
  g_assert_true(unapply_count == 1);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/Breakpoint/condition_property", test_adw_breakpoint_condition_property);
  g_test_add_func("/Adwaita/Breakpoint/add_setter", test_adw_breakpoint_add_setter);
  g_test_add_func("/Adwaita/Breakpoint/add_setters", test_adw_breakpoint_add_setters);
  g_test_add_func("/Adwaita/Breakpoint/signals", test_adw_breakpoint_signals);

  return g_test_run();
}
