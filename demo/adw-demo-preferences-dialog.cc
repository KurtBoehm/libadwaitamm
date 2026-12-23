#include "adw-demo-preferences-dialog.h"

namespace Adw {
const char DemoPreferencesDialog::class_name[] = "AdwDemoPreferencesDialog";

void DemoPreferencesDialog::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/adw-demo-preferences-dialog.ui");

  s.bind_widget("subpage1");
  s.bind_widget("subpage2");

  s.bind_callback("subpage1_activated_cb",
                  Gtk::ptr_fun_to_mem_fun<&DemoPreferencesDialog::subpage1_activated>());
  s.bind_callback("subpage2_activated_cb",
                  Gtk::ptr_fun_to_mem_fun<&DemoPreferencesDialog::subpage2_activated>());
}

DemoPreferencesDialog* DemoPreferencesDialog::create() {
  GObject* obj =
    g_object_new_with_properties(DemoPreferencesDialog::get_type(), 0, nullptr, nullptr);
  return DemoPreferencesDialog::wrap(obj);
}

void DemoPreferencesDialog::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();

  i.bind_widget(subpage1, "subpage1");
  i.bind_widget(subpage2, "subpage2");

  auto simple_action_group = Gio::SimpleActionGroup::create();
  simple_action_group->add_action("show", sigc::mem_fun(*this, &DemoPreferencesDialog::toast_show));
  insert_action_group("toast", simple_action_group);
}

void DemoPreferencesDialog::subpage1_activated() {
  push_subpage(*subpage1);
}

void DemoPreferencesDialog::subpage2_activated() {
  push_subpage(*subpage2);
}

void DemoPreferencesDialog::toast_show() {
  add_toast(Adw::Toast::create("Example Toast"));
}
} // namespace Adw
