#!/usr/bin/env python3
"""Upgrade the working Patrick overlay with transcripts and streamed responses."""
import argparse
from datetime import datetime
import os
import re
from pathlib import Path
import shutil

OVERLAY_CODE = r'''#!/usr/bin/python3
"""Patrick's non-interactive desktop activity indicator (GTK 3, X11)."""
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo
import cairo

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache") / "patrick-overlay"
STATE = RUNTIME / "state.json"
WIDTH, HEIGHT = 510, 146
STATES = {
    "listening": ("Listening", 12),
    "thinking": ("Thinking", 180),
    "searching": ("Searching the web", 90),
    "speaking": ("Speaking", 240),
}

def read_state():
    try:
        data = json.loads(STATE.read_text())
        state, pid = data["state"], int(data["pid"])
        age = time.monotonic() - float(data["time"])
        if state not in STATES or pid <= 1 or not 0 <= age <= STATES[state][1]:
            return ("idle", "", "")
        os.kill(pid, 0)
        return (state, str(data.get("question", "")), str(data.get("answer", "")))
    except (OSError, ValueError, KeyError, TypeError):
        return ("idle", "", "")

def rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    for cx, cy, a in [(x+w-r,y+r,-90),(x+w-r,y+h-r,0),
                      (x+r,y+h-r,90),(x+r,y+r,180)]:
        cr.arc(cx, cy, r, math.radians(a), math.radians(a+90))
    cr.close_path()

class Overlay:
    def __init__(self, demo=False):
        self.demo = demo
        self.started = time.monotonic()
        self.state = "idle"
        self.question = self.answer = ""
        self.window = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.window.set_title("Patrick Activity")
        self.window.set_decorated(False)
        self.window.set_keep_above(True)
        self.window.set_accept_focus(False)
        self.window.set_focus_on_map(False)
        self.window.set_skip_taskbar_hint(True)
        self.window.set_skip_pager_hint(True)
        self.window.set_resizable(False)
        self.window.set_app_paintable(True)
        screen = self.window.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        self.window.set_default_size(WIDTH, HEIGHT)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(WIDTH, HEIGHT)
        self.area.connect("draw", self.draw)
        self.window.add(self.area)
        self.window.connect("realize", self.realize)
        GLib.timeout_add(120, self.update)
        GLib.timeout_add(33, self.animate)

    def realize(self, widget):
        native = widget.get_window()
        if native and hasattr(native, "set_pass_through"):
            native.set_pass_through(True)

    def position(self):
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor:
            r = monitor.get_workarea()
            self.window.move(r.x + (r.width-WIDTH)//2, r.y+12)

    def update(self):
        if self.demo:
            n = int((time.monotonic() - self.started) / 3)
            if n >= 5:
                Gtk.main_quit()
                return False
            state = ["listening","thinking","searching","speaking","idle"][n]
            question = "" if n == 0 else "What is the temperature of my GPU?"
            answer = "" if n < 2 else "Your GPU is currently operating at a normal temperature."[:int((time.monotonic()-self.started-6)*20)]
        else:
            state, question, answer = read_state()
        if (state, question, answer) != (self.state, self.question, self.answer):
            self.question, self.answer = question, answer
            changed = state != self.state
            self.state = state
            if state == "idle":
                self.window.hide()
            else:
                if changed or not self.window.get_visible():
                    self.position()
                    self.window.show_all()
                    self.position()
                self.area.queue_draw()
        return True

    def animate(self):
        if self.state != "idle":
            self.area.queue_draw()
        return True

    def draw(self, _, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0,0,0,0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        rounded(cr, 3, 4, WIDTH-6, HEIGHT-8, 25)
        cr.set_source_rgba(.035,.057,.083,.97)
        cr.fill_preserve()
        cr.set_source_rgba(.21,.63,.76,.48)
        cr.set_line_width(1)
        cr.stroke()

        t = time.monotonic()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for i in range(9):
            strength = {"listening":1,"thinking":.45,"searching":.65,"speaking":1.0}.get(self.state,.5)
            h = 5 + strength * (9 + 8*math.sin(t*6+i*.9)) * (1-abs(i-4)*.09)
            x = 22 + i*5.4
            cr.set_source_rgba(.29,.86,1,.9 if i%2==0 else .7)
            cr.set_line_width(2.7)
            cr.move_to(x, 29-h/2)
            cr.line_to(x, 29+h/2)
            cr.stroke()

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9)
        cr.set_source_rgb(.48,.77,.84)
        cr.move_to(82, 22)
        cr.show_text("PATRICK")
        cr.set_font_size(14)
        cr.set_source_rgb(.89,.97,1)
        cr.move_to(82, 39)
        cr.show_text(STATES.get(self.state, ("",0))[0])
        cr.arc(WIDTH-18, 29, 2.6, 0, 2*math.pi)
        cr.set_source_rgb(.29,.86,1)
        cr.fill()
        cr.set_source_rgba(.21,.63,.76,.25)
        cr.set_line_width(1)
        cr.move_to(17, 50)
        cr.line_to(WIDTH-17, 50)
        cr.stroke()
        def text_line(label, text, y, color):
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(10)
            cr.set_source_rgb(.48,.77,.84)
            cr.move_to(18, y+12)
            cr.show_text(label)
            layout = PangoCairo.create_layout(cr)
            layout.set_font_description(Pango.FontDescription("Sans 11"))
            layout.set_width((WIDTH-100)*Pango.SCALE)
            layout.set_height(-2)
            layout.set_ellipsize(Pango.EllipsizeMode.END)
            text = " ".join(text.split())
            # Keep the most recent words visible as the response grows.
            if len(text) > 155:
                text = "… " + text[-150:]
            layout.set_text(text, -1)
            cr.set_source_rgb(*color)
            cr.move_to(82, y)
            PangoCairo.show_layout(cr, layout)
        text_line("YOU", self.question or ("Speak now…" if self.state == "listening" else "Recognising speech…"), 57, (.88,.94,.97))
        text_line("PATRICK", self.answer or "…", 101, (.58,.88,.98))
        return False

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = None
    if not args.demo:
        lock = (RUNTIME / "overlay.lock").open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
    Overlay(args.demo)
    Gtk.main()

if __name__ == "__main__":
    main()
'''

