#!/usr/bin/env python3
"""
capture.py — Mac-side capture + logging for the RuneScape agent project.

Writes play sessions in EXACTLY the dataset format defined by the
`runescape` MCP server (~/workspace/mcp-servers/runescape-mcp/server.py,
tool `log_step`):

  one JSON object per step, one file per session, in the data dir:

  {"ts": "<iso-8601 utc>", "session": "<id>", "game": "rs3|osrs",
   "screenshot": "<path or reference>", "action": "<label or object>",
   "gold": <int|null>, "note": "<str|null>", "extra": <any|null>}

  session file: <out_dir>/<sanitized-session-id>.jsonl
  screenshots:  <out_dir>/screenshots/<sanitized-session-id>/NNNNNN.png
  (the record's "screenshot" value is that path relative to out_dir)

Two ways to use it:

  1. Import mode (Buffy's scripts):

         from capture import Session
         s = Session(game="osrs", window="RuneLite")
         s.step("click_tree")
         s.step({"type": "click", "x": 512, "y": 340, "target": "tree"},
                gold=12345)

  2. Passive CLI mode (frames only, no action labels):

         python3 capture.py --game osrs --interval 2 --window RuneLite

     Takes a screenshot every N seconds with action "tick" until Ctrl-C.
     Honest passive frames: they record what was on screen, not what was
     done. Use import mode when the actions themselves matter.

Config (flags beat env vars):
  --game / RUNESCAPE_GAME            "osrs" (default) or "rs3"
  --out-dir / RUNESCAPE_AGENT_DATA   default ~/workspace/runescape-agent/data
                                     (same default as the MCP server)
  --session                          session id (default: <game>-<utc timestamp>)
  --window / RUNESCAPE_CAPTURE_WINDOW  window title substring to capture
                                     (e.g. "RuneLite"); macOS only
  --region / RUNESCAPE_CAPTURE_REGION  "x,y,w,h" screen region; macOS only

Screenshot failures never kill logging: the record is still written with
"screenshot": null and the error appended to "note".

macOS notes: capture uses the built-in `screencapture` tool. The terminal
(or the app running the script) needs Screen Recording permission
(System Settings > Privacy & Security > Screen Recording). Window-title
matching goes through System Events via `osascript`, which may also ask
for Accessibility permission.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DATA_DIR = Path.home() / "workspace" / "runescape-agent" / "data"


# ---------------------------------------------------------------------------
# Format helpers — these mirror runescape-mcp/server.py exactly.
# ---------------------------------------------------------------------------

def sanitize_session_id(session_id: str) -> str:
    """Same sanitization as the MCP server's _session_file()."""
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", session_id).strip("-")
    return safe or "session"


