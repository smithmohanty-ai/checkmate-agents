# Use-case brief: supplier onboarding intake

_Synthetic. Fernhill Supply Co. is an invented company; every name, number and detail in this brief is made up for the demo._

**Customer:** Fernhill Supply Co., a regional distributor of packaging and janitorial supplies.

**Situation.** New suppliers send onboarding packs by email: a W-9 style tax form, a bank letter, a certificate of insurance and a signed supplier agreement. A two-person vendor team keys them into the ERP by hand. Packs arrive incomplete about half the time, and the team chases missing pages over email.

**Goals**

1. Read each onboarding pack and extract supplier name, tax ID, remit-to address, bank account details and insurance expiry date.
2. Tell the vendor team which documents in a pack are missing or unsigned.
3. Flag a supplier whose tax ID already exists in the vendor master.
4. Hold any supplier whose insurance certificate expires within 30 days.

**Constraints**

- Bank account numbers must never appear in email, chat or logs; show only the last four digits.
- A person on the vendor team approves every new supplier before it is created in the ERP.

**Out of scope for the pilot:** payment runs, supplier risk scoring, and any change to existing suppliers.
