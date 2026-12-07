# Can a Small Fine-Tuned Model Learn a Money Loop? A Preregistered Study of Learned vs Scripted Play in RuneScape

**Status: PREREGISTERED — NOT RUN.** No training has happened. No play
sessions have been logged. There are no results in this document, and
any number below is a protocol parameter or a prediction, not a finding.

Author: Abdelrahman El Sayad (Del). Ordered Dec 7, 2026.

## 1. Research question

Can a small vision-language model, fine-tuned on logged play, learn one
narrow money-making loop in RuneScape — walk to trees, chop until the
inventory is full, bank or sell, repeat — and how does it compare to the
scripted player that generated its training data?

Secondary question, measured not assumed: how long does an automated
account survive in each game before a ban, recorded as an outcome of
the study rather than treated as an embarrassment to hide.

## 2. Starting state (verified Dec 7, 2026)

- Buffy is playing RS3 through Freebuff **using scripts**. The current
  player is a scripted baseline, not a learned model. Its play is the
  baseline arm and the source of the first demonstrations.
- Sessions are **not logged**. No training data exists yet. The first
  engineering task of this project is the logger, and it now exists
  (Section 6).
- Nothing about money has been earned or measured. "Gold per hour" in
  this spec is an in-game metric. Selling gold for real money is
  real-world trading, which Jagex bans; this study does not do it and
  the paper will not claim real-money earnings.

## 3. The loop (task definition, fixed in advance)

One **loop** is:

1. Start state: character at the bank, inventory empty except the axe.
2. Walk to the designated tree spot (spot fixed per arm before data
   collection; normal trees for v0).
3. Chop until the inventory is full of logs.
4. Walk back to the bank. Deposit all logs (bank variant) or, in the
   sell variant, walk to the Grand Exchange and list the logs.
5. End state: inventory empty again. That is one completed loop.

A loop attempt **fails** if: the character dies, gets stuck for more
than 120 seconds, a human intervenes, or the end state is not reached
within 15 minutes. Interventions are counted, never hidden.

## 4. Arms

- **Arm 1 — RS3.** First. Buffy's scripted play already runs here.
- **Arm 2 — OSRS.** Second. Same loop definition, same metrics, same
  model recipe, fresh account and fresh fine-tune (no cross-game
  transfer claim in v0; transfer is a later study if this one works).
- **Baseline (both arms) — the scripted player.** Buffy's current
  scripts, run under the same loop definition and scored on the same
  metrics. The learned model is compared against its own teacher.

## 5. Predictions (registered before any run)

- **P1.** After training on the v0 dataset (Section 6), the fine-tuned
  model completes the RS3 loop at a rate of at least 50% over the
  evaluation block (Section 7). Below 50%, P1 fails and is reported as
  failed.
- **P2.** In v1, the learned model's gold per hour is **lower** than
  the scripted baseline's. Scripts are exact; a small model imitating
  them should start worse. If the learned model beats the script on
  gold per hour in v1, that is a surprise to be reported as one, not a
  prediction retrofitted.
- **P3.** At equal dataset size and equal training, OSRS loop
  completion is lower than RS3 completion. The interfaces and the
  enforcement environment differ; the study measures the gap rather
  than guessing it.

## 6. Data plan

**Logger.** The `runescape` MCP server (built Dec 7, 2026;
`~/workspace/mcp-servers/runescape-mcp/`) provides `log_step` and
`dataset_stats`. One JSON object per step, one file per session, under
`~/workspace/runescape-agent/data/`:

```json
{"ts": "<iso-8601 utc>", "session": "<id>", "game": "rs3|osrs",
 "screenshot": "<path or reference>", "action": "<label or object>",
 "gold": <int|null>, "note": "<str|null>", "extra": <any|null>}
```

`action` is a label (`click_tree`, `open_bank`, `sell_all`) or a
structured object (`{"type": "click", "x": 512, "y": 340, "target":
"tree"}`). The logger records a screenshot path/reference; capture
itself happens on the game machine and is wired in when play and
logging are joined — that join has **not** happened yet.

**v0 demonstrations.** Once logging is joined to play, Buffy's scripted
sessions are recorded in the same format. The scripts are the teacher:
their actions are the labels. Declared contamination, stated now so it
cannot be forgotten later: scripted demonstrations are not human play.
They are rigid, exactly timed, and drawn from a narrow state
distribution. A model trained on them inherits those limits, and any
failure of the learned model to recover from states the script never
visits is a finding about the data, not an excuse.

**Dataset target (protocol parameter).** Minimum 5,000 logged steps
per arm before the first training run of that arm. If collection falls
short, the shortfall is reported and the target is not quietly lowered.

## 7. Evaluation protocol (fixed in advance)

- Per arm, per player (scripted baseline and each trained model):
  **20 consecutive loop attempts**, no human intervention allowed,
  interventions counted when they happen anyway.
- Metrics, all recorded per attempt and aggregated:
  - **Loop completion rate** (primary): completed loops / 20.
  - **Loops per hour** and **logs per hour**.
  - **Gold per hour**: logs banked/sold valued at the live GE price at
    eval time, pulled through the `runescape__ge_price` tool so the
    price source is on the record.
  - **Interventions** per block.
  - **Time-to-ban**: account creation to ban, in days, with the ban
    event timestamped if it occurs. Recorded for every account,
    including the scripted baseline's. A ban during evaluation ends
    that block and is reported, not restarted around.
