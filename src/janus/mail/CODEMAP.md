# CODEMAP: `src/janus/mail/`

Mail ingestion: from a mailbox to a filed mail.

| Need | Start here |
| --- | --- |
| What a fetched mail is | `incoming_mail.py` (`IncomingMail`, `MailAttachment`) |
| Addressed to whom, list or automatic mail, sender history | `signals.py` (`MailSignals`) |
| What the user's own corrections say about a new mail | `corrections.py` (`Corrections`) |
| How well mail was sorted, from those corrections (Stats) | `correction_stats.py` |
| Which conversation a mail belongs to, whether a text asks something | `conversations.py` |
| Sent mail, what it answers, what the user waits for | `sent.py` (`SentFolderReader`, `waiting_for_them`), `imap_sent.py` |
| A promise with a day in the user's own text | `promises.py` |
| A draft into the mailbox's Drafts folder | `imap_drafts.py` (called by `../services/email_sender.py`) |
| Rules, hand-over to automations, storing, follow-up steps | `processor.py` (`EmailProcessor`, `validate_regex`) |
| The one model call per mail and storing what it found | `reading.py` (`Reading`, `read`, `store_*`) |
| IMAP mailboxes | `imap_service.py` |
| Outlook mailboxes (Microsoft Graph) | `graph_mail_service.py` |

Related: the worker that runs the monitors is `../workers/email.py`; what a model reads out of a mail is `../services/mail_reading.py` (the one call) and `../services/mail_analysis.py`; sending is `../services/email_sender.py`.
