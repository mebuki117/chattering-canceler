import csv
from datetime import datetime
from pathlib import Path
from queue import SimpleQueue, Empty


FOLDER = Path(__file__).resolve().parent / 'logs'
MODES = ('通常クリック', 'ドラッグクリック', '自由測定')


class ClickLog:
    def __init__(self, mode, folder=FOLDER):
        folder.mkdir(exist_ok=True)
        self.path = folder / f'{datetime.now():%Y%m%d_%H%M%S_%f}_{mode}.csv'
        self.pending = SimpleQueue()
        self.file = self.path.open('x', encoding='utf-8-sig', newline='')
        self.writer = csv.writer(self.file)
        try:
            self.writer.writerow(['押下日時', 'ボタン', '前回周期_ms', '今回周期_ms',
                                  '前回押下時間_ms', '離す→押す_ms', '判定', '抑制基準',
                                  '抑制閾値_ms', '自動保護', '自動保護閾値_ms', '手動保護',
                                  'クリック周期に応じた追加抑制', '前回下限_ms', '前回上限_ms', '今回閾値_ms',
                                  '次打確認_ms', '次打判定対象_ms'])
            self.file.flush()
        except OSError:
            self.file.close()
            raise

    def flush(self):
        while True:
            try:
                stamp, index, previous, cycle, duration, gap, action, settings, bypass = self.pending.get_nowait()
            except Empty:
                break
            limits, auto, interval, use_cycle, rules, confirm, target = settings
            rule = rules[index]
            times = ['' if v is None else f'{v:.3f}' for v in (previous, cycle, duration, gap)]
            self.writer.writerow([datetime.fromtimestamp(stamp).isoformat(' ', 'milliseconds'),
                                  ('左', '右')[index], *times, action,
                                  '押す→押す' if use_cycle else '離す→押す',
                                  limits[index], int(auto), interval, int(bypass),
                                  int(rule['enabled']), rule['lower'], rule['upper'], rule['threshold'],
                                  confirm, target])
        self.file.flush()

    def close(self):
        try:
            self.flush()
        finally:
            self.file.close()
