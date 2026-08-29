/*
 * Copyright (C) 2024 GNOME Foundation Inc.
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * Author: Alice Mikhaylenko <alicem@gnome.org>
 * Author: Kurt Böhm <kurbo96@gmail.com>
 */

#include <cstddef>

#include <glib.h>
#include <gtk/gtk.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

static void test_adw_wrap_layout_child_spacing() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_child_spacing().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<int>("child-spacing") == 0);

  layout->set_child_spacing(0);
  g_assert_true(notified == 0);

  layout->set_child_spacing(6);
  g_assert_true(layout->get_child_spacing() == 6);
  g_assert_true(notified == 1);

  layout->set_property<int>("child-spacing", 12);
  g_assert_true(layout->get_child_spacing() == 12);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_child_spacing_unit() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_child_spacing_unit().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<Adw::LengthUnit>("child-spacing-unit") == Adw::LengthUnit::PX);

  layout->set_child_spacing_unit(Adw::LengthUnit::PX);
  g_assert_true(notified == 0);

  layout->set_child_spacing_unit(Adw::LengthUnit::SP);
  g_assert_true(layout->get_child_spacing_unit() == Adw::LengthUnit::SP);
  g_assert_true(notified == 1);

  layout->set_property<Adw::LengthUnit>("child-spacing-unit", Adw::LengthUnit::PT);
  g_assert_true(layout->get_child_spacing_unit() == Adw::LengthUnit::PT);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_pack_direction() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_pack_direction().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<Adw::PackDirection>("pack-direction") ==
                Adw::PackDirection::START_TO_END);

  layout->set_pack_direction(Adw::PackDirection::START_TO_END);
  g_assert_true(notified == 0);

  layout->set_pack_direction(Adw::PackDirection::END_TO_START);
  g_assert_true(layout->get_pack_direction() == Adw::PackDirection::END_TO_START);
  g_assert_true(notified == 1);

  layout->set_property<Adw::PackDirection>("pack-direction", Adw::PackDirection::START_TO_END);
  g_assert_true(layout->get_pack_direction() == Adw::PackDirection::START_TO_END);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_align() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_align().signal_changed().connect([&notified] { ++notified; });

  g_assert_cmpfloat_with_epsilon(layout->get_property<float>("align"), 0.0, 0.005);

  layout->set_align(0);
  g_assert_true(notified == 0);

  layout->set_align(0.5);
  g_assert_cmpfloat_with_epsilon(layout->get_align(), 0.5, 0.005);
  g_assert_true(notified == 1);

  layout->set_property<float>("align", 1.0f);
  g_assert_cmpfloat_with_epsilon(layout->get_align(), 1, 0.005);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_justify() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_justify().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<Adw::JustifyMode>("justify") == Adw::JustifyMode::NONE);

  layout->set_justify(Adw::JustifyMode::NONE);
  g_assert_true(notified == 0);

  layout->set_justify(Adw::JustifyMode::FILL);
  g_assert_true(layout->get_justify() == Adw::JustifyMode::FILL);
  g_assert_true(notified == 1);

  layout->set_property<Adw::JustifyMode>("justify", Adw::JustifyMode::SPREAD);
  g_assert_true(layout->get_justify() == Adw::JustifyMode::SPREAD);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_justify_last_line() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_justify_last_line().signal_changed().connect([&notified] { ++notified; });

  g_assert_false(layout->get_property<bool>("justify-last-line"));

  layout->set_justify_last_line(false);
  g_assert_true(notified == 0);

  layout->set_justify_last_line(true);
  g_assert_true(layout->get_justify_last_line());
  g_assert_true(notified == 1);

  layout->set_property<bool>("justify-last-line", false);
  g_assert_false(layout->get_justify_last_line());
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_line_spacing() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_line_spacing().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<int>("line-spacing") == 0);

  layout->set_line_spacing(0);
  g_assert_true(notified == 0);

  layout->set_line_spacing(6);
  g_assert_true(layout->get_line_spacing() == 6);
  g_assert_true(notified == 1);

  layout->set_property<int>("line-spacing", 12);
  g_assert_true(layout->get_line_spacing() == 12);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_line_spacing_unit() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_line_spacing_unit().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<Adw::LengthUnit>("line-spacing-unit") == Adw::LengthUnit::PX);

  layout->set_line_spacing_unit(Adw::LengthUnit::PX);
  g_assert_true(notified == 0);

  layout->set_line_spacing_unit(Adw::LengthUnit::SP);
  g_assert_true(layout->get_line_spacing_unit() == Adw::LengthUnit::SP);
  g_assert_true(notified == 1);

  layout->set_property<Adw::LengthUnit>("line-spacing-unit", Adw::LengthUnit::PT);
  g_assert_true(layout->get_line_spacing_unit() == Adw::LengthUnit::PT);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_line_homogeneous() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_line_homogeneous().signal_changed().connect([&notified] { ++notified; });

  g_assert_false(layout->get_property<bool>("line-homogeneous"));

  layout->set_line_homogeneous(false);
  g_assert_true(notified == 0);

  layout->set_line_homogeneous(true);
  g_assert_true(layout->get_line_homogeneous());
  g_assert_true(notified == 1);

  layout->set_property<bool>("line-homogeneous", false);
  g_assert_false(layout->get_line_homogeneous());
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_natural_line_length() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_natural_line_length().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<int>("natural-line-length") == -1);

  layout->set_natural_line_length(-1);
  g_assert_true(notified == 0);

  layout->set_natural_line_length(200);
  g_assert_true(layout->get_natural_line_length() == 200);
  g_assert_true(notified == 1);

  layout->set_property<int>("natural-line-length", 300);
  g_assert_true(layout->get_natural_line_length() == 300);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_natural_line_length_unit() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_natural_line_length_unit().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<Adw::LengthUnit>("natural-line-length-unit") ==
                Adw::LengthUnit::PX);

  layout->set_natural_line_length_unit(Adw::LengthUnit::PX);
  g_assert_true(notified == 0);

  layout->set_natural_line_length_unit(Adw::LengthUnit::SP);
  g_assert_true(layout->get_natural_line_length_unit() == Adw::LengthUnit::SP);
  g_assert_true(notified == 1);

  layout->set_property<Adw::LengthUnit>("natural-line-length-unit", Adw::LengthUnit::PT);
  g_assert_true(layout->get_natural_line_length_unit() == Adw::LengthUnit::PT);
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_wrap_reverse() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_wrap_reverse().signal_changed().connect([&notified] { ++notified; });

  g_assert_false(layout->get_property<bool>("wrap-reverse"));

  layout->set_wrap_reverse(false);
  g_assert_true(notified == 0);

  layout->set_wrap_reverse(true);
  g_assert_true(layout->get_wrap_reverse());
  g_assert_true(notified == 1);

  layout->set_property<bool>("wrap-reverse", false);
  g_assert_false(layout->get_wrap_reverse());
  g_assert_true(notified == 2);
}

