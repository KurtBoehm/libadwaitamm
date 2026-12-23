#include "adw-demo-page-split-views.h"

#include "adw-demo-utils.h"

namespace Adw {
const char DemoPageSplitViews::class_name[] = "AdwDemoPageSplitViews";

void DemoPageSplitViews::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/split-views/adw-demo-page-split-views.ui");
  s.install_action("demo.run-navigation",
                   Gtk::ptr_fun_to_mem_fun<&DemoPageSplitViews::run_navigation_cb>());
  s.install_action("demo.run-overlay",
                   Gtk::ptr_fun_to_mem_fun<&DemoPageSplitViews::run_overlay_cb>());
}

void DemoPageSplitViews::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}

void DemoPageSplitViews::run_navigation_cb() {
  show_demo_dialog(*this, "split-views/adw-navigation-split-view-demo-dialog.ui");
}

void DemoPageSplitViews::run_overlay_cb() {
  auto builder = show_demo_dialog(*this, "split-views/adw-overlay-split-view-demo-dialog.ui");
  auto* split_view = builder->get_widget<OverlaySplitView>("split_view");
  auto* position_group = builder->get_widget<ToggleGroup>("position_group");

  position_group->property_active_name().signal_changed().connect([split_view, position_group]() {
    const bool start = position_group->get_active_name() == "start";
    split_view->set_sidebar_position(start ? Gtk::PackType::START : Gtk::PackType::END);
  });
}
} // namespace Adw
