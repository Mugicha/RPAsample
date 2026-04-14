"""
RPA エンジン - 自動化アクションの実行モジュール
"""

import os
import time
import platform
import subprocess
import threading

import pyautogui
import pyperclip

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.3

# OS別キーバインド
_OS = platform.system()
COPY_KEY   = ('command', 'c') if _OS == 'Darwin' else ('ctrl', 'c')
PASTE_KEY  = ('command', 'v') if _OS == 'Darwin' else ('ctrl', 'v')
SELECT_ALL = ('command', 'a') if _OS == 'Darwin' else ('ctrl', 'a')

# アクション定義: (表示名, パラメータリスト)
# パラメータ: (key, 表示名, タイプ, デフォルト値)
# タイプ: 'entry' | 'int' | 'float' | 'text' | 'key_combo' | 'file'
ACTION_DEFS = {
    'open_app':      ('アプリを開く',         [('path', 'パス / URL', 'file', '')]),
    'click':         ('クリック',             [('x', 'X座標', 'int', '0'), ('y', 'Y座標', 'int', '0')]),
    'double_click':  ('ダブルクリック',       [('x', 'X座標', 'int', '0'), ('y', 'Y座標', 'int', '0')]),
    'right_click':   ('右クリック',           [('x', 'X座標', 'int', '0'), ('y', 'Y座標', 'int', '0')]),
    'move_to':       ('マウス移動',           [('x', 'X座標', 'int', '0'), ('y', 'Y座標', 'int', '0')]),
    'type_text':     ('テキスト入力',         [('text', 'テキスト', 'text', '')]),
    'press_key':     ('キー押下',             [('key', 'キー', 'key_combo', 'enter')]),
    'hotkey':        ('ホットキー',           [('keys', 'キー (カンマ区切り)', 'entry', 'ctrl,c')]),
    'copy':          ('コピー (Ctrl+C)',      []),
    'paste':         ('ペースト (Ctrl+V)',    []),
    'set_clipboard': ('クリップボードに設定', [('text', 'テキスト', 'text', '')]),
    'get_clipboard': ('クリップボード取得',   [('var', '変数名', 'entry', 'clipboard')]),
    'wait':          ('待機',                 [('seconds', '秒数', 'float', '1.0')]),
    'scroll':        ('スクロール',           [('x', 'X座標', 'int', '0'), ('y', 'Y座標', 'int', '0'),
                                               ('clicks', 'クリック数 (負=下)', 'int', '3')]),
    'screenshot':    ('スクリーンショット',   [('filename', 'ファイル名', 'entry', 'screenshot.png')]),
}

ACTION_LABELS = {k: v[0] for k, v in ACTION_DEFS.items()}


class RPAEngine:
    """RPA アクションを実行するエンジン"""

    def __init__(self, log_callback=None):
        self.log_callback = log_callback
        self.running = False
        self.variables: dict[str, str] = {}  # タスク実行中の変数ストア

    # ------------------------------------------------------------------ #
    # ロギング
    # ------------------------------------------------------------------ #

    def log(self, message: str):
        if self.log_callback:
            self.log_callback(message)
        print(message)

    # ------------------------------------------------------------------ #
    # アクション実行
    # ------------------------------------------------------------------ #

    def execute_step(self, step: dict):
        action = step.get('action', '')
        params = step.get('params', {})
        desc   = step.get('description', '')
        label  = ACTION_LABELS.get(action, action)
        self.log(f"  → {label}" + (f" ({desc})" if desc else ""))

        try:
            match action:
                case 'open_app':
                    self._open_app(params.get('path', ''))
                case 'click':
                    pyautogui.click(int(params.get('x', 0)), int(params.get('y', 0)))
                case 'double_click':
                    pyautogui.doubleClick(int(params.get('x', 0)), int(params.get('y', 0)))
                case 'right_click':
                    pyautogui.rightClick(int(params.get('x', 0)), int(params.get('y', 0)))
                case 'move_to':
                    pyautogui.moveTo(int(params.get('x', 0)), int(params.get('y', 0)))
                case 'type_text':
                    self._type_text(params.get('text', ''))
                case 'press_key':
                    pyautogui.press(params.get('key', 'enter'))
                case 'hotkey':
                    keys = [k.strip() for k in params.get('keys', '').split(',') if k.strip()]
                    pyautogui.hotkey(*keys)
                case 'copy':
                    pyautogui.hotkey(*COPY_KEY)
                    time.sleep(0.3)
                    self.log(f"    クリップボード: {pyperclip.paste()!r}")
                case 'paste':
                    pyautogui.hotkey(*PASTE_KEY)
                case 'set_clipboard':
                    text = params.get('text', '')
                    pyperclip.copy(text)
                    self.log(f"    設定: {text!r}")
                case 'get_clipboard':
                    value = pyperclip.paste()
                    var = params.get('var', 'clipboard')
                    self.variables[var] = value
                    self.log(f"    {var} = {value!r}")
                case 'wait':
                    secs = float(params.get('seconds', 1))
                    self.log(f"    {secs}秒 待機...")
                    time.sleep(secs)
                case 'scroll':
                    pyautogui.scroll(
                        int(params.get('clicks', 3)),
                        x=int(params.get('x', 0)),
                        y=int(params.get('y', 0)),
                    )
                case 'screenshot':
                    fname = params.get('filename', 'screenshot.png')
                    pyautogui.screenshot(fname)
                    self.log(f"    保存: {fname}")
                case _:
                    self.log(f"    [警告] 不明なアクション: {action}")
        except pyautogui.FailSafeException:
            raise RuntimeError("フェイルセーフ発動: マウスが画面左上コーナーに移動しました")

    def _open_app(self, path: str):
        if not path:
            raise ValueError("パスが空です")
        if _OS == 'Darwin':
            subprocess.Popen(['open', path])
        elif _OS == 'Windows':
            os.startfile(path)
        else:
            subprocess.Popen(['xdg-open', path])
        time.sleep(1)

    def _type_text(self, text: str):
        if not text:
            return
        if all(ord(c) < 128 for c in text):
            pyautogui.typewrite(text, interval=0.05)
        else:
            # 日本語など非 ASCII はクリップボード経由で貼り付け
            original = pyperclip.paste()
            pyperclip.copy(text)
            time.sleep(0.1)
            pyautogui.hotkey(*PASTE_KEY)
            time.sleep(0.2)
            pyperclip.copy(original)

    # ------------------------------------------------------------------ #
    # タスク実行
    # ------------------------------------------------------------------ #

    def run_task(self, task: dict):
        self.running = True
        self.variables = {}
        steps = task.get('steps', [])
        name  = task.get('name', '無名タスク')
        self.log(f"========== タスク開始: {name} ==========")

        try:
            for i, step in enumerate(steps, 1):
                if not self.running:
                    self.log("タスクが中断されました")
                    return
                self.log(f"[ステップ {i}/{len(steps)}]")
                self.execute_step(step)
        except Exception as e:
            self.log(f"[エラー] {e}")
        finally:
            self.running = False
            self.log(f"========== タスク終了: {name} ==========")

    def run_task_async(self, task: dict, on_done=None):
        """別スレッドでタスクを実行する"""
        def _runner():
            self.run_task(task)
            if on_done:
                on_done()

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        return t

    def stop(self):
        self.running = False

    # ------------------------------------------------------------------ #
    # ユーティリティ
    # ------------------------------------------------------------------ #

    @staticmethod
    def get_mouse_position() -> tuple[int, int]:
        return pyautogui.position()