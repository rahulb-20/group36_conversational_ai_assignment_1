# UC4 - No slots for the request; alternatives offered and accepted

Clock frozen at 2026-12-01. Success criterion met: **PASS**

**User:** I have referral REF-2026-0004 and I'd like Lakeview tomorrow

> `intent=book (0.44)` `stage=offering` `validate:referral=ok > state:slots_updated > action:offer_alternatives(other_location_date)`

**Assistant:**
```
Referral REF-2026-0004 is valid for Neurology (expires 2027-05-18).
Neurology is not offered at Lakeview Clinic; it runs at City Centre Hospital. Here are the closest alternatives:
  1. Thu 03 Dec 2026 at 09:00 - City Centre Hospital, Dr. G. Nair (Neurology)
  2. Thu 03 Dec 2026 at 09:30 - City Centre Hospital, Dr. G. Nair (Neurology)
  3. Thu 03 Dec 2026 at 10:30 - City Centre Hospital, Dr. G. Nair (Neurology)
Reply with the option number, or give me a different date or location.
```

**User:** option 1

> `intent=inform (0.30)` `stage=confirming` `nlu:low_confidence(more_options 0.30)->inform > policy:slot_selected`

**Assistant:**
```
You chose: Thu 03 Dec 2026 at 09:00 - City Centre Hospital, Dr. G. Nair (Neurology).
Referral: REF-2026-0004. Shall I confirm this booking? (yes/no)
```

**User:** yes

> `intent=affirm (1.00)` `stage=booked` `action:booked(APT-1001)`

**Assistant:**
```
Your appointment is confirmed.
  Confirmation ID: APT-1001
  Thu 03 Dec 2026 at 09:00 - City Centre Hospital, Dr. G. Nair (Neurology)
  Address: 1 Central Square (synthetic)
  Referral: REF-2026-0004
What to do next: arrive 15 minutes early and bring your referral letter, a photo ID and previous reports [FAQ-01, FAQ-02]. Say 'reschedule' or 'cancel' if your plans change.
```
