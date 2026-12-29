"""Windows notification icon, serviced by Tk's GUI thread."""
import ctypes as c
from ctypes import wintypes as w
from collections import deque

from monitor import bind, user, kernel

create_event = bind(kernel.CreateEventW, w.HANDLE, c.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR)
signal = bind(kernel.SetEvent, w.BOOL, w.HANDLE)
wait = bind(kernel.WaitForSingleObject, w.DWORD, w.HANDLE, w.DWORD)
close_handle = bind(kernel.CloseHandle, w.BOOL, w.HANDLE)
INSTANCE_NAME = r'Local\ChatteringCanceler.Show.6b5de211'


def acquire_instance(start_hidden):
    # The named event both reserves the session and queues a request to show the UI.
    c.set_last_error(0)
    handle = create_event(None, False, False, INSTANCE_NAME)
    error = c.get_last_error()
    if not handle:
        raise c.WinError(error)
    if error == 183:  # ERROR_ALREADY_EXISTS
        if not start_hidden:
            signal(handle)
        close_handle(handle)
        return None
    return handle

MESSAGE = 0x8010
PROC = c.WINFUNCTYPE(w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class IconData(c.Structure):
    # NOTIFYICONDATAW v1
    _fields_ = [('size', w.DWORD), ('window', w.HWND), ('id', w.UINT),
                ('flags', w.UINT), ('message', w.UINT), ('icon', w.HICON),
                ('tip', w.WCHAR * 64)]


notify = bind(c.windll.shell32.Shell_NotifyIconW, w.BOOL, w.DWORD, c.POINTER(IconData))
create = bind(user.CreateWindowExW, w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR,
              w.DWORD, c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU,
              w.HINSTANCE, c.c_void_p)
set_proc = bind(user.SetWindowLongPtrW if c.sizeof(w.HWND) == 8 else user.SetWindowLongW,
                c.c_void_p, w.HWND, c.c_int, c.c_void_p)
call = bind(user.CallWindowProcW, w.LPARAM, c.c_void_p, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
destroy = bind(user.DestroyWindow, w.BOOL, w.HWND)
foreground = bind(user.SetForegroundWindow, w.BOOL, w.HWND)
new_menu = bind(user.CreatePopupMenu, w.HMENU)
append = bind(user.AppendMenuW, w.BOOL, w.HMENU, w.UINT, w.WPARAM, w.LPCWSTR)
popup = bind(user.TrackPopupMenu, w.UINT, w.HMENU, w.UINT, c.c_int, c.c_int,
             c.c_int, w.HWND, c.c_void_p)
free_menu = bind(user.DestroyMenu, w.BOOL, w.HMENU)
make_icon = bind(user.CreateIcon, w.HICON, w.HINSTANCE, c.c_int, c.c_int,
                 w.BYTE, w.BYTE, c.c_void_p, c.c_void_p)
free_icon = bind(user.DestroyIcon, w.BOOL, w.HICON)


def mouse_icon():
    pixels = (w.DWORD * 256)()
    for y in range(16):
        for x in range(16):
            if (x - 7.5)**2 + (y - 7.5)**2 <= 62:
                color = 0xff145e72
                if 4 <= x <= 11 and 2 <= y <= 13 and (x in (4, 11) or
                        y in (2, 7, 13) or (y > 7 and x in (7, 8))):
                    color = 0xffffffff
                pixels[(15 - y) * 16 + x] = color
    return make_icon(None, 16, 16, 1, 32, (w.BYTE * 32)(), pixels)


class Tray:
    def __init__(self):
        self.actions = deque()
        self.restart = user.RegisterWindowMessageW('TaskbarCreated')
        self.proc = PROC(self.dispatch)
        self.window = create(0, 'STATIC', 'Chattering Canceler Tray', 0x80000000,
                             0, 0, 0, 0, None, None, None, None)
        self.icon = mouse_icon()
        self.data = IconData(c.sizeof(IconData), self.window, 1, 7, MESSAGE,
                             self.icon, 'Chattering Canceler')
        self.old = set_proc(self.window, -4, self.proc) if self.window else None
        self.active = bool(self.old and self.icon and notify(0, c.byref(self.data)))

    def dispatch(self, hwnd, msg, wp, lp):
        if msg == MESSAGE:
            if lp == 0x202:  # WM_LBUTTONUP
                self.actions.append('show')
            elif lp == 0x205:  # WM_RBUTTONUP
                self.menu()
            return 0
        if self.restart and msg == self.restart:
            self.active = bool(notify(0, c.byref(self.data)))
            if not self.active:
                self.actions.append('show')
        return call(self.old, hwnd, msg, wp, lp)

    def menu(self):
        menu = new_menu()
        try:
            append(menu, 0, 1, '設定画面を開く')
            append(menu, 0, 2, '終了')
            point = w.POINT()
            user.GetCursorPos(c.byref(point))
            foreground(self.window)
            choice = popup(menu, 0x102, point.x, point.y, 0, self.window, None)
            user.PostMessageW(w.HWND(self.window), 0, 0, 0)
            if choice:
                self.actions.append('show' if choice == 1 else 'exit')
        finally:
            free_menu(menu)

    def close(self):
        if self.active:
            notify(2, c.byref(self.data))
        if self.window:
            if self.old:
                set_proc(self.window, -4, self.old)
            destroy(self.window)
        if self.icon:
            free_icon(self.icon)
