import ctypes as c
from ctypes import wintypes as w
from queue import SimpleQueue
from threading import Thread, Event
from time import perf_counter_ns, time

from debounce import Button
from preferences import DOUBLE

user = c.WinDLL('user32', use_last_error=True)
kernel = c.WinDLL('kernel32', use_last_error=True)
callback = c.WINFUNCTYPE(w.LPARAM, c.c_int, w.WPARAM, w.LPARAM)


class Mouse(c.Structure):
    _fields_ = [('pt', w.POINT), ('data', w.DWORD), ('flags', w.DWORD),
                ('time', w.DWORD), ('extra', w.WPARAM)]


def bind(fn, result, *args):
    fn.restype, fn.argtypes = result, args
    return fn


install = bind(user.SetWindowsHookExW, w.HHOOK, c.c_int, callback, w.HINSTANCE, w.DWORD)
forward = bind(user.CallNextHookEx, w.LPARAM, w.HHOOK, c.c_int, w.WPARAM, w.LPARAM)
remove = bind(user.UnhookWindowsHookEx, w.BOOL, w.HHOOK)
module = bind(kernel.GetModuleHandleW, w.HINSTANCE, w.LPCWSTR)
get_message = bind(user.GetMessageW, c.c_int, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
events = {0x201: (0, True), 0x202: (0, False), 0x204: (1, True), 0x205: (1, False)}


HOTKEYS = {'無効': (0, 0)}
HOTKEYS.update({f'F{i}': (0, 0x6F + i) for i in range(1, 25) if i != 12})
HOTKEYS.update({f'Ctrl+Shift+{chr(k)}': (6, k) for k in range(65, 91)})


class Monitor(Thread):
    def __init__(self, initial_key='F8'):
        super().__init__(daemon=True)
        self.buttons = [Button(), Button()]
        self.rows = SimpleQueue()
        self.recording = None
        self.settings = ((0, 0), True, 85, True, (DOUBLE, DOUBLE), 50, 35)
        self.bypass = False
        self.ready = Event()
        self.initial_key = initial_key
        self.key_done = Event()
        self.error = None
        self.hotkey = '無効'
        self.key_id = 1
        self.errors = SimpleQueue()
        self.watch_errors = SimpleQueue()

    def refresh_hook(self):
        if not self.is_alive() or not user.PostThreadMessageW(self.tid, 0x8002, 0, 0):
            self.watch_errors.put('監視スレッドに接続できません。アプリを再起動してください。')

    def request_key(self, name):
        self.key_done.clear()
        if not user.PostThreadMessageW(self.tid, 0x8001, list(HOTKEYS).index(name), 0):
            self.errors.put('キー変更を送信できませんでした。')
        elif not self.key_done.wait(1):
            self.errors.put('キー変更を確認できませんでした。')
            return False
        return True

    def change_key(self, name):
        if name == self.hotkey:
            return
        mods, vk = HOTKEYS[name]
        new_id = 3 - self.key_id
        if vk and not user.RegisterHotKey(None, new_id, 0x4000 | mods, vk):
            self.errors.put(f'{name} を登録できません。現在の設定は {self.hotkey} です。')
            return
        if self.hotkey != '無効':
            user.UnregisterHotKey(None, self.key_id)
        self.key_id = new_id
        self.hotkey = name

    def process(self, code, msg, ptr):
        if code == 0 and msg in events and not Mouse.from_address(ptr).flags & 1:
            index, pressed = events[msg]
            settings, bypass, recording = self.settings, self.bypass, self.recording
            limits, auto, interval, use_cycle, rules, confirm, target = settings
            limit = 0 if bypass else limits[index]
            previous = self.buttons[index].previous_cycle
            first = pressed and self.buttons[index].down is None and self.buttons[index].up is None
            block, row = self.buttons[index].event(
                pressed, perf_counter_ns() / 1_000_000, limit, auto, interval, use_cycle,
                rules[index], confirm, target)
            if row:
                gap, cycle, rapid = row
                result = ('保護中' if bypass else '測定' if not limit else
                          '抑制（次打判定）' if self.buttons[index].confirm_blocked else
                          '抑制（前回周期）' if self.buttons[index].double_blocked else
                          '抑制（周期超過）' if block and auto and cycle > interval else
                          '抑制' if block else '連打保護' if rapid else '通過')
            elif first:
                gap, cycle, result = None, None, '初回'
            if row or first:
                self.rows.put((index, gap, cycle, result))
                if recording is not None:
                    recording.put((time(), index, None if previous == float('inf') else previous,
                                   cycle, None if first else self.buttons[index].duration,
                                   gap, result, settings, bypass))
            if block:
                return 1
        return forward(None, code, msg, ptr)

    def run(self):
        self.tid = kernel.GetCurrentThreadId()
        proc = callback(self.process)
        hook = install(14, proc, module(None), 0)
        if not hook:
            self.error = str(c.WinError(c.get_last_error()))
            self.ready.set()
            return
        self.change_key(self.initial_key)
        msg = w.MSG()
        self.ready.set()
        try:
            while get_message(c.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x8002:
                    replacement = install(14, proc, module(None), 0)
                    if replacement:
                        remove(hook)
                        hook = replacement
                        for index, button in enumerate(self.buttons):
                            if button.down is not None and not user.GetAsyncKeyState(index + 1) & 0x8000:
                                self.buttons[index] = Button()
                    else:
                        self.watch_errors.put(f'監視の再登録に失敗しました。\n{c.WinError(c.get_last_error())}')
                elif msg.message == 0x8001:
                    self.change_key(list(HOTKEYS)[msg.wParam])
                    self.key_done.set()
                elif msg.message == 0x312 and msg.wParam == self.key_id and self.hotkey != '無効':
                    self.bypass = not self.bypass
        finally:
            if self.hotkey != '無効':
                user.UnregisterHotKey(None, self.key_id)
            remove(hook)

    def close(self):
        if self.is_alive():
            user.PostThreadMessageW(self.tid, 0x12, 0, 0)
            self.join(1)