STATE_CODE = r'''"""Ephemeral status/transcript bridge. Failure never blocks Patrick."""
import atexit
import json
import os
from pathlib import Path
import time

_DIRECTORY = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache") / "patrick-overlay"
_state = "idle"
_question = ""
_answer = ""
_last = 0.0

def _publish(force=False):
    global _last
    now = time.monotonic()
    if not force and now - _last < .10:
        return
    try:
        _DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = _DIRECTORY / ("state.%d.tmp" % os.getpid())
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(dict(state=_state, pid=os.getpid(), time=now,
                           question=_question[-1500:], answer=_answer[-4000:]), f)
        tmp.replace(_DIRECTORY / "state.json")
        _last = now
    except (OSError, ValueError):
        pass

def set_state(state):
    global _state, _question, _answer
    _state = state
    if state in ("idle", "listening"):
        _question = _answer = ""
    _publish(True)

def set_question(text, force=True):
    global _question
    _question = text
    _publish(force)

def set_answer(text, force=True):
    global _answer
    _answer = text
    _publish(force)

def transcribe_segments(segments):
    parts = []
    for segment in segments:
        parts.append(segment.text)
        set_question(" ".join(parts).strip(), False)
    text = " ".join(parts).strip()
    set_question(text)
    return text

def stream_reply(response):
    import requests
    parts = []
    done = False
    with response:
        for line in response.iter_lines():
            if not line:
                continue
            try:
                item = json.loads(line)
                if item.get("error"):
                    raise requests.RequestException(str(item["error"]))
                part = item.get("message", {}).get("content", "")
                parts.append(part)
                set_answer("".join(parts), False)
                if item.get("done"):
                    done = True
                    break
            except (ValueError, TypeError, AttributeError) as e:
                raise requests.RequestException("Invalid Ollama stream") from e
    if not done:
        raise requests.RequestException("Ollama stream ended prematurely")
    answer = "".join(parts)
    set_answer(answer)
    return answer

atexit.register(set_state, "idle")
'''

