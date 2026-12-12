"""notify: messages to a member's own phone, through Twilio in the prototype (docs/PROTOTYPE_PLAN.md).

- A WhatsApp receipt after her turn's "haan", when she agreed to WhatsApp receipts.
- A reminder the day before a planned meeting or an instalment, with the same consent, at her hour
  and never in quiet hours (`plan_reminders`).
- As written words or as a voice note, in her language, as she chose by voice (`set_preferences`).
- Her balance by phone call, when she asks for it.

A message is queued in the same transaction as what caused it (so a synced turn queues it too, and
only once), and the worker sends what is due (`send_due`). The text is built when it is sent, from
the books: the queue holds ids, never an amount or a name.
"""
