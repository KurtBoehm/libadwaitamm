#include "adw-demo-page-wrap-box.h"

namespace Adw {
const char DemoPageWrapBox::class_name[] = "AdwDemoPageWrapBox";

void DemoPageWrapBox::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/wrap-box/adw-demo-page-wrap-box.ui");
  s.bind_widget("wrap_box");
  s.bind_widget("add_button");
}

void DemoPageWrapBox::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
  i.bind_widget(wrap_box, "wrap_box");
  i.bind_widget(add_button, "add_button");

  add_button->signal_clicked().connect(sigc::mem_fun(*this, &DemoPageWrapBox::add_tag));
  for (int j = 0; j < 10; ++j) {
    add_tag();
  }
}

void DemoPageWrapBox::add_tag() {
  static constexpr const char* words[] = {"Lorem", "Ipsum",       "Dolor",      "Sit",
                                          "Amet",  "Consectetur", "Adipiscing", "Elit"};
  const char* word = words[tag_count++ % G_N_ELEMENTS(words)];

  auto* tag = Gtk::make_managed<Gtk::Box>();
  tag->add_css_class("tag");
  tag->append(*Gtk::make_managed<Gtk::Label>(word));

  auto* remove_button = Gtk::make_managed<Gtk::Button>();
  remove_button->set_icon_name("window-close-symbolic");
  remove_button->add_css_class("flat");
  remove_button->add_css_class("circular");
  remove_button->signal_clicked().connect([this, tag]() { wrap_box->remove(*tag); });
  tag->append(*remove_button);

  // Keep the button for adding tags at the end.
  wrap_box->insert_child_after(*tag, add_button->get_prev_sibling());
}
} // namespace Adw
