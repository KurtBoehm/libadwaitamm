/*
 * Copyright (C) 2020 Alice Mikhaylenko <alicem@gnome.org>
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */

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

static void test_adw_carousel_indicator_dots_carousel() {
  Adw::CarouselIndicatorDots dots;
  Adw::Carousel carousel;

  notified = 0;
  dots.property_carousel().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_null(dots.get_carousel());
  g_assert_true(notified == 0);

  dots.set_carousel(&carousel);
  g_assert_true(dots.get_carousel()->gobj() == carousel.gobj());
  g_assert_true(notified == 1);

  // Setting the same carousel again should not notify
  dots.set_carousel(&carousel);
  g_assert_true(notified == 1);

  dots.set_carousel(nullptr);
  g_assert_null(dots.get_carousel());
  g_assert_true(notified == 2);
}

static void test_adw_carousel_indicator_dots_orientation() {
  Adw::CarouselIndicatorDots dots;

  notified = 0;
  dots.property_orientation().signal_changed().connect(sigc::ptr_fun(notify_cb));

  g_assert_true(dots.get_orientation() == Gtk::Orientation::HORIZONTAL);
  dots.set_orientation(Gtk::Orientation::VERTICAL);
  g_assert_true(dots.get_orientation() == Gtk::Orientation::VERTICAL);
  g_assert_true(notified == 1);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/CarouselIndicatorDots/carousel",
                  test_adw_carousel_indicator_dots_carousel);
  g_test_add_func("/Adwaita/CarouselIndicatorDots/orientation",
                  test_adw_carousel_indicator_dots_orientation);
  return g_test_run();
}
