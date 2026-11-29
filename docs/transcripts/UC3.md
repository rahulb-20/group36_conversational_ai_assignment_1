# UC3 - User correction after options were offered

Clock frozen at 2026-12-01. Success criterion met: **PASS**

**User:** REF-2026-0010

> `intent=inform (0.20)` `stage=collecting` `nlu:referral_code_present(faq 0.20)->inform > validate:referral=ok > state:slots_updated > action:ask(location)`

**Assistant:**
```
Referral REF-2026-0010 is valid for Cardiology (expires 2027-05-25).
Which location do you prefer? Cardiology is available at Riverside Clinic or City Centre Hospital. You can also say 'any'.
```

**User:** Riverside

> `intent=inform (0.12)` `stage=collecting` `nlu:statement_with_entities(faq 0.12)->inform > state:slots_updated > action:ask(date)`

**Assistant:**
```
What date would you like? For example 'tomorrow', 'next Monday', '12 Dec' or 'earliest available'.
```

**User:** tomorrow

> `intent=inform (0.13)` `stage=offering` `nlu:low_confidence(out_of_scope 0.13)->inform > state:slots_updated > action:offer(3)`

**Assistant:**
```
Looking for Cardiology at Riverside Clinic, Wed 02 Dec 2026.
I found these available slots:
  1. Wed 02 Dec 2026 at 09:30 - Riverside Clinic, Dr. A. Rao (Cardiology)
  2. Wed 02 Dec 2026 at 11:00 - Riverside Clinic, Dr. A. Rao (Cardiology)
  3. Wed 02 Dec 2026 at 12:30 - Riverside Clinic, Dr. A. Rao (Cardiology)
Reply with the option number, or say 'more options'.
```

**User:** actually make it City Centre on Thursday instead

> `intent=inform (0.23)` `stage=offering` `nlu:low_confidence(handoff 0.23)->inform > state:slots_updated > policy:correction_invalidates_offer > action:offer(3)`

**Assistant:**
```
Updated location: Riverside Clinic -> City Centre Hospital. Updated date: Wed 02 Dec 2026 -> Thu 03 Dec 2026.
Looking for Cardiology at City Centre Hospital, Thu 03 Dec 2026.
I found these available slots:
  1. Thu 03 Dec 2026 at 14:30 - City Centre Hospital, Dr. B. Menon (Cardiology)
  2. Thu 03 Dec 2026 at 16:30 - City Centre Hospital, Dr. B. Menon (Cardiology)
  3. Thu 03 Dec 2026 at 17:00 - City Centre Hospital, Dr. B. Menon (Cardiology)
Reply with the option number, or say 'more options'.
```

**User:** the first one

> `intent=inform (0.20)` `stage=confirming` `nlu:statement_with_entities(faq 0.20)->inform > policy:slot_selected`

**Assistant:**
```
You chose: Thu 03 Dec 2026 at 14:30 - City Centre Hospital, Dr. B. Menon (Cardiology).
Referral: REF-2026-0010. Shall I confirm this booking? (yes/no)
```

**User:** yes

> `intent=affirm (1.00)` `stage=booked` `action:booked(APT-1001)`

**Assistant:**
```
Your appointment is confirmed.
  Confirmation ID: APT-1001
  Thu 03 Dec 2026 at 14:30 - City Centre Hospital, Dr. B. Menon (Cardiology)
  Address: 1 Central Square (synthetic)
  Referral: REF-2026-0010
What to do next: arrive 15 minutes early and bring your referral letter, a photo ID and previous reports [FAQ-01, FAQ-02]. Say 'reschedule' or 'cancel' if your plans change.
```
