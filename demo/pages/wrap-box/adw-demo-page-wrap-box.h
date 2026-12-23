#pragma once

#include <libadwaitamm.h>
#include <libadwaitamm/private/bin_p.h>

#include "templatewidget.h"

namespace Adw {
class DemoPageWrapBox : public Gtk::TemplateWidget<DemoPageWrapBox, Adw::Bin> {
  friend CppClassType;

protected:
  explicit DemoPageWrapBox(GtkWidget* obj) : TemplateWidgetBase(obj) {}

private:
  static const char class_name[];
  static void setup_template(Gtk::TemplateWidgetSetup& s);
  void init_widget(Gtk::TemplateWidgetInit& i);

  void add_tag();

  Adw::WrapBox* wrap_box = nullptr;
  Gtk::Button* add_button = nullptr;
  int tag_count = 0;
};
} // namespace Adw
