# Coaches

A coach helps you keep a plan: training for a race, practising an instrument, learning vocabulary. It asks one short question on the days that count, judges each week with a traffic light, and makes the next week easier when the last one was too much. It never makes a plan harder.

You find coaches on the **Coaches** page. A coach costs no model calls: its questions, its verdict and its limits are fixed rules you can read and change.

## Two kinds of plan

| Plan | Where it lives | Good for |
| --- | --- | --- |
| **In a Google Sheet** | Your own sheet stays the valid plan. The coach reads it before every question and writes into a few cells | A training plan with fixed days |
| **A number of times a week** | In Janus: a number of units per week and how long one is | A habit without fixed days |

### What a sheet needs

- One row per week, and one column per weekday. The header row names all seven weekdays (*Mon … Sun*, *Mo … So* and similar).
- A column with the first day of the week.
- Planned amounts as plain numbers, for example minutes. A cell with text, such as *45 hills*, is read (45) but never changed, and neither is a formula.
- If you like, a column for what you really did and one for feedback. The coach fills them in from your answers.

Janus finds the columns itself and shows them to you before the coach starts.

## Start a coach

Open **Coaches**, press **New coach** and say what it is for. Then there are two ways:

- **Set it up with Janus** opens the chat. Janus asks for what is missing, looks through your Google Sheets for the plan, and starts the coach after you approve it. If there is no plan yet, it can write one with you and create the sheet. You can also just ask in chat: "Start a coach for my guitar practice".
- **Or set it up here:**
    1. Choose where the plan is. A Google Sheet is offered only with a connected Google account; without one, the plan is a number of times a week. For a Google Sheet, press **Allow Google Drive** once (see [Integrations](integrations.md#google-drive)).
    2. Pick the sheet. Your latest ones are listed, and a sheet with a plan says **Plan found**. Type a part of the name to find an older one, or paste its link. Janus then shows one week of the plan and the columns it writes into.
    3. If you like, add a goal and its date. **More settings** holds the time of the evening question and whether the coach may shorten a week on its own.
    4. Press **Start coach**.

You can have up to ten coaches.

## The question in the evening

On a day with a planned unit the coach asks how it went, at the time you chose: done as planned, shorter or not at all, how it felt, and whether you have new complaints. On the last day of the week it also asks about sleep and stress.

You can answer on the Coaches page, on the owl's home page, or open the question from a [notification](mobile.md). **Skip** closes the question for good. Nothing is asked on rest days, while the coach is paused, or during a [vacation](planner.md#vacation-mode). After three questions without an answer the coach only asks once a week, until you answer again.

A coach without fixed days asks only when the days left in the week are just enough for the units left.

**Report today** lets you report without being asked. An answer can be corrected until the week is closed.

## With a Polar watch

A coach that counts minutes or kilometres can read your Polar watch. It then fills in the amount itself, also into your sheet and also when you skip the question, and in the evening only asks how it felt.

1. An operator sets up Polar once, see [Integrations](integrations.md#polar). Without that, nothing about watches is shown.
2. Press **Connect Polar** on the coach's card, or under **Settings and limits**, and allow the access at Polar.
3. After a run, sync the watch with Polar Flow. The coach has it within about ten minutes; **Read again** or **Read now** fetches it at once.

Polar only gives out runs uploaded after you connected.

- **What counts** is running and trail running until you press **Change sports**. Several units on one day are added up.
- **Wrong run** takes out what the watch recorded that day, for good, and the coach asks as usual.
- **You have the last word.** A day you reported yourself is not overwritten.
- **Nothing recorded?** The coach asks as it does without a watch.
- **Sleep.** With at least four recorded nights in a week, their average replaces the question about sleep: *good* from a sleep score of 70, *so-so* from 50, otherwise *bad*. Stress is still asked.
- **Pulse** is shown with each run and with your sleep. It changes nothing in the verdict.

Janus keeps the duration, distance, start and average pulse of each unit and the length, score and average pulse of each night, for 60 days. In chat, Janus sees the minutes of a day as if you had reported them, but not your pulse, sleep, distances or times. **Disconnect** ends the access at Polar and deletes all of it; the amounts already filled in stay.

## The verdict on a week

| Light | When | Next week |
| --- | --- | --- |
| Green | Nothing below applies | stays as planned |
| Yellow | Less than 70 % done of what was planned on the days you reported, or more than two hard units, or bad sleep together with high stress | 20 % shorter |
| Red | New complaints that are not gone | 50 % shorter |
| No light | You reported nothing | stays as planned |

The numbers are defaults; change them under **Settings and limits** on the coach's card. Shortened amounts are rounded down to steps of five.

**Complaints hold the plan back.** Once you report some, the coach asks on training days whether they are gone. You then choose between the full plan and keeping it short for now.

## What a coach may change

- It shortens the planned days of the next week. With **shorten on its own** switched off it only suggests that, with a button.
- It never touches the day of your goal, a cell with text or a formula, or a cell you changed in the meantime. Your change always wins.
- Every shortened day shows the old amount and an **Undo** button, on the card, until the day has passed.
- In the sheet it writes only planned amounts and the two columns for what you did and your feedback.

When Google cannot be reached, the coach works from the plan it read last, says so on its card, and writes its changes later.

A coach is not a doctor. It only makes a plan smaller after what you report.

## Pause or delete

**Pause** stops the questions until you press **Go on**. **Delete coach** removes the coach and everything you reported to it from Janus. Your Google Sheet stays as it is, including shortened amounts.

In chat you can ask about your coaches ("How was my week?"); Janus reads them and can start a new one, but does not change one. See [Read coaches](tools.md#read-coaches) and [Start coaches](tools.md#start-coaches).
