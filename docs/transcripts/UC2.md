# UC2 - One-shot request; assistant asks only for the missing date

Clock frozen at 2026-12-01. Success criterion met: **PASS**

**User:** Book dermatology at Hilltop with REF-2026-0002

> `intent=book (0.57)` `stage=collecting` `validate:referral=ok > state:slots_updated > action:ask(date)`

**Assistant:**
```
Referral REF-2026-0002 is valid for Dermatology (expires 2027-05-12).
What date would you like? For example 'tomorrow', 'next Monday', '12 Dec' or 'earliest available'.
```

**User:** earliest available

> `intent=more_options (0.48)` `stage=offering` `state:slots_updated > action:offer(3)`

**Assistant:**
```
Looking for Dermatology at Hilltop Medical Centre, earliest available.
I found these available slots:
  1. Wed 02 Dec 2026 at 10:00 - Hilltop Medical Centre, Dr. C. Shah (Dermatology)
  2. Wed 02 Dec 2026 at 10:30 - Hilltop Medical Centre, Dr. C. Shah (Dermatology)
  3. Wed 02 Dec 2026 at 11:00 - Hilltop Medical Centre, Dr. C. Shah (Dermatology)
Reply with the option number, or say 'more options'.
```

**User:** the first one

> `intent=inform (0.20)` `stage=confirming` `nlu:statement_with_entities(faq 0.20)->inform > policy:slot_selected`

**Assistant:**
```
You chose: Wed 02 Dec 2026 at 10:00 - Hilltop Medical Centre, Dr. C. Shah (Dermatology).
Referral: REF-2026-0002. Shall I confirm this booking? (yes/no)
```

**User:** yes please

> `intent=affirm (1.00)` `stage=booked` `action:booked(APT-1001)`

**Assistant:**
```
Your appointment is confirmed.
  Confirmation ID: APT-1001
  Wed 02 Dec 2026 at 10:00 - Hilltop Medical Centre, Dr. C. Shah (Dermatology)
  Address: 4 Summit Lane (synthetic)
  Referral: REF-2026-0002
What to do next: arrive 15 minutes early and bring your referral letter, a photo ID and previous reports [FAQ-01, FAQ-02]. Say 'reschedule' or 'cancel' if your plans change.
```
