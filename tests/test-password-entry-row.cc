/*
 * Copyright (C) 2022 Purism SPC
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * Author: Alice Mikhaylenko <alice.mikhaylenko@puri.sm>
 * Author: Kurt Böhm <kurbo96@gmail.com>
 */

#include <glib.h>
#include <gtk/gtk.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

static void test_adw_password_entry_row_new() {
  Adw::PasswordEntryRow row;
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/PasswordEntryRow/new", test_adw_password_entry_row_new);

  return g_test_run();
}
