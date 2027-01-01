// The Janus service worker: shows Web Push notifications and opens the app when one is tapped.
// It has no fetch handler and caches nothing, so the app itself always loads from the server.
//
// A push payload is JSON from `push_subscription_service.messages_for`:
// { title, body, url, tag, badge }. Every push must show a notification: browsers (Safari first)
// revoke a subscription whose pushes stay silent.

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
  var path = safePath(event.notification.data && event.notification.data.url);
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (windows) {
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
    }),
  );
});
