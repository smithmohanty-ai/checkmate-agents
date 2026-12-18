# Use-case brief: returns authorisation

_Synthetic. Fernhill Supply Co. is an invented company; every detail is made up._

**Customer:** Fernhill Supply Co., a regional distributor.

**Situation.** Customers ask for returns by email. The service desk checks the order, the return window and the item condition rules before issuing a return number.

**Goals**

1. Read each return request and find the order.
2. Check the request against the 30-day return window.
3. Issue a return number for eligible requests.
4. Explain to the customer why an ineligible request was declined.

**Constraints**

- Refunds are never issued by the system.
- A service lead reviews every declined request before the customer is told.

**Out of scope for the pilot:** restocking and inspection, exchanges.
