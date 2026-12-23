/*
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */

// Tests that the binding neither leaks references nor drops ones it does not own.

#include <glib-object.h>
#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

/** Checks a function that adds an object to a container.
 *
 * @param object The only reference to the object.
 * @param add Adds the object to a container that it destroys before it returns.
 */
template<typename T, typename Add>
static void check_add(Glib::RefPtr<T> object, Add add) {
  GObject* instance = G_OBJECT(object->gobj());
  g_object_add_weak_pointer(instance, reinterpret_cast<gpointer*>(&instance));

  add(object);
  // The container has only dropped its own reference.
  g_assert_nonnull(instance);

  object.reset();
  // Nothing else holds a reference.
  g_assert_null(instance);
}

/** Checks a function that returns an object which something else owns. */
template<typename Get>
static void check_get(Get get) {
  auto object = get();
  g_assert_true(object);
  GObject* instance = G_OBJECT(object->gobj());
  const guint ref_count = instance->ref_count;

  {
    auto again = get();
    g_assert_true(again == object);
    g_assert_true(instance->ref_count == ref_count + 1);
  }
  g_assert_true(instance->ref_count == ref_count);
}

static void test_adw_ownership_add() {
  check_add(Adw::Breakpoint::create(Adw::BreakpointCondition::parse("max-width: 400px")),
            [](const auto& breakpoint) {
              Adw::BreakpointBin bin;
              bin.add_breakpoint(breakpoint);
            });
  check_add(Adw::Layout::create(*Gtk::make_managed<Adw::Bin>()), [](const auto& layout) {
    Adw::MultiLayoutView view;
    view.add_layout(layout);
  });
  check_add(Adw::ShortcutsItem::create("Title", "<Control>a"), [](const auto& item) {
    Adw::ShortcutsSection::create("Title")->add(item);
  });
  check_add(Adw::ShortcutsSection::create("Title"), [](const auto& section) {
    Adw::ShortcutsDialog dialog;
    dialog.add(section);
  });
  check_add(Adw::SidebarItem::create("Title"), [](const auto& item) {
    Adw::SidebarSection::create()->append(item);
  });
  check_add(Adw::SidebarSection::create(), [](const auto& section) {
    Adw::Sidebar sidebar;
    sidebar.append(section);
  });
  check_add(Adw::Toast::create("Title"), [](const auto& toast) {
    Adw::ToastOverlay overlay;
    overlay.add_toast(toast);
  });
  check_add(Adw::Toggle::create(), [](const auto& toggle) {
    Adw::ToggleGroup group;
    group.add(toggle);
  });
}

static void test_adw_ownership_get() {
  Adw::ComboRow row;
  row.set_model(Gtk::StringList::create({"One", "Two"}));
  check_get([&row]() { return row.get_selected_item(); });
  check_get([&row]() { return row.get_model(); });

  Glib::RefPtr<Adw::Toggle> toggle = Adw::Toggle::create();
  Adw::ToggleGroup group;
  group.add(toggle);
  check_get([&group]() { return group.get_toggle(0); });

  auto target = Adw::PropertyAnimationTarget::create(toggle, "enabled");
  check_get([&target]() { return target->get_object(); });

  check_get([]() { return Adw::StyleManager::get_default(); });

#if ADW_CHECK_VERSION(1, 10, 0)
  Adw::Bin bin;
  auto binding = Adw::CssClassBinding::bind_property_to_css_class(*toggle, "enabled", bin, "class");
  check_get([&binding]() { return binding->get_source(); });
#endif
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  g_test_add_func("/Adwaita/Ownership/add", test_adw_ownership_add);
  g_test_add_func("/Adwaita/Ownership/get", test_adw_ownership_get);

  return g_test_run();
}
