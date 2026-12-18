# Use-case brief: contract renewal reminders

_Synthetic. Fernhill Supply Co. is an invented company; every detail is made up._

**Customer:** Fernhill Supply Co., a regional distributor.

**Situation.** Supplier contracts renew automatically unless notice is given. Notice dates are tracked in a calendar that is often out of date.

**Goals**

1. Read each supplier contract and find its renewal and notice terms.
2. Compute the last day to give notice for each contract.
3. Remind the contract owner 60 days before that day.
4. List contracts whose notice day has passed.

**Constraints**

- The system never sends notice to a supplier.
- Contract owners confirm each computed date.

**Out of scope for the pilot:** drafting new contracts, price negotiation.
