/*
 * Copyright (C) 2019 Purism SPC
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */

#include <glib.h>
#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

static void test_adw_view_switcher_policy() {
  Adw::ViewSwitcher view_switcher;

  g_assert_true(view_switcher.get_policy() == Adw::ViewSwitcher::Policy::NARROW);

  view_switcher.set_policy(Adw::ViewSwitcher::Policy::WIDE);
  g_assert_true(view_switcher.get_policy() == Adw::ViewSwitcher::Policy::WIDE);

  view_switcher.set_policy(Adw::ViewSwitcher::Policy::NARROW);
  g_assert_true(view_switcher.get_policy() == Adw::ViewSwitcher::Policy::NARROW);
}

static void test_adw_view_switcher_stack() {
  Adw::ViewSwitcher view_switcher;
  Adw::ViewStack* view_stack = Gtk::make_managed<Adw::ViewStack>();

  g_assert_true(view_switcher.get_stack() == nullptr);

  view_switcher.set_stack(view_stack);
  g_assert_true(view_switcher.get_stack() == view_stack);

  view_switcher.set_stack(nullptr);
  g_assert_true(view_switcher.get_stack() == nullptr);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/ViewSwitcher/policy", test_adw_view_switcher_policy);
  g_test_add_func("/Adwaita/ViewSwitcher/stack", test_adw_view_switcher_stack);

  return g_test_run();
}
