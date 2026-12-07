# runescape-agent

Can a small fine-tuned model learn a money loop in RuneScape? This is
the code and preregistration for that study (Del, Dec 2026).

The study compares a learned player against the scripted player that
taught it, on one narrow loop — walk to trees, chop until the inventory
is full, bank or sell, repeat — in RS3 first, then OSRS. The full
protocol, predictions, and metrics are preregistered in
[SPEC.md](SPEC.md) **before any run**. Nothing has been trained yet;
there are no results yet.

## Layout

| File | What it is |
|---|---|
| `SPEC.md` | The preregistration: research question, loop definition, arms, predictions P1–P3, data plan, evaluation protocol, declared risks. |
| `capture.py` | Mac-side capture + logging. Records play sessions (screenshots + actions) in the exact dataset format the project's `runescape` MCP server defines. Stdlib only. |

The dataset itself (JSONL session files + screenshots) is **not** in
this repo. It lives in the data dir (below) and is written either by
`capture.py` on the game machine or by the MCP server's `log_step`
tool — both produce the identical format:

```json
{"ts": "<iso-8601 utc>", "session": "<id>", "game": "rs3|osrs",
 "screenshot": "<path or reference>", "action": "<label or object>",
 "gold": <int|null>, "note": "<str|null>", "extra": <any|null>}
```

One file per session: `<data-dir>/<session-id>.jsonl`, with screenshots
under `<data-dir>/screenshots/<session-id>/NNNNNN.png`.

## Mac setup

Buffy plays on the Mac; capture runs there too.

1. Needs only Python 3 (stdlib only, no pip installs).
2. Put `capture.py` somewhere stable, e.g. `~/runescape-agent/capture.py`,
   next to the scripts that play.
3. **Screen Recording permission:** `screencapture` silently produces
   nothing without it. Grant it to the terminal (or whichever app runs
   the script) under System Settings → Privacy & Security → Screen
   Recording. If capture fails, sessions still log — with
   `"screenshot": null` and the error in `note` — so a permission
   problem shows up in the data instead of killing the run.
4. Window-title matching (`--window RuneLite`) uses System Events via
   `osascript`, which may also prompt for Accessibility permission.
5. Point the data dir where you want the dataset: `--out-dir`, or the
   `RUNESCAPE_AGENT_DATA` env var. Default is
   `~/workspace/runescape-agent/data` (the same default the MCP server
   uses on the sandbox side).

## How Buffy uses it

### Import mode (preferred — actions are the labels)

```python
from capture import Session

s = Session(game="osrs", window="RuneLite")   # or game="rs3"
s.step("click_tree")
s.step({"type": "click", "x": 512, "y": 340, "target": "tree"}, gold=12345)
s.step("open_bank")
```

One `step()` call after every action: it screenshots the game window,
then appends the record. Actions are plain labels (`click_tree`,
`open_bank`, `sell_all`) or structured dicts with click coordinates —
the same format the fine-tune will learn to output.

To capture a screen region instead of a window:
`Session(game="osrs", region="100,100,1024,768")`, or set
`RUNESCAPE_CAPTURE_REGION`. A window substring can also come from
`RUNESCAPE_CAPTURE_WINDOW`.

### Passive mode (frames only)

```bash
python3 capture.py --game osrs --interval 2 --window RuneLite
```

Screenshots every 2 seconds with action `"tick"` until Ctrl-C. These
are honest passive frames — they show what was on screen, not what was
done — so they are weaker training data than import mode. Use them for
recon (what does the loop look like?) or when the playing script cannot
be modified.

## The one-line instruction for Buffy

> Before every play session, log it: `from capture import Session; s = Session(game='osrs', window='RuneLite')` and call `s.step('<action>')` after every action you take — never play unlogged.

## Status

Preregistered, not run. Logger built and smoke-tested; no session has
been logged, no model trained, no gold earned or measured. See SPEC.md
§11 for the honest exists / does-not-exist list, and §10 for declared
risks (bans are a measured outcome of this study, and gold per hour is
an in-game metric only — nothing here sells gold).
