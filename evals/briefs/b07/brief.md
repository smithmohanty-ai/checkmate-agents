# Use-case brief: purchase requisition approvals

_Synthetic. Fernhill Supply Co. is an invented company; every detail is made up._

**Customer:** Fernhill Supply Co., a regional distributor.

**Situation.** Staff raise purchase requisitions in a form. Approvers are chosen by hand from a spending matrix, and requests wait days for the wrong person.

**Goals**

1. Read each requisition and pick the approver from the spending matrix.
2. Send the requisition to that approver with a summary.
3. Remind approvers about requests waiting more than two days.
4. Show the requester where their request is.

**Constraints**

- The system never approves a requisition.
- The spending matrix is read from finance's master copy only.

**Out of scope for the pilot:** creating purchase orders, supplier selection.
