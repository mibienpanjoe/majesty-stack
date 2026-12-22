# Targeted review cases

Select cases relevant to the actual contract. Do not add the example policies to
an unrelated product. For rejected requests, check both the user response and
that no unintended mutation occurred.

| Context | Case to exercise | What to inspect |
| --- | --- | --- |
| Approval workflow | Open revision A, then another actor submits revision B before approval | The operation follows the documented revision policy; an old form cannot silently approve B. |
| Order management | An order changes state while an old page remains open | Cancellation is offered and enforced according to that product's policy, with a truthful current-state response. |
| Invitation or onboarding | Accept once, then revisit the invitation | The repeated action follows the contract and does not duplicate membership; the view presents a useful next step. |
| Upload/review workflow | Submit material, enter review, then receive approval or changes requested | Controls match the review state; supporting attachments and review submissions have distinct effects where the product distinguishes them. |
| Multi-tenant application | Use an old control under another account or workspace | UI targeting and authoritative ownership agree; no cross-tenant mutation or disclosure occurs. |
| Desktop app or CLI | Change the selected object while a confirmation is open | Confirmation remains bound to the intended object or is invalidated; it does not silently target the new selection. |
| Asynchronous operation | Delay the response or fail cosmetic cleanup after commit | Acknowledgment stays within platform constraints; the user sees the actual result and is not induced to duplicate it. |
| Dense list or split message | Use long content and enough records to exceed the initial view | Summaries remain scannable; required details and related controls remain reachable and logically grouped. |

Examples of scoped conclusions:

- A previously approved record may still allow another submission if the product
  supports multiple deliverables. Do not infer a one-submission rule from approval.
- An expired control may remain visible in immutable history. Test safe handling
  and current-view recovery instead of requiring deletion.
- A successful simulated receiver test establishes payload and handler behavior;
  it does not prove native autocomplete, modal behavior or client rendering.
- If a payment result is uncertain, inspect status or use the existing recovery
  mechanism. Do not submit another live payment as a retry test.
