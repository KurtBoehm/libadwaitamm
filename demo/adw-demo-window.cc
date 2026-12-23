#include "adw-demo-window.h"

#include "pages/about/adw-demo-page-about.h"
#include "pages/animations/adw-demo-page-animations.h"
#include "pages/avatar/adw-demo-page-avatar.h"
#include "pages/banners/adw-demo-page-banners.h"
#include "pages/bottom-sheets/adw-demo-page-bottom-sheets.h"
#include "pages/buttons/adw-demo-page-buttons.h"
#include "pages/carousel/adw-demo-page-carousel.h"
#include "pages/clamp/adw-demo-page-clamp.h"
#include "pages/dialogs/adw-demo-page-dialogs.h"
#include "pages/lists/adw-demo-page-lists.h"
#include "pages/multi-layout/adw-demo-page-multi-layout.h"
#include "pages/navigation-view/adw-demo-page-navigation-view.h"
#include "pages/spinner/adw-demo-page-spinner.h"
#include "pages/split-views/adw-demo-page-split-views.h"
#include "pages/styles/adw-demo-page-styles.h"
#include "pages/tab-view/adw-demo-page-tab-view.h"
#include "pages/toasts/adw-demo-page-toasts.h"
#include "pages/toggles/adw-demo-page-toggles.h"
#include "pages/view-switcher/adw-demo-page-view-switcher.h"
#include "pages/welcome/adw-demo-page-welcome.h"
#include "pages/wrap-box/adw-demo-page-wrap-box.h"

namespace Adw {
const char DemoWindow::class_name[] = "AdwDemoWindow";

void DemoWindow::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/adw-demo-window.ui");

  s.bind_widget("color_scheme_button");
  s.bind_widget("content_page");
  s.bind_widget("sidebar");
  s.bind_widget("split_view");
  s.bind_widget("stack");
  s.bind_widget("toasts_page");

  s.bind_callback("get_color_scheme_icon_name",
                  Gtk::ptr_fun_to_mem_fun<&DemoWindow::get_color_scheme_icon_name>());
  s.bind_callback("color_scheme_button_clicked_cb",
                  Gtk::ptr_fun_to_mem_fun<&DemoWindow::color_scheme_button_clicked_cb>());
}

DemoWindow* DemoWindow::create(const Glib::RefPtr<Gtk::Application>& application) {
  Glib::ConstructParams params(type_class_.init(), "application", Glib::unwrap(application),
                               nullptr);
  GObject* obj = g_object_new_with_properties(DemoWindow::get_type(), params.n_parameters,
                                              params.parameter_names, params.parameter_values);
  return DemoWindow::wrap(obj);
}

void DemoWindow::init_widget(Gtk::TemplateWidgetInit& i) {
  g_type_ensure(DemoPageAbout::get_type());
  g_type_ensure(DemoPageAnimations::get_type());
  g_type_ensure(DemoPageAvatar::get_type());
  g_type_ensure(DemoPageBanners::get_type());
  g_type_ensure(DemoPageBottomSheets::get_type());
  g_type_ensure(DemoPageButtons::get_type());
  g_type_ensure(DemoPageCarousel::get_type());
  g_type_ensure(DemoPageClamp::get_type());
  g_type_ensure(DemoPageDialogs::get_type());
  g_type_ensure(DemoPageLists::get_type());
  g_type_ensure(DemoPageMultiLayout::get_type());
  g_type_ensure(DemoPageNavigationView::get_type());
  g_type_ensure(DemoPageSpinner::get_type());
  g_type_ensure(DemoPageSplitViews::get_type());
  g_type_ensure(DemoPageStyles::get_type());
  g_type_ensure(DemoPageTabView::get_type());
  g_type_ensure(DemoPageToasts::get_type());
  g_type_ensure(DemoPageToggles::get_type());
  g_type_ensure(DemoPageViewSwitcher::get_type());
  g_type_ensure(DemoPageWelcome::get_type());
  g_type_ensure(DemoPageWrapBox::get_type());

  i.init_template();

  i.bind_widget(color_scheme_button, "color_scheme_button");
  i.bind_widget(content_page, "content_page");
  i.bind_widget(sidebar, "sidebar");
  i.bind_widget(split_view, "split_view");
  i.bind_widget(stack, "stack");
  i.bind_widget(toasts_page, "toasts_page");

  auto simple_action_group = Gio::SimpleActionGroup::create();
  simple_action_group->add_action("undo", sigc::mem_fun(*this, &DemoWindow::toast_undo_cb));
  insert_action_group("toast", simple_action_group);

  auto demo_actions = Gio::SimpleActionGroup::create();
  demo_actions->add_action("adaptive-preview",
                           [this]() { set_adaptive_preview(!get_adaptive_preview()); });
  insert_action_group("demo", demo_actions);

  auto manager = StyleManager::get_default();
  manager->property_system_supports_color_schemes().signal_changed().connect(
    sigc::mem_fun(*this, &DemoWindow::notify_system_supports_color_schemes_cb));

  stack->property_visible_child().signal_changed().connect(
    sigc::mem_fun(*this, &DemoWindow::update_content_title));
  sidebar->signal_activated().connect([this]() { split_view->set_show_content(true); });
}

void DemoWindow::color_scheme_button_clicked_cb() {
  auto manager = StyleManager::get_default();

  if (manager->get_dark()) {
    manager->set_color_scheme(ColorScheme::FORCE_LIGHT);
  } else {
    manager->set_color_scheme(ColorScheme::FORCE_DARK);
  }
}

void DemoWindow::update_content_title() {
  if (auto* child = stack->get_visible_child()) {
    content_page->set_title(stack->get_page(*child)->get_title());
  }
}

void DemoWindow::toast_undo_cb() {
  toasts_page->undo();
}

void DemoWindow::notify_system_supports_color_schemes_cb() {
  auto manager = StyleManager::get_default();
  bool supports = manager->get_system_supports_color_schemes();

  color_scheme_button->set_visible(!supports);

  if (supports) {
    manager->set_color_scheme(ColorScheme::DEFAULT);
  }
}

char* DemoWindow::get_color_scheme_icon_name(gboolean dark) {
  return g_strdup(dark ? "light-mode-symbolic" : "dark-mode-symbolic");
}
} // namespace Adw
