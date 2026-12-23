#include "adw-demo-page-multi-layout.h"

#include "adw-demo-utils.h"

namespace Adw {
const char DemoPageMultiLayout::class_name[] = "AdwDemoPageMultiLayout";

void DemoPageMultiLayout::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/multi-layout/adw-demo-page-multi-layout.ui");
  s.install_action("demo.run", Gtk::ptr_fun_to_mem_fun<&DemoPageMultiLayout::demo_run_cb>());
}

void DemoPageMultiLayout::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}

void DemoPageMultiLayout::demo_run_cb() {
  show_demo_dialog(*this, "multi-layout/adw-multi-layout-demo-dialog.ui");
}
} // namespace Adw
