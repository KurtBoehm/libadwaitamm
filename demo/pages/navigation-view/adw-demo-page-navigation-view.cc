#include "adw-demo-page-navigation-view.h"

#include "adw-demo-utils.h"

namespace Adw {
const char DemoPageNavigationView::class_name[] = "AdwDemoPageNavigationView";

void DemoPageNavigationView::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/navigation-view/"
                 "adw-demo-page-navigation-view.ui");
  s.install_action("demo.run", Gtk::ptr_fun_to_mem_fun<&DemoPageNavigationView::demo_run_cb>());
}

void DemoPageNavigationView::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}

void DemoPageNavigationView::demo_run_cb() {
  show_demo_dialog(*this, "navigation-view/adw-navigation-view-demo-dialog.ui");
}
} // namespace Adw
