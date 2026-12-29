import json
from pathlib import Path
from tempfile import NamedTemporaryFile

PATH = Path(__file__).with_name('settings.json')
DOUBLE = dict(enabled=True, lower=100, upper=280, threshold=32)
HOLD = dict(enabled=False, minimum=150, delay=20, initial=8)
DEFAULTS = dict(enabled=[False, False], limits=[12, 12], auto=True,
                interval=85, hotkey='F8', use_cycle=True, confirm=50, target=35,
                double=[DOUBLE.copy(), DOUBLE.copy()], hold=[HOLD.copy(), HOLD.copy()])


def valid_hold(rule):
    return (isinstance(rule, dict) and type(rule.get('enabled')) is bool
            and type(rule.get('initial', 8)) is int and 0 <= rule.get('initial', 8) <= 50
            and type(rule.get('minimum')) is int and 1 <= rule['minimum'] <= 10000
            and type(rule.get('delay')) is int and 1 <= rule['delay'] <= 200)


def valid_double(rule):
    return (isinstance(rule, dict) and type(rule.get('enabled')) is bool
            and all(type(rule.get(k)) is int for k in ('lower', 'upper', 'threshold'))
            and 0 <= rule['lower'] <= 9999
            and (rule['upper'] == 0 or rule['lower'] < rule['upper'] <= 10000)
            and 0 <= rule['threshold'] <= 100)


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
            and type(data.get('confirm', 50)) is int and 0 <= data.get('confirm', 50) <= 500
            and type(data.get('target', 35)) is int and 1 <= data.get('target', 35) <= 100
            and type(data.get('use_cycle', True)) is bool
            and type(data.get('interval')) is int and 1 <= data['interval'] <= 500
            and isinstance(data.get('hotkey'), str) and data['hotkey'] in keys):
        raise ValueError('設定の形式または値が正しくありません。')
    data.setdefault('use_cycle', True)
    data.setdefault('confirm', 50)
    data.setdefault('target', 35)
    rules = data.setdefault('double', [DOUBLE.copy(), DOUBLE.copy()])
    if not isinstance(rules, list) or len(rules) != 2 or not all(map(valid_double, rules)):
        raise ValueError('クリック周期に応じた追加抑制の設定が正しくありません。')
    holds = data.setdefault('hold', [HOLD.copy(), HOLD.copy()])
    if not isinstance(holds, list) or len(holds) != 2 or not all(map(valid_hold, holds)):
        raise ValueError('長押し保護の設定が正しくありません。')
    for hold in holds:
        hold.setdefault('initial', 8)
    return data


def save(data):
    with NamedTemporaryFile(dir=PATH.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(PATH)
    finally:
        tmp.unlink(missing_ok=True)
