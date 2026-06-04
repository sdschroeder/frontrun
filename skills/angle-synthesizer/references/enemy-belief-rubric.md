# enemy-belief rubric

an angle with no enemy is a description, not a position. this file is how you find the enemy belief, how to write a `generic_version` that is honestly the mush you're beating, and the rule that lets a diffusing item jump the queue.

## what an enemy belief is

the enemy belief is the **specific wrong thing the market currently believes** that your angle exists to overturn. it is a sentence the buyer would nod at today, before they meet you. your angle's whole job is to make that nod stop.

it is NOT:
- a restatement of your angle name (the schema rejects this and so should you).
- a competitor's name. a competitor is not a belief.
- a vague vibe ("people don't get it yet").

it IS:
- a falsifiable claim the market holds. "switching tools means a two-week migration." "all of these products are basically the same." "if it were really that good it wouldn't be this cheap."

## how to find it

1. open the objection-map and the trust-gaps section. the loudest objection usually sits on top of a belief. "too expensive" often rides on the belief "cheap means worse" or "price tracks value here."
2. read the myths cluster in the voice-map. myths ARE enemy beliefs the market already half-doubts.
3. ask: what would have to be TRUE for the buyer to keep doing what they do now? write that down. that's the enemy.
4. test it: can you say "the market believes X, and they're wrong because Y"? if you can't fill Y with a `proof_object`, the enemy is real but you don't have the receipt yet. that goes in `proof_gap`, the angle can still ship as `strong_inference`.

## the enemy-belief test (three checks)

- **falsifiable?** could a reasonable buyer say it out loud and mean it? if no one believes it, it's a strawman.
- **distinct from the angle name?** if `enemy_belief` is just `angle_name` flipped negative, you've written nothing. rewrite.
- **does beating it change a decision?** if disproving the belief doesn't move someone toward buy/switch/renew, it's trivia, not an enemy.

## writing generic_version honestly

`generic_version` is the flattened, persona-mush phrasing your angle beats. the temptation is to write a weak strawman so `mined_version` looks brilliant by comparison. don't. the operator has to see the REAL mush an average AI would output, because that's the thing they'd otherwise ship.

rules:
- write the generic_version as the best version of the bad default, not the worst. it should be plausible boardroom copy.
- it should be sentiment-true and decision-useless. "customers want a tool that's easy to use and saves them time." nods all around, sells nothing.
- if your generic_version is obviously stupid, you cheated. make it credible, then beat it.

worked pair:
- generic_version: "switching is easier than you think." (true-ish, says nothing, every vendor says it.)
- mined_version: "your old tool's CSV export is the only thing holding the migration hostage. we import it in one click." (sourced from the churn trigger card, names the exact object.)
- why_mined_wins: it names the one fear that actually stalls the switch instead of waving it away.

## the diffusing-jumps-the-queue rule

a phrase flagged `diffusing` (present in BOTH creator voice and user voice: a creator minted it, users now repeat it) is the highest-value mined language in the run. it is proven AND already spreading.

rule: a diffusing item **jumps the ranking queue** regardless of its recurrence score. you still:
- run the full scorecard on it (so the math is visible),
- still require it to clear the hard promotion gate (specificity >= 4 AND commercial_intent >= 4 OR differentiation >= 4),
- still require a qualifying confidence label (`direct_quote` or `strong_inference`) for the slate.

what "jumps the queue" means in practice: when two opportunities tie or sit close on `ranked_score`, the diffusing one ranks first, and you note in `why_mined_wins` that the language is already spreading from creator to user. that spread IS the differentiation proof.

what it does NOT mean: it does not bypass the gate, the confidence rule, or the receipt requirement. diffusing is a tiebreaker and a velocity signal, not a free pass.
