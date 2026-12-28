import tkinter as tk
from tkinter import ttk, messagebox
from time import strftime
from monitor import Monitor, HOTKEYS
import preferences
import sys
import startup
from tray import Tray


def main(smoke=False, start_hidden=False):
    root = tk.Tk()
    if start_hidden:
        root.withdraw()
    root.title('Chattering Canceler')
    root.configure(bg='#eef3f7')
    root.option_add('*Font', ('Yu Gothic UI', 10))
    style = ttk.Style()
    style.theme_use('clam')
    style.configure('Treeview', rowheight=26, font=('Yu Gothic UI', 10))
    panel = tk.Frame(root, bg='white', padx=20, pady=16)
    panel.pack(fill='both', expand=True, padx=14, pady=14)
    try:
        cfg = preferences.load(HOTKEYS)
    except (OSError, ValueError) as exc:
        messagebox.showwarning('設定', f'設定を読み込めないため初期値で起動します。\n{exc}')
        cfg = preferences.DEFAULTS
    monitor = Monitor(cfg['hotkey'])
    enabled = [tk.BooleanVar(value=v) for v in cfg['enabled']]
    limits = [tk.StringVar(value=v) for v in cfg['limits']]
    auto = tk.BooleanVar(value=cfg['auto'])
    monitor.settings = (tuple(v if e else 0 for v, e in zip(cfg['limits'], cfg['enabled'])),
                        cfg['auto'], cfg['interval'], cfg['use_cycle'])
    status = tk.Label(panel, bg='#123354', fg='white', pady=10)
    status.pack(fill='x')
    latest = []
    readings = [None, None]
    counts = [0, 0]
    names = ['左', '右']
    for i in range(2):
        line = tk.Frame(panel, bg='white')
        line.pack(fill='x', pady=6)
        tk.Checkbutton(line, text=names[i]+'クリックを抑制', variable=enabled[i],
                       bg='white').pack(side='left')
        ttk.Spinbox(line, from_=1, to=100, width=5,
                    textvariable=limits[i]).pack(side='left', padx=6)
        tk.Label(line, text='ms 未満', bg='white').pack(side='left')
        latest.append(tk.Label(line, bg='white', fg='#075e63'))
        latest[i].pack(side='right')
    use_cycle = tk.BooleanVar(value=cfg['use_cycle'])
    line = tk.Frame(panel, bg='white')
    line.pack(fill='x', pady=4)
    tk.Label(line, text='抑制の判定基準（左右共通）', bg='white').pack(side='left')
    for value, title in [(True, '押す→押す'), (False, '離す→押す')]:
        tk.Radiobutton(line, text=title, variable=use_cycle, value=value,
                       bg='white').pack(side='left', padx=6)
    interval = tk.StringVar(value=cfg['interval'])
    shortcut = tk.StringVar(value=cfg['hotkey'])
    line = tk.Frame(panel, bg='white')
    line.pack(fill='x', pady=4)
    tk.Checkbutton(line, text='自動連打保護', variable=auto, bg='white').pack(side='left')
    ttk.Spinbox(line, from_=1, to=500, width=5, textvariable=interval).pack(side='left', padx=6)
    tk.Label(line, text='ms 以下の周期（押す→押す）が2回続くと通過', bg='white').pack(side='left')
    line = tk.Frame(panel, bg='white')
    line.pack(fill='x', pady=4)
    tk.Label(line, text='手動保護の切り替えキー', bg='white').pack(side='left')
    ttk.Combobox(line, textvariable=shortcut, values=list(HOTKEYS), state='readonly',
                 width=16).pack(side='left', padx=8)
    try:
        registered = startup.enabled()
    except OSError:
        registered = None
    launch = tk.BooleanVar(value=bool(registered))
    tk.Checkbutton(panel, text='Windowsへのサインイン時に起動してトレイに常駐'
                   if registered is not None else 'スタートアップ設定を読み込めません',
                   variable=launch, bg='white',
                   state='disabled' if registered is None else 'normal').pack(anchor='w')
    bar = tk.Frame(panel, bg='white')
    bar.pack(fill='x', pady=8)

    def apply():
        nonlocal registered
        try:
            values = [int(v.get()) for v in limits]
            if not all(1 <= v <= 100 for v in values):
                raise ValueError
        except ValueError:
            messagebox.showerror('設定', '左右とも 1～100 の整数を入力してください。')
            return
        try:
            period = int(interval.get())
            if not 1 <= period <= 500:
                raise ValueError
        except ValueError:
            messagebox.showerror('設定', '自動連打保護には 1～500 の整数を入力してください。')
            return
        monitor.settings = (tuple(v if e.get() else 0 for v, e in zip(values, enabled)),
                            auto.get(), period, use_cycle.get())
        if monitor.request_key(shortcut.get()):
            try:
                preferences.save(dict(enabled=[e.get() for e in enabled], limits=values,
                                      auto=auto.get(), interval=period, hotkey=monitor.hotkey,
                                      use_cycle=use_cycle.get()))
            except OSError as exc:
                messagebox.showerror('設定', f'設定を適用しましたが保存できませんでした。\n{exc}')

        if registered is not None and launch.get() != registered:
            try:
                startup.configure(launch.get())
                registered = launch.get()
            except OSError as exc:
                launch.set(registered)
                messagebox.showerror('スタートアップ', f'自動起動の設定を変更できませんでした。\n{exc}')

    def toggle():
        monitor.bypass = not monitor.bypass

    ttk.Button(bar, text='設定を適用・保存', command=apply).pack(side='left')
    protect = ttk.Button(bar, command=toggle)
    protect.pack(side='left', padx=8)
    table = ttk.Treeview(panel, columns=list('abcde'), show='headings', height=10)
    for key, name, width in zip('abcde', ['時刻', 'ボタン', '離す→押す (ms)', '押す→押す (ms)', '処理'],
                                [84, 64, 135, 135, 130]):
        table.heading(key, text=name)
        table.column(key, width=width, anchor='center')
    table.tag_configure('抑制', foreground='#b32e20', background='#fff0ec')
    table.tag_configure('連打保護', foreground='#007260')
    table.pack(fill='both', expand=True)

    def clear():
        table.delete(*table.get_children())
        counts[:] = [0, 0]
        readings[:] = [None, None]
        for label in latest:
            label.config(text='間隔待ち')
    clear()
    ttk.Button(bar, text='履歴をクリア', command=clear).pack(side='right')
    tk.Label(panel, text='各ボタンの2打目から表示。「周期超過」が連打中に続く場合は、\n'
             '「押す→押す」を目安に自動連打保護の設定値を上げてください。\n'
             '高速連打の前に手動保護をオンにすると、左右とも全打通過します。',
             bg='white', justify='left', fg='#475569').pack(anchor='w', pady=(10, 0))

    tray = Tray()
    if start_hidden and not tray.active:
        root.deiconify()
    footer = tk.Frame(panel, bg='white')
    footer.pack(fill='x', pady=(10, 0))
    hint = tk.Label(footer, bg='white', fg='#475569')
    hint.pack(side='left')
    ttk.Button(footer, text='終了', command=root.destroy).pack(side='right')

    def hide():
        if tray.active:
            root.withdraw()
        else:
            root.destroy()

    def minimize(event):
        if event.widget is root and tray.active and root.state() == 'iconic':
            root.withdraw()

    root.protocol('WM_DELETE_WINDOW', hide)
    root.bind('<Unmap>', minimize)

    def refresh():
        while tray.actions:
            if tray.actions.popleft() == 'exit':
                root.destroy()
                return
            root.deiconify()
            root.lift()
            root.focus_force()
        hint.config(text='最小化・× でトレイに常駐します。' if tray.active else
                    'トレイを利用できません。× で終了します。')
        if not monitor.errors.empty():
            shortcut.set(monitor.hotkey)
            messagebox.showwarning('手動保護キー', monitor.errors.get())
        limits_now, active, period, by_cycle = monitor.settings
        info = '   '.join(n + (f' {v} ms' if v else ' 測定のみ') for n, v in zip(names, limits_now))
        status.config(text='手動保護中   左右とも全打通過' if monitor.bypass else
                      ('押す→押す   ' if by_cycle else '離す→押す   ') +
                      info + (f'   自動保護 {period} ms' if active else '   自動保護 OFF'))
        protect.config(text=('手動保護を解除' if monitor.bypass else '手動保護を開始') +
                       f'  [{monitor.hotkey if monitor.hotkey != "無効" else "キー無効"}]')
        while not monitor.rows.empty():
            i, gap, cycle, action = monitor.rows.get()
            suppressed = action.startswith('抑制')
            counts[i] += suppressed
            readings[i] = (gap, cycle)
            table.insert('', 0, values=(strftime('%H:%M:%S'), names[i], f'{gap:.1f}',
                                         f'{cycle:.1f}', action), tags=('抑制' if suppressed else action,))
            if len(table.get_children()) > 100:
                table.delete(table.get_children()[-1])
        for i, reading in enumerate(readings):
            if reading is not None:
                elapsed = reading[1] if by_cycle else reading[0]
                latest[i].config(text=f'直近 {elapsed:.1f} ms   抑制 {counts[i]} 回')
        root.after(60, refresh)

    monitor.start()
    try:
        if not monitor.ready.wait(3) or monitor.error:
            messagebox.showerror('マウス監視エラー', monitor.error or '起動タイムアウト')
            return
        refresh()
        if smoke:
            root.after(200, root.destroy)
        root.mainloop()
    finally:
        monitor.close()
        tray.close()


if __name__ == '__main__':
    main(start_hidden='--startup' in sys.argv)
