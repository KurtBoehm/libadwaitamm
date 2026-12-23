#pragma once

#include <libadwaitamm.h>
#include <libadwaitamm/private/bin_p.h>

#include "templatewidget.h"

namespace Adw {
class DemoPageBanners : public Gtk::TemplateWidget<DemoPageBanners, Adw::Bin> {
  friend CppClassType;

protected:
  explicit DemoPageBanners(GtkWidget* obj) : TemplateWidgetBase(obj) {}

private:
  static const char class_name[];
  static void setup_template(Gtk::TemplateWidgetSetup& s);
  void init_widget(Gtk::TemplateWidgetInit& i);

  void update_button();

  Adw::Banner* banner = nullptr;
  Adw::EntryRow* button_label_row = nullptr;
  Adw::SwitchRow* button_style_row = nullptr;
};
} // namespace Adw
