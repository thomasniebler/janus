// The Janus service worker: shows Web Push notifications and opens the app when one is tapped.
// It has no fetch handler and caches nothing, so the app itself always loads from the server.
//
// A push payload is JSON from `push_subscription_service.messages_for`:
// { title, body, url, tag, badge } and, for one question or approval request, { actions, action_token }
// (`push_buttons.for_notice`). Every push must show a notification: browsers (Safari first)
// revoke a subscription whose pushes stay silent.
//
// A pressed button is posted to /api/push/actions with that token; it is the only request this worker makes.

self.addEventListener('install', function () {
  self.skipWaiting();
});

self.addEventListener('activate', function (event) {
  event.waitUntil(self.clients.claim());
});

// Only a path on this origin may be opened from a notification.
function safePath(value) {
  return typeof value === 'string' && value.charAt(0) === '/' && value.charAt(1) !== '/' && value.charAt(1) !== '\\'
    ? value
    : '/';
}

// The answer buttons of a notification, as many as this device shows (two on most; none on iPhone and iPad).
function safeButtons(value) {
  var room = typeof Notification !== 'undefined' && typeof Notification.maxActions === 'number' ? Notification.maxActions : 0;
  if (!Array.isArray(value) || room < 1) return [];
  var buttons = value
    .filter(function (entry) {
      return entry && typeof entry.action === 'string' && entry.action && typeof entry.title === 'string' && entry.title;
    })
    .map(function (entry) {
      return { action: entry.action, title: entry.title };
    });
  if (buttons.length <= room) return buttons;
  // Too many for this device: the answers come first, and Skip gives way (dismissing skips nothing either way).
  return buttons.slice(0, room);
}

// Sends a pressed button to the server. The notification's own token authorizes it, so no cookie goes along.
function pressButton(token, action) {
  return fetch('/api/push/actions', {
    method: 'POST',
    credentials: 'omit',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token: token, action: action }),
  }).then(function (response) {
    if (!response.ok) throw new Error('not applied');
  });
}

function openApp(path) {
  return self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (windows) {
    var target = windows[0];
    if (!target) return self.clients.openWindow(path);
    return target
      .navigate(path)
      .then(function (client) {
        return (client || target).focus();
      })
      .catch(function () {
        return self.clients.openWindow(path);
      });
  });
}

self.addEventListener('push', function (event) {
  var data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (error) {
    data = {};
  }
  if (!data || typeof data !== 'object') data = {};
  var title = typeof data.title === 'string' && data.title ? data.title : 'Janus';
  var options = {
    body: typeof data.body === 'string' ? data.body : '',
    icon: '/icons/icon-192.png',
    data: { url: safePath(data.url) },
  };
  var buttons = safeButtons(data.actions);
  if (buttons.length && typeof data.action_token === 'string' && data.action_token) {
    options.actions = buttons;
    options.data.token = data.action_token;
  }
  if (typeof data.tag === 'string' && data.tag) {
    options.tag = data.tag;
    // A reminder replaces the notification with its tag; without this it would do so silently.
    options.renotify = true;
  }

  var work = [self.registration.showNotification(title, options)];
  if (typeof data.badge === 'number' && self.navigator && self.navigator.setAppBadge) {
    // A badge is a nicety: a failure must not fail the push.
    work.push(self.navigator.setAppBadge(data.badge).catch(function () {}));
  }
  event.waitUntil(Promise.all(work));
});

self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  var data = event.notification.data || {};
  var path = safePath(data.url);
  if (event.action && typeof data.token === 'string' && data.token) {
    // A button: answer without opening the app. If the answer does not count any more, show the item instead.
    event.waitUntil(
      pressButton(data.token, event.action).catch(function () {
        return openApp(path);
      }),
    );
    return;
  }
  event.waitUntil(openApp(path));
});