static void test_adw_wrap_layout_wrap_policy() {
  auto layout = Adw::WrapLayout::create();

  int notified = 0;
  layout->property_wrap_policy().signal_changed().connect([&notified] { ++notified; });

  g_assert_true(layout->get_property<Adw::WrapPolicy>("wrap-policy") == Adw::WrapPolicy::NATURAL);

  layout->set_wrap_policy(Adw::WrapPolicy::NATURAL);
  g_assert_true(notified == 0);

  layout->set_wrap_policy(Adw::WrapPolicy::MINIMUM);
  g_assert_true(layout->get_wrap_policy() == Adw::WrapPolicy::MINIMUM);
  g_assert_true(notified == 1);

  layout->set_property<Adw::WrapPolicy>("wrap-policy", Adw::WrapPolicy::NATURAL);
  g_assert_true(layout->get_wrap_policy() == Adw::WrapPolicy::NATURAL);
  g_assert_true(notified == 2);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/WrapLayout/child_spacing", test_adw_wrap_layout_child_spacing);
  g_test_add_func("/Adwaita/WrapLayout/child_spacing_unit",
                  test_adw_wrap_layout_child_spacing_unit);
  g_test_add_func("/Adwaita/WrapLayout/pack_direction", test_adw_wrap_layout_pack_direction);
  g_test_add_func("/Adwaita/WrapLayout/align", test_adw_wrap_layout_align);
  g_test_add_func("/Adwaita/WrapLayout/justify", test_adw_wrap_layout_justify);
  g_test_add_func("/Adwaita/WrapLayout/justify_last_line", test_adw_wrap_layout_justify_last_line);
  g_test_add_func("/Adwaita/WrapLayout/line_spacing", test_adw_wrap_layout_line_spacing);
  g_test_add_func("/Adwaita/WrapLayout/line_spacing_unit", test_adw_wrap_layout_line_spacing_unit);
  g_test_add_func("/Adwaita/WrapLayout/line_homogeneous", test_adw_wrap_layout_line_homogeneous);
  g_test_add_func("/Adwaita/WrapLayout/natural_line_length",
                  test_adw_wrap_layout_natural_line_length);
  g_test_add_func("/Adwaita/WrapLayout/natural_line_length_unit",
                  test_adw_wrap_layout_natural_line_length_unit);
  g_test_add_func("/Adwaita/WrapLayout/wrap_reverse", test_adw_wrap_layout_wrap_reverse);
  g_test_add_func("/Adwaita/WrapLayout/wrap_policy", test_adw_wrap_layout_wrap_policy);

  return g_test_run();
}
