/* Copyright (c) 2019 Roger Ferrer <rofirrim@gmail.com>
 * Copyright (c) 2026 Kurt Böhm <kurbo96@gmail.com>
 *
 * This file is part of libadwaitamm.
 *
 * libadwaitamm is free software: you can redistribute it and/or modify it
 * under the terms of the GNU Lesser General Public License as published
 * by the Free Software Foundation, either version 2.1 of the License,
 * or (at your option) any later version.
 *
 * libadwaitamm is distributed in the hope that it will be useful, but
 * WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

// libadwaitamm/tools/extra_defs_gen/generate_defs_libadwaita.cc
//
// Prints libadwaita_signals.defs (properties and signals) to stdout, one
// get_defs() call per wrapped GObject type. Built as the
// generate_defs_libadwaita executable; run via `ninja gen-signals` in a
// maintainer-mode meson build (see tools/generate_signals.sh) or from
// tools/generate_defs_and_docs.sh. See tools/README.md.
//
// When a class is added to (or removed from) libadwaita/src/*.hg, add (or
// remove) its ADW_TYPE_* here too, in alphabetical order by type name (not
// grouped by .hg file) -- otherwise its properties/signals are silently
// left out of libadwaita_signals.defs.

// We always need to generate the .defs for all types because the code
// using deprecated API is generated unconditionally and only disabled
// at compile time.
#undef LIBADWAITA_DISABLE_DEPRECATED

#include <adwaita.h>
#include <glibmm_generate_extra_defs/generate_extra_defs.h>
#include <iostream>

int main(int, char**) {
  adw_init();

  std::cout << get_defs(ADW_TYPE_ABOUT_DIALOG);
  std::cout << get_defs(ADW_TYPE_ABOUT_WINDOW);
  std::cout << get_defs(ADW_TYPE_ACTION_ROW);
  std::cout << get_defs(ADW_TYPE_ALERT_DIALOG);
  std::cout << get_defs(ADW_TYPE_ANIMATION);
  std::cout << get_defs(ADW_TYPE_ANIMATION_TARGET);
  std::cout << get_defs(ADW_TYPE_APPLICATION);
  std::cout << get_defs(ADW_TYPE_APPLICATION_WINDOW);
  std::cout << get_defs(ADW_TYPE_AVATAR);
  std::cout << get_defs(ADW_TYPE_BANNER);
  std::cout << get_defs(ADW_TYPE_BIN);
  std::cout << get_defs(ADW_TYPE_BOTTOM_SHEET);
  std::cout << get_defs(ADW_TYPE_BREAKPOINT);
  std::cout << get_defs(ADW_TYPE_BREAKPOINT_BIN);
  std::cout << get_defs(ADW_TYPE_BUTTON_CONTENT);
  std::cout << get_defs(ADW_TYPE_BUTTON_ROW);
  std::cout << get_defs(ADW_TYPE_CALLBACK_ANIMATION_TARGET);
  std::cout << get_defs(ADW_TYPE_CAROUSEL);
  std::cout << get_defs(ADW_TYPE_CAROUSEL_INDICATOR_DOTS);
  std::cout << get_defs(ADW_TYPE_CAROUSEL_INDICATOR_LINES);
  std::cout << get_defs(ADW_TYPE_CLAMP);
  std::cout << get_defs(ADW_TYPE_CLAMP_LAYOUT);
  std::cout << get_defs(ADW_TYPE_CLAMP_SCROLLABLE);
  std::cout << get_defs(ADW_TYPE_COMBO_ROW);
#if ADW_CHECK_VERSION(1, 10, 0)
  std::cout << get_defs(ADW_TYPE_CSS_CLASS_BINDING);
#endif
  std::cout << get_defs(ADW_TYPE_DIALOG);
  std::cout << get_defs(ADW_TYPE_ENTRY_ROW);
  std::cout << get_defs(ADW_TYPE_ENUM_LIST_ITEM);
  std::cout << get_defs(ADW_TYPE_ENUM_LIST_MODEL);
  std::cout << get_defs(ADW_TYPE_EXPANDER_ROW);
  std::cout << get_defs(ADW_TYPE_FLAP);
  std::cout << get_defs(ADW_TYPE_HEADER_BAR);
  std::cout << get_defs(ADW_TYPE_INLINE_VIEW_SWITCHER);
  std::cout << get_defs(ADW_TYPE_LAYOUT);
  std::cout << get_defs(ADW_TYPE_LAYOUT_SLOT);
  std::cout << get_defs(ADW_TYPE_LEAFLET);
  std::cout << get_defs(ADW_TYPE_LEAFLET_PAGE);
  std::cout << get_defs(ADW_TYPE_MESSAGE_DIALOG);
#if ADW_CHECK_VERSION(1, 6, 0)
  std::cout << get_defs(ADW_TYPE_MULTI_LAYOUT_VIEW);
#endif
#if ADW_CHECK_VERSION(1, 4, 0)
  std::cout << get_defs(ADW_TYPE_NAVIGATION_PAGE);
#endif
#if ADW_CHECK_VERSION(1, 4, 0)
  std::cout << get_defs(ADW_TYPE_NAVIGATION_SPLIT_VIEW);
#endif
#if ADW_CHECK_VERSION(1, 4, 0)
  std::cout << get_defs(ADW_TYPE_NAVIGATION_VIEW);
#endif
  std::cout << get_defs(ADW_TYPE_NONE_ANIMATION_TARGET);
#if ADW_CHECK_VERSION(1, 4, 0)
  std::cout << get_defs(ADW_TYPE_OVERLAY_SPLIT_VIEW);
#endif
  std::cout << get_defs(ADW_TYPE_PASSWORD_ENTRY_ROW);
#if ADW_CHECK_VERSION(1, 5, 0)
  std::cout << get_defs(ADW_TYPE_PREFERENCES_DIALOG);
#endif
  std::cout << get_defs(ADW_TYPE_PREFERENCES_GROUP);
  std::cout << get_defs(ADW_TYPE_PREFERENCES_PAGE);
  std::cout << get_defs(ADW_TYPE_PREFERENCES_ROW);
  std::cout << get_defs(ADW_TYPE_PREFERENCES_WINDOW);
  std::cout << get_defs(ADW_TYPE_PROPERTY_ANIMATION_TARGET);
#if ADW_CHECK_VERSION(1, 8, 0)
  std::cout << get_defs(ADW_TYPE_SHORTCUTS_DIALOG);
#endif
#if ADW_CHECK_VERSION(1, 8, 0)
  std::cout << get_defs(ADW_TYPE_SHORTCUTS_ITEM);
#endif
#if ADW_CHECK_VERSION(1, 8, 0)
  std::cout << get_defs(ADW_TYPE_SHORTCUTS_SECTION);
#endif
#if ADW_CHECK_VERSION(1, 8, 0)
  std::cout << get_defs(ADW_TYPE_SHORTCUT_LABEL);
#endif
#if ADW_CHECK_VERSION(1, 9, 0)
  std::cout << get_defs(ADW_TYPE_SIDEBAR);
#endif
#if ADW_CHECK_VERSION(1, 9, 0)
  std::cout << get_defs(ADW_TYPE_SIDEBAR_ITEM);
#endif
#if ADW_CHECK_VERSION(1, 9, 0)
  std::cout << get_defs(ADW_TYPE_SIDEBAR_SECTION);
#endif
  std::cout << get_defs(ADW_TYPE_SPINNER);
  std::cout << get_defs(ADW_TYPE_SPINNER_PAINTABLE);
#if ADW_CHECK_VERSION(1, 4, 0)
  std::cout << get_defs(ADW_TYPE_SPIN_ROW);
#endif
  std::cout << get_defs(ADW_TYPE_SPLIT_BUTTON);
  std::cout << get_defs(ADW_TYPE_SPRING_ANIMATION);
  std::cout << get_defs(ADW_TYPE_SQUEEZER);
  std::cout << get_defs(ADW_TYPE_SQUEEZER_PAGE);
  std::cout << get_defs(ADW_TYPE_STATUS_PAGE);
  std::cout << get_defs(ADW_TYPE_STYLE_MANAGER);
  std::cout << get_defs(ADW_TYPE_SWIPEABLE);
  std::cout << get_defs(ADW_TYPE_SWIPE_TRACKER);
#if ADW_CHECK_VERSION(1, 4, 0)
  std::cout << get_defs(ADW_TYPE_SWITCH_ROW);
#endif
  std::cout << get_defs(ADW_TYPE_TAB_BAR);
  std::cout << get_defs(ADW_TYPE_TAB_BUTTON);
  std::cout << get_defs(ADW_TYPE_TAB_OVERVIEW);
  std::cout << get_defs(ADW_TYPE_TAB_PAGE);
  std::cout << get_defs(ADW_TYPE_TAB_VIEW);
  std::cout << get_defs(ADW_TYPE_TIMED_ANIMATION);
  std::cout << get_defs(ADW_TYPE_TOAST);
  std::cout << get_defs(ADW_TYPE_TOAST_OVERLAY);
#if ADW_CHECK_VERSION(1, 7, 0)
  std::cout << get_defs(ADW_TYPE_TOGGLE);
  std::cout << get_defs(ADW_TYPE_TOGGLE_GROUP);
#endif
#if ADW_CHECK_VERSION(1, 7, 0)
  std::cout << get_defs(ADW_TYPE_TOGGLE_GROUP);
#endif
  std::cout << get_defs(ADW_TYPE_TOOLBAR_VIEW);
  std::cout << get_defs(ADW_TYPE_VIEW_STACK);
  std::cout << get_defs(ADW_TYPE_VIEW_STACK_PAGE);
#if ADW_CHECK_VERSION(1, 4, 0)
  std::cout << get_defs(ADW_TYPE_VIEW_STACK_PAGES);
#endif
  std::cout << get_defs(ADW_TYPE_VIEW_SWITCHER);
  std::cout << get_defs(ADW_TYPE_VIEW_SWITCHER_BAR);
#if ADW_CHECK_VERSION(1, 9, 0)
  std::cout << get_defs(ADW_TYPE_VIEW_SWITCHER_SIDEBAR);
#endif
  std::cout << get_defs(ADW_TYPE_VIEW_SWITCHER_TITLE);
  std::cout << get_defs(ADW_TYPE_WINDOW);
  std::cout << get_defs(ADW_TYPE_WINDOW_TITLE);
#if ADW_CHECK_VERSION(1, 7, 0)
  std::cout << get_defs(ADW_TYPE_WRAP_BOX);
#endif
#if ADW_CHECK_VERSION(1, 7, 0)
  std::cout << get_defs(ADW_TYPE_WRAP_LAYOUT);
#endif
}
