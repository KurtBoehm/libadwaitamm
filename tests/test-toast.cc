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
#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init
#include <sigc++/sigc++.h>

int notified;

static void notify_cb() {
  ++notified;
}

static void test_adw_toast_title() {
  auto toast = Adw::Toast::create("Title");

  notified = 0;
  toast->property_title().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Glib::ustring title = toast->get_property<Glib::ustring>("title");
  g_assert_true(title == "Title");

  toast->set_title("Another title");
  g_assert_true(toast->get_title() == "Another title");
  g_assert_true(notified == 1);

  toast->set_property<Glib::ustring>("title", "Title");
  g_assert_true(toast->get_title() == "Title");
  g_assert_true(notified == 2);
}

static void test_adw_toast_title_format() {
  // adw_toast_new_format() is variadic. Glib::ustring::sprintf() takes its place.
  auto toast = Adw::Toast::create(Glib::ustring::sprintf("Title %d", 42));

  g_assert_true(toast->get_property<Glib::ustring>("title") == "Title 42");
}

static void test_adw_toast_button_label() {
  auto toast = Adw::Toast::create("Title");

  g_assert_nonnull(toast);

  notified = 0;
  toast->property_button_label().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Glib::ustring button_label = toast->get_property<Glib::ustring>("button-label");
  g_assert_true(button_label == "");

  toast->set_button_label("Button");
  g_assert_true(toast->get_button_label() == "Button");
  g_assert_true(notified == 1);

  toast->set_property<Glib::ustring>("button-label", "Button 2");
  g_assert_true(toast->get_button_label() == "Button 2");
  g_assert_true(notified == 2);
}

static void test_adw_toast_action_name() {
  auto toast = Adw::Toast::create("Title");

  notified = 0;
  toast->property_action_name().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Glib::ustring action_name = toast->get_property<Glib::ustring>("action-name");
  g_assert_true(action_name == "");

  toast->set_action_name("win.something");
  g_assert_true(toast->get_action_name() == "win.something");
  g_assert_true(notified == 1);

  toast->set_property<Glib::ustring>("action-name", "win.something-else");
  g_assert_true(toast->get_action_name() == "win.something-else");
  g_assert_true(notified == 2);
}

static void test_adw_toast_action_target() {
  auto toast = Adw::Toast::create("Title");

  notified = 0;
  toast->property_action_target().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Glib::VariantBase action_target = toast->get_property<Glib::VariantBase>("action-target");
  g_assert_false(action_target);

  Glib::VariantBase variant = Glib::Variant<gint32>::create(1);
  toast->set_action_target_value(Glib::Variant<gint32>::create(1));
  g_assert_true(toast->get_action_target_value() == variant);
  g_assert_true(notified == 1);

  variant = Glib::Variant<gint32>::create(2);
  toast->set_property<Glib::VariantBase>("action-target", Glib::Variant<gint32>::create(2));
  g_assert_true(toast->get_action_target_value() == variant);
  g_assert_true(notified == 2);

  // adw_toast_set_action_target() is variadic. A typed variant takes its place.
  variant = Glib::Variant<gint32>::create(3);
  toast->set_action_target_value(Glib::Variant<gint32>::create(3));
  g_assert_true(toast->get_action_target_value() == variant);
  g_assert_true(notified == 3);
}

static void test_adw_toast_detailed_action_name() {
  auto toast = Adw::Toast::create("Title");

  g_assert_true(toast->get_action_name() == "");
  g_assert_false(toast->get_action_target_value());

  toast->set_detailed_action_name("win.something");
  g_assert_true(toast->get_action_name() == "win.something");
  g_assert_false(toast->get_action_target_value());

  toast->set_detailed_action_name("win.something(2)");
  g_assert_true(toast->get_action_name() == "win.something");
  Glib::VariantBase variant = Glib::Variant<gint32>::create(2);
  g_assert_true(toast->get_action_target_value() == variant);
}

static void test_adw_toast_priority() {
  auto toast = Adw::Toast::create("Title");

  notified = 0;
  toast->property_priority().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Adw::Toast::Priority priority = toast->get_property<Adw::Toast::Priority>("priority");
  g_assert_true(priority == Adw::Toast::Priority::NORMAL);

  toast->set_priority(Adw::Toast::Priority::HIGH);
  g_assert_true(toast->get_priority() == Adw::Toast::Priority::HIGH);
  g_assert_true(notified == 1);

  toast->set_property<Adw::Toast::Priority>("priority", Adw::Toast::Priority::NORMAL);
  g_assert_true(toast->get_priority() == Adw::Toast::Priority::NORMAL);
  g_assert_true(notified == 2);
}

