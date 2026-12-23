/*
 * Copyright (C) 2021 Purism SPC
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * Author: Alice Mikhaylenko <alice.mikhaylenko@puri.sm>
 * Author: Kurt Böhm <kurbo96@gmail.com>
 */

#include <glib.h>
#include <glibmm.h>
#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init
#include <sigc++/sigc++.h>

int notified;

static void notify_cb() {
  ++notified;
}

static void test_adw_style_manager_color_scheme() {
  Glib::RefPtr<Adw::StyleManager> manager = Adw::StyleManager::get_default();
  Adw::ColorScheme color_scheme;

  notified = 0;
  sigc::connection conn =
    manager->property_color_scheme().signal_changed().connect(sigc::ptr_fun(notify_cb));

  color_scheme = manager->get_property<Adw::ColorScheme>("color-scheme");
  g_assert_true(color_scheme == Adw::ColorScheme::DEFAULT);
  g_assert_true(notified == 0);

  manager->set_color_scheme(Adw::ColorScheme::DEFAULT);
  g_assert_true(notified == 0);

  manager->set_color_scheme(Adw::ColorScheme::PREFER_DARK);
  color_scheme = manager->get_property<Adw::ColorScheme>("color-scheme");
  g_assert_true(color_scheme == Adw::ColorScheme::PREFER_DARK);
  g_assert_true(notified == 1);

  manager->set_property<Adw::ColorScheme>("color-scheme", Adw::ColorScheme::PREFER_LIGHT);
  g_assert_true(manager->get_color_scheme() == Adw::ColorScheme::PREFER_LIGHT);
  g_assert_true(notified == 2);

  conn.disconnect();
  manager->set_color_scheme(Adw::ColorScheme::DEFAULT);
}

// The C tests for the following functions override the system settings through private API. These
// tests only check what holds for all system settings.

static void test_adw_style_manager_dark() {
  Glib::RefPtr<Adw::StyleManager> manager = Adw::StyleManager::get_default();

  manager->set_color_scheme(Adw::ColorScheme::FORCE_LIGHT);
  g_assert_false(manager->get_dark());

  notified = 0;
  sigc::connection conn =
    manager->property_dark().signal_changed().connect(sigc::ptr_fun(notify_cb));

  manager->set_color_scheme(Adw::ColorScheme::FORCE_DARK);
  g_assert_true(manager->get_dark());
  g_assert_true(manager->get_property<bool>("dark"));
  g_assert_true(notified == 1);

  manager->set_color_scheme(Adw::ColorScheme::FORCE_LIGHT);
  g_assert_false(manager->get_dark());
  g_assert_false(manager->get_property<bool>("dark"));
  g_assert_true(notified == 2);

  conn.disconnect();
  manager->set_color_scheme(Adw::ColorScheme::DEFAULT);
}

static void test_adw_style_manager_high_contrast() {
  Glib::RefPtr<Adw::StyleManager> manager = Adw::StyleManager::get_default();
  bool expected = adw_style_manager_get_high_contrast(adw_style_manager_get_default());

  g_assert_true(manager->get_high_contrast() == expected);
  g_assert_true(manager->get_property<bool>("high-contrast") == expected);
}

static void test_adw_style_manager_system_supports_color_schemes() {
  Glib::RefPtr<Adw::StyleManager> manager = Adw::StyleManager::get_default();
  bool expected =
    adw_style_manager_get_system_supports_color_schemes(adw_style_manager_get_default());

  g_assert_true(manager->get_system_supports_color_schemes() == expected);
  g_assert_true(manager->get_property<bool>("system-supports-color-schemes") == expected);
}

static void test_adw_style_manager_inheritance() {
  Glib::RefPtr<Adw::StyleManager> default_manager = Adw::StyleManager::get_default();
  Glib::RefPtr<Adw::StyleManager> display_manager =
    Adw::StyleManager::get_for_display(Gdk::Display::get_default());

  // The manager of a display follows the default one unless it has a color scheme of its own.
  default_manager->set_color_scheme(Adw::ColorScheme::FORCE_DARK);
  g_assert_true(display_manager->get_color_scheme() == Adw::ColorScheme::DEFAULT);
  g_assert_true(default_manager->get_dark());
  g_assert_true(display_manager->get_dark());

  display_manager->set_color_scheme(Adw::ColorScheme::FORCE_LIGHT);
  g_assert_true(default_manager->get_dark());
  g_assert_false(display_manager->get_dark());

  default_manager->set_color_scheme(Adw::ColorScheme::FORCE_LIGHT);
  display_manager->set_color_scheme(Adw::ColorScheme::DEFAULT);
  g_assert_false(default_manager->get_dark());
  g_assert_false(display_manager->get_dark());

  default_manager->set_color_scheme(Adw::ColorScheme::DEFAULT);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/StyleManager/color_scheme", test_adw_style_manager_color_scheme);
  g_test_add_func("/Adwaita/StyleManager/dark", test_adw_style_manager_dark);
  g_test_add_func("/Adwaita/StyleManager/high_contrast", test_adw_style_manager_high_contrast);
  g_test_add_func("/Adwaita/StyleManager/system_supports_color_schemes",
                  test_adw_style_manager_system_supports_color_schemes);
  g_test_add_func("/Adwaita/StyleManager/inheritance", test_adw_style_manager_inheritance);

  return g_test_run();
}
