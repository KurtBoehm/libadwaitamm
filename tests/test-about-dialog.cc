/*
 * Copyright (C) 2022 Purism SPC
 * Copyright (C) 2024 GNOME Foundation Inc.
 * Copyright (C) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 *
 * Author: Alice Mikhaylenko <alice.mikhaylenko@puri.sm>
 * Author: Kurt Böhm <kurbo96@gmail.com>
 */

#include <vector>

#include <adwaita.h>
#include <giomm.h>
#include <glib.h>
#include <glibmm.h>
#include <gobject/gobject.h>
#include <gtk/gtk.h>
#include <gtkmm.h>
#include <libadwaitamm.h>
#include <libadwaitamm/init.h> // Adw::init

#include "adwaita-test-resources.h"

static void test_adw_about_dialog_create() {
  Adw::AboutDialog dialog;

  std::vector<Glib::ustring> developers{"Angela Avery"};
  std::vector<Glib::ustring> designers{"GNOME Design Team"};
  std::vector<Glib::ustring> artists{"GNOME Design Team"};
  std::vector<Glib::ustring> documenters{"Angela Avery"};
  std::vector<Glib::ustring> credits{"Angela Avery"};
  std::vector<Glib::ustring> acknowledgements{"Angela Avery"};

  dialog.set_application_name("Example");
  dialog.set_application_icon("org.gnome.Example");
  dialog.set_developer_name("Angela Avery");
  dialog.set_version("1.2.3");
  dialog.set_release_notes_version("1.2.0");
  dialog.set_release_notes("<p>Example</p>");
  dialog.set_comments("Comments");
  dialog.set_website("https://example.org");
  dialog.set_issue_url("https://example.org");
  dialog.set_support_url("https://example.org");
  dialog.set_debug_info("Debug");
  dialog.set_debug_info_filename("debug.txt");
  dialog.set_developers(developers);
  dialog.set_designers(designers);
  dialog.set_artists(artists);
  dialog.set_documenters(documenters);
  dialog.set_translator_credits("translator-credits");
  dialog.set_copyright("© 2022 Angela Avery");
  dialog.set_license_type(Gtk::License::GPL_3_0);
#if ADW_CHECK_VERSION(1, 10, 0)
  dialog.set_other_apps_title("Example");
#endif

  g_assert_true(dialog.get_appdata_resource_path() == "");
  g_assert_true(dialog.get_application_name() == "Example");
  g_assert_true(dialog.get_application_icon() == "org.gnome.Example");
  g_assert_true(dialog.get_developer_name() == "Angela Avery");
  g_assert_true(dialog.get_version() == "1.2.3");
  g_assert_true(dialog.get_release_notes_version() == "1.2.0");
  g_assert_true(dialog.get_release_notes() == "<p>Example</p>");

  g_assert_true(dialog.get_comments() == "Comments");
  g_assert_true(dialog.get_website() == "https://example.org");
  g_assert_true(dialog.get_issue_url() == "https://example.org");
  g_assert_true(dialog.get_support_url() == "https://example.org");
  g_assert_true(dialog.get_debug_info() == "Debug");
  g_assert_true(dialog.get_debug_info_filename() == "debug.txt");

  g_assert_true(dialog.get_developers() == developers);
  g_assert_true(dialog.get_designers() == designers);
  g_assert_true(dialog.get_artists() == artists);
  g_assert_true(dialog.get_documenters() == documenters);

  g_assert_true(dialog.get_translator_credits() == "translator-credits");
  g_assert_true(dialog.get_copyright() == "© 2022 Angela Avery");
  g_assert_true(dialog.get_license_type() == Gtk::License::GPL_3_0);
#if ADW_CHECK_VERSION(1, 10, 0)
  g_assert_true(dialog.get_other_apps_title() == "Example");
#endif

  dialog.add_link("Example", "https://example.org");
  dialog.add_credit_section("Example", credits);
  dialog.add_acknowledgement_section("Example", acknowledgements);
  dialog.add_legal_section("Example", "© 2022 Example", Gtk::License::GPL_3_0, "");
  dialog.add_legal_section("Example", "© 2022 Example", Gtk::License::CUSTOM, "License");
  dialog.add_other_app("org.example.App", "Example App", "Example summary");
}

// Some versions of the libraries that libadwaita uses for this end the notes with a newline.
static Glib::ustring without_newline(const Glib::ustring& notes) {
  return !notes.empty() && *notes.rbegin() == '\n' ? notes.substr(0, notes.size() - 1) : notes;
}

