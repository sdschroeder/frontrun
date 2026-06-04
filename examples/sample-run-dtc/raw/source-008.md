# source-008: Support email to Lull (churn, format switch)

- src_id: src_008
- source_type: support_email
- platform: email (Gorgias export)
- url: internal://lull-support/ticket-8841
- date: 2026-05-09
- reliability: high (first-party support log, synthetic fixture)
- visibility: private

---

## inbound email (verbatim)

> Subject: cancel my subscription
>
> Hi, please cancel my subscription effective immediately. I'm not upset at the company, the gummies genuinely fixed my sleep, but I cannot do capsules. I have pill fatigue from other meds and the only reason your product worked for me was that it didn't feel like another pill. The day my order arrived as capsules instead of gummies I knew I was done. If you ever bring the gummy back email me first. - Marcus

## support agent internal note (verbatim)

> Third cancel this week citing the gummy-to-capsule switch. Flagging to retention. All three said they'd come back if the gummy returns. Logged refund.

## notes

- First-party confirmation of the format-switch churn trigger (matches src_004, src_013).
- "pill fatigue" is a sharp, specific reason gummies mattered. Un-inventable customer language.
- Support agent note independently confirms recurrence ("third cancel this week") and the reversibility ("come back if the gummy returns"). Proof object: the support log itself.
