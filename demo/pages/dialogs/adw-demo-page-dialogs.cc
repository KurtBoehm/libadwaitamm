#include "adw-demo-page-dialogs.h"

#include <glib/gi18n.h>

#include "adw-demo-utils.h"

namespace Adw {
const char DemoPageDialogs::class_name[] = "AdwDemoPageDialogs";

void DemoPageDialogs::setup_template(Gtk::TemplateWidgetSetup& s) {
  s.set_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/dialogs/adw-demo-page-dialogs.ui");
  s.install_action("demo.alert-dialog",
                   Gtk::ptr_fun_to_mem_fun<&DemoPageDialogs::demo_alert_dialog_cb>());
}

void DemoPageDialogs::init_widget(Gtk::TemplateWidgetInit& i) {
  i.init_template();
}

void DemoPageDialogs::demo_alert_dialog_cb() {
  auto* dialog = Gtk::make_managed<AlertDialog>(
    _("Save Changes?"), _("Open document contains unsaved changes. Changes which are not saved "
                          "will be permanently lost."));

  dialog->add_responses(
    {{"cancel", _("_Cancel")}, {"discard", _("_Discard")}, {"save", _("_Save")}});
  dialog->set_response_appearance("discard", ResponseAppearance::DESTRUCTIVE);
  dialog->set_response_appearance("save", ResponseAppearance::SUGGESTED);
  dialog->set_default_response("save");
  dialog->set_close_response("cancel");

  dialog->signal_response().connect([this](const Glib::ustring& response) {
    show_demo_toast(*this,
                    Toast::create(Glib::ustring::sprintf(_("Dialog response: %s"), response)));
  });

  dialog->present(this);
}
} // namespace Adw
