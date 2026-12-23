/*
 * Copyright (C) 2024 GNOME Foundation Inc.
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * Author: Alice Mikhaylenko <alicem@gnome.org>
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

static void test_adw_bottom_sheet_content() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_content().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Gtk::Widget* widget = sheet.get_property<Gtk::Widget*>("content");
  g_assert_null(widget);

  sheet.set_content(nullptr);
  g_assert_true(notified == 0);

  widget = Gtk::make_managed<Gtk::Button>();
  sheet.set_content(widget);
  g_assert_true(sheet.get_content() == widget);
  g_assert_true(notified == 1);

  sheet.set_property<Gtk::Widget*>("content", nullptr);
  g_assert_null(sheet.get_content());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_sheet() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_sheet().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Gtk::Widget* widget = sheet.get_property<Gtk::Widget*>("sheet");
  g_assert_null(widget);

  sheet.set_sheet(nullptr);
  g_assert_true(notified == 0);

  widget = Gtk::make_managed<Gtk::Button>();
  sheet.set_sheet(widget);
  g_assert_true(sheet.get_sheet() == widget);
  g_assert_true(notified == 1);

  sheet.set_property<Gtk::Widget*>("sheet", nullptr);
  g_assert_null(sheet.get_sheet());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_bottom_bar() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_bottom_bar().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Gtk::Widget* widget = sheet.get_property<Gtk::Widget*>("bottom-bar");
  g_assert_null(widget);

  sheet.set_bottom_bar(nullptr);
  g_assert_true(notified == 0);

  widget = Gtk::make_managed<Gtk::Button>();
  sheet.set_bottom_bar(widget);
  g_assert_true(sheet.get_bottom_bar() == widget);
  g_assert_true(notified == 1);

  sheet.set_property<Gtk::Widget*>("bottom-bar", nullptr);
  g_assert_null(sheet.get_bottom_bar());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_open() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_open().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_false(sheet.get_property<bool>("open"));

  sheet.set_open(false);
  g_assert_true(notified == 0);

  sheet.set_open(true);
  g_assert_true(sheet.get_open());
  g_assert_true(notified == 1);

  sheet.set_property<bool>("open", false);
  g_assert_false(sheet.get_open());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_align() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_align().signal_changed().connect(sigc::ptr_fun(notify_cb));

  float align = sheet.get_property<float>("align");
  g_assert_cmpfloat_with_epsilon(align, 0.5, 0.005);

  sheet.set_align(0.5);
  g_assert_true(notified == 0);

  sheet.set_align(1);
  g_assert_cmpfloat_with_epsilon(sheet.get_align(), 1, 0.005);
  g_assert_true(notified == 1);

  sheet.set_property<float>("align", 0);
  g_assert_cmpfloat_with_epsilon(sheet.get_align(), 0, 0.005);
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_full_width() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_full_width().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(sheet.get_property<bool>("full-width"));

  sheet.set_full_width(true);
  g_assert_true(notified == 0);

  sheet.set_full_width(false);
  g_assert_false(sheet.get_full_width());
  g_assert_true(notified == 1);

  sheet.set_property<bool>("full-width", true);
  g_assert_true(sheet.get_full_width());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_show_drag_handle() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_show_drag_handle().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(sheet.get_property<bool>("show-drag-handle"));

  sheet.set_show_drag_handle(true);
  g_assert_true(notified == 0);

  sheet.set_show_drag_handle(false);
  g_assert_false(sheet.get_show_drag_handle());
  g_assert_true(notified == 1);

  sheet.set_property<bool>("show-drag-handle", true);
  g_assert_true(sheet.get_show_drag_handle());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_modal() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_modal().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(sheet.get_property<bool>("modal"));

  sheet.set_modal(true);
  g_assert_true(notified == 0);

  sheet.set_modal(false);
  g_assert_false(sheet.get_modal());
  g_assert_true(notified == 1);

  sheet.set_property<bool>("modal", true);
  g_assert_true(sheet.get_modal());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_can_open() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_can_open().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(sheet.get_property<bool>("can-open"));

  sheet.set_can_open(true);
  g_assert_true(notified == 0);

  sheet.set_can_open(false);
  g_assert_false(sheet.get_can_open());
  g_assert_true(notified == 1);

  sheet.set_property<bool>("can-open", true);
  g_assert_true(sheet.get_can_open());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_can_close() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_can_close().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(sheet.get_property<bool>("can-close"));

  sheet.set_can_close(true);
  g_assert_true(notified == 0);

  sheet.set_can_close(false);
  g_assert_false(sheet.get_can_close());
  g_assert_true(notified == 1);

  sheet.set_property<bool>("can-close", true);
  g_assert_true(sheet.get_can_close());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_reveal_bottom_bar() {
  Adw::BottomSheet sheet;

  notified = 0;
  sheet.property_reveal_bottom_bar().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(sheet.get_property<bool>("reveal-bottom-bar"));

  sheet.set_reveal_bottom_bar(true);
  g_assert_true(notified == 0);

  sheet.set_reveal_bottom_bar(false);
  g_assert_false(sheet.get_reveal_bottom_bar());
  g_assert_true(notified == 1);

  sheet.set_property<bool>("reveal-bottom-bar", true);
  g_assert_true(sheet.get_reveal_bottom_bar());
  g_assert_true(notified == 2);
}

static void test_adw_bottom_sheet_close_attempt() {
  Adw::BottomSheet sheet;

  int close_attempt_count = 0;
  sheet.signal_close_attempt().connect([&close_attempt_count]() { close_attempt_count++; });

  g_signal_emit_by_name(sheet.gobj(), "close-attempt");
  g_assert_true(close_attempt_count == 1);
}

static void test_adw_bottom_sheet_heights() {
  Adw::BottomSheet sheet;

  // Read-only, but should be well-defined even with no sheet/bottom bar set.
  g_assert_true(sheet.get_sheet_height() >= 0);
  g_assert_true(sheet.get_bottom_bar_height() >= 0);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/BottomSheet/content", test_adw_bottom_sheet_content);
  g_test_add_func("/Adwaita/BottomSheet/sheet", test_adw_bottom_sheet_sheet);
  g_test_add_func("/Adwaita/BottomSheet/bottom_bar", test_adw_bottom_sheet_bottom_bar);
  g_test_add_func("/Adwaita/BottomSheet/open", test_adw_bottom_sheet_open);
  g_test_add_func("/Adwaita/BottomSheet/align", test_adw_bottom_sheet_align);
  g_test_add_func("/Adwaita/BottomSheet/full_width", test_adw_bottom_sheet_full_width);
  g_test_add_func("/Adwaita/BottomSheet/show_drag_handle", test_adw_bottom_sheet_show_drag_handle);
  g_test_add_func("/Adwaita/BottomSheet/modal", test_adw_bottom_sheet_modal);
  g_test_add_func("/Adwaita/BottomSheet/can_open", test_adw_bottom_sheet_can_open);
  g_test_add_func("/Adwaita/BottomSheet/can_close", test_adw_bottom_sheet_can_close);
  g_test_add_func("/Adwaita/BottomSheet/reveal_bottom_bar",
                  test_adw_bottom_sheet_reveal_bottom_bar);
  g_test_add_func("/Adwaita/BottomSheet/close_attempt", test_adw_bottom_sheet_close_attempt);
  g_test_add_func("/Adwaita/BottomSheet/heights", test_adw_bottom_sheet_heights);

  return g_test_run();
}
