# UC1 - Step-by-step booking (context carried across turns)

Clock frozen at 2026-12-01. Success criterion met: **PASS**

**User:** hi

> `intent=greet (0.94)` `stage=collecting` `policy:greet > action:ask(referral_code)`

**Assistant:**
```
Hello! I'm the specialist referral scheduling assistant (demo with synthetic data). I can book, reschedule or cancel a specialist appointment using your referral code.
What is your referral code? It looks like REF-2026-0001.
```

**User:** I need to book a specialist appointment

> `intent=book (0.96)` `stage=collecting` `policy:start_booking > action:ask(referral_code)`

**Assistant:**
```
Sure, let's get that booked. What is your referral code? It looks like REF-2026-0001.
```

**User:** REF-2026-0001

> `intent=inform (0.20)` `stage=collecting` `nlu:referral_code_present(faq 0.20)->inform > validate:referral=ok > state:slots_updated > action:ask(location)`

**Assistant:**
```
Referral REF-2026-0001 is valid for Cardiology (expires 2027-05-10).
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

**User:** 2

> `intent=inform (0.14)` `stage=confirming` `nlu:low_confidence(affirm 0.14)->inform > policy:slot_selected`

**Assistant:**
```
You chose: Wed 02 Dec 2026 at 11:00 - Riverside Clinic, Dr. A. Rao (Cardiology).
Referral: REF-2026-0001. Shall I confirm this booking? (yes/no)
```

**User:** yes

> `intent=affirm (1.00)` `stage=booked` `action:booked(APT-1001)`

**Assistant:**
```
Your appointment is confirmed.
  Confirmation ID: APT-1001
  Wed 02 Dec 2026 at 11:00 - Riverside Clinic, Dr. A. Rao (Cardiology)
  Address: 12 River Road (synthetic)
  Referral: REF-2026-0001
What to do next: arrive 15 minutes early and bring your referral letter, a photo ID and previous reports [FAQ-01, FAQ-02]. Say 'reschedule' or 'cancel' if your plans change.
```