static void test_adw_toast_timeout() {
  auto toast = Adw::Toast::create("Title");

  notified = 0;
  toast->property_timeout().signal_changed().connect(sigc::ptr_fun(notify_cb));

  guint timeout = toast->get_property<guint>("timeout");
  g_assert_true(timeout == 5);

  toast->set_timeout(10);
  g_assert_true(toast->get_timeout() == 10);
  g_assert_true(notified == 1);

  toast->set_property<guint>("timeout", 5);
  g_assert_true(toast->get_timeout() == 5);
  g_assert_true(notified == 2);
}

static void test_adw_toast_dismiss() {
  auto toast = Adw::Toast::create("Title");
  Adw::ToastOverlay overlay;

  // This is not obvious: dismiss will emit the "dismiss" signal. When a toast
  // is added to an overlay, it stays in a queue until dismissed. At that point
  // the overlay won't own the reference to the toast anymore, so the toast
  // would be freed.
  // Avoid this if we want to keep using the toast after calling dismiss.
  toast->reference();
  overlay.add_toast(toast);
  toast->dismiss();

  /* Repeat dismiss() calls should no-op */
  toast->reference();
  overlay.add_toast(toast);
  toast->dismiss();
  toast->dismiss();
  toast->dismiss();
}

static void test_adw_toast_custom_title() {
  auto toast = Adw::Toast::create("Title");

  notified = 0;
  toast->property_custom_title().signal_changed().connect(sigc::ptr_fun(notify_cb));

  Glib::ustring title = toast->get_property<Glib::ustring>("title");
  g_assert_true(title == "Title");
  Gtk::Widget* widget = toast->get_property<Gtk::Widget*>("custom-title");
  g_assert_true(widget == nullptr);

  toast->set_title("Another title");
  g_assert_true(notified == 0);

  widget = Gtk::make_managed<Gtk::Button>("Custom title");
  toast->set_custom_title(widget);
  g_assert_true(toast->get_custom_title() == widget);
  g_assert_true(toast->get_title() == "");
  g_assert_true(notified == 1);

  toast->set_title("Final title");
  g_assert_true(toast->get_custom_title() == nullptr);
  g_assert_true(toast->get_title() == "Final title");
  g_assert_true(notified == 2);
}

static void test_adw_toast_custom_title_overlay() {
  Adw::ToastOverlay first_overlay;
  Adw::ToastOverlay second_overlay;
  Gtk::Label widget("Custom title");
  auto toast = Adw::Toast::create("");

  toast->set_custom_title(&widget);

  toast->reference();
  first_overlay.add_toast(toast);
  toast->dismiss();

  toast->reference();
  second_overlay.add_toast(toast);
}

static void test_adw_toast_use_markup() {
  Adw::ToastOverlay toast_overlay;
  auto toast = Adw::Toast::create("");

  toast->reference();
  toast_overlay.add_toast(toast);
  toast->set_use_markup(false);
  toast->set_title("<span false>bad markup</sp>");

  g_assert_true(toast->get_title() == "<span false>bad markup</sp>");
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/Toast/title", test_adw_toast_title);
  g_test_add_func("/Adwaita/Toast/title_format", test_adw_toast_title_format);
  g_test_add_func("/Adwaita/Toast/button_label", test_adw_toast_button_label);
  g_test_add_func("/Adwaita/Toast/action_name", test_adw_toast_action_name);
  g_test_add_func("/Adwaita/Toast/action_target", test_adw_toast_action_target);
  g_test_add_func("/Adwaita/Toast/detailed_action_name", test_adw_toast_detailed_action_name);
  g_test_add_func("/Adwaita/Toast/priority", test_adw_toast_priority);
  g_test_add_func("/Adwaita/Toast/timeout", test_adw_toast_timeout);
  g_test_add_func("/Adwaita/Toast/dismiss", test_adw_toast_dismiss);
  g_test_add_func("/Adwaita/Toast/custom_title", test_adw_toast_custom_title);
  g_test_add_func("/Adwaita/Toast/custom_title_overlay", test_adw_toast_custom_title_overlay);
  g_test_add_func("/Adwaita/Toast/use_markup", test_adw_toast_use_markup);

  return g_test_run();
}
