# Use-case brief: invoice exception routing

_Synthetic. Fernhill Supply Co. is an invented company; every detail is made up._

**Customer:** Fernhill Supply Co., a regional distributor.

**Situation.** Supplier invoices that do not match a purchase order land in a shared AP inbox. Two clerks read each one and forward it to the buyer who owns the order.

**Goals**

1. Read each exception invoice and match it to its purchase order.
2. Name the reason for the mismatch: price, quantity or missing receipt.
3. Route the exception to the buyer who owns the order.
4. Show the AP team every exception older than five business days.

**Constraints**

- Invoice amounts are never changed by the system.
- A clerk confirms each routing before the buyer is notified.

**Out of scope for the pilot:** paying invoices, disputes with suppliers.
