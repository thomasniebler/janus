// Applies the cached UI shell and its owl favicon before the React bundle loads so
// the page never flashes the wrong chrome. `?ui=<version>` overrides the cache.
// Keep the tables in sync with `src/contexts/uiVersion.ts`.
//
// A separate same-origin file, loaded by a blocking <script src> in index.html's
// <head>, not an inline script: the backend's Content-Security-Policy
// (`script-src 'self'`) blocks inline scripts, which left <html> without its
// `dark` and shell classes until React mounted (JAN-225).
(function () {
  // The per-shell identity class is optional; a shell not listed as light is dark.
  var SHELL_CLASSES = { v1: null, v2: 'ui-v2', v3: 'ui-v3', v4: 'ui-v4', v5: 'ui-v5' };
  var LIGHT_SHELLS = ['v4'];
  var SHELL_ICONS = { v1: '/assets/janus-v1.svg', v2: '/assets/janus-v2.svg', v3: '/assets/janus-v3.svg', v4: '/assets/janus-v4.svg', v5: '/assets/janus-v5.svg' };
  var root = document.documentElement;

  var known = function (value) {
    return Object.prototype.hasOwnProperty.call(SHELL_CLASSES, value);
  };

  var version = null;
  // The `?ui=` override is resolved on its own so that blocked storage
  // (private mode) can never swallow the rollback escape hatch.
  try {
    var forced = new URLSearchParams(window.location.search).get('ui');
    if (known(forced)) {
      version = forced;
    }
  } catch (error) {
    /* No usable override. */
  }

  if (version === null) {
    try {
      var stored = window.localStorage.getItem('ui_version');
      if (known(stored)) {
        version = stored;
      }
    } catch (error) {
      /* Storage unavailable — the backend stays authoritative. */
    }
  }

  version = version || 'v1';
  root.classList.toggle('dark', LIGHT_SHELLS.indexOf(version) === -1);

  Object.keys(SHELL_CLASSES).forEach(function (key) {
    if (SHELL_CLASSES[key]) {
      root.classList.toggle(SHELL_CLASSES[key], key === version);
    }
  });

  // index.html links its <link rel="icon"> before this script, so it already exists.
  var icon = document.querySelector('link[rel~="icon"]');
  if (icon) {
    icon.setAttribute('href', SHELL_ICONS[version]);
  }
})();
