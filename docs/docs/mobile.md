# Phone and notifications

Janus runs in the browser of your phone, and you can add it to the Home Screen
so it opens like an app, full screen and with its own icon. An installed Janus
can notify you when something new lands in your
[action inbox](inbox.md#the-action-inbox).

Notifications need a Janus address that starts with `https://`. An address
that works only on your home network is fine, as long as the phone can reach
it when you set things up.

## Add Janus to the Home Screen

**iPhone and iPad** (iOS 16.4 or later):

1. Open your Janus address in Safari and sign in.
2. Tap the Share button, then **Add to Home Screen**, then **Add**.
3. Open Janus from the new icon and sign in once more. The installed app keeps
   its own session.

**Android:** open Janus in Chrome, open the menu, and choose **Add to Home
screen** or **Install app**.

**Desktop:** Chrome and Edge offer **Install Janus** in the address bar. This
is optional; notifications also work in a normal browser tab.

## Turn on notifications

Do this on every device that should be notified:

1. Open **Settings → Security → Notifications**. On an iPhone or iPad, do
   this in the app you opened from the Home Screen, not in a Safari tab.
2. Press **Turn on notifications** and allow them when the device asks.
3. Press **Send test** next to the new entry. A notification should arrive
   within a few seconds.

The list shows every device that receives notifications, when it was added,
and when a notification last reached it. **Remove** stops notifications for a
device. You can have up to ten.

## What you are notified about

Janus checks your action inbox once a minute and notifies you about items
that were not there before:

| Item | Notification title |
| --- | --- |
| A chat waits for you to approve a tool call | Janus needs your approval |
| A conversation Janus started | New conversation |
| A planner suggestion | Planner suggestion |
| An automation Janus proposed | Proposed automation |
| A vacation found in your calendar | Turn on vacation mode? |
| A question from a [coach](coaches.md) | Your coach |
| A question from a paired peer | Peer question |

The text is the item's title. Tapping a notification opens that item in
Janus. When more than three items arrive at once, you get one notification
with the count instead. Items that were already waiting when you turned
notifications on are not announced.

During a [vacation](planner.md#vacation-mode) nothing is sent. Items from that
time are not announced afterwards either; the vacation digest is.

## Privacy

A notification reaches your device through the push service of your browser
vendor: Apple for Safari and the Home Screen app, Google for Chrome, Mozilla
for Firefox, Microsoft for Edge. Janus encrypts each notification for your
device before sending it, so the push service cannot read the title. It does
see that your Janus server sent something, and when. To identify itself to
the push service, Janus sends its own address if that is an `https://`
address.

Nothing is sent to a push service until you turn notifications on, and
removing every device stops it again.

## If notifications do not arrive

- **The Notifications card shows steps instead of a button.** You are in a
  Safari tab. Open Janus from the Home Screen icon.
- **"This browser cannot receive notifications."** The address is not
  `https://`, or the browser is too old.
- **"Notifications are blocked."** Allow notifications for Janus in the
  device's settings (on iPhone: **Settings → Notifications → Janus**), then
  press **Turn on notifications** again.
- **The test fails with an error.** The Janus server could not reach the push
  service. A server with restricted outbound access must allow HTTPS to
  `web.push.apple.com`, `fcm.googleapis.com`,
  `updates.push.services.mozilla.com` and `*.notify.windows.com`.
- **A device disappeared from the list.** Its push service reported the
  subscription as gone, for example after the app was deleted. Turn
  notifications on again.
- **Notifications stopped after a restore or a move.** The server's push key
  (`.janus_vapid_key`, next to the encryption key) identifies it to the push
  services. Without that file, every device has to turn notifications on
  again. Back it up with the rest of the data directory.

A native iOS app also exists as source code
([`ios/`](https://github.com/thomasniebler/janus/tree/main/ios)); building it
needs a Mac with Xcode.
