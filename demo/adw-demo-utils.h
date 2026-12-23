#pragma once

#include <string>

#include <libadwaitamm.h>

namespace Adw {
// Show a toast in the toast overlay that contains the widget.
inline void show_demo_toast(Gtk::Widget& widget, const Glib::RefPtr<Toast>& toast) {
  if (auto* overlay = dynamic_cast<ToastOverlay*>(widget.get_ancestor(ToastOverlay::get_type()))) {
    overlay->add_toast(toast);
  }
}

// Present the object “dialog” of a UI file in “pages”.
// The returned builder gives access to the other objects in the file.
inline Glib::RefPtr<Gtk::Builder> show_demo_dialog(Gtk::Widget& parent, const std::string& path) {
  auto builder = Gtk::Builder::create_from_resource("/org/gnome/Adwaitamm1/Demo/ui/pages/" + path);
  builder->get_widget<Dialog>("dialog")->present(&parent);
  return builder;
}
} // namespace Adw
