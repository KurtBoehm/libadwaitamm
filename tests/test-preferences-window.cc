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

static void test_adw_preferences_window_add_remove() {
  Adw::PreferencesWindow window;
  Adw::PreferencesPage page;

  window.add(page);
  window.remove(page);
}

static void test_adw_preferences_window_add_toast() {
  Adw::PreferencesWindow window;
  auto toast = Adw::Toast::create("Test notification");
  window.add_toast(toast);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/PreferencesWindow/add_remove", test_adw_preferences_window_add_remove);
  g_test_add_func("/Adwaita/PreferencesWindow/add_toast", test_adw_preferences_window_add_toast);

  return g_test_run();
}
