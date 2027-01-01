# Phone and notifications

Janus runs in the browser of your phone, and you can add it to the Home Screen
so it opens like an app, full screen and with its own icon. An installed Janus
can notify you when something waits for you, and remind you until it is done.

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

Janus checks once a minute. New items in your
[action inbox](inbox.md#the-action-inbox) always arrive:

| Item | Notification title |
| --- | --- |
| A chat waits for you to approve a tool call | Janus needs your approval |
| A thread Janus started | New conversation |
| A planner suggestion | Planner suggestion |
| An automation Janus proposed | Proposed automation |
| A vacation found in your calendar | Turn on vacation mode? |
| A question from a [coach](coaches.md) | Your coach |
| A question from a paired peer | Peer question |

The switches below the device list add more. They apply to all your devices and
are on at first:

| Switch | You are notified when |
| --- | --- |
| **Answers** | Janus finished an answer while you were not looking at the chat, or could not answer |
| **Open questions** | a [thread](chat.md) asks you something; if you have seen the question, only after 10 minutes without an answer |
| **Due tasks** | a task reaches its due time; a task with only a date is announced in the morning |
| **Important mail** | new mail is rated as important and passes your sender and keyword filters |

### Answer from the notification

Some notifications carry buttons, so you can answer without opening Janus:

| Notification | Buttons |
|---|---|
| A question with one or two answers | The answers, and **Skip** where the device has room for a third button |
| A tool call that waits for your approval | **Deny** |

Pressing a button answers at once; Janus goes on with the thread as if you had
answered there. A question with more answers, and everything else, opens in
Janus as before.

Three things to know:

- Allowing a tool call is not offered on a notification. A notification shows
  a title, not what exactly would be sent or changed, so you allow it in Janus,
  where you see the request.
- Most browsers show two buttons. On an iPhone or iPad, notifications of a web
  app show no buttons at all; there a tap opens the item.
- A button works for a day, and only on a device that is still in your list.
  If the answer no longer counts, for example because you already answered on
  another device, the item opens instead.

Tapping a notification opens the item in Janus. When more than three items
arrive at once, you get one notification with the count instead. Items that
were already waiting when you turned notifications or a switch on are not
announced.

### Reminders

With **Keep reminding me** on, Janus repeats what still waits for you:
approvals, questions and due tasks. The first reminder comes after one hour,
the next one three hours later, then one a day for three days. It stops as
soon as you answer, or finish or move the task. Answers, mail and suggestions
are announced once.

### Quiet hours

Nothing arrives between **Quiet from** and **Quiet until** (22:00 to 07:00 at
first). Janus catches up in the first minute afterwards. The line below the two
fields names the time zone in use. It is the one of your coach or, without a
coach, of your morning briefing. The same hour in both fields means no quiet
time.

The quiet hours also hold for the Telegram and WhatsApp messages your
automations send you. A message from that time is not lost. It opens a
conversation, so it shows under **Waiting for you**, and Telegram brings
everything that was held in one message once the quiet hours are over. Three
things come through at any hour: a conversation an automation marked as urgent,
the answer to a Telegram message you just wrote yourself, and the alert of the
urgent check during a vacation.

### At most per day

**At most per day** limits how many notifications reach you in one day, on all
channels together (30 at first; **No limit** switches it off). One notification
counts once, however many of your devices show it. What goes over the limit
waits like a message in the quiet hours and arrives the next day. Urgent
messages are not held back by the limit.

During a [vacation](planner.md#vacation-mode) nothing is sent either. Items from
that time are not announced afterwards; the vacation digest is.

## Add tasks from an iPhone Shortcut

You can speak a note into your iPhone and have it arrive in Janus as separate
tasks. A shortcut in Apple's **Shortcuts** app does this: Apple's model on the
iPhone splits the note, and Janus works out the dates. It needs iOS 27 and an
iPhone with Apple Intelligence switched on (iPhone 15 Pro, 16 or later).

**Create the token.** In Janus, open **Settings → Security → Desktop and
device access**, enter a name such as "iPhone Shortcut", set **What it may
do** to **Add tasks**, and press **Create token**. Copy it. The token can only
add tasks; it cannot read anything. With two Janus instances, create one token
in each and build one shortcut for each.

**Build the shortcut.** Add these actions in this order:

1. **Dictate Text**.
2. **Use Model**, with the model set to **On-Device**, the output set to
   **Text**, and this prompt, followed by the **Dictated Text** variable:

    ```text
    Split the note into tasks. Write one task per line and nothing else.
    If the note names a day or time for a task, write " | " after the task
    and then exactly the words for the day or time. Do not calculate dates.
    Do not add anything. Example:
    Send the receipts to Ms Kern | Friday
    Buy milk
    Note:
    ```

3. **Get Contents of URL**, with your Janus address followed by
   `/api/capture/tasks`. Under **Show More**, set the method to **POST**, add
   the header `Authorization` with the value `Bearer`, a space and your
   token, and set the request body to **JSON** with one text field named
   `text` that holds the model's **Response**.
4. **Get Dictionary Value**, for the key `summary`.
5. **Show Result**, with the dictionary value.

The last step shows the tasks Janus saved, with the dates it understood. If it
shows nothing, nothing was saved: check the address and the token, or whether
the iPhone was offline. The shortcut does not keep a note it could not send.

Janus understands days in English and German, such as "tomorrow", "Friday",
"in 3 days", "14 March" or "31.12.", with an optional time such as "15:00". Words it
does not understand stay in the task's title. "Today" follows the time zone of
your **Secretary** automation. One note can hold up to 20 tasks. Text that reads
like instructions to an AI is refused.

The token is stored in the shortcut. Do not share the shortcut with others,
and revoke the token in Janus if you lose the iPhone.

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
([`ios/`](https://github.com/thomasniebler/janus/tree/main/ios)). It is frozen:
it gets no new features, shows neither cards nor memory lines, and building it
needs a Mac with Xcode. Use the installed web app described on this page.
