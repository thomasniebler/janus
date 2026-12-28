# Coaches

A coach helps you keep a plan: training for a race, practising an instrument, learning vocabulary. It asks one short question on the days that count, judges each week with a traffic light, and makes the next week easier when the last one was too much. It never makes a plan harder.

You find coaches on the **Coaches** page. A coach costs no model calls: its questions, its verdict and its limits are fixed rules you can read and change.

## Two kinds of plan

| Plan | Where it lives | Good for |
| --- | --- | --- |
| **In a Google Sheet** | Your own sheet stays the valid plan. The coach reads it before every question and writes into a few cells | A training plan with fixed days |
| **So many times a week** | In Janus: a number of units per week and how long one is | A habit without fixed days |

### What a sheet needs

- One row per week, and one column per weekday. The header row names all seven weekdays (*Mon … Sun*, *Mo … So* and similar).
- A column with the first day of the week.
- Planned amounts as plain numbers, for example minutes. A cell with text, such as *45 hills*, is read (45) but never changed, and neither is a formula.
- If you like, a column for what you really did and one for feedback. The coach fills them in from your answers.

Janus finds the columns itself and shows them to you before the coach starts.

## Start a coach

1. Open **Coaches** and press **New coach**.
2. Choose where the plan is. A Google Sheet is offered only with a connected Google account; without one, the plan is a weekly number. For a Google Sheet, press **Allow Google Drive** once (see [Integrations](integrations.md#google-drive)), then search for the sheet by name or paste its link.
3. Give the coach a name and, if you like, a goal and its date.
4. Choose when it asks, and press **Start coach**.

You can have up to ten coaches.

## The question in the evening

On a day with a planned unit the coach asks how it went, at the time you chose: done as planned, shorter or not at all, how it felt, and whether you have new complaints. On the last day of the week it also asks about sleep and stress.

You can answer on the Coaches page, on the owl's home page, or open the question from a [notification](mobile.md). **Skip** closes the question for good. Nothing is asked on rest days, while the coach is paused, or during a [vacation](planner.md#vacation-mode). After three questions without an answer the coach only asks once a week, until you answer again.

A coach without fixed days asks only when the days left in the week are just enough for the units left.

**Report today** lets you report without being asked. An answer can be corrected until the week is closed.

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

In chat you can ask about your coaches ("How was my week?"); Janus reads them but cannot change them. See [Read coaches](tools.md#read-coaches).