- Same account age, same tree spot, same time-of-day window per arm
  for baseline and model blocks, as far as the games allow.

## 8. Model shortlist (to be frozen before training)

Small VLM, LoRA fine-tune, through the existing Model Factory / Halo
SFT pipeline (the same `sft.py` recipe used for the CellGemma entry).
Input: screenshot. Output: next action (label or click coordinates in
the logger's action format).

Candidates:

- **Qwen2.5-VL-3B class** — the default choice; the pipeline already
  trains Qwen-family models.
- **Gemma 3 4B class** — alternate if the Qwen vision stack fights the
  pipeline.
- **SmolVLM-500M** — listed for completeness and expected to be too
  weak: it scored zero on the persona-steering task (Dec 2026), and
  this study will not pretend otherwise. It is a candidate only as a
  floor condition if time allows.

Exactly one is frozen as the v0 model before the RS3 training run.
Choosing after seeing results is prohibited by this preregistration.

## 9. Data sources (surveyed and verified live, Dec 7, 2026)

All keyless, no account needed:

- **OSRS GE prices** — `https://prices.runescape.wiki/api/v1/osrs`
  (`/mapping`: item ids, names, members, buy limits, high-alch;
  `/latest`: insta-buy/insta-sell spread; `/1h`, `/5m`, `/timeseries`).
  Verified live: Cannonball high 220 / low 215 at probe time.
- **RS3 GE prices** — `https://api.weirdgloop.org/exchange/history/rs/latest`
  (the RS3 Wiki's price backend; accepts `id=` or `name=`; returns
  price, daily volume, timestamp). Verified live: Abyssal whip 72,227
  gp at probe time. Note: `prices.runescape.wiki` has **no** RS3 route
  (probed, 404) — RS3 and OSRS prices come from different backends.
- **Item search** — OSRS from the prices API `/mapping`; RS3 from the
  RS3 Wiki MediaWiki API (`runescape.wiki/api.php`, opensearch over the
  Exchange namespace).
- **Hiscores** — Jagex `index_lite.ws` for both games
  (`m=hiscore` for RS3, `m=hiscore_oldschool` plus ironman/ultimate/
  hardcore/deadman variants for OSRS): overall + per-skill
  rank/level/xp as plain text. Verified live for both games.
- **Existing coverage (do not duplicate blindly)** — Del's older
  `osrs-mcp` server (Node, `~/workspace/mcp-servers/osrs-mcp`) already
  provides OSRS hiscores **with boss/activity counts**, OSRS GE price
  by name, and hot-items-by-volume. The new `runescape` MCP server
  overlaps it on OSRS prices/hiscores deliberately (one project server
  for both games plus the logger), and adds everything RS3 and the
  whole dataset layer, which `osrs-mcp` does not have. Note:
  `osrs-mcp` is not currently registered in the gateway's
  `backends.json`; `runescape-mcp` now is (prefix `runescape`,
  registered Dec 7, 2026; appears after the next gateway restart).
- Jagex's own RS3 itemdb API (`services.runescape.com/m=itemdb_rs`)
  redirects and is treated as deprecated; not used.

## 10. Declared risks

- **Bans.** Jagex bans automated play in both games, and bans
  real-world trading. Every account in this study is a disposable
  research account. Time-to-ban is a measured outcome (Section 7), and
  the paper reports it for scripted and learned players alike. If both
  die fast, that is the result.
- **No real-money claim.** Gold per hour is an in-game number. Nothing
  in this study sells gold, and the paper will say so.
- **Teacher ceiling.** The learned model is trained on script output;
  it cannot exceed its teacher by imitation alone. Beating the baseline
  (against P2) would require something beyond imitation and would be
  investigated, not celebrated on sight.
- **Perception limits.** Screenshot-only input, no game-state API: the
  model sees what a screenshot shows, including nothing about hidden
  state. Failures from occlusion, camera angle, and UI pop-ups are
  expected and are data.
- **Detection asymmetry.** RS3 and OSRS enforcement are different
  systems run by the same company. Cross-arm survival comparisons are
  descriptive, not controlled.
- **Small-model floor.** The persona-steering precedent (SmolVLM-500M,
  zero) says a too-small model can fail to learn the task at all. A
  null result at 3B is a publishable answer to the research question,
  not a failed study.

## 11. What exists today, and what does not

Exists (Dec 7, 2026):

- This preregistration.
- The `runescape` MCP server: 5 tools (`ge_price`, `item_search`,
  `hiscores`, `log_step`, `dataset_stats`), smoke-tested live —
  tools list verified, both price backends answered, both hiscores
  answered, logger wrote and counted records correctly. Registered in
  the gateway config. Dataset directory exists and is empty.

Does not exist:

- Any logged play session. Any training data. Any trained model.
- Any loop attempt, scripted or learned, scored under Section 7.
- Any result. Any earnings, in gold or dollars.

## 12. Order of work

1. Join the logger to Buffy's scripted RS3 play; verify
   `dataset_stats` grows from real sessions.
2. Collect the RS3 v0 dataset to the Section 6 target.
3. Freeze the model choice (Section 8). Train. Evaluate under
   Section 7 against the scripted baseline.
4. Repeat for OSRS (fresh dataset, fresh account, same protocol).
5. Write the paper from the logged numbers, predictions scored as
   registered in Section 5, bans included.
