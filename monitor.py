import ctypes as c
from ctypes import wintypes as w
from queue import SimpleQueue
from threading import Thread, Event
from time import perf_counter_ns, time

from debounce import Button
from preferences import DOUBLE, HOLD
from math import ceil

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
peek = bind(user.PeekMessageW, w.BOOL, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT)
wait_messages = bind(user.MsgWaitForMultipleObjectsEx, w.DWORD, w.DWORD, c.c_void_p,
                     w.DWORD, w.DWORD, w.DWORD)


# MOUSEINPUT has the same layout as Mouse (two LONGs, three DWORDs, ULONG_PTR).
class Input(c.Structure):
    _fields_ = [('kind', w.DWORD), ('mouse', Mouse)]


send = bind(user.SendInput, w.UINT, w.UINT, c.POINTER(Input), c.c_int)


def send_release(index, follow_down=False):
    flags = (4, 16)[index]
    inputs = (Input * (2 if follow_down else 1))()
    inputs[0].mouse.flags = flags
    if follow_down:
        inputs[1].mouse.flags = flags >> 1
    return send(len(inputs), inputs, c.sizeof(Input))


def milliseconds():
    return perf_counter_ns() / 1_000_000

events = {0x201: (0, True), 0x202: (0, False), 0x204: (1, True), 0x205: (1, False)}


HOTKEYS = {'無効': (0, 0)}
HOTKEYS.update({f'F{i}': (0, 0x6F + i) for i in range(1, 25) if i != 12})
HOTKEYS.update({f'Ctrl+Shift+{chr(k)}': (6, k) for k in range(65, 91)})


class Monitor(Thread):
    def __init__(self, initial_key='F8'):
        super().__init__(daemon=True)
        self.buttons = [Button(), Button()]
        self.holds = (HOLD, HOLD)
        self.releases = [None, None]
        self.hold_started = [False, False]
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

    def finish_release(self, index):
        released, _ = self.releases[index]
        self.releases[index] = None
        self.buttons[index].event(False, released, 0, False)

    def deliver_release(self, index, follow_down=False):
        count = send_release(index, follow_down)
        if not count:
            count = send_release(index, follow_down)
        if count == 0:
            self.watch_errors.put('解除を送信できませんでした。長押し保護を切り、ボタンを再度押して離してください。')
        return count

    def flush_releases(self, now, force=False):
        for index, pending in enumerate(self.releases):
            if pending and (force or now >= pending[1] or self.bypass or not self.holds[index]['enabled']):
                self.finish_release(index)
                self.deliver_release(index)

    def process(self, code, msg, ptr):
        if code == 0 and msg in events and not Mouse.from_address(ptr).flags & 1:
            index, pressed = events[msg]
            settings, bypass, recording = self.settings, self.bypass, self.recording
            limits, auto, interval, use_cycle, rules, confirm, target = settings
            limit = 0 if bypass else limits[index]
            now = milliseconds()
            button = self.buttons[index]
            hold = self.holds[index]
            pending = self.releases[index]
            if pending:
                released, deadline = pending
                if not pressed:
                    return 1
                if now < deadline and hold['enabled'] and not bypass:
                    self.releases[index] = None
                    self.hold_started[index] = True
                    gap, cycle = now - released, now - button.down
                    self.rows.put((index, gap, cycle, '長押し継続'))
                    if recording is not None:
                        prior = button.previous_cycle
                        recording.put((time(), index, None if prior == float('inf') else prior,
                                       cycle, released - button.down, gap, '長押し継続', settings, bypass))
                    return 1
                # A physical press raced the timeout. Queue UP before the new DOWN.
                self.finish_release(index)
            if pressed and button.down is None:
                self.hold_started[index] = False
            if (not pressed and not bypass and hold['enabled'] and not button.blocked
                    and button.down is not None):
                duration = now - button.down
                # Only bridge early contact bounce on the first press of a burst.
                initial = hold.get('initial', HOLD['initial'])
                early = (0 < initial and duration <= initial
                         and button.previous_cycle > max(75, confirm, interval if auto else 0))
                if early or self.hold_started[index] or duration >= hold['minimum']:
                    self.releases[index] = (now, now + hold['delay'])
                    if hasattr(self, 'tid'):
                        user.PostThreadMessageW(self.tid, 0, 0, 0)
                    return 1
            previous = self.buttons[index].previous_cycle
            first = pressed and self.buttons[index].down is None and self.buttons[index].up is None
            block, row = self.buttons[index].event(
                pressed, now, limit, auto, interval, use_cycle,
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
            if pending and self.deliver_release(index, not block) == 2:
                return 1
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
            while True:
                # PeekMessage also dispatches the synchronous mouse hook callbacks.
                if not peek(c.byref(msg), None, 0, 0, 1):
                    self.flush_releases(milliseconds())
                    deadline = min((p[1] for p in self.releases if p), default=None)
                    timeout = 0xffffffff if deadline is None else max(0, ceil(deadline - milliseconds()))
                    if wait_messages(0, None, timeout, 0x04ff, 4) == 0xffffffff:
                        self.watch_errors.put('マウス監視が停止しました。再起動してください。')
                        break
                    continue
                if msg.message == 0x12:
                    break
                if msg.message == 0x8002:
                    replacement = install(14, proc, module(None), 0)
                    if replacement:
                        remove(hook)
                        hook = replacement
                        for index, button in enumerate(self.buttons):
                            if (not self.releases[index] and button.down is not None
                                    and not user.GetAsyncKeyState(index + 1) & 0x8000):
                                self.buttons[index] = Button()
                    else:
                        self.watch_errors.put(f'監視の再登録に失敗しました。\n{c.WinError(c.get_last_error())}')
                elif msg.message == 0x8001:
                    self.change_key(list(HOTKEYS)[msg.wParam])
                    self.key_done.set()
                elif msg.message == 0x312 and msg.wParam == self.key_id and self.hotkey != '無効':
                    self.bypass = not self.bypass
        finally:
            self.flush_releases(milliseconds(), force=True)
            if self.hotkey != '無効':
                user.UnregisterHotKey(None, self.key_id)
            remove(hook)

    def close(self):
        if self.is_alive():
            user.PostThreadMessageW(self.tid, 0x12, 0, 0)
            self.join(1)
