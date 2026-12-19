"""設定値のプリセットの保存・読み込み(FreeCAD非依存)。

1つの JSON ファイルに {"種類": {"プリセット名": {項目名: 値, ...}, ...}, ...} の形で持つ。
種類はダイアログごと("plate" と "nameplate")。ファイルが無い・壊れているときは空として扱う。"""
import json
import os


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)  # 書き込み途中で壊れないように置き換える


def load(path, kind):
    """kind のプリセット {名前: 値の辞書}。"""
    presets = _read(path).get(kind)
    return {n: v for n, v in presets.items() if isinstance(v, dict)} if isinstance(presets, dict) else {}


def save(path, kind, name, values):
    data = _read(path)
    if not isinstance(data.get(kind), dict):
        data[kind] = {}
    data[kind][name] = values
    _write(path, data)


def delete(path, kind, name):
    data = _read(path)
    if isinstance(data.get(kind), dict) and name in data[kind]:
        del data[kind][name]
        _write(path, data)
