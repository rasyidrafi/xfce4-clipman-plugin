#!/usr/bin/python3
"""Run under an isolated Xvfb/D-Bus session; see README.md."""
import ctypes
import os
import re
from pathlib import Path
import subprocess
import time
import gi

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf

x = ctypes.CDLL('libX11.so.6')
t = ctypes.CDLL('libXtst.so.6')
x.XOpenDisplay.restype = ctypes.c_void_p
display = x.XOpenDisplay(None)
x.XStringToKeysym.restype = ctypes.c_ulong
x.XStringToKeysym.argtypes = [ctypes.c_char_p]
x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
t.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
t.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
t.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
x.XFlush.argtypes = [ctypes.c_void_p]
x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
x.XInternAtom.restype = ctypes.c_ulong
x.XGetInputFocus.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int)]
x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]

class ClientMessage(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong),
                ('send_event', ctypes.c_int), ('display', ctypes.c_void_p),
                ('window', ctypes.c_ulong), ('message_type', ctypes.c_ulong),
                ('format', ctypes.c_int), ('data', ctypes.c_long * 5)]

class XEvent(ctypes.Union):
    _fields_ = [('client', ClientMessage), ('pad', ctypes.c_long * 24)]

def close_window():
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

def key(name):
    code = x.XKeysymToKeycode(display, x.XStringToKeysym(name.encode()))
    t.XTestFakeKeyEvent(display, code, 1, 0)
    t.XTestFakeKeyEvent(display, code, 0, 0)
    x.XFlush(display)

def wait(seconds=.7):
    end = time.time() + seconds
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(.01)

def open_picker():
    subprocess.run(['panel-plugin/xfce4-popup-clipman'], check=True, timeout=5)
    wait()

def query(text):
    for char in text:
        key(char)
    wait()

def pixel():
    image = clipboard.wait_for_image()
    assert image is not None, 'no image on clipboard'
    return tuple(image.get_pixels()[:3])

def image(color):
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 20, 20)
    pixbuf.fill(color)
    clipboard.set_image(pixbuf)
    wait()

