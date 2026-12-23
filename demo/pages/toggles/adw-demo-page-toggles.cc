#include "adw-demo-page-toggles.h"

namespace Adw {
const char DemoPageToggles::class_name[] = "AdwDemoPageToggles";

void DemoPageToggles::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/toggles/adw-demo-page-toggles.ui");
}

void DemoPageToggles::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}
} // namespace Adw
