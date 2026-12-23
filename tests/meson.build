test_env = [
  'G_TEST_SRCDIR=@0@'.format(meson.current_source_dir()),
  'G_TEST_BUILDDIR=@0@'.format(meson.current_build_dir()),
  'G_DEBUG=gc-friendly,fatal-warnings',
  'GSETTINGS_BACKEND=memory',
  'PYTHONDONTWRITEBYTECODE=yes',
  'MALLOC_CHECK_=2',
  'GTK_A11Y=none',
]

# With -Db_sanitize=address, only look for leaks in tests that do not initialize GTK,
# as its dependencies leak memory. test-ownership finds leaked references without it.
leak_checked_tests = ['test-breakpoint-condition']

test_cppflags = [
  '-DADW_LOG_DOMAIN="Adwaita"',
  '-DTEST_DATA_DIR="@0@/data"'.format(meson.current_source_dir()),
]

test_link_args = []
use_pie = false

cpp = meson.get_compiler('cpp')
if cpp.get_argument_syntax() != 'msvc'
  test_link_args += '-fPIC'
  use_pie = true
endif

# Same GResource bundle the C test suite uses, so tests that construct
# widgets from AppStream metadata (e.g. AboutDialog/AboutWindow) can find it.
test_resources = gnome.compile_resources(
  'adwaita-test-resources',
  'tests.gresources.xml',
  source_dir: join_paths(meson.current_source_dir()),
  c_name: 'test',
)

# Tests that need the compiled-in AppStream metadata resource.
tests_needing_resources = [
  'test-about-dialog',
  'test-about-window',
]

test_names = [
  'test-about-dialog',
  'test-about-window',
  'test-accent-color',
  'test-action-row',
  'test-alert-dialog',
  'test-animation',
  'test-animation-target',
  'test-application-window',
  'test-avatar',
  'test-banner',
  'test-bin',
  'test-bottom-sheet',
  'test-button-content',
  'test-button-row',
  'test-breakpoint',
  'test-breakpoint-condition',
  'test-breakpoint-bin',
  'test-carousel',
  'test-carousel-indicator-dots',
  'test-carousel-indicator-lines',
  'test-clamp',
  'test-clamp-layout',
  'test-clamp-scrollable',
  'test-dialog',
  'test-combo-row',
  'test-easing',
  'test-entry-row',
  'test-enum-list-model',
  'test-expander-row',
  'test-flap',
  'test-header-bar',
  'test-inline-view-switcher',
  'test-leaflet',
  'test-message-dialog',
  'test-multi-layout-view',
  'test-navigation-split-view',
  'test-navigation-view',
  'test-overlay-split-view',
  'test-ownership',
  'test-password-entry-row',
  'test-preferences-dialog',
  'test-preferences-group',
  'test-preferences-page',
  'test-preferences-row',
  'test-preferences-window',
  'test-shortcut-label',
  'test-sidebar',
  'test-sidebar-item',
  'test-sidebar-section',
  'test-spin-row',
  'test-spinner',
  'test-spinner-paintable',
  'test-split-button',
  'test-squeezer',
  'test-status-page',
  'test-style-manager',
  'test-swipeable',
  'test-switch-row',
  'test-tab-bar',
  'test-tab-button',
  'test-tab-overview',
  'test-tab-view',
  'test-timed-animation',
  'test-toast',
  'test-toast-overlay',
  'test-toggle-group',
  'test-toolbar-view',
  'test-view-switcher',
  'test-view-switcher-bar',
  'test-view-switcher-sidebar',
  'test-window',
  'test-window-title',
  'test-wrap-layout',
]

if libadwaita_has_1_10
  test_names += 'test-css-class-binding'
endif

foreach test_name : test_names
  test_sources = [test_name + '.cc']
  if tests_needing_resources.contains(test_name)
    test_sources += test_resources
  endif

  t = executable(test_name, test_sources,
                     cpp_args: test_cppflags,
                    link_args: test_link_args,
                 dependencies: libadwaitamm_own_dep,
                          pie: use_pie)
  detect_leaks = leak_checked_tests.contains(test_name) ? 1 : 0
  test(test_name, t, env: test_env + ['ASAN_OPTIONS=detect_leaks=@0@'.format(detect_leaks)])
endforeach
