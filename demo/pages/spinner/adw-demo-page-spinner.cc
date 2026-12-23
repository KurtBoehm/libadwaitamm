#include "adw-demo-page-spinner.h"

namespace Adw {
const char DemoPageSpinner::class_name[] = "AdwDemoPageSpinner";

void DemoPageSpinner::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/spinner/adw-demo-page-spinner.ui");
}

void DemoPageSpinner::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}
} // namespace Adw
