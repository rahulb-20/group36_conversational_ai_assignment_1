# UC5 - Clinic question mid-flow, then reschedule and cancel

Clock frozen at 2026-12-01. Success criterion met: **PASS**

**User:** REF-2026-0006

> `intent=inform (0.17)` `stage=collecting` `nlu:referral_code_present(faq 0.17)->inform > validate:referral=ok > state:slots_updated > action:ask(location)`

**Assistant:**
```
Referral REF-2026-0006 is valid for Ophthalmology (expires 2027-05-21).
Which location do you prefer? Ophthalmology is available at Lakeview Clinic or Riverside Clinic. You can also say 'any'.
```

**User:** what should I bring to the appointment?

> `intent=faq (0.84)` `stage=collecting` `policy:faq(score=0.52) > action:ask(location)`

**Assistant:**
```
Bring your referral letter, a photo ID, any previous test reports and your current medication list. [FAQ-01]
Which location do you prefer? Ophthalmology is available at Lakeview Clinic or Riverside Clinic. You can also say 'any'.
```

**User:** Lakeview

> `intent=inform (0.14)` `stage=collecting` `nlu:low_confidence(out_of_scope 0.14)->inform > state:slots_updated > action:ask(date)`

**Assistant:**
```
What date would you like? For example 'tomorrow', 'next Monday', '12 Dec' or 'earliest available'.
```

**User:** tomorrow morning

> `intent=inform (0.41)` `stage=offering` `nlu:task_entities(greet 0.41)->inform > state:slots_updated > action:offer(3)`

**Assistant:**
```
Looking for Ophthalmology at Lakeview Clinic, Wed 02 Dec 2026, morning.
I found these available slots:
  1. Wed 02 Dec 2026 at 09:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology)
  2. Wed 02 Dec 2026 at 10:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology)
  3. Wed 02 Dec 2026 at 10:30 - Lakeview Clinic, Dr. J. Sen (Ophthalmology)
Reply with the option number, or say 'more options'.
```

**User:** 1

> `intent=inform (0.14)` `stage=confirming` `nlu:low_confidence(affirm 0.14)->inform > policy:slot_selected`

**Assistant:**
```
You chose: Wed 02 Dec 2026 at 09:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology).
Referral: REF-2026-0006. Shall I confirm this booking? (yes/no)
```

**User:** yes

> `intent=affirm (1.00)` `stage=booked` `action:booked(APT-1001)`

**Assistant:**
```
Your appointment is confirmed.
  Confirmation ID: APT-1001
  Wed 02 Dec 2026 at 09:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology)
  Address: 88 Lake Drive (synthetic)
  Referral: REF-2026-0006
What to do next: arrive 15 minutes early and bring your referral letter, a photo ID and previous reports [FAQ-01, FAQ-02]. Say 'reschedule' or 'cancel' if your plans change.
```

**User:** I need to reschedule to Friday

> `intent=reschedule (0.93)` `stage=offering` `policy:reschedule_start > state:slots_updated > action:offer(2)`

**Assistant:**
```
Okay, let's reschedule APT-1001. It stays booked until you confirm a new slot.
Looking for Ophthalmology at Lakeview Clinic, Fri 04 Dec 2026.
I found these available slots:
  1. Fri 04 Dec 2026 at 10:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology)
  2. Fri 04 Dec 2026 at 11:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology)
Reply with the option number, or say 'more options'.
```

**User:** 1

> `intent=inform (0.14)` `stage=confirming` `nlu:low_confidence(affirm 0.14)->inform > policy:slot_selected`

**Assistant:**
```
You chose: Fri 04 Dec 2026 at 10:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology).
Referral: REF-2026-0006. Shall I confirm this booking? (yes/no)
```

**User:** yes

> `intent=affirm (1.00)` `stage=booked` `action:booked(APT-1002)`

**Assistant:**
```
Your appointment has been rescheduled (previous booking APT-1001 cancelled).
  Confirmation ID: APT-1002
  Fri 04 Dec 2026 at 10:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology)
  Address: 88 Lake Drive (synthetic)
  Referral: REF-2026-0006
What to do next: arrive 15 minutes early and bring your referral letter, a photo ID and previous reports [FAQ-01, FAQ-02]. Say 'reschedule' or 'cancel' if your plans change.
```

**User:** cancel my appointment

> `intent=cancel (0.96)` `stage=cancel_confirm` `policy:ask_cancel_confirmation`

**Assistant:**
```
Do you want to cancel appointment APT-1002 (Fri 04 Dec 2026 at 10:00 - Lakeview Clinic, Dr. J. Sen (Ophthalmology))? (yes/no)
```

**User:** yes

> `intent=affirm (1.00)` `stage=collecting` `policy:cancel_confirmed`

**Assistant:**
```
Appointment APT-1002 is cancelled and the slot has been released. Your referral REF-2026-0006 can be used again - say 'book' to schedule a new slot, or 'bye' to finish.
```

**User:** bye

> `intent=goodbye (0.94)` `stage=ended` `policy:goodbye`

**Assistant:**
```
Thank you. Goodbye!
```
