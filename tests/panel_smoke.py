#!/usr/bin/python3
"""Run inside the isolated panel namespace prepared by panel_smoke.sh."""
import ctypes
import os
import re
import select
import subprocess
import time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk

x = ctypes.CDLL('libX11.so.6')
t = ctypes.CDLL('libXtst.so.6')
x.XOpenDisplay.restype = ctypes.c_void_p
display = x.XOpenDisplay(None)
x.XFlush.argtypes = [ctypes.c_void_p]
x.XStringToKeysym.argtypes = [ctypes.c_char_p]
x.XStringToKeysym.restype = ctypes.c_ulong
x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
t.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
t.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
t.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
x.XInternAtom.restype = ctypes.c_ulong
x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]

class ClientMessage(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong), ('send_event', ctypes.c_int),
                ('display', ctypes.c_void_p), ('window', ctypes.c_ulong),
                ('message_type', ctypes.c_ulong), ('format', ctypes.c_int), ('data', ctypes.c_long * 5)]

class XEvent(ctypes.Union):
    _fields_ = [('client', ClientMessage), ('pad', ctypes.c_long * 24)]

def close_picker():
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'(0x[0-9a-f]+) "Clipboard history"', tree)
    assert match, tree
    window = int(match.group(1), 16)
    event = XEvent()
    event.client.type = 33
    event.client.display = display
    event.client.window = window
    event.client.message_type = x.XInternAtom(display, b'WM_PROTOCOLS', 0)
    event.client.format = 32
    event.client.data[0] = x.XInternAtom(display, b'WM_DELETE_WINDOW', 0)
    assert x.XSendEvent(display, window, 0, 0, ctypes.byref(event))
    x.XFlush(display)

def wait(seconds=.8):
    end = time.time() + seconds
    while time.time() < end:
        while Gtk.events_pending(): Gtk.main_iteration()
        time.sleep(.01)

def key_state(name, pressed):
    code = x.XKeysymToKeycode(display, x.XStringToKeysym(name.encode()))
    t.XTestFakeKeyEvent(display, code, pressed, 0)
    x.XFlush(display)

def key(name):
    key_state(name, 1)
    key_state(name, 0)

def picker_mapped():
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'(0x[0-9a-f]+) "Clipboard history"', tree)
    if not match: return False
    info = subprocess.check_output(['xwininfo', '-id', match.group(1)], text=True)
    return 'Map State: IsViewable' in info

