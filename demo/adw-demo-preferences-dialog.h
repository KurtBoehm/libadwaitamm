#pragma once

#include <libadwaitamm.h>
#include <libadwaitamm/private/preferencesdialog_p.h>

#include "templatewidget.h"

namespace Adw {
class DemoPreferencesDialog
    : public Gtk::TemplateWidget<DemoPreferencesDialog, Adw::PreferencesDialog> {
public:
  static DemoPreferencesDialog* create();

protected:
  explicit DemoPreferencesDialog(GtkWidget* obj) : TemplateWidgetBase(obj) {}

private:
  void subpage1_activated();
  void subpage2_activated();
  void toast_show();

  static const char class_name[];
  static void setup_template(Gtk::TemplateWidgetSetup& s);
  void init_widget(Gtk::TemplateWidgetInit& i);

  Adw::NavigationPage* subpage1 = nullptr;
  Adw::NavigationPage* subpage2 = nullptr;

  friend CppClassType;
};
} // namespace Adw