def _parse_maybe_json(value):
    """Same action/extra handling as the MCP server's log_step():
    a JSON string is stored as the parsed value, anything else verbatim."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


# ---------------------------------------------------------------------------
# Screenshot (macOS)
# ---------------------------------------------------------------------------

def _window_region(title_match: str) -> tuple[int, int, int, int]:
    """Find a window whose title contains title_match (via System Events)
    and return its (x, y, w, h). Raises RuntimeError if none matches."""
    escaped = title_match.replace("\\", "\\\\").replace('"', '\\"')
    script = f'''
tell application "System Events"
  repeat with p in (every process whose background only is false)
    repeat with w in (every window of p)
      if name of w contains "{escaped}" then
        set pos to position of w
        set sz to size of w
        return (item 1 of pos as text) & "," & (item 2 of pos as text) & "," ¬
          & (item 1 of sz as text) & "," & (item 2 of sz as text)
      end if
    end repeat
  end repeat
end tell
'''
    out = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=15,
    )
    if out.returncode != 0:
        raise RuntimeError(f"osascript window lookup failed: {out.stderr.strip()}")
    parts = out.stdout.strip().split(",")
    if len(parts) != 4:
        raise RuntimeError(f"no window title matches {title_match!r}")
    x, y, w, h = (int(v.strip()) for v in parts)
    if w <= 0 or h <= 0:
        raise RuntimeError(f"window matching {title_match!r} has no area")
    return x, y, w, h


def parse_region(region: str) -> tuple[int, int, int, int]:
    parts = [p.strip() for p in region.split(",")]
    if len(parts) != 4:
        raise ValueError(f"region must be 'x,y,w,h', got {region!r}")
    x, y, w, h = (int(p) for p in parts)
    if w <= 0 or h <= 0:
        raise ValueError(f"region width/height must be positive, got {region!r}")
    return x, y, w, h


def take_screenshot(dest: Path, window: str | None = None,
                    region: str | None = None) -> Path:
    """Capture a screenshot to dest (PNG) with macOS `screencapture`.

    window: title substring — capture that window's screen area.
    region: "x,y,w,h" — capture that screen area.
    Neither: full screen. Raises RuntimeError on any failure.
    """
    if sys.platform != "darwin":
        raise RuntimeError(
            f"screencapture is macOS-only; this platform is {sys.platform!r}"
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["screencapture", "-x"]
    if region:
        x, y, w, h = parse_region(region)
        cmd.append(f"-R{x},{y},{w},{h}")
    elif window:
        x, y, w, h = _window_region(window)
        cmd.append(f"-R{x},{y},{w},{h}")
    cmd.append(str(dest))
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        raise RuntimeError(f"screencapture failed: {out.stderr.strip()}")
    if not dest.exists() or dest.stat().st_size == 0:
        raise RuntimeError("screencapture produced no file "
                           "(Screen Recording permission missing?)")
    return dest


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

class Session:
    """One play session: a JSONL file + its numbered screenshots.

    game: "osrs" or "rs3". out_dir: dataset directory (default matches
    the MCP server's DATA_DIR). capture_fn: screenshot function with
    signature (dest, window, region) -> Path; injectable for testing.
    """

    def __init__(self, game: str = "osrs", out_dir=None, session_id: str | None = None,
                 window: str | None = None, region: str | None = None,
                 capture_fn=None):
        self.game = game.lower().strip()
        if self.game not in ("osrs", "rs3"):
            raise ValueError(f"unknown game: {game!r} (use 'osrs' or 'rs3')")
        self.out_dir = Path(
            out_dir
            or os.environ.get("RUNESCAPE_AGENT_DATA")
            or DEFAULT_DATA_DIR
        )
        if session_id is None:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            session_id = f"{self.game}-{stamp}"
        self.session_id = session_id
        self.safe_id = sanitize_session_id(session_id)
        self.window = window if window is not None else os.environ.get(
            "RUNESCAPE_CAPTURE_WINDOW")
        self.region = region if region is not None else os.environ.get(
            "RUNESCAPE_CAPTURE_REGION")
        self.capture_fn = capture_fn or take_screenshot
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.shot_dir = self.out_dir / "screenshots" / self.safe_id
        self.file = self.out_dir / f"{self.safe_id}.jsonl"
        self._counter = self._existing_shot_count()
        self.rows = 0

    def _existing_shot_count(self) -> int:
        if not self.shot_dir.exists():
            return 0
        nums = []
        for p in self.shot_dir.glob("*.png"):
            if p.stem.isdigit():
                nums.append(int(p.stem))
        return max(nums, default=0)

    def step(self, action, gold=None, note=None, extra=None) -> dict:
        """Screenshot + append one record. Never raises for a failed
        screenshot: the record is written with screenshot=None and the
        error appended to note. Returns the record written."""
        self._counter += 1
        shot_name = f"{self._counter:06d}.png"
        dest = self.shot_dir / shot_name
        screenshot = None
        try:
            self.capture_fn(dest, window=self.window, region=self.region)
            screenshot = f"screenshots/{self.safe_id}/{shot_name}"
        except Exception as exc:  # logging must survive capture failures
            err = f"screenshot failed: {exc}"
            note = f"{note} | {err}" if note else err
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "session": self.session_id,
            "game": self.game,
            "screenshot": screenshot,
            "action": _parse_maybe_json(action),
            "gold": gold,
            "note": note,
            "extra": _parse_maybe_json(extra) if extra is not None else None,
        }
        with self.file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        self.rows += 1
        return record


# ---------------------------------------------------------------------------
# Passive CLI mode
# ---------------------------------------------------------------------------

def run_passive(session: Session, interval: float, max_steps: int | None = None) -> int:
    """Screenshot every `interval` seconds with action "tick" until
    Ctrl-C (or max_steps, used by tests). Returns rows written."""
    print(f"session: {session.session_id}")
    print(f"file:    {session.file}")
    print(f"shots:   {session.shot_dir}")
    print(f"passive capture every {interval}s — Ctrl-C to stop")
    n = 0
    try:
        while max_steps is None or n < max_steps:
            rec = session.step("tick")
            n += 1
            state = rec["screenshot"] or "NO SCREENSHOT (see note)"
            print(f"[{n}] {rec['ts']} {state}")
            if max_steps is not None and n >= max_steps:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    print(f"done: {n} rows written to {session.file}")
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Passive RuneScape session capture (macOS). "
                    "Screenshots every N seconds, logged in the "
                    "runescape-agent dataset format.")
    ap.add_argument("--game", default=os.environ.get("RUNESCAPE_GAME", "osrs"),
                    choices=["osrs", "rs3"], help="game being played")
    ap.add_argument("--interval", type=float, default=2.0,
                    help="seconds between frames (default 2)")
    ap.add_argument("--out-dir", default=None,
                    help="dataset directory (default: RUNESCAPE_AGENT_DATA "
                         "or ~/workspace/runescape-agent/data)")
    ap.add_argument("--session", default=None, help="session id")
    ap.add_argument("--window", default=None,
                    help="window title substring to capture (e.g. RuneLite)")
    ap.add_argument("--region", default=None,
                    help="screen region 'x,y,w,h' to capture")
    args = ap.parse_args(argv)
    if args.interval <= 0:
        ap.error("--interval must be positive")
    session = Session(game=args.game, out_dir=args.out_dir,
                      session_id=args.session, window=args.window,
                      region=args.region)
    run_passive(session, args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
