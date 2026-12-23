#include "adw-demo-page-banners.h"

#include <glib/gi18n.h>

#include "adw-demo-utils.h"

namespace Adw {
const char DemoPageBanners::class_name[] = "AdwDemoPageBanners";

void DemoPageBanners::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/banners/adw-demo-page-banners.ui");
  s.bind_widget("banner");
  s.bind_widget("button_label_row");
  s.bind_widget("button_style_row");
}

void DemoPageBanners::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
  i.bind_widget(banner, "banner");
  i.bind_widget(button_label_row, "button_label_row");
  i.bind_widget(button_style_row, "button_style_row");

  banner->signal_button_clicked().connect(
    [this]() { show_demo_toast(*this, Toast::create(_("Banner button clicked"))); });

  const auto update = sigc::mem_fun(*this, &DemoPageBanners::update_button);
  button_label_row->property_text().signal_changed().connect(update);
  button_style_row->property_active().signal_changed().connect(update);
  update_button();
}

void DemoPageBanners::update_button() {
  banner->set_button_label(button_label_row->get_text());
  banner->set_button_style(button_style_row->get_active() ? Banner::ButtonStyle::SUGGESTED
                                                          : Banner::ButtonStyle::DEFAULT);
}
} // namespace Adw