HOME = Path.home()
SCRIPTS = HOME / "scripts"
VOICE = SCRIPTS / "patrick_voice.py"
STATE = SCRIPTS / "patrick_overlay_state.py"
OVERLAY = SCRIPTS / "patrick_overlay.py"
BACKUPS = HOME / ".local/share/patrick-overlay/transcript-backups"

def replace_once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("Expected exactly one occurrence of: " + old + ". No files changed.")
    return s.replace(old, new, 1)

def patch(s):
    marker = "from patrick_overlay_state import set_state as _patrick_ui_state"
    if "_patrick_stream_reply" in s:
        raise ValueError("Transcript upgrade is already installed.")
    s = replace_once(s, marker, marker + "\nfrom patrick_overlay_state import transcribe_segments as _patrick_transcribe, stream_reply as _patrick_stream_reply, set_answer as _patrick_set_answer")
    s = replace_once(s, 'question = " ".join(s.text for s in segments).strip()', 'question = _patrick_transcribe(segments)')
    matches = list(re.finditer(r'^([ \t]*)"stream": False[ \t]*$', s, re.M))
    if len(matches) != 1:
        raise ValueError("Cannot identify Ollama stream setting safely.")
    m = matches[0]
    s = s[:m.start()] + m.group(1) + '"stream": True,\n' + m.group(1) + '"keep_alive": "15m"' + s[m.end():]
    s = replace_once(s, 'timeout=120', 'timeout=(10, 120), stream=True')
    s = replace_once(s, 'answer = result.json()["message"]["content"]', 'answer = _patrick_stream_reply(result)')
    s = replace_once(s, '    print("Patrick:", answer)', '    _patrick_set_answer(answer)\n    print("Patrick:", answer)')
    compile(s, str(VOICE), "exec")
    return s

def restore(backup):
    backup = Path(backup).expanduser()
    if not all((backup / p.name).is_file() for p in (VOICE, STATE, OVERLAY)):
        raise ValueError("Backup incomplete; nothing restored.")
    for p in (VOICE, STATE, OVERLAY):
        shutil.copy2(backup / p.name, p)

def write(path, data):
    tmp = path.with_name(path.name + ".upgrade-tmp")
    try:
        tmp.write_text(data, encoding="utf-8")
        os.chmod(tmp, path.stat().st_mode & 0o777)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rollback", type=Path)
    args = ap.parse_args()
    try:
        if args.rollback:
            restore(args.rollback)
            print("Original files restored. Restart Patrick and its overlay.")
            return
        if not all(p.is_file() for p in (VOICE, STATE, OVERLAY)):
            raise ValueError("The original Patrick overlay must be installed first.")
        updated = patch(VOICE.read_text(encoding="utf-8"))
        compile(STATE_CODE, str(STATE), "exec")
        compile(OVERLAY_CODE, str(OVERLAY), "exec")
        backup = BACKUPS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup.mkdir(parents=True, mode=0o700)
        for p in (VOICE, STATE, OVERLAY):
            shutil.copy2(p, backup / p.name)
        try:
            write(STATE, STATE_CODE)
            write(OVERLAY, OVERLAY_CODE)
            write(VOICE, updated)
        except Exception:
            restore(backup)
            raise
        print("Patrick transcript upgrade installed.")
        print("Backup:", backup)
        print("Restart Patrick and its overlay to apply.")
    except (OSError, ValueError, SyntaxError) as e:
        ap.exit(1, f"Upgrade stopped: {e}\n")

if __name__ == "__main__":
    main()
