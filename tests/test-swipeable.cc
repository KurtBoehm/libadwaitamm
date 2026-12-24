/*
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */

// Tests that C++ classes can implement Adw::Swipeable. libadwaita has no C test for this.

#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

#include <vector>

namespace {
/** Overrides all virtual functions. */
class CustomSwipeable : public Adw::Swipeable, public Gtk::Widget {
public:
  CustomSwipeable() : Glib::ObjectBase("TestCustomSwipeable") {}

protected:
  double get_distance_vfunc() const override {
    return 300;
  }
  std::vector<double> get_snap_points_vfunc() const override {
    return {0, 0.5, 1};
  }
  double get_progress_vfunc() const override {
    return 0.25;
  }
  double get_cancel_progress_vfunc() const override {
    return 1;
  }
  Gdk::Rectangle get_swipe_area_vfunc(Adw::NavigationDirection navigation_direction,
                                      bool is_drag) const override {
    const bool is_back = navigation_direction == Adw::NavigationDirection::BACK;
    return Gdk::Rectangle(is_back ? 1 : 2, is_drag ? 3 : 4, 50, 60);
  }
};

/** Overrides nothing. */
class DefaultSwipeable : public Adw::Swipeable, public Gtk::Widget {
public:
  DefaultSwipeable() : Glib::ObjectBase("TestDefaultSwipeable") {}
};
} // anonymous namespace

static void check_area(const Gdk::Rectangle& area, int x, int y, int width, int height) {
  g_assert_cmpint(area.get_x(), ==, x);
  g_assert_cmpint(area.get_y(), ==, y);
  g_assert_cmpint(area.get_width(), ==, width);
  g_assert_cmpint(area.get_height(), ==, height);
}

static void test_adw_swipeable_custom() {
  CustomSwipeable widget;
  // These methods call the C functions, which call the overrides.
  const Adw::Swipeable& swipeable = widget;

  g_assert_true(swipeable.get_distance() == 300);
  g_assert_true(swipeable.get_progress() == 0.25);
  g_assert_true(swipeable.get_cancel_progress() == 1);
  g_assert_true((swipeable.get_snap_points() == std::vector<double>{0, 0.5, 1}));
  check_area(swipeable.get_swipe_area(Adw::NavigationDirection::BACK, true), 1, 3, 50, 60);
  check_area(swipeable.get_swipe_area(Adw::NavigationDirection::FORWARD, false), 2, 4, 50, 60);
}

static void test_adw_swipeable_default() {
  DefaultSwipeable widget;
  const Adw::Swipeable& swipeable = widget;

  g_assert_true(swipeable.get_distance() == 0);
  g_assert_true(swipeable.get_progress() == 0);
  g_assert_true(swipeable.get_cancel_progress() == 0);
  g_assert_true(swipeable.get_snap_points().empty());

  // The default swipe area is the whole widget.
  GtkWidget* instance = static_cast<Gtk::Widget&>(widget).gobj();
  gtk_widget_measure(instance, GTK_ORIENTATION_HORIZONTAL, -1, nullptr, nullptr, nullptr, nullptr);
  gtk_widget_allocate(instance, 200, 100, -1, nullptr);
  check_area(swipeable.get_swipe_area(Adw::NavigationDirection::BACK, false), 0, 0, 200, 100);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/Swipeable/custom", test_adw_swipeable_custom);
  g_test_add_func("/Adwaita/Swipeable/default", test_adw_swipeable_default);
  return g_test_run();
}
