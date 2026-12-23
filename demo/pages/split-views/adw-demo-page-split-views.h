#pragma once

#include <libadwaitamm.h>
#include <libadwaitamm/private/bin_p.h>

#include "templatewidget.h"

namespace Adw {
class DemoPageSplitViews : public Gtk::TemplateWidget<DemoPageSplitViews, Adw::Bin> {
  friend CppClassType;

protected:
  explicit DemoPageSplitViews(GtkWidget* obj) : TemplateWidgetBase(obj) {}

private:
  static const char class_name[];
  static void setup_template(Gtk::TemplateWidgetSetup& s);
  void init_widget(Gtk::TemplateWidgetInit& i);

  void run_navigation_cb();
  void run_overlay_cb();
};
} // namespace Adw
