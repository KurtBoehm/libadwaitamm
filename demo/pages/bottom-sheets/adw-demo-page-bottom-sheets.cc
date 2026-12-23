#include "adw-demo-page-bottom-sheets.h"

namespace Adw {
const char DemoPageBottomSheets::class_name[] = "AdwDemoPageBottomSheets";

void DemoPageBottomSheets::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/bottom-sheets/"
                 "adw-demo-page-bottom-sheets.ui");
}

void DemoPageBottomSheets::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}
} // namespace Adw