static void test_adw_about_dialog_from_appdata() {
  const Glib::ustring resource_path =
    "/org/gnome/Adwaita1/Test/org.gnome.Adwaita1.Test.metainfo.xml";

  {
    Adw::AboutDialog dialog(resource_path, "1.0");

    g_assert_true(dialog.get_appdata_resource_path() == resource_path);
    g_assert_true(without_newline(dialog.get_release_notes()) == "<p>Testing Build</p>");
    g_assert_true(dialog.get_release_notes_version() == "1.0");
    g_assert_true(dialog.get_version() == "1.0");
    g_assert_true(dialog.get_application_icon() == "org.gnome.Adwaita1.Test");
    g_assert_true(dialog.get_application_name() == "Adwaita Test");
    g_assert_true(dialog.get_developer_name() == "The GNOME Project");
    g_assert_true(dialog.get_issue_url() == "https://github.com/KurtBoehm/libadwaitamm/issues");
    g_assert_true(dialog.get_support_url() == "https://github.com/KurtBoehm/libadwaitamm/issues");
    g_assert_true(dialog.get_website() == "https://github.com/KurtBoehm/libadwaitamm");
    g_assert_true(dialog.get_license_type() == Gtk::License::LGPL_2_1);
  }

  {
    Adw::AboutDialog dialog(resource_path, "0.1");

    g_assert_true(dialog.get_appdata_resource_path() == resource_path);
    g_assert_true(without_newline(dialog.get_release_notes()) == "<p>Testing Build Older</p>");
    g_assert_true(dialog.get_release_notes_version() == "0.1");
    g_assert_true(dialog.get_version() == "1.0");
  }

  {
    // The C test passes NULL here; the constructor's own conversion falls
    // back to "" for a null release_notes_version, so this is equivalent.
    Adw::AboutDialog dialog(resource_path, "");

    g_assert_true(dialog.get_appdata_resource_path() == resource_path);
    g_assert_true(dialog.get_release_notes() == "");
    g_assert_true(dialog.get_release_notes_version() == "");
    g_assert_true(dialog.get_version() == "1.0");
  }
}

static void test_adw_about_dialog_application_name() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_application_name().signal_changed().connect([&notified] { ++notified; });

  Glib::ustring name = dialog.get_property<Glib::ustring>("application-name");
  g_assert_true(name == "");

  dialog.set_application_name("Test App");
  g_assert_true(dialog.get_application_name() == "Test App");
  g_assert_true(notified == 1);

  dialog.set_property<Glib::ustring>("application-name", "Test App 2");
  g_assert_true(dialog.get_application_name() == "Test App 2");
  g_assert_true(notified == 2);
}

static void test_adw_about_dialog_application_icon() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_application_icon().signal_changed().connect([&notified] { ++notified; });

  dialog.set_application_icon("test-icon-symbolic");
  g_assert_true(dialog.get_application_icon() == "test-icon-symbolic");
  g_assert_true(notified == 1);

  dialog.set_property<Glib::ustring>("application-icon", "other-icon-symbolic");
  g_assert_true(dialog.get_application_icon() == "other-icon-symbolic");
  g_assert_true(notified == 2);
}

static void test_adw_about_dialog_developer_name() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_developer_name().signal_changed().connect([&notified] { ++notified; });

  dialog.set_developer_name("A Developer");
  g_assert_true(dialog.get_developer_name() == "A Developer");
  g_assert_true(notified == 1);

  dialog.set_property<Glib::ustring>("developer-name", "Another Developer");
  g_assert_true(dialog.get_developer_name() == "Another Developer");
  g_assert_true(notified == 2);
}

static void test_adw_about_dialog_version() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_version().signal_changed().connect([&notified] { ++notified; });

  dialog.set_version("1.0.0");
  g_assert_true(dialog.get_version() == "1.0.0");
  g_assert_true(notified == 1);

  dialog.set_property<Glib::ustring>("version", "2.0.0");
  g_assert_true(dialog.get_version() == "2.0.0");
  g_assert_true(notified == 2);
}

