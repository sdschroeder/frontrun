# start here

60 seconds. Here's what this is and what to do.

## what this is

Frontrun reads a category the way a sharp operator would.

Paste a URL. It pulls raw market voice across reviews, creators, ads, and search, then hands you where the category is moving, where competitors are exposed, and the ad angle to run next. Every claim it makes traces back to a real sentence someone actually said.

It's not a summarizer. It refuses to flatten "double-books room 3" into "scheduling concerns." It's an anti-flattening machine. The operator stays the editor.

## the fast path (URL in, brief out)

```bash
# 1. add your keys
cp .env.example .env
# open .env and paste your 4 API keys

# 2. run it
python3 run.py --url https://yourbrand.com --out runs/yourbrand
```

That chains every stage (collect, extract, recall, guard, gate, gap, brief) into one command and writes an executive brief plus the full run packet to the out dir. ~5 minutes, a few cents of API spend per run.

No URL handy? Run a raw category query instead:

```bash
python3 run.py --query "magnesium glycinate sleep" --out runs/mag
```

## the agent-native path (CSV in, skills run it)

If you'd rather drive it from inside an agent (Claude Code, Codex, or any skills-reading agent) and bring your own corpus:

```bash
./install.sh claude        # or: ./install.sh codex
                           # or: ./install.sh --dir <path-to-skills>
```

Restart your agent, then run `/frontrun`. It confirms scope, normalizes your input, and runs the five specialists with explicit gates.

Bring a CSV of what your market says. The one hard-required column is `verbatim`. Minimum viable input is 50 to 200 comments or reviews.

- shape to copy: `examples/sanitized-input-sample.csv`
- the four on-ramps (manual to bring-your-own-pipeline): `docs/how-to-get-raw-voice.md`

Output lands in `frontrun-runs/YYYY-MM-DD-<market-slug>/` in your working directory.

## map of the run packet

The run folder is the product. It reads top to bottom as a pipeline.

```
00-intake.md            what we're mining, what's in/out, the goal
00b-scope-contract.md   is the pool deep enough? thin_pool gate.
01-source-index.md      every source, traced to raw/
raw/                    the unpolished source excerpts. voice stays visible.
02-evidence-cards.json  the atomic unit. everything traces here.
03-voice-map.md         what to SAY (forward: desires, myths, enemy beliefs)
04-objection-map.md     what to ANSWER (defensive: friction, anxiety, trust gaps)
04b-competitor-map.md   per competitor: where to attack, where NOT to
05-creator-map.md       who shapes the category language: pitch / mine / watch / ignore
06-angle-slate.md       the ranked, scored angles. this is the money artifact.
07-brief-pack.md        six one-shot briefs. each ends in an operator action.
08-watchlist.md         rising language vs last run + a reason to re-run
run-manifest.json       counts, distributions, validation status
```

Want the proof first? Open `examples/sample-run-saas/` (B2B SaaS) or `examples/sample-run-dtc/` (DTC) for complete golden runs, including the 26.0-vs-3.2 score table in `06-angle-slate.md`.

Then read `README.md` for the full picture and `AGENTS.md` for the operating rules.
