import json
from pathlib import Path
from tempfile import NamedTemporaryFile

PATH = Path(__file__).with_name('settings.json')
DEFAULTS = dict(enabled=[False, False], limits=[12, 12], auto=True,
                interval=85, hotkey='F8', use_cycle=True)


def load(keys):
    try:
        data = json.loads(PATH.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return DEFAULTS.copy()
    if not (isinstance(data, dict)
            and isinstance(data.get('enabled'), list) and len(data['enabled']) == 2
            and all(type(v) is bool for v in data['enabled'])
            and isinstance(data.get('limits'), list) and len(data['limits']) == 2
            and all(type(v) is int and 1 <= v <= 100 for v in data['limits'])
            and type(data.get('auto')) is bool
            and type(data.get('use_cycle', True)) is bool
            and type(data.get('interval')) is int and 1 <= data['interval'] <= 500
            and isinstance(data.get('hotkey'), str) and data['hotkey'] in keys):
        raise ValueError('設定の形式または値が正しくありません。')
    data.setdefault('use_cycle', True)
    return data


def save(data):
    with NamedTemporaryFile(dir=PATH.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(PATH)
    finally:
        tmp.unlink(missing_ok=True)