static void test_adw_about_dialog_release_notes() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_release_notes().signal_changed().connect([&notified] { ++notified; });

  Glib::ustring notes = dialog.get_property<Glib::ustring>("release-notes");
  g_assert_true(notes == "");

  dialog.set_release_notes("<p>Initial release</p>");
  g_assert_true(dialog.get_release_notes() == "<p>Initial release</p>");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_release_notes_version() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_release_notes_version().signal_changed().connect([&notified] { ++notified; });

  dialog.set_release_notes_version("1.5.0");
  g_assert_true(dialog.get_release_notes_version() == "1.5.0");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_comments() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_comments().signal_changed().connect([&notified] { ++notified; });

  dialog.set_comments("Some comments");
  g_assert_true(dialog.get_comments() == "Some comments");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_website() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_website().signal_changed().connect([&notified] { ++notified; });

  dialog.set_website("https://example.com");
  g_assert_true(dialog.get_website() == "https://example.com");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_support_url() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_support_url().signal_changed().connect([&notified] { ++notified; });

  dialog.set_support_url("https://example.com/support");
  g_assert_true(dialog.get_support_url() == "https://example.com/support");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_issue_url() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_issue_url().signal_changed().connect([&notified] { ++notified; });

  dialog.set_issue_url("https://example.com/issues");
  g_assert_true(dialog.get_issue_url() == "https://example.com/issues");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_debug_info() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_debug_info().signal_changed().connect([&notified] { ++notified; });

  dialog.set_debug_info("debug: ok");
  g_assert_true(dialog.get_debug_info() == "debug: ok");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_debug_info_filename() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_debug_info_filename().signal_changed().connect([&notified] { ++notified; });

  dialog.set_debug_info_filename("debug-info.txt");
  g_assert_true(dialog.get_debug_info_filename() == "debug-info.txt");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_copyright() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_copyright().signal_changed().connect([&notified] { ++notified; });

  dialog.set_copyright("© 2026 Someone");
  g_assert_true(dialog.get_copyright() == "© 2026 Someone");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_license() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_license().signal_changed().connect([&notified] { ++notified; });

  dialog.set_license("Custom license text");
  g_assert_true(dialog.get_license() == "Custom license text");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_license_type() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_license_type().signal_changed().connect([&notified] { ++notified; });

  Gtk::License license_type = dialog.get_property<Gtk::License>("license-type");
  g_assert_true(license_type == Gtk::License::UNKNOWN);

  dialog.set_license_type(Gtk::License::GPL_3_0);
  g_assert_true(dialog.get_license_type() == Gtk::License::GPL_3_0);
  g_assert_true(notified == 1);

  dialog.set_property<Gtk::License>("license-type", Gtk::License::MIT_X11);
  g_assert_true(dialog.get_license_type() == Gtk::License::MIT_X11);
  g_assert_true(notified == 2);
}

static void test_adw_about_dialog_translator_credits() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_translator_credits().signal_changed().connect([&notified] { ++notified; });

  dialog.set_translator_credits("Translator One");
  g_assert_true(dialog.get_translator_credits() == "Translator One");
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_developers() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_developers().signal_changed().connect([&notified] { ++notified; });

  std::vector<Glib::ustring> devs = dialog.get_developers();
  g_assert_true(devs.empty());

  std::vector<Glib::ustring> new_devs{"Dev One", "Dev Two"};
  dialog.set_developers(new_devs);
  g_assert_true(dialog.get_developers() == new_devs);
  g_assert_true(notified == 1);
}

static void test_adw_about_dialog_designers() {
  Adw::AboutDialog dialog;

  std::vector<Glib::ustring> designers{"Designer One"};
  dialog.set_designers(designers);
  g_assert_true(dialog.get_designers() == designers);
}

static void test_adw_about_dialog_artists() {
  Adw::AboutDialog dialog;

  std::vector<Glib::ustring> artists{"Artist One"};
  dialog.set_artists(artists);
  g_assert_true(dialog.get_artists() == artists);
}

static void test_adw_about_dialog_documenters() {
  Adw::AboutDialog dialog;

  std::vector<Glib::ustring> documenters{"Documenter One"};
  dialog.set_documenters(documenters);
  g_assert_true(dialog.get_documenters() == documenters);
}

#if ADW_CHECK_VERSION(1, 10, 0)
static void test_adw_about_dialog_other_apps_title() {
  Adw::AboutDialog dialog;

  int notified = 0;
  dialog.property_other_apps_title().signal_changed().connect([&notified] { ++notified; });

  dialog.set_other_apps_title("Other Apps");
  g_assert_true(dialog.get_other_apps_title() == "Other Apps");
  g_assert_true(notified == 1);
}
#endif

static void test_adw_about_dialog_add_link() {
  Adw::AboutDialog dialog;

  // No getter is exposed for links; just ensure this doesn't crash.
  dialog.add_link("Donate", "https://example.com/donate");
}

static void test_adw_about_dialog_add_credit_section() {
  Adw::AboutDialog dialog;

  std::vector<Glib::ustring> people{"Contributor One"};
  dialog.add_credit_section("Contributors", people);
}

static void test_adw_about_dialog_add_acknowledgement_section() {
  Adw::AboutDialog dialog;

  std::vector<Glib::ustring> people{"Sponsor One"};
  dialog.add_acknowledgement_section("Sponsors", people);
}

