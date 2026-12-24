/*
 * Copyright (C) 2023 Purism SPC
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * Author: Alice Mikhaylenko <alice.mikhaylenko@puri.sm>
 * Author: Kurt Böhm <kurbo96@gmail.com>
 */

// These tests do not initialize GTK, as its dependencies leak memory. That way, AddressSanitizer
// can check these tests for leaks (see meson.build).

#include <glib.h>
#include <libadwaitamm.h>

static void test_adw_breakpoint_condition_length() {
  g_assert_true(Adw::BreakpointCondition::create_length(
                  Adw::BreakpointCondition::LengthType::MAX_WIDTH, 400, Adw::LengthUnit::PX)
                  .to_string() == "max-width: 400px");

  g_assert_true(Adw::BreakpointCondition::create_length(
                  Adw::BreakpointCondition::LengthType::MIN_HEIGHT, 200, Adw::LengthUnit::PT)
                  .to_string() == "min-height: 200pt");

  g_assert_true(Adw::BreakpointCondition::create_length(
                  Adw::BreakpointCondition::LengthType::MIN_HEIGHT, 200.5, Adw::LengthUnit::PT)
                  .to_string() == "min-height: 200.5pt");
}

static void test_adw_breakpoint_condition_ratio() {
  g_assert_true(Adw::BreakpointCondition::create_ratio(
                  Adw::BreakpointCondition::RatioType::MIN_ASPECT_RATIO, 4, 3)
                  .to_string() == "min-aspect-ratio: 4/3");

  // Ratios are simplified.
  g_assert_true(Adw::BreakpointCondition::create_ratio(
                  Adw::BreakpointCondition::RatioType::MIN_ASPECT_RATIO, 2, 1)
                  .to_string() == "min-aspect-ratio: 2");
  g_assert_true(Adw::BreakpointCondition::create_ratio(
                  Adw::BreakpointCondition::RatioType::MIN_ASPECT_RATIO, 0, 2)
                  .to_string() == "min-aspect-ratio: 0");
}

static void test_adw_breakpoint_condition_and_or() {
  auto condition_1 = Adw::BreakpointCondition::create_length(
    Adw::BreakpointCondition::LengthType::MAX_WIDTH, 400, Adw::LengthUnit::PX);
  auto condition_2 = Adw::BreakpointCondition::create_ratio(
    Adw::BreakpointCondition::RatioType::MIN_ASPECT_RATIO, 4, 3);
  auto condition_3 = Adw::BreakpointCondition::create_ratio(
    Adw::BreakpointCondition::RatioType::MAX_ASPECT_RATIO, 2, 1);

  g_assert_true(Adw::BreakpointCondition::create_and(condition_1, condition_2).to_string() ==
                "max-width: 400px and min-aspect-ratio: 4/3");

  g_assert_true(Adw::BreakpointCondition::create_or(condition_1, condition_2).to_string() ==
                "max-width: 400px or min-aspect-ratio: 4/3");

  // Nested conditions of the same kind don't get parentheses...
  g_assert_true(Adw::BreakpointCondition::create_and(
                  condition_1, Adw::BreakpointCondition::create_and(condition_2, condition_3))
                  .to_string() ==
                "max-width: 400px and min-aspect-ratio: 4/3 and max-aspect-ratio: 2");

  // ...but nested conditions of a different kind do.
  g_assert_true(Adw::BreakpointCondition::create_and(
                  condition_1, Adw::BreakpointCondition::create_or(condition_2, condition_3))
                  .to_string() ==
                "max-width: 400px and (min-aspect-ratio: 4/3 or max-aspect-ratio: 2)");

  g_assert_true(Adw::BreakpointCondition::create_or(
                  Adw::BreakpointCondition::create_and(condition_1, condition_2), condition_3)
                  .to_string() ==
                "(max-width: 400px and min-aspect-ratio: 4/3) or max-aspect-ratio: 2");
}

static void test_adw_breakpoint_condition_parse() {
  auto check = [](const char* input, const char* expected) {
    g_assert_true(Adw::BreakpointCondition::parse(input).to_string() == expected);
  };

  // Length: unit defaults to px, and trailing zeroes are dropped.
  check("max-width: 400px", "max-width: 400px");
  check("max-width: 400", "max-width: 400px");
  check("max-width: 400pt", "max-width: 400pt");
  check("max-width:400pt", "max-width: 400pt");
  check("max-width: 400.0px", "max-width: 400px");
  check("max-width: 400.5px", "max-width: 400.5px");
  check("      max-width        :        400     pt       ", "max-width: 400pt");

  // Ratio: height defaults to 1, and the ratio is simplified.
  check("max-aspect-ratio: 4/3", "max-aspect-ratio: 4/3");
  check("max-aspect-ratio: 2", "max-aspect-ratio: 2");
  check("max-aspect-ratio: 2/1", "max-aspect-ratio: 2");
  check("max-aspect-ratio: 0/3", "max-aspect-ratio: 0");
  check("max-aspect-ratio:4/3", "max-aspect-ratio: 4/3");
  check("       max-aspect-ratio   :         4/3       ", "max-aspect-ratio: 4/3");

  // Parentheses can be used to group a single condition.
  check("(max-width: 100px)", "max-width: 100px");
  check("(((max-width: 100px)))", "max-width: 100px");
  check("   (   max-width   :   100px   )   ", "max-width: 100px");

  // Multiple conditions, with and without parentheses.
  check("max-width: 100px and max-height: 200px", "max-width: 100px and max-height: 200px");
  check("max-width: 100px or max-height: 200px", "max-width: 100px or max-height: 200px");
  check("(max-width: 100px) and max-height: 200px", "max-width: 100px and max-height: 200px");
  check("max-width: 100px and (max-height: 200px)", "max-width: 100px and max-height: 200px");
  check("(max-width: 100px and max-height: 200px)", "max-width: 100px and max-height: 200px");
  check("    max-width    :    100px    or    max-height    :    200px    ",
        "max-width: 100px or max-height: 200px");
  check("(max-width: 100px) and (max-height: 200px)", "max-width: 100px and max-height: 200px");
  check("(max-width: 100px and max-height: 200px) or max-aspect-ratio: 3/2",
        "(max-width: 100px and max-height: 200px) or max-aspect-ratio: 3/2");
  check("max-width: 100px and (max-height: 200px or max-aspect-ratio: 3/2)",
        "max-width: 100px and (max-height: 200px or max-aspect-ratio: 3/2)");
  check("max-width: 100px and max-height: 200px and max-aspect-ratio: 3/2 and "
        "min-aspect-ratio: 1/2",
        "max-width: 100px and max-height: 200px and max-aspect-ratio: 3/2 and "
        "min-aspect-ratio: 1/2");
  check("max-width: 100px or max-height: 200px or max-aspect-ratio: 3/2 or "
        "min-aspect-ratio: 1/2",
        "max-width: 100px or max-height: 200px or max-aspect-ratio: 3/2 or "
        "min-aspect-ratio: 1/2");

  // Without parentheses, the first operator takes priority.
  check("max-width: 100px and max-height: 200px or max-aspect-ratio: 3/2 and "
        "min-aspect-ratio: 1/2",
        "((max-width: 100px and max-height: 200px) or max-aspect-ratio: "
        "3/2) and min-aspect-ratio: 1/2");

  // Invalid conditions.
  for (const char* input : {
         "",
         "()",
         "foo",
         "max-width:",
         "max-width: px",
         "max-length: 400px",
         "max-width 400px",
         "max-width: -1px",
         "max-width: 400p",
         "max-width: 400px;",
         "max-aspect-ratio:",
         "max-aspect-ratio: 4/3px",
         "max-aspect-ratio: 4px",
         "max-aspect-ratio: -4",
         "max-aspect-ratio: -4/3",
         "max-aspect-ratio: 4/0",
         "max-aspect-ratio: 4/3;",
         "(max-width: 100px",
         "(max-width: 100px(",
         "(max-width): 100px",
         "(max-width: 100px))",
         "max-width: 100pxor max-height: 200px",
         "max-width: 100px ormax-height: 200px",
         "max-width: 100px max-height: 200px",
         "max-width: 100px or max-height",
         "max-width: 100px o",
         "max-width: 100px or ()",
         "() or max-height: 200px",
       }) {
    g_test_expect_message(ADW_LOG_DOMAIN, G_LOG_LEVEL_CRITICAL, "*Unable to parse condition*");
    g_assert_null(Adw::BreakpointCondition::parse(input).gobj());
    g_test_assert_expected_messages();
  }
}

int main(int argc, char* argv[]) {
  g_test_init(&argc, &argv, nullptr);

  g_test_add_func("/Adwaita/Breakpoint/condition_length", test_adw_breakpoint_condition_length);
  g_test_add_func("/Adwaita/Breakpoint/condition_ratio", test_adw_breakpoint_condition_ratio);
  g_test_add_func("/Adwaita/Breakpoint/condition_and_or", test_adw_breakpoint_condition_and_or);
  g_test_add_func("/Adwaita/Breakpoint/condition_parse", test_adw_breakpoint_condition_parse);

  return g_test_run();
}
