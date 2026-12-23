/*
 * Copyright (C) 2019 Purism SPC
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */

#include <glib.h>
#include <gtk/gtk.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

static void test_adw_preferences_page_add_remove() {
  Adw::PreferencesPage page;
  Adw::PreferencesGroup group;

  page.add(group);
  page.remove(group);
}

static void test_adw_preferences_page_title() {
  Adw::PreferencesPage page;

  g_assert_true(page.get_title() == "");

  page.set_title("Dummy title");
  g_assert_true(page.get_title() == "Dummy title");

  page.set_title("<b>Dummy title</b>");
  g_assert_true(page.get_title() == "<b>Dummy title</b>");

  page.set_title("");
  g_assert_true(page.get_title() == "");
}

static void test_adw_preferences_page_icon_name() {
  Adw::PreferencesPage page;

  g_assert_true(page.get_icon_name() == "");

  page.set_icon_name("dummy-icon-name");
  g_assert_true(page.get_icon_name() == "dummy-icon-name");

  page.set_icon_name("");
  g_assert_true(page.get_icon_name() == "");
}

static void test_adw_preferences_page_description() {
  Adw::PreferencesPage page;

  g_assert_true(page.get_description() == "");

  page.set_description("Dummy description");
  g_assert_true(page.get_description() == "Dummy description");

  page.set_description("<b>Dummy description</b>");
  g_assert_true(page.get_description() == "<b>Dummy description</b>");

  page.set_description("");
  g_assert_true(page.get_description() == "");
}

static void test_adw_preferences_page_use_underline() {
  Adw::PreferencesPage page;

  g_assert_false(page.get_use_underline());

  page.set_use_underline(true);
  g_assert_true(page.get_use_underline());

  page.set_use_underline(false);
  g_assert_false(page.get_use_underline());
}

static void test_adw_preferences_page_description_center() {
  Adw::PreferencesPage page;

  g_assert_false(page.get_description_centered());

  page.set_description_centered(true);
  g_assert_true(page.get_description_centered());
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/PreferencesPage/add_remove", test_adw_preferences_page_add_remove);
  g_test_add_func("/Adwaita/PreferencesPage/title", test_adw_preferences_page_title);
  g_test_add_func("/Adwaita/PreferencesPage/icon_name", test_adw_preferences_page_icon_name);
  g_test_add_func("/Adwaita/PreferencesPage/description", test_adw_preferences_page_description);
  g_test_add_func("/Adwaita/PreferencesPage/use_underline",
                  test_adw_preferences_page_use_underline);
  g_test_add_func("/Adwaita/PreferencesPage/description_center",
                  test_adw_preferences_page_description_center);

  return g_test_run();
}