static void test_adw_about_dialog_add_legal_section() {
  Adw::AboutDialog dialog;

  dialog.add_legal_section("Third-Party Library", "© 2026 Library Author", Gtk::License::MIT_X11,
                           "");
}

static void test_adw_about_dialog_add_other_app() {
  Adw::AboutDialog dialog;

  dialog.add_other_app("org.example.OtherApp", "Other App", "A companion application");
}

static void test_adw_about_dialog_activate_link_signal() {
  Adw::AboutDialog dialog;

  int activated_links = 0;
  Glib::ustring last_activated_uri = "";
  dialog.signal_activate_link().connect(
    [&activated_links, &last_activated_uri](const Glib::ustring& uri) {
      activated_links++;
      last_activated_uri = uri;
      return true;
    },
    false);

  gboolean handled = FALSE;
  g_signal_emit_by_name(dialog.gobj(), "activate-link", "https://example.com", &handled);

  g_assert_true(activated_links == 1);
  g_assert_true(last_activated_uri == "https://example.com");
  g_assert_true(handled);
}

int main(int argc, char* argv[]) {
  gtk_test_init(&argc, &argv, nullptr);
  Adw::init();

  GResource* test_resources = test_get_resource();
  g_resources_register(test_resources);

  g_test_add_func("/Adwaita/AboutDialog/create", test_adw_about_dialog_create);
  g_test_add_func("/Adwaita/AboutDialog/from_appdata", test_adw_about_dialog_from_appdata);
  g_test_add_func("/Adwaita/AboutDialog/application_name", test_adw_about_dialog_application_name);
  g_test_add_func("/Adwaita/AboutDialog/application_icon", test_adw_about_dialog_application_icon);
  g_test_add_func("/Adwaita/AboutDialog/developer_name", test_adw_about_dialog_developer_name);
  g_test_add_func("/Adwaita/AboutDialog/version", test_adw_about_dialog_version);
  g_test_add_func("/Adwaita/AboutDialog/release_notes", test_adw_about_dialog_release_notes);
  g_test_add_func("/Adwaita/AboutDialog/release_notes_version",
                  test_adw_about_dialog_release_notes_version);
  g_test_add_func("/Adwaita/AboutDialog/comments", test_adw_about_dialog_comments);
  g_test_add_func("/Adwaita/AboutDialog/website", test_adw_about_dialog_website);
  g_test_add_func("/Adwaita/AboutDialog/support_url", test_adw_about_dialog_support_url);
  g_test_add_func("/Adwaita/AboutDialog/issue_url", test_adw_about_dialog_issue_url);
  g_test_add_func("/Adwaita/AboutDialog/debug_info", test_adw_about_dialog_debug_info);
  g_test_add_func("/Adwaita/AboutDialog/debug_info_filename",
                  test_adw_about_dialog_debug_info_filename);
  g_test_add_func("/Adwaita/AboutDialog/copyright", test_adw_about_dialog_copyright);
  g_test_add_func("/Adwaita/AboutDialog/license", test_adw_about_dialog_license);
  g_test_add_func("/Adwaita/AboutDialog/license_type", test_adw_about_dialog_license_type);
  g_test_add_func("/Adwaita/AboutDialog/translator_credits",
                  test_adw_about_dialog_translator_credits);
  g_test_add_func("/Adwaita/AboutDialog/developers", test_adw_about_dialog_developers);
  g_test_add_func("/Adwaita/AboutDialog/designers", test_adw_about_dialog_designers);
  g_test_add_func("/Adwaita/AboutDialog/artists", test_adw_about_dialog_artists);
  g_test_add_func("/Adwaita/AboutDialog/documenters", test_adw_about_dialog_documenters);
#if ADW_CHECK_VERSION(1, 10, 0)
  g_test_add_func("/Adwaita/AboutDialog/other_apps_title", test_adw_about_dialog_other_apps_title);
#endif
  g_test_add_func("/Adwaita/AboutDialog/add_link", test_adw_about_dialog_add_link);
  g_test_add_func("/Adwaita/AboutDialog/add_credit_section",
                  test_adw_about_dialog_add_credit_section);
  g_test_add_func("/Adwaita/AboutDialog/add_acknowledgement_section",
                  test_adw_about_dialog_add_acknowledgement_section);
  g_test_add_func("/Adwaita/AboutDialog/add_legal_section",
                  test_adw_about_dialog_add_legal_section);
  g_test_add_func("/Adwaita/AboutDialog/add_other_app", test_adw_about_dialog_add_other_app);
  g_test_add_func("/Adwaita/AboutDialog/activate_link_signal",
                  test_adw_about_dialog_activate_link_signal);

  return g_test_run();
}