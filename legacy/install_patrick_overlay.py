#!/usr/bin/env python3
"""Install the Patrick activity overlay; no sudo or network access needed here."""
import argparse
import ast
from datetime import datetime
import json
import os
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
from gi.repository import Gtk, Gdk, GLib
import cairo

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache") / "patrick-overlay"
STATE = RUNTIME / "state.json"
WIDTH, HEIGHT = 256, 58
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
            return "idle"
        os.kill(pid, 0)
        return state
    except (OSError, ValueError, KeyError, TypeError):
        return "idle"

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
        else:
            state = read_state()
        if state != self.state:
            self.state = state
            if state == "idle":
                self.window.hide()
            else:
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
            cr.move_to(x, HEIGHT/2-h/2)
            cr.line_to(x, HEIGHT/2+h/2)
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
        cr.arc(WIDTH-18, HEIGHT/2, 2.6, 0, 2*math.pi)
        cr.set_source_rgb(.29,.86,1)
        cr.fill()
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

STATE_CODE = r'''"""Best-effort state reporting; UI failures never interrupt Patrick."""
import atexit
import json
import os
from pathlib import Path
import time

_DIRECTORY = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache") / "patrick-overlay"

def set_state(state):
    try:
        _DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = _DIRECTORY / ("state.%d.tmp" % os.getpid())
        with temp.open("w") as f:
            json.dump({"state": state, "pid": os.getpid(), "time": time.monotonic()}, f)
        temp.replace(_DIRECTORY / "state.json")
    except (OSError, ValueError):
        pass

atexit.register(set_state, "idle")
'''

HOME = Path.home()
SCRIPTS = HOME / "scripts"
VOICE = SCRIPTS / "patrick_voice.py"
STATE = SCRIPTS / "patrick_overlay_state.py"
OVERLAY = SCRIPTS / "patrick_overlay.py"
AUTOSTART = HOME / ".config/autostart/patrick-overlay.desktop"
BACKUPS = HOME / ".local/share/patrick-overlay/backups"
MARKER = "from patrick_overlay_state import set_state as _patrick_ui_state"

def patch(source):
    if MARKER in source:
        raise ValueError("Overlay bridge is already installed; restore a backup before reinstalling.")
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    inserts = {}
    counts = {s: 0 for s in ("idle", "listening", "thinking", "searching", "speaking")}
    def insert(node, state, after=False):
        line = node.lineno-1
        indent = lines[line][:len(lines[line])-len(lines[line].lstrip())]
        pos = node.end_lineno if after else line
        inserts.setdefault(pos, []).append(indent + f'_patrick_ui_state("{state}")\n')
        counts[state] += 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if isinstance(call.func, ast.Name) and call.func.id == "print" and call.args:
                arg = call.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    val = arg.value.strip()
                    if val.startswith("STANDBY //"):
                        insert(node, "idle")
                    elif val == "Listening...":
                        insert(node, "listening")
                    elif val == "Processing..." or val.startswith("PATRICK // SCANNING SYSTEM"):
                        insert(node, "thinking")
                    elif val == "PATRICK // SEARCHING WEB":
                        insert(node, "searching")
                    elif val == "Patrick:":
                        insert(node, "thinking")
            if isinstance(call.func, ast.Attribute) and call.func.attr == "run" and call.args:
                arg = call.args[0]
                if isinstance(arg, (ast.List, ast.Tuple)) and arg.elts:
                    first = arg.elts[0]
                    if isinstance(first, ast.Constant) and first.value == "mpv":
                        insert(node, "speaking")
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            if isinstance(node.value.func, ast.Name) and node.value.func.id == "web_search":
                insert(node, "thinking", after=True)
    missing = [s for s,n in counts.items() if n == 0]
    if missing:
        raise ValueError("Could not safely identify these states in your existing script: " + ", ".join(missing) + ". No files changed.")
    body = tree.body
    i = 0
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        i += 1
    while i < len(body) and isinstance(body[i], ast.ImportFrom) and body[i].module == "__future__":
        i += 1
    pos = body[i].lineno - 1
    inserts.setdefault(pos, []).insert(0, MARKER + '\n_patrick_ui_state("idle")\n')
    result = "".join("".join(inserts.get(i, [])) + line for i,line in enumerate(lines)) + "".join(inserts.get(len(lines),[]))
    compile(result, str(VOICE), "exec")
    return result, counts

def atomic_write(path, content, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".install-tmp")
    try:
        temp.write_text(content, encoding="utf-8")
        os.chmod(temp, mode if mode is not None else 0o644)
        temp.replace(path)
    finally:
        if temp.exists():
            temp.unlink()

def install():
    if not VOICE.is_file():
        raise ValueError(f"Cannot find {VOICE}")
    source = VOICE.read_text(encoding="utf-8")
    updated, counts = patch(source)
    compile(OVERLAY_CODE, str(OVERLAY), "exec")
    compile(STATE_CODE, str(STATE), "exec")
    targets = [VOICE, STATE, OVERLAY, AUTOSTART]
    backup = BACKUPS / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True, mode=0o700)
    manifest = {}
    for target in targets:
        name = target.name
        manifest[name] = target.exists()
        if target.exists():
            shutil.copy2(target, backup / name)
    (backup / "manifest.json").write_text(json.dumps(manifest))
    # Desktop entry uses an absolute path, no shell command or expansions.
    escaped = str(OVERLAY).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    launcher = '[Desktop Entry]\nType=Application\nName=Patrick Overlay\nExec=/usr/bin/python3 "' + escaped + '"\nTerminal=false\nX-GNOME-Autostart-enabled=true\n'
    try:
        atomic_write(STATE, STATE_CODE)
        atomic_write(OVERLAY, OVERLAY_CODE)
        atomic_write(AUTOSTART, launcher)
        atomic_write(VOICE, updated, VOICE.stat().st_mode & 0o777)
    except Exception:
        restore(backup, quiet=True)
        raise
    print("Patrick overlay installed.")
    print("Backed up original files to:", backup)
    print("State markers:", counts)
    print("Restart Patrick, then launch the overlay as described in the instructions.")

def restore(backup, quiet=False):
    backup = Path(backup).expanduser()
    manifest = json.loads((backup / "manifest.json").read_text())
    targets = [VOICE, STATE, OVERLAY, AUTOSTART]
    for target in targets:
        if manifest[target.name] and not (backup / target.name).is_file():
            raise ValueError("Backup incomplete; restoration stopped.")
    for target in targets:
        if manifest[target.name]:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup / target.name, target)
        elif target.exists():
            target.unlink()
    if not quiet:
        print("Restored files from", backup)
        print("Restart patrick.service and stop the running overlay if needed.")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rollback", type=Path, help="restore a specific printed backup directory")
    args = ap.parse_args()
    try:
        if args.rollback:
            restore(args.rollback)
        else:
            install()
    except (OSError, ValueError, SyntaxError) as e:
        ap.exit(1, f"Installation stopped: {e}\n")

if __name__ == "__main__":
    main()