wm = subprocess.Popen(['xfwm4', '--compositor=off'])
app = None
try:
    subprocess.run(['xfconf-query', '-c', 'xfce4-panel', '-p',
                    '/plugins/clipman/settings/max-images-in-history', '-n',
                    '-t', 'uint', '-s', '2'], check=True)
    app = subprocess.Popen(['panel-plugin/xfce4-clipman'])
    wait(2)
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text('first_unique', -1)
    wait()
    clipboard.set_text('second_unique', -1)
    wait()
    open_picker(); query('first'); key('Return'); wait()
    assert clipboard.wait_for_text() == 'first_unique'
    print('PASS text search and Enter')
    open_picker(); key('Down'); key('Down'); key('Return'); wait()
    assert clipboard.wait_for_text() == 'second_unique'
    print('PASS keyboard navigation')
    image(0xff0000ff); image(0x00ff00ff); image(0x0000ffff)
    open_picker(); query('image'); key('Return'); wait()
    assert pixel() == (0, 0, 255), pixel()
    print('PASS newest image')
    open_picker(); query('image'); key('Down'); key('Down'); key('Return'); wait()
    assert pixel() == (0, 255, 0), pixel()
    print('PASS second image and oldest eviction')
    open_picker(); key('Escape'); wait()
    assert pixel() == (0, 255, 0)
    print('PASS Escape')
    open_picker(); close_window(); wait(); open_picker(); query('first'); key('Return'); wait()
    assert clipboard.wait_for_text() == 'first_unique'
    print('PASS WM close and reopen')
    app.terminate(); app.wait(timeout=5)
    app = subprocess.Popen(['panel-plugin/xfce4-clipman'])
    wait(2)
    app.terminate(); app.wait(timeout=5)
    app = subprocess.Popen(['panel-plugin/xfce4-clipman'])
    wait(2)
    open_picker(); query('image'); key('Return'); wait()
    first_image = pixel()
    open_picker(); query('image'); key('Down'); key('Down'); key('Return'); wait()
    assert {first_image, pixel()} == {(0, 0, 255), (0, 255, 0)}, (first_image, pixel())
    print('PASS retained images after two restarts without intervening mutation')
    subprocess.run(['xfconf-query', '-c', 'xfce4-panel', '-p',
                    '/plugins/clipman/settings/max-images-in-history', '-s', '1'], check=True)
    wait()
    assert len(list((Path(os.environ['XDG_CACHE_HOME']) / 'xfce4/clipman').glob('image*.png'))) == 1
    open_picker(); query('image'); key('Down'); key('Down'); key('Return'); wait()
    assert pixel() in ((0, 0, 255), (0, 255, 0)), pixel()
    print('PASS lowering image limit')
    open_picker()
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+\d+\+\d+\s+\+(\d+)\+(\d+)', tree)
    if match is None:
        match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+(\d+)\+(\d+)', tree)
    assert match, tree
    width, height, left, top = map(int, match.groups())
    t.XTestFakeMotionEvent(display, -1, left + width // 2, top + height - 20, 0)
    t.XTestFakeButtonEvent(display, 1, 1, 0); t.XTestFakeButtonEvent(display, 1, 0, 0); x.XFlush(display)
    wait()
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    assert re.search(r'\(has no name\): \("xfce4-clipman" "Xfce4-clipman"\)\s+[2-9]\d\dx[5-9]\d\+', tree), tree
    clipboard.set_text('mutation_during_confirmation', -1); wait(2)
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    assert not re.search(r'\(has no name\): \("xfce4-clipman" "Xfce4-clipman"\)\s+[2-9]\d\dx[5-9]\d\+', tree), tree
    print('PASS confirmation closes on history mutation')
    open_picker()
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+\d+\+\d+\s+\+(\d+)\+(\d+)', tree)
    if match is None: match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+(\d+)\+(\d+)', tree)
    assert match, tree
    width, height, left, top = map(int, match.groups())
    t.XTestFakeMotionEvent(display, -1, left + width // 2, top + height - 20, 0)
    t.XTestFakeButtonEvent(display, 1, 1, 0); t.XTestFakeButtonEvent(display, 1, 0, 0); x.XFlush(display)
    wait()
    app.terminate(); app.wait(timeout=5)
    app = subprocess.Popen(['panel-plugin/xfce4-clipman']); wait(2)
    open_picker(); query('first'); key('Return'); wait()
    assert clipboard.wait_for_text() == 'first_unique'
    print('PASS destroy while clear confirmation is open')
    open_picker(); query('second'); clipboard.set_text('new_live_value', -1); wait()
    key('Return'); wait()
    assert clipboard.wait_for_text() == 'new_live_value'
    print('PASS history mutation dismisses stale picker')
    primary = Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY)
    clipboard.set_text('private_clipboard', -1)
    primary.set_text('private_primary', -1)
    wait(2)
    assert clipboard.wait_for_text() == 'private_clipboard'
    assert primary.wait_for_text() == 'private_primary'
    open_picker()
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+\d+\+\d+\s+\+(\d+)\+(\d+)', tree)
    if match is None: match = re.search(r'"Clipboard history".*?\s(\d+)x(\d+)\+(\d+)\+(\d+)', tree)
    assert match, tree
    width, height, left, top = map(int, match.groups())
    t.XTestFakeMotionEvent(display, -1, left + width // 2, top + height - 20, 0)
    t.XTestFakeButtonEvent(display, 1, 1, 0); t.XTestFakeButtonEvent(display, 1, 0, 0); x.XFlush(display)
    wait()
    tree = subprocess.check_output(['xwininfo', '-root', '-tree'], text=True)
    assert re.search(r'\(has no name\): \("xfce4-clipman" "Xfce4-clipman"\)\s+[2-9]\d\dx[5-9]\d\+', tree), tree
    key('Tab'); key('Return'); wait(2)
    assert not clipboard.wait_for_text(), repr(clipboard.wait_for_text())
    assert not primary.wait_for_text(), repr(primary.wait_for_text())
    cache = Path(os.environ['XDG_CACHE_HOME']) / 'xfce4/clipman'
    assert not list(cache.glob('image*.png'))
    assert not (cache / 'textsrc').exists()
    app.terminate(); app.wait(timeout=5)
    app = subprocess.Popen(['panel-plugin/xfce4-clipman']); wait(2)
    open_picker(); query('private'); key('Return'); wait()
    assert not clipboard.wait_for_text()
    print('PASS clear external owners, both selections and persisted history')
finally:
    if app is not None:
        app.terminate()
        app.wait(timeout=5)
    wm.terminate()
    wm.wait(timeout=5)
