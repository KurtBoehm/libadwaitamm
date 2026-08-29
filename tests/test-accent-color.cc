/*
 * Copyright (C) 2024 Alice Mikhaylenko <alicem@gnome.org>
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */

#include <cmath>

#include <gdkmm.h>
#include <glib.h>
#include <gtk/gtk.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

static inline int rgba_to_hex(const Gdk::RGBA& rgba) {
  return (int)(std::round(rgba.get_red() * 0xff)) << 16 |
         (int)(std::round(rgba.get_green() * 0xff)) << 8 |
         (int)(std::round(rgba.get_blue() * 0xff));
}

static inline Gdk::RGBA hex_to_rgba(int hex) {
  Gdk::RGBA rgba;
  rgba.set_red((float)((hex >> 16) & 0xff) / 0xff);
  rgba.set_green((float)((hex >> 8) & 0xff) / 0xff);
  rgba.set_blue((float)(hex & 0xff) / 0xff);
  rgba.set_alpha(1);
  return rgba;
}

static void test_adw_accent_color_to_rgba() {
  Gdk::RGBA rgba;

  rgba = Adw::to_rgba(Adw::AccentColor::BLUE);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x3584e4);

  rgba = Adw::to_rgba(Adw::AccentColor::TEAL);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x2190a4);

  rgba = Adw::to_rgba(Adw::AccentColor::GREEN);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x3a944a);

  rgba = Adw::to_rgba(Adw::AccentColor::YELLOW);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xc88800);

  rgba = Adw::to_rgba(Adw::AccentColor::ORANGE);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xed5b00);

  rgba = Adw::to_rgba(Adw::AccentColor::RED);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xe62d42);

  rgba = Adw::to_rgba(Adw::AccentColor::PINK);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xd56199);

  rgba = Adw::to_rgba(Adw::AccentColor::PURPLE);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x9141ac);

  rgba = Adw::to_rgba(Adw::AccentColor::SLATE);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x6f8396);
}

static void test_adw_accent_color_to_standalone_rgba() {
  Gdk::RGBA rgba;

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::BLUE, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x0461be);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::TEAL, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x007184);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::GREEN, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x15772e);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::YELLOW, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x905300);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::ORANGE, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xb62200);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::RED, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xc00023);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::PINK, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xa2326c);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::PURPLE, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x8939a4);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::SLATE, false);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x526678);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::BLUE, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x81d0ff);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::TEAL, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x7bdff4);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::GREEN, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0x8de698);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::YELLOW, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xffc057);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::ORANGE, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xff9c5b);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::RED, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xff888c);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::PINK, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xffa0d8);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::PURPLE, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xfba7ff);

  rgba = Adw::to_standalone_rgba(Adw::AccentColor::SLATE, true);
  g_assert_cmphex(rgba_to_hex(rgba), ==, 0xbbd1e5);
}

static void test_adw_accent_color_rgba_to_standalone() {
  Gdk::RGBA rgba = hex_to_rgba(0x3584e4);
  Gdk::RGBA standalone;

  standalone = Adw::rgba_to_standalone(rgba, false);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0x0461be);

  standalone = Adw::rgba_to_standalone(rgba, true);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0x81d0ff);

  rgba = hex_to_rgba(0xffffff);
  standalone = Adw::rgba_to_standalone(rgba, false);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0x636363);
  standalone = Adw::rgba_to_standalone(rgba, true);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0xffffff);

  rgba = hex_to_rgba(0x000000);
  standalone = Adw::rgba_to_standalone(rgba, false);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0x000000);
  standalone = Adw::rgba_to_standalone(rgba, true);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0xcecece);

  rgba = hex_to_rgba(0x959595);
  standalone = Adw::rgba_to_standalone(rgba, false);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0x636363);
  standalone = Adw::rgba_to_standalone(rgba, true);
  g_assert_cmphex(rgba_to_hex(standalone), ==, 0xcecece);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/AccentColor/to_rgba", test_adw_accent_color_to_rgba);
  g_test_add_func("/Adwaita/AccentColor/to_standalone_rgba",
                  test_adw_accent_color_to_standalone_rgba);
  g_test_add_func("/Adwaita/AccentColor/rgba_to_standalone",
                  test_adw_accent_color_rgba_to_standalone);

  return g_test_run();
}