def click_panel(button=1):
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'"Clipman".*?\s(\d+)x(\d+)\+0\+0\s+\+(\d+)\+(\d+)', tree)
    assert match, tree
    width, height, left, top = map(int, match.groups())
    t.XTestFakeMotionEvent(display, -1, left + width // 2, top + height // 2, 0)
    t.XTestFakeButtonEvent(display, button, 1, 0)
    t.XTestFakeButtonEvent(display, button, 0, 0)
    x.XFlush(display)
    wait()

def search(text):
    for char in text: key(char)
    wait()
    key('Return')
    wait()

def start_delayed_owner():
    process = subprocess.Popen([os.environ['CLIPMAN_DELAYED_OWNER']], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True, bufsize=1)
    assert process.stdout.readline().strip() == 'READY'
    readable, _, _ = select.select([process.stdout], [], [], 8)
    assert readable and process.stdout.readline().strip() == 'PENDING', 'no delayed PRIMARY request'
    return process

def release_delayed_owner(process):
    process.stdin.write('x'); process.stdin.flush()
    readable, _, _ = select.select([process.stdout], [], [], 5)
    assert readable and process.stdout.readline().strip() == 'REPLIED'
    process.stdin.close(); process.wait(timeout=5)

wm = subprocess.Popen(['xfwm4', '--compositor=off'])
panel = subprocess.Popen(['xfce4-panel', '-d'])
settings = None
owner = None
try:
    subprocess.run(['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-p',
                    '/commands/custom/<Super>v', '-n', '-t', 'string', '-s',
                    os.path.abspath('panel-plugin/xfce4-popup-clipman')], check=True)
    settings = subprocess.Popen(['xfsettingsd', '--no-daemon'])
    wait(3)
    subprocess.run(['xfce4-panel', '--add=clipman'], check=True, timeout=10)
    wait(3)
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text('panel_first', -1); wait()
    clipboard.set_text('panel_second', -1); wait()
    click_panel(); search('first')
    assert clipboard.wait_for_text() == 'panel_first'
    print('PASS panel click, search and Enter', flush=True)
    click_panel(); key('Escape'); wait()
    click_panel(); search('second')
    assert clipboard.wait_for_text() == 'panel_second'
    print('PASS panel toggle reset after Escape', flush=True)
    click_panel(); close_picker(); wait(); click_panel(); search('first')
    assert clipboard.wait_for_text() == 'panel_first'
    print('PASS WM close and reopen from panel', flush=True)
    clipboard.set_text('panel_edge_marker', -1); wait()
    click_panel()
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+\d+\+\d+\s+\+(\d+)\+(\d+)', tree)
    if match is None: match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+(\d+)\+(\d+)', tree)
    assert match, tree
    width, height, left, top = map(int, match.groups())
    assert left >= 0 and top >= 0 and left + width <= 1280 and top + height <= 1024
    key('Escape'); wait()
    print('PASS panel-edge picker fits Xvfb screen', flush=True)
    clipboard.set_text('shortcut_marker', -1); wait()
    key_state('Super_L', 1); key('v'); key_state('Super_L', 0)
    wait(); assert picker_mapped(), 'Super+V did not map picker'
    search('first')
    assert clipboard.wait_for_text() == 'panel_first'
    print('PASS XFCE Super+V binding and clipboard selection', flush=True)
    subprocess.run(['xfconf-query', '-c', 'xfce4-panel', '-p',
                    '/plugins/clipman/settings/history-ignore-primary-clipboard', '-n',
                    '-t', 'bool', '-s', 'false'], check=True)
    wait()
    owner = start_delayed_owner()
    print('PASS delayed PRIMARY request held before teardown', flush=True)
    click_panel(3)
    gi.require_version('Atspi', '2.0')
    from gi.repository import Atspi
    Atspi.init()
    def find_remove(node, in_clipman_menu=False):
        try:
            children = [node.get_child_at_index(i) for i in range(node.get_child_count())]
            names = [child.get_name() for child in children]
            if node.get_role_name() == 'menu' and 'Clipman' in names and 'Remove' in names:
                return children[names.index('Remove')]
            for child in children:
                result = find_remove(child)
                if result: return result
        except Exception:
            pass
        return None
    remove = find_remove(Atspi.get_desktop(0))
    assert remove is not None, 'panel context Remove action not found'
    rect = remove.get_component().get_extents(Atspi.CoordType.SCREEN)
    t.XTestFakeMotionEvent(display, -1, rect.x + rect.width // 2, rect.y + rect.height // 2, 0)
    t.XTestFakeButtonEvent(display, 1, 1, 0); t.XTestFakeButtonEvent(display, 1, 0, 0); x.XFlush(display)
    wait()
    def confirm_remove(node):
        try:
            children = [node.get_child_at_index(i) for i in range(node.get_child_count())]
            for child in children:
                if child.get_name() == 'Remove' and child.get_role_name() == 'button':
                    return child
                result = confirm_remove(child)
                if result: return result
        except Exception:
            pass
        return None
    confirm = confirm_remove(Atspi.get_desktop(0))
    assert confirm is not None, 'remove confirmation not found'
    rect = confirm.get_component().get_extents(Atspi.CoordType.SCREEN)
    t.XTestFakeMotionEvent(display, -1, rect.x + rect.width // 2, rect.y + rect.height // 2, 0)
    t.XTestFakeButtonEvent(display, 1, 1, 0); t.XTestFakeButtonEvent(display, 1, 0, 0); x.XFlush(display)
    wait(3)
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    assert not re.search(r'"Clipman".*?\s\d+x\d+\+0\+0\s+\+\d+\+\d+', tree), tree
    release_delayed_owner(owner); owner = None
    subprocess.run(['xfce4-panel', '--add=clipman'], check=True, timeout=10)
    wait(3)
    clipboard.set_text('after_removal_marker', -1); wait()
    click_panel(); search('first')
    assert clipboard.wait_for_text() == 'panel_first'
    print('PASS delayed reply after panel removal and re-addition', flush=True)
    owner = start_delayed_owner()
    click_panel()
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+\d+\+\d+\s+\+(\d+)\+(\d+)', tree)
    if match is None: match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+(\d+)\+(\d+)', tree)
    assert match, tree
    width, height, left, top = map(int, match.groups())
    t.XTestFakeMotionEvent(display, -1, left + width // 2, top + height - 20, 0)
    t.XTestFakeButtonEvent(display, 1, 1, 0); t.XTestFakeButtonEvent(display, 1, 0, 0); x.XFlush(display)
    wait()
    key('Tab'); key('Return'); wait()
    assert not clipboard.wait_for_text(), 'history clear was not confirmed'
    release_delayed_owner(owner); owner = None
    wait(2)
    clipboard.set_text('after_clear_marker', -1); wait()
    click_panel(); assert picker_mapped(), 'picker did not open after clear'
    search('delayed')
    assert clipboard.wait_for_text() == 'after_clear_marker'
    cache = os.path.join(os.environ['XDG_CACHE_HOME'], 'xfce4', 'clipman', 'textsrc')
    if os.path.exists(cache):
        with open(cache, 'rb') as history_file:
            assert b'delayed_secret' not in history_file.read(), 'delayed text was persisted'
    print('PASS delayed PRIMARY reply cannot repopulate cleared history', flush=True)
finally:
    if owner is not None:
        owner.terminate(); owner.wait(timeout=5)
    subprocess.run(['xfce4-panel', '-q'], timeout=5, check=False)
    try: panel.wait(timeout=5)
    except subprocess.TimeoutExpired:
        panel.terminate(); panel.wait(timeout=5)
    if settings is not None:
        settings.terminate(); settings.wait(timeout=5)
    wm.terminate(); wm.wait(timeout=5)
