#include "adw-demo-page-lists.h"

#include <glib/gi18n.h>

#include "adw-demo-utils.h"

namespace Adw {
const char DemoPageLists::class_name[] = "AdwDemoPageLists";

void DemoPageLists::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/lists/adw-demo-page-lists.ui");

  s.bind_callback("entry_apply_cb", Gtk::ptr_fun_to_mem_fun<&DemoPageLists::entry_apply_cb>());
}

void DemoPageLists::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}

void DemoPageLists::entry_apply_cb() {
  auto toast = Adw::Toast::create("Changes applied");
  show_demo_toast(*this, toast);
}
} // namespace Adw
