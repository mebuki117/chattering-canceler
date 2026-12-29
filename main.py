import tkinter as tk
from tkinter import ttk, messagebox
from time import strftime
from monitor import Monitor, HOTKEYS
import preferences
import sys
import startup
from click_log import ClickLog, MODES
from tray import Tray, acquire_instance, wait, close_handle


def main(smoke=False, start_hidden=False):
    instance = acquire_instance(start_hidden)
    if instance is None:
        return
    try:
        run_app(smoke, start_hidden, instance)
    finally:
        close_handle(instance)


def run_app(smoke, start_hidden, instance):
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
    monitor.holds = cfg['hold']
    enabled = [tk.BooleanVar(value=v) for v in cfg['enabled']]
    limits = [tk.StringVar(value=v) for v in cfg['limits']]
    auto = tk.BooleanVar(value=cfg['auto'])
    monitor.settings = (tuple(v if e else 0 for v, e in zip(cfg['limits'], cfg['enabled'])),
                        cfg['auto'], cfg['interval'], cfg['use_cycle'], cfg['double'], cfg['confirm'], cfg['target'])
    status = tk.Label(panel, bg='#123354', fg='white', pady=10)
    status.pack(fill='x')
    latest = []
    readings = [None, None]
    counts = [0, 0]
    names = ['左', '右']
    tabs = ttk.Notebook(panel)
    tabs.pack(fill='x', pady=(8, 4))
    normal = tk.Frame(tabs, bg='white', padx=6, pady=4)
    group = tk.Frame(tabs, bg='white', padx=6, pady=4)
    tabs.add(normal, text='チャタリング制御')
    tabs.add(group, text='高度な設定')
    for i in range(2):
        line = tk.Frame(normal, bg='white')
        line.pack(fill='x', pady=6)
        tk.Checkbutton(line, text=names[i]+'クリックを抑制', variable=enabled[i],
                       bg='white').pack(side='left')
        ttk.Spinbox(line, from_=1, to=100, width=5,
                    textvariable=limits[i]).pack(side='left', padx=6)
        tk.Label(line, text='ms 未満', bg='white').pack(side='left')
        latest.append(tk.Label(line, bg='white', fg='#075e63'))
        latest[i].pack(side='right')
    use_cycle = tk.BooleanVar(value=cfg['use_cycle'])
    line = tk.Frame(normal, bg='white')
    line.pack(fill='x', pady=4)
    tk.Label(line, text='抑制の判定基準（左右共通）', bg='white').pack(side='left')
    for value, title in [(False, '離す→押す'), (True, '押す→押す')]:
        tk.Radiobutton(line, text=title, variable=use_cycle, value=value,
                       bg='white').pack(side='left', padx=6)
    tk.Label(group, text='クリック周期に応じた追加抑制', bg='white', fg='#123354',
             font=('Yu Gothic UI', 11, 'bold')).pack(anchor='w')
    tk.Label(group, text='チャタリング制御を有効にしたボタンで、直前と今回の「押す→押す」の周期を調べます。',
             bg='white', fg='#475569').pack(anchor='w', pady=(0, 6))
    fields = []
    for i, rule in enumerate(cfg['double']):
        line = tk.Frame(group, bg='white')
        line.pack(fill='x')
        row = {'enabled': tk.BooleanVar(value=rule['enabled'])}
        fields.append(row)
        tk.Checkbutton(line, text=names[i], variable=row['enabled'], bg='white').pack(side='left')
        for k, label, minimum, maximum in [('lower', '前回', 0, 9999),
                                           ('upper', 'ms 以上', 0, 10000),
                                           ('threshold', 'ms 未満で、今回', 0, 100)]:
            tk.Label(line, text=label, bg='white').pack(side='left', padx=3)
            row[k] = tk.StringVar(value=rule[k])
            ttk.Spinbox(line, from_=minimum, to=maximum, width=5,
                        textvariable=row[k]).pack(side='left')
        tk.Label(line, text='ms 未満', bg='white').pack(side='left')
    tk.Label(group, text='「ms 未満」は 0 で上限なし。今回を 0 にすると通常のクリックも抑制されます。',
             bg='white', fg='#994215').pack(anchor='w')
    tk.Label(group, text='長押し保護（通常の抑制とは独立）', bg='white', fg='#123354',
             font=('Yu Gothic UI', 11, 'bold')).pack(anchor='w', pady=(6, 0))
    hold_fields = []
    for i, hold in enumerate(cfg['hold']):
        line = tk.Frame(group, bg='white')
        line.pack(fill='x')
        row = {'enabled': tk.BooleanVar(value=hold['enabled'])}
        hold_fields.append(row)
        tk.Checkbutton(line, text=names[i], variable=row['enabled'], bg='white').pack(side='left')
        for key, label, maximum in [('initial', '押下', 50), ('minimum', 'ms 以内 または', 10000), ('delay', 'ms 以上で解除を', 200)]:
            tk.Label(line, text=label, bg='white').pack(side='left', padx=4)
            row[key] = tk.StringVar(value=hold[key])
            ttk.Spinbox(line, from_=0 if key == 'initial' else 1, to=maximum, width=5,
                        textvariable=row[key]).pack(side='left')
        tk.Label(line, text='ms 保留', bg='white').pack(side='left')
    tk.Label(group, text='開始直後の保護は連打中を除きます（0で無効）。保留中に押し直すと長押しを継続します。',
             bg='white', fg='#475569').pack(anchor='w')
    interval = tk.StringVar(value=cfg['interval'])
    shortcut = tk.StringVar(value=cfg['hotkey'])
    line = tk.Frame(normal, bg='white')
    line.pack(fill='x', pady=4)
    tk.Checkbutton(line, text='自動連打保護', variable=auto, bg='white').pack(side='left')
    ttk.Spinbox(line, from_=1, to=500, width=5, textvariable=interval).pack(side='left', padx=6)
    tk.Label(line, text='ms 以内の連打で保護を継続（押す→押す）', bg='white').pack(side='left')
    confirm = tk.StringVar(value=cfg['confirm'])
    target = tk.StringVar(value=cfg['target'])
    line = tk.Frame(normal, bg='white')
    line.pack(fill='x')
    tk.Label(line, text='次打判定（押す→押す）', bg='white').pack(side='left')
    ttk.Spinbox(line, from_=1, to=100, width=5, textvariable=target).pack(side='left', padx=6)
    tk.Label(line, text='ms 未満を抑制し、確認時間', bg='white').pack(side='left')
    ttk.Spinbox(line, from_=0, to=500, width=5, textvariable=confirm).pack(side='left', padx=6)
    tk.Label(line, text='ms', bg='white').pack(side='left')
    tk.Label(normal, text='自動連打保護がOFFでも確認時間内の次打から通過。確認時間 0 で次打判定OFF。',
             bg='white', fg='#475569').pack(anchor='w')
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
            tabs.select(normal)
            messagebox.showerror('設定', '左右とも 1～100 の整数を入力してください。')
            return
        try:
            period = int(interval.get())
            if not 1 <= period <= 500:
                raise ValueError
        except ValueError:
            tabs.select(normal)
            messagebox.showerror('設定', '自動連打保護には 1～500 の整数を入力してください。')
            return
        try:
            window = int(confirm.get())
            threshold = int(target.get())
            if not (0 <= window <= 500 and 1 <= threshold <= 100):
                raise ValueError
        except ValueError:
            tabs.select(normal)
            messagebox.showerror('設定', '次打判定の対象は 1～100、確認時間は 0～500 の整数です。')
            return
        rules = []
        for name, row in zip(names, fields):
            try:
                rule = {k: v.get() if k == 'enabled' else int(v.get()) for k, v in row.items()}
                if not preferences.valid_double(rule):
                    raise ValueError
            except ValueError:
                tabs.select(group)
                messagebox.showerror('クリック周期に応じた追加抑制', f'{name}の設定を確認してください。\n'
                                     '前回は下限 0～9999、上限は下限より大きい整数（最大10000）。\n'
                                     '今回は 0～100 の整数です。上限は 0 で無制限です。')
                return
            rules.append(rule)
        holds = []
        for name, row in zip(names, hold_fields):
            try:
                hold = {k: v.get() if k == 'enabled' else int(v.get()) for k, v in row.items()}
                if not preferences.valid_hold(hold):
                    raise ValueError
            except ValueError:
                tabs.select(group)
                messagebox.showerror('長押し保護', f'{name}の開始直後は0～50、長押しは1～10000、保留は1～200の整数です。')
                return
            holds.append(hold)
        monitor.holds = holds
        monitor.settings = (tuple(v if e.get() else 0 for v, e in zip(values, enabled)),
                            auto.get(), period, use_cycle.get(), rules, window, threshold)
        if monitor.request_key(shortcut.get()):
            try:
                preferences.save(dict(enabled=[e.get() for e in enabled], limits=values,
                                      auto=auto.get(), interval=period, hotkey=monitor.hotkey,
                                      use_cycle=use_cycle.get(), double=rules, confirm=window, target=threshold,
                                      hold=holds))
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
    history_height = max(1, min(5, 5 + (root.winfo_screenheight() - 900) // 26))
    table = ttk.Treeview(panel, columns=list('abcde'), show='headings', height=history_height)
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
    tk.Label(panel, text='間隔は各ボタンの2打目から表示。「周期超過」が連打中に続く場合は、\n'
             '「押す→押す」を目安に自動連打保護の設定値を上げてください。\n'
             '高速連打の前に手動保護をオンにすると、左右とも全打通過します。',
             bg='white', justify='left', fg='#475569').pack(anchor='w', pady=(10, 0))

    log = None
    logbar = tk.Frame(panel, bg='white')
    logbar.pack(fill='x', pady=5)
    mode = ttk.Combobox(logbar, values=MODES, state='readonly', width=17)
    mode.current(0)
    mode.pack(side='left')
    log_status = tk.Label(logbar, text='保存先  logs フォルダ', bg='white')

    def stop_log():
        nonlocal log
        monitor.recording = None
        current, log = log, None
        mode.config(state='readonly')
        record.config(text='CSV記録開始')
        log_status.config(text='logs に保存しました', fg='#075e63')
        try:
            current.close()
        except OSError as exc:
            log_status.config(text='保存エラー', fg='#b32e20')
            messagebox.showerror('CSV記録', str(exc))

    def toggle_log():
        nonlocal log
        if log is not None:
            stop_log()
            return
        try:
            log = ClickLog(mode.get())
        except OSError as exc:
            messagebox.showerror('CSV記録', str(exc))
            return
        mode.config(state='disabled')
        record.config(text='記録停止')
        record.focus_set()
        log_status.config(text='記録中（トレイでも継続）', fg='#b32e20')
        monitor.recording = log.pending

    record = ttk.Button(logbar, text='CSV記録開始', command=toggle_log)
    record.pack(side='left', padx=8)
    log_status.pack(side='left')
    tray = Tray()
    if start_hidden and not tray.active:
        root.deiconify()
    footer = tk.Frame(panel, bg='white')
    footer.pack(fill='x', pady=(10, 0))
    hint = tk.Label(footer, bg='white', fg='#475569')
    hint.pack(side='left')
    ttk.Button(footer, text='終了', command=root.destroy).pack(side='right')
    ttk.Button(footer, text='監視を再登録', command=monitor.refresh_hook).pack(side='right', padx=5)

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
        if log is not None and not log.pending.empty():
            try:
                log.flush()
            except OSError as exc:
                stop_log()
                log_status.config(text='記録エラー', fg='#b32e20')
                messagebox.showerror('CSV記録を中断しました', str(exc))
        if wait(instance, 0) == 0:
            tray.actions.append('show')
        while tray.actions:
            if tray.actions.popleft() == 'exit':
                root.destroy()
                return
            root.deiconify()
            root.lift()
            root.focus_force()
        hint.config(text='最小化・× でトレイに常駐します。' if tray.active else
                    'トレイを利用できません。× で終了します。')
        if not monitor.watch_errors.empty():
            messagebox.showwarning('マウス監視', monitor.watch_errors.get())
        if not monitor.errors.empty():
            shortcut.set(monitor.hotkey)
            messagebox.showwarning('手動保護キー', monitor.errors.get())
        limits_now, active, period, by_cycle, _, window, threshold = monitor.settings
        info = '   '.join(n + (f' {v} ms' if v else '' if h['enabled'] else ' 測定のみ') + ('＋長押し' if h['enabled'] else '')
                          for n, v, h in zip(names, limits_now, monitor.holds))
        status.config(text='手動保護中   左右とも全打通過' if monitor.bypass else
                      ('押す→押す   ' if by_cycle else '離す→押す   ') +
                      info + (f'   自動保護 {period} ms' if active else '   自動保護 OFF') +
                      (f'   次打 {threshold} ms / 確認 {window} ms' if window else '   次打 OFF'))
        protect.config(text=('手動保護を解除' if monitor.bypass else '手動保護を開始') +
                       f'  [{monitor.hotkey if monitor.hotkey != "無効" else "キー無効"}]')
        while not monitor.rows.empty():
            i, gap, cycle, action = monitor.rows.get()
            suppressed = action.startswith('抑制')
            counts[i] += suppressed
            if gap is not None:
                readings[i] = (gap, cycle)
            times = ('—', '—') if gap is None else (f'{gap:.1f}', f'{cycle:.1f}')
            table.insert('', 0, values=(strftime('%H:%M:%S'), names[i], *times, action),
                         tags=('抑制' if suppressed else action,))
            if len(table.get_children()) > 100:
                table.delete(table.get_children()[-1])
        for i, reading in enumerate(readings):
            if reading is not None:
                elapsed = reading[1] if by_cycle else reading[0]
                latest[i].config(text=f'直近 {elapsed:.1f} ms   抑制 {counts[i]} 回')
        root.after(60, refresh)

    monitor.start()
    try:
        if not monitor.ready.wait(15 if start_hidden else 3) or monitor.error:
            messagebox.showerror('マウス監視エラー', monitor.error or '起動タイムアウト')
            return
        if start_hidden:
            root.after(15000, monitor.refresh_hook)
        refresh()
        if smoke:
            root.after(200, root.destroy)
        root.mainloop()
    finally:
        monitor.close()
        tray.close()
        if log is not None:
            try:
                log.close()
            except OSError as exc:
                messagebox.showerror('CSV保存エラー', str(exc))


if __name__ == '__main__':
    main(start_hidden='--startup' in sys.argv)
