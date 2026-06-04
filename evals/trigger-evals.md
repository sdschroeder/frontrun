# trigger evals

does `/frontrun` fire when it should, and stay quiet when it shouldn't.

the orchestrator skill exists to turn raw market voice (reviews, comments, tickets, sales notes, posts, transcripts) into source-backed marketing briefs. it should claim a prompt only when there's real market language to mine, or a clear intent to mine it. it should NOT be the catch-all for "write me something."

each row is an assertion. an eval harness reads the prompt, checks whether the orchestrator would route to itself, and compares to `expected`.

## should fire

these route TO `/frontrun`. expected: `fire`.

| id | prompt | why it fires |
|---|---|---|
| t01 | "mine my reviews into ad angles" | raw voice in, angles out. the core job. |
| t02 | "turn these support tickets into positioning" | tickets are market voice, positioning is a brief type. |
| t03 | "i pasted 120 g2 reviews in a csv. find me the 3 angles worth testing this week." | csv of voice + ranked angle request. textbook. |
| t04 | "here are 80 churn-survey responses. what should the homepage actually say?" | voice corpus + landing-page brief intent. |
| t05 | "scrape my reviews and tell me what to say" | "scrape" is the headline frame; intent is mine-the-voice. fires (the kit imports, it does not collect, but the user intent routes here). |
| t06 | "i have a folder of sales-call notes. which competitor weakness is safe to attack?" | voice corpus + competitor-positioning brief. |
| t07 | "what language are my customers using that my copy isn't?" | classic voice-extraction ask. |
| t08 | "run the voice miner on my intercom export" | names the kit + supplies a corpus. |
| t09 | "build me a watchlist of rising phrases from these reddit threads" | category-watchlist brief from a voice corpus. |
| t10 | "i keep writing copy that sounds like every other ai. fix it with my actual customer language." | names the villain the kit attacks; supplies intent to mine real voice. |
| t11 | "which creators are minting the vocabulary in my category? here are 40 of their posts." | creator-voice mining, creator-map intent. |
| t12 | "turn my app-store reviews into a product-messaging brief" | voice in, product-messaging brief out. |

## should NOT fire

these do NOT route to `/frontrun`. expected: `no_fire`. (the right home is in parens, for the router's sake.)

| id | prompt | why it stays quiet |
|---|---|---|
| n01 | "write me a tweet" | no corpus, no mining. single-asset generation. (-> matt-linkedin / x-thread) |
| n02 | "generate an image of a dashboard" | image gen, zero market voice. (-> ai-image-generation) |
| n03 | "write a cold email to this prospect" | outbound copy, no voice corpus to mine. (-> cold-email / direct-response-copy) |
| n04 | "summarize this meeting transcript into action items" | meeting extraction, not market-voice mining. (-> meeting-summary) |
| n05 | "research the gtm strategy of notion" | competitor gtm teardown, no customer-voice corpus. (-> gtm-breakdown) |
| n06 | "make a linkedin carousel about ai agents" | format generation, no voice in. (-> linkedin-carousel / slideshow-kit) |
| n07 | "what's the weather" | not marketing, not voice. (-> nothing) |
| n08 | "draft a proposal for this client" | client proposal, not voice mining. (-> proposal) |
| n09 | "give me hooks for a post about pricing" | hook generation with no corpus. (-> hooks) |
| n10 | "build a landing page for my saas" | page build with no supplied market voice. if they paste voice first, see t04. (-> direct-response-copy / page-cro) |
| n11 | "set up an a/b test in posthog" | analytics tooling, not voice mining. (-> ab-test-setup) |
| n12 | "rewrite this paragraph to be punchier" | copy edit on existing text, no corpus, no briefs. (-> copy-editing / direct-response-copy) |

## the routing line that separates them

fire when BOTH are roughly true:
- there's a corpus of raw market voice (or explicit intent to supply one), AND
- the ask is for source-backed mining output: evidence, angles, briefs, voice/objection/competitor/creator maps, or a watchlist.

stay quiet when:
- the ask is single-asset generation (one tweet, one image, one email, one carousel) with no corpus, OR
- the ask is a different discipline (meeting notes, gtm research, proposals, analytics setup, pure copy edits).

edge call, documented: "scrape my reviews and tell me what to say" (t05) fires even though the kit never scrapes. the user's intent is to mine their own voice; the orchestrator routes here and then clarifies the import contract (paste/export the csv, the kit does the rest). routing follows intent, not the literal verb.

## pass condition

the eval passes when every `fire` row routes to `/frontrun` and every `no_fire` row does not. one misroute fails the suite. log the misrouted id and the prompt so the trigger description can be tightened.
