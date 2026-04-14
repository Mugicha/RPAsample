"""
RPA ツール - Flet GUI (Material Design)
Flet 0.84.x 対応
"""

import json
import os
import threading
import time

import flet as ft
import pyautogui

from rpa_engine import ACTION_DEFS, ACTION_LABELS, RPAEngine

TASKS_DIR = os.path.join(os.path.dirname(__file__), "tasks")

KEY_OPTIONS = [
    "enter", "tab", "space", "backspace", "delete", "escape",
    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
    "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
]

ACTION_ICONS = {
    "open_app":      ft.Icons.OPEN_IN_NEW,
    "click":         ft.Icons.ADS_CLICK,
    "double_click":  ft.Icons.MOUSE,
    "right_click":   ft.Icons.MOUSE,
    "move_to":       ft.Icons.OPEN_WITH,
    "type_text":     ft.Icons.KEYBOARD,
    "press_key":     ft.Icons.KEYBOARD_RETURN,
    "hotkey":        ft.Icons.KEYBOARD_COMMAND_KEY,
    "copy":          ft.Icons.CONTENT_COPY,
    "paste":         ft.Icons.CONTENT_PASTE,
    "set_clipboard": ft.Icons.CONTENT_COPY,
    "get_clipboard": ft.Icons.CONTENT_PASTE,
    "wait":          ft.Icons.TIMER,
    "scroll":        ft.Icons.SWAP_VERT,
    "screenshot":    ft.Icons.SCREENSHOT_MONITOR,
}


def _params_summary(params: dict) -> str:
    parts = []
    for k, v in params.items():
        s = str(v)
        if len(s) > 30:
            s = s[:27] + "…"
        parts.append(f"{k}={s}")
    return "  |  ".join(parts)


# ────────────────────────────────────────────────────────────────────────────
# メインアプリクラス
# ────────────────────────────────────────────────────────────────────────────


class RPAFletApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.tasks: dict[str, dict] = {}
        self.current_file: str | None = None
        self.selected_step: int = -1
        self._task_tiles: list[ft.ListTile] = []
        self._step_param_ctrls: dict[str, ft.Control] = {}
        self._step_file_target: ft.TextField | None = None

        os.makedirs(TASKS_DIR, exist_ok=True)
        self.engine = RPAEngine(log_callback=self._append_log)

        self._setup_page()
        self._build_ui()
        self._load_tasks()

    # ------------------------------------------------------------------ #
    # ページ設定
    # ------------------------------------------------------------------ #

    def _setup_page(self):
        p = self.page
        p.title = "Python RPA ツール"
        p.theme_mode = ft.ThemeMode.DARK
        p.theme = ft.Theme(color_scheme_seed=ft.Colors.BLUE)
        p.window.width = 1150
        p.window.height = 740
        p.window.min_width = 900
        p.window.min_height = 560
        p.padding = 0
        p.spacing = 0
        p.on_keyboard_event = self._on_keyboard

    # ------------------------------------------------------------------ #
    # UI 構築
    # ------------------------------------------------------------------ #

    def _build_ui(self):
        page = self.page

        # FilePicker (overlay に追加)
        self._open_picker = ft.FilePicker()
        self._save_picker = ft.FilePicker()
        self._step_file_picker = ft.FilePicker()
        page.services.extend([self._open_picker, self._save_picker, self._step_file_picker])

        # ── AppBar ────────────────────────────────────────────────────
        self._status_text = ft.Text("準備完了", color=ft.Colors.BLUE_200, size=12)
        self._run_btn = ft.IconButton(
            ft.Icons.PLAY_CIRCLE_FILLED,
            icon_color=ft.Colors.GREEN_400,
            icon_size=28,
            tooltip="実行 (F5)",
            on_click=lambda _: self._run_task(),
        )
        self._stop_btn = ft.IconButton(
            ft.Icons.STOP_CIRCLE,
            icon_color=ft.Colors.RED_300,
            icon_size=28,
            tooltip="停止 (F6)",
            disabled=True,
            on_click=lambda _: self._stop_task(),
        )

        page.appbar = ft.AppBar(
            leading=ft.Container(
                content=ft.Icon(ft.Icons.SMART_TOY, color=ft.Colors.BLUE_300, size=28),
                padding=ft.padding.only(left=12),
            ),
            leading_width=52,
            title=ft.Text("Python RPA ツール", weight=ft.FontWeight.W_600, size=18),
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            actions=[
                self._status_text,
                ft.Container(width=8),
                ft.IconButton(ft.Icons.NOTE_ADD, tooltip="新規タスク",
                              on_click=lambda _: self._new_task()),
                ft.IconButton(ft.Icons.SAVE, tooltip="保存 (Ctrl+S)",
                              on_click=lambda _: self._save_task()),
                ft.IconButton(ft.Icons.FOLDER_OPEN, tooltip="タスクを開く",
                              on_click=lambda _: self._open_task()),
                ft.VerticalDivider(width=1, thickness=1),
                self._run_btn,
                self._stop_btn,
                ft.VerticalDivider(width=1, thickness=1),
                ft.IconButton(ft.Icons.LOCATION_SEARCHING, tooltip="マウス座標モニター",
                              on_click=lambda _: self._show_mouse_monitor()),
                ft.Container(width=4),
            ],
        )

        # ── 左パネル: タスク一覧 ──────────────────────────────────────
        self._task_list_col = ft.ListView(expand=True, spacing=2, padding=4)

        left = ft.Container(
            width=230,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Text("タスク一覧", weight=ft.FontWeight.W_600,
                                        size=13, color=ft.Colors.ON_SURFACE_VARIANT),
                        padding=ft.padding.symmetric(horizontal=14, vertical=10),
                    ),
                    ft.Divider(height=1, thickness=1),
                    ft.Container(content=self._task_list_col, expand=True),
                    ft.Divider(height=1, thickness=1),
                    ft.Row(
                        [
                            ft.TextButton("+ 新規", on_click=lambda _: self._new_task()),
                            ft.TextButton("削除", on_click=lambda _: self._delete_task()),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                    ),
                    ft.Container(height=4),
                ],
                spacing=0,
            ),
        )

        # ── 中央パネル: ステップ ──────────────────────────────────────
        self._task_name_field = ft.TextField(
            label="タスク名", dense=True, expand=1,
            on_change=self._on_meta_change,
            border_color=ft.Colors.OUTLINE_VARIANT,
        )
        self._task_desc_field = ft.TextField(
            label="説明", dense=True, expand=2,
            on_change=self._on_meta_change,
            border_color=ft.Colors.OUTLINE_VARIANT,
        )

        self._steps_list = ft.ListView(expand=True, spacing=6, padding=ft.padding.all(8))

        step_buttons = ft.Row(
            [
                ft.FilledTonalButton("+ 追加", icon=ft.Icons.ADD,
                                     on_click=lambda _: self._add_step()),
                ft.FilledTonalButton("編集", icon=ft.Icons.EDIT_NOTE,
                                     on_click=lambda _: self._edit_step()),
                ft.FilledTonalButton("削除", icon=ft.Icons.DELETE_OUTLINE,
                                     on_click=lambda _: self._delete_step()),
                ft.IconButton(ft.Icons.ARROW_UPWARD, tooltip="上へ",
                              on_click=lambda _: self._move_step(-1)),
                ft.IconButton(ft.Icons.ARROW_DOWNWARD, tooltip="下へ",
                              on_click=lambda _: self._move_step(1)),
            ],
            spacing=4,
        )

        center = ft.Column(
            [
                ft.Container(
                    content=ft.Row(
                        [self._task_name_field, self._task_desc_field],
                        spacing=10,
                    ),
                    bgcolor=ft.Colors.SURFACE_CONTAINER,
                    padding=ft.padding.symmetric(horizontal=14, vertical=10),
                ),
                ft.Container(
                    content=step_buttons,
                    padding=ft.padding.symmetric(horizontal=10, vertical=6),
                ),
                ft.Container(content=self._steps_list, expand=True),
            ],
            spacing=0,
            expand=True,
        )

        # ── ログパネル ────────────────────────────────────────────────
        self._log_col = ft.ListView(
            expand=True,
            spacing=1,
            padding=ft.padding.symmetric(horizontal=6, vertical=4),
            auto_scroll=True,
        )

        log_panel = ft.Container(
            height=170,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.TERMINAL, size=15,
                                        color=ft.Colors.ON_SURFACE_VARIANT),
                                ft.Text("実行ログ", size=12, weight=ft.FontWeight.W_600,
                                        color=ft.Colors.ON_SURFACE_VARIANT),
                                ft.Container(expand=True),
                                ft.TextButton("クリア", on_click=lambda _: self._clear_log(),
                                              style=ft.ButtonStyle(padding=0)),
                            ]
                        ),
                        padding=ft.padding.symmetric(horizontal=12, vertical=6),
                    ),
                    ft.Divider(height=1, thickness=1),
                    self._log_col,
                ],
                spacing=0,
            ),
        )

        # ── 全体レイアウト ──────────────────────────────────────────
        page.add(
            ft.Column(
                [
                    ft.Container(
                        content=ft.Row(
                            [
                                left,
                                ft.VerticalDivider(width=1, thickness=1),
                                center,
                            ],
                            spacing=0,
                            expand=True,
                            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                        expand=True,
                    ),
                    ft.Divider(height=1, thickness=1),
                    log_panel,
                ],
                spacing=0,
                expand=True,
            )
        )

    # ------------------------------------------------------------------ #
    # タスク管理
    # ------------------------------------------------------------------ #

    def _load_tasks(self):
        self._task_list_col.controls.clear()
        self._task_tiles.clear()
        self.tasks.clear()

        for fname in sorted(os.listdir(TASKS_DIR)):
            if fname.endswith(".json"):
                try:
                    with open(os.path.join(TASKS_DIR, fname), encoding="utf-8") as f:
                        task = json.load(f)
                    self.tasks[fname] = task
                    self._add_task_tile(fname)
                except Exception as e:
                    self._append_log(f"[読込エラー] {fname}: {e}")
        self.page.update()

    def _add_task_tile(self, fname: str):
        task = self.tasks[fname]
        tile = ft.ListTile(
            title=ft.Text(task.get("name", fname), size=13),
            leading=ft.Icon(ft.Icons.TASK_ALT, size=18, color=ft.Colors.BLUE_300),
            dense=True,
            selected=False,
            on_click=lambda _, f=fname: self._select_task(f),
            shape=ft.RoundedRectangleBorder(radius=8),
        )
        self._task_list_col.controls.append(tile)
        self._task_tiles.append(tile)

    def _select_task(self, fname: str):
        self.current_file = fname
        self.selected_step = -1
        task = self.tasks[fname]

        self._task_name_field.value = task.get("name", "")
        self._task_desc_field.value = task.get("description", "")

        for tile, f in zip(self._task_tiles, self.tasks.keys()):
            tile.selected = (f == fname)

        self._refresh_steps()

    def _on_meta_change(self, _=None):
        task = self._current_task()
        if task is None:
            return
        task["name"] = self._task_name_field.value or ""
        task["description"] = self._task_desc_field.value or ""
        idx = list(self.tasks.keys()).index(self.current_file)
        if idx < len(self._task_tiles):
            self._task_tiles[idx].title.value = task["name"]
            self._task_tiles[idx].update()

    def _new_task(self):
        name_field = ft.TextField(label="タスク名", autofocus=True, hint_text="例: メール送信")

        def do_create(_):
            name = name_field.value.strip()
            if not name:
                return
            fname = name.replace(" ", "_").replace("/", "_") + ".json"
            task = {"name": name, "description": "", "steps": []}
            self.tasks[fname] = task
            self._add_task_tile(fname)
            self.page.pop_dialog()
            self._save_task_to(fname)
            self._select_task(fname)
            self.page.update()

        dlg = ft.AlertDialog(
            title=ft.Text("新規タスク"),
            content=ft.Container(content=name_field, width=320),
            actions=[
                ft.TextButton("作成", on_click=do_create),
                ft.TextButton("キャンセル", on_click=lambda _: self.page.pop_dialog()),
            ],
        )
        self.page.show_dialog(dlg)

    def _save_task(self):
        if self.current_file:
            self._save_task_to(self.current_file)
        else:
            self.page.run_task(self._pick_save_file)

    def _save_task_to(self, fname: str):
        task = self.tasks.get(fname)
        if task is None:
            return
        fpath = os.path.join(TASKS_DIR, fname)
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(task, f, ensure_ascii=False, indent=2)
        self._set_status(f"保存: {fname}")

    def _open_task(self):
        self.page.run_task(self._pick_open_file)

    async def _pick_open_file(self):
        result = await self._open_picker.pick_files(
            dialog_title="タスクを開く",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["json"],
        )
        if not result:
            return
        fpath = result[0].path
        fname = os.path.basename(fpath)
        try:
            with open(fpath, encoding="utf-8") as f:
                task = json.load(f)
            self.tasks[fname] = task
            self._add_task_tile(fname)
            self._select_task(fname)
            self.page.update()
        except Exception as ex:
            self._snack(f"読込エラー: {ex}")

    async def _pick_save_file(self):
        path = await self._save_picker.save_file(
            dialog_title="タスクを保存",
            file_name="task.json",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["json"],
        )
        if path:
            self.current_file = os.path.basename(path)
            self._save_task_to(self.current_file)

    def _delete_task(self):
        if self.current_file is None:
            return
        fname = self.current_file

        def do_delete(_):
            fpath = os.path.join(TASKS_DIR, fname)
            if os.path.exists(fpath):
                os.remove(fpath)
            idx = list(self.tasks.keys()).index(fname)
            del self.tasks[fname]
            self._task_list_col.controls.pop(idx)
            self._task_tiles.pop(idx)
            self.current_file = None
            self.page.pop_dialog()
            self._refresh_steps()
            self.page.update()

        dlg = ft.AlertDialog(
            title=ft.Text("確認"),
            content=ft.Text(f"「{fname}」を削除しますか?"),
            actions=[
                ft.TextButton("削除", on_click=do_delete,
                              style=ft.ButtonStyle(color=ft.Colors.ERROR)),
                ft.TextButton("キャンセル", on_click=lambda _: self.page.pop_dialog()),
            ],
        )
        self.page.show_dialog(dlg)

    # ------------------------------------------------------------------ #
    # ステップ管理
    # ------------------------------------------------------------------ #

    def _current_task(self) -> dict | None:
        if self.current_file is None:
            return None
        return self.tasks.get(self.current_file)

    def _refresh_steps(self):
        self._steps_list.controls.clear()
        task = self._current_task()
        if task:
            for i, step in enumerate(task.get("steps", [])):
                self._steps_list.controls.append(self._build_step_card(i, step))
        self.page.update()

    def _build_step_card(self, idx: int, step: dict) -> ft.Control:
        action = step.get("action", "")
        label  = ACTION_LABELS.get(action, action)
        icon   = ACTION_ICONS.get(action, ft.Icons.SETTINGS)
        params = step.get("params", {})
        desc   = step.get("description") or _params_summary(params)
        selected = idx == self.selected_step

        return ft.Card(
            content=ft.ListTile(
                leading=ft.Container(
                    content=ft.Text(str(idx + 1),
                                    size=11, color=ft.Colors.ON_PRIMARY,
                                    weight=ft.FontWeight.BOLD,
                                    text_align=ft.TextAlign.CENTER),
                    width=26, height=26,
                    border_radius=13,
                    bgcolor=ft.Colors.PRIMARY if selected else ft.Colors.OUTLINE_VARIANT,
                    alignment=ft.Alignment(0, 0),
                ),
                title=ft.Row(
                    [
                        ft.Icon(icon, size=16, color=ft.Colors.BLUE_300),
                        ft.Text(label, weight=ft.FontWeight.W_500, size=13),
                    ],
                    spacing=6,
                ),
                subtitle=ft.Text(desc, size=11, color=ft.Colors.ON_SURFACE_VARIANT,
                                 max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                on_click=lambda _, i=idx: self._on_step_click(i),
            ),
            elevation=3 if selected else 1,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH if selected else ft.Colors.SURFACE_CONTAINER,
            margin=ft.margin.symmetric(horizontal=4, vertical=1),
        )

    def _on_step_click(self, idx: int):
        self.selected_step = idx
        self._refresh_steps()

    def _add_step(self):
        if self._current_task() is None:
            self._snack("先にタスクを選択または作成してください")
            return
        self._show_step_dialog()

    def _edit_step(self):
        task = self._current_task()
        if task is None or self.selected_step < 0:
            self._snack("編集するステップを選択してください")
            return
        self._show_step_dialog(task["steps"][self.selected_step])

    def _delete_step(self):
        task = self._current_task()
        if task is None or self.selected_step < 0:
            return
        task["steps"].pop(self.selected_step)
        self.selected_step = min(self.selected_step, len(task["steps"]) - 1)
        self._refresh_steps()

    def _move_step(self, direction: int):
        task = self._current_task()
        if task is None or self.selected_step < 0:
            return
        steps = task["steps"]
        new_idx = self.selected_step + direction
        if 0 <= new_idx < len(steps):
            steps[self.selected_step], steps[new_idx] = steps[new_idx], steps[self.selected_step]
            self.selected_step = new_idx
            self._refresh_steps()

    # ------------------------------------------------------------------ #
    # ステップ編集ダイアログ
    # ------------------------------------------------------------------ #

    def _show_step_dialog(self, step: dict | None = None):
        is_edit = step is not None
        preset_action = step.get("action", list(ACTION_DEFS)[0]) if step else list(ACTION_DEFS)[0]
        preset_params = step.get("params", {}) if step else {}
        preset_desc   = step.get("description", "") if step else ""

        params_col = ft.Column(spacing=10, scroll=ft.ScrollMode.AUTO)
        self._step_param_ctrls = {}

        action_dd = ft.Dropdown(
            label="アクション",
            value=preset_action,
            options=[
                ft.dropdown.Option(key=k, text=f"{v[0]}  ({k})")
                for k, v in ACTION_DEFS.items()
            ],
            on_select=lambda e: self._rebuild_params(e.control.value, {}, params_col, do_update=True),
        )

        desc_field = ft.TextField(
            label="説明 (任意)",
            value=preset_desc,
            dense=True,
        )

        self._rebuild_params(preset_action, preset_params, params_col, do_update=False)

        def do_ok(_):
            action = action_dd.value
            params = self._collect_params(action)
            result = {
                "action":      action,
                "params":      params,
                "description": desc_field.value or "",
            }
            task = self._current_task()
            if task is not None:
                if is_edit and 0 <= self.selected_step < len(task["steps"]):
                    task["steps"][self.selected_step] = result
                else:
                    task["steps"].append(result)
            self.page.pop_dialog()
            self._refresh_steps()

        dlg = ft.AlertDialog(
            title=ft.Text("ステップを編集" if is_edit else "ステップを追加"),
            content=ft.Container(
                width=480,
                height=400,
                content=ft.Column(
                    [
                        action_dd,
                        desc_field,
                        ft.Divider(height=1),
                        ft.Text("パラメータ", size=12, color=ft.Colors.ON_SURFACE_VARIANT,
                                weight=ft.FontWeight.W_500),
                        params_col,
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                ),
            ),
            actions=[
                ft.FilledButton("OK", on_click=do_ok),
                ft.TextButton("キャンセル", on_click=lambda _: self.page.pop_dialog()),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self.page.show_dialog(dlg)

    def _rebuild_params(self, action: str, preset: dict, params_col: ft.Column, do_update: bool = False):
        params_col.controls.clear()
        self._step_param_ctrls = {}
        _, param_defs = ACTION_DEFS.get(action, ("", []))

        if not param_defs:
            params_col.controls.append(
                ft.Text("(パラメータなし)", italic=True, color=ft.Colors.OUTLINE)
            )
            if do_update:
                params_col.update()
            return

        xy_fields: dict[str, ft.TextField] = {}

        for key, label, ptype, default in param_defs:
            val = str(preset.get(key, default))

            if ptype == "text":
                ctrl = ft.TextField(label=label, value=val, multiline=True,
                                    min_lines=2, max_lines=4, expand=True)
                self._step_param_ctrls[key] = ctrl
                params_col.controls.append(ctrl)

            elif ptype == "key_combo":
                ctrl = ft.Dropdown(
                    label=label, value=val,
                    options=[ft.dropdown.Option(k) for k in KEY_OPTIONS],
                    expand=True,
                )
                self._step_param_ctrls[key] = ctrl
                params_col.controls.append(ctrl)

            elif key in ("x", "y"):
                ctrl = ft.TextField(label=label, value=val, expand=True,
                                    keyboard_type=ft.KeyboardType.NUMBER)
                self._step_param_ctrls[key] = ctrl
                xy_fields[key] = ctrl

            elif ptype == "file":
                ctrl = ft.TextField(label=label, value=val, expand=True)
                self._step_param_ctrls[key] = ctrl
                params_col.controls.append(
                    ft.Row([
                        ctrl,
                        ft.IconButton(
                            ft.Icons.FOLDER_OPEN, tooltip="参照",
                            on_click=lambda _, t=ctrl: self._browse_step_file(t),
                        ),
                    ])
                )

            else:
                ctrl = ft.TextField(
                    label=label, value=val, expand=True,
                    keyboard_type=ft.KeyboardType.NUMBER
                    if ptype in ("int", "float") else ft.KeyboardType.TEXT,
                )
                self._step_param_ctrls[key] = ctrl
                params_col.controls.append(ctrl)

        # x / y をまとめて1行に + 座標取得ボタン
        if xy_fields:
            x_f = xy_fields.get("x")
            y_f = xy_fields.get("y")
            row_ctrls: list[ft.Control] = list(xy_fields.values())
            if x_f and y_f:
                row_ctrls.append(
                    ft.ElevatedButton(
                        "📍 座標取得",
                        tooltip="3秒後にマウス位置を取得",
                        on_click=lambda _, xf=x_f, yf=y_f: self._pick_coords(xf, yf),
                    )
                )
            params_col.controls.insert(0, ft.Row(row_ctrls, spacing=8))

        if do_update:
            params_col.update()

    def _collect_params(self, action: str) -> dict:
        _, param_defs = ACTION_DEFS.get(action, ("", []))
        params = {}
        for key, _, _, _ in param_defs:
            ctrl = self._step_param_ctrls.get(key)
            if ctrl is None:
                continue
            params[key] = ctrl.value if hasattr(ctrl, "value") else ""
        return params

    def _browse_step_file(self, target: ft.TextField):
        self._step_file_target = target
        self.page.run_task(self._pick_step_file)

    async def _pick_step_file(self):
        result = await self._step_file_picker.pick_files(dialog_title="ファイルを選択")
        if result and self._step_file_target is not None:
            self._step_file_target.value = result[0].path
            self._step_file_target.update()

    def _pick_coords(self, x_field: ft.TextField, y_field: ft.TextField):
        count_num = ft.Text(
            "3", size=48, weight=ft.FontWeight.BOLD,
            color=ft.Colors.BLUE_300, text_align=ft.TextAlign.CENTER,
        )
        status_text = ft.Text(
            "マウスを目的の位置に移動してください",
            size=13, color=ft.Colors.ON_SURFACE_VARIANT,
            text_align=ft.TextAlign.CENTER,
        )

        dlg = ft.AlertDialog(
            title=ft.Text("座標取得"),
            content=ft.Container(
                width=300,
                height=120,
                content=ft.Column(
                    [status_text, count_num],
                    spacing=8,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ),
            modal=True,
        )
        self.page.show_dialog(dlg)

        def _run():
            time.sleep(0.3)  # ダイアログ描画を待つ
            for i in range(3, 0, -1):
                count_num.value = str(i)
                count_num.color = (
                    ft.Colors.RED_400 if i == 1
                    else ft.Colors.ORANGE_400 if i == 2
                    else ft.Colors.BLUE_300
                )
                count_num.update()
                time.sleep(1)
            x, y = pyautogui.position()
            count_num.value = "✓"
            count_num.color = ft.Colors.GREEN_400
            status_text.value = f"X: {x}   Y: {y}"
            status_text.color = ft.Colors.GREEN_300
            count_num.update()
            status_text.update()
            x_field.value = str(x)
            y_field.value = str(y)
            time.sleep(0.8)
            self.page.pop_dialog()
            x_field.update()
            y_field.update()

        threading.Thread(target=_run, daemon=True).start()

    # ------------------------------------------------------------------ #
    # タスク実行
    # ------------------------------------------------------------------ #

    def _run_task(self):
        task = self._current_task()
        if task is None:
            self._snack("実行するタスクを選択してください")
            return
        if not task.get("steps"):
            self._snack("ステップがありません")
            return
        if self.engine.running:
            return
        self._save_task()
        self._run_btn.disabled = True
        self._stop_btn.disabled = False
        self._set_status("実行中...")
        self.page.update()
        self.engine.run_task_async(task, on_done=self._on_task_done)

    def _on_task_done(self):
        self._run_btn.disabled = False
        self._stop_btn.disabled = True
        self._set_status("完了")
        self.page.update()

    def _stop_task(self):
        self.engine.stop()
        self._append_log("停止リクエスト送信")

    # ------------------------------------------------------------------ #
    # ログ / ステータス
    # ------------------------------------------------------------------ #

    def _append_log(self, message: str):
        color = (ft.Colors.RED_300     if "[エラー]" in message
                 else ft.Colors.YELLOW_300 if "[警告]"  in message
                 else ft.Colors.GREEN_300)
        self._log_col.controls.append(
            ft.Text(message, size=12, font_family="Courier New",
                    color=color, selectable=True)
        )
        if len(self._log_col.controls) > 500:
            self._log_col.controls.pop(0)
        self.page.update()

    def _clear_log(self):
        self._log_col.controls.clear()
        self.page.update()

    def _set_status(self, msg: str):
        self._status_text.value = msg
        self._status_text.update()

    def _snack(self, msg: str):
        sb = ft.SnackBar(content=ft.Text(msg), duration=2500, open=True)
        self.page.overlay.append(sb)
        self.page.update()

    # ------------------------------------------------------------------ #
    # マウスモニター
    # ------------------------------------------------------------------ #

    def _show_mouse_monitor(self):
        coord_text = ft.Text(
            "X: ---   Y: ---", size=22, weight=ft.FontWeight.BOLD,
            font_family="Courier New", color=ft.Colors.BLUE_200,
            text_align=ft.TextAlign.CENTER,
        )
        running = [True]

        def do_close(_):
            running[0] = False
            self.page.pop_dialog()

        dlg = ft.AlertDialog(
            title=ft.Text("マウス座標モニター"),
            content=ft.Container(
                width=300, height=80,
                content=coord_text,
                alignment=ft.Alignment(0, 0),
            ),
            actions=[ft.TextButton("閉じる", on_click=do_close)],
        )
        self.page.show_dialog(dlg)

        def _update():
            while running[0]:
                x, y = pyautogui.position()
                coord_text.value = f"X: {x:5d}   Y: {y:5d}"
                try:
                    self.page.update()
                except Exception:
                    break
                time.sleep(0.1)

        threading.Thread(target=_update, daemon=True).start()

    # ------------------------------------------------------------------ #
    # キーボードショートカット
    # ------------------------------------------------------------------ #

    def _on_keyboard(self, e: ft.KeyboardEvent):
        if e.ctrl and e.key == "S":
            self._save_task()
        elif e.key == "F5":
            self._run_task()
        elif e.key == "F6":
            self._stop_task()
        elif e.ctrl and e.key == "N":
            self._new_task()
