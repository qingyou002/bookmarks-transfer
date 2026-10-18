from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .backup import write_json
from .bookmark_dialog import BarSelectionDialog, BookmarkCompareDialog
from .bridge import register_host
from .cli import environment
from .engine import Engine, safe_error
from .models import BROWSERS, ITEMS, LABELS, MigrationError, PROJECT, RUNTIME, supported_items
from .windows import EXTENSION_PAGES, browser_running, discover, launch, private_dir

STATUS = {"pending": "等待", "success": "完成", "partial": "部分完成", "failed": "失败",
          "cancelled": "已取消", "skipped": "已跳过"}


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("浏览器迁移 · Edge / Chrome / Firefox")
        self.root.geometry("960x730")
        self.root.minsize(800, 630)
        self.root.configure(bg="#f4f6f8")
        self.profiles = discover()
        self.messages = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        self.close_requested = False
        self.report = None
        self.prompt_window = None
        self.prompt_reply = None
        self.source_browser = tk.StringVar(value="Edge")
        self.target_browser = tk.StringVar(value="Chrome")
        self.selection_note = tk.StringVar()
        self.profile_choices = {}
        self._current_browsers = None
        self.source_choice = tk.StringVar()
        self.target_choice = tk.StringVar()
        self.selected = {name: tk.BooleanVar(value=True) for name in ITEMS}
        self.item_preferences = {name: True for name in ITEMS}
        self.bookmarks_mode = tk.StringVar(value="主书签栏比较")
        self.always_on_top = tk.BooleanVar(value=False)
        self.stage = tk.StringVar(value="就绪 · 请先检查环境并设置扩展")
        self._build()
        self._load_settings()
        self._direction_changed()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(100, self._pump)

    def _build(self):
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("TFrame", background="#f4f6f8")
        style.configure("TLabel", background="#f4f6f8", font=("Microsoft YaHei UI", 10))
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 22, "bold"), foreground="#183b35")
        style.configure("Note.TLabel", foreground="#536676")
        style.configure("Warning.TLabel", foreground="#a12622", font=("Microsoft YaHei UI", 12, "bold"))
        style.configure("Treeview", rowheight=30, font=("Microsoft YaHei UI", 10))
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 10))
        outer = ttk.Frame(self.root, padding=24)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x")
        ttk.Label(header, text="浏览器迁移", style="Title.TLabel").pack(side="left")
        ttk.Checkbutton(header, text="窗口置顶", variable=self.always_on_top,
                        command=self._toggle_topmost).pack(side="right")
        ttk.Label(outer, text="Edge / Chrome / Firefox  ·  先比较主书签栏，再按确认的选择更新目标", style="Note.TLabel").pack(anchor="w", pady=(4, 18))
        choices = ttk.Frame(outer)
        choices.pack(fill="x", pady=12)
        ttk.Label(choices, text="导出浏览器").grid(row=0, column=0, sticky="w")
        ttk.Label(choices, text="导入浏览器").grid(row=0, column=1, sticky="w")
        self.source_browser_combo = ttk.Combobox(choices, textvariable=self.source_browser,
                                                 state="readonly", values=BROWSERS, width=30)
        self.target_browser_combo = ttk.Combobox(choices, textvariable=self.target_browser,
                                                 state="readonly", values=BROWSERS, width=30)
        self.source_browser_combo.grid(row=1, column=0, sticky="ew", padx=(0, 24), pady=(4, 10))
        self.target_browser_combo.grid(row=1, column=1, sticky="ew", pady=(4, 10))
        for combo in (self.source_browser_combo, self.target_browser_combo):
            combo.bind("<<ComboboxSelected>>", lambda _: self._direction_changed())
        self.source_label = ttk.Label(choices, text="导出配置")
        self.source_label.grid(row=2, column=0, sticky="w")
        self.source_combo = ttk.Combobox(choices, textvariable=self.source_choice, state="readonly", width=30)
        self.source_combo.grid(row=3, column=0, sticky="ew", padx=(0, 24), pady=(4, 0))
        self.target_label = ttk.Label(choices, text="导入配置")
        self.target_label.grid(row=2, column=1, sticky="w")
        self.target_combo = ttk.Combobox(choices, textvariable=self.target_choice, state="readonly", width=30)
        self.target_combo.grid(row=3, column=1, sticky="ew", pady=(4, 0))
        for combo in (self.source_combo, self.target_combo):
            combo.bind("<<ComboboxSelected>>", lambda _: self._remember_profiles())
        choices.columnconfigure(0, weight=1)
        choices.columnconfigure(1, weight=1)
        ttk.Label(outer, textvariable=self.selection_note, style="Note.TLabel").pack(anchor="w", pady=(0, 6))
        options = ttk.Frame(outer)
        options.pack(fill="x", pady=(0, 10))
        self.checkboxes = {}
        for name in ITEMS:
            widget = ttk.Checkbutton(options, text=LABELS[name], variable=self.selected[name],
                                     command=lambda n=name: self._item_changed(n))
            widget.pack(side="left", padx=(0, 14))
            self.checkboxes[name] = widget
        mode_row = ttk.Frame(outer)
        mode_row.pack(fill="x", pady=(0, 8))
        ttk.Label(mode_row, text="收藏夹模式：").pack(side="left")
        self.mode_combo = ttk.Combobox(mode_row, textvariable=self.bookmarks_mode, state="readonly", width=30,
                                      values=("主书签栏比较", "导入到来源专用目录（备份方式）"))
        self.mode_combo.pack(side="left")
        ttk.Label(outer, text="关闭前请保存未完成的工作；确认后直接强制关闭两边所有配置窗口。Cookie 不保证登录。",
                  style="Note.TLabel", wraplength=850).pack(anchor="w", pady=(0, 14))
        buttons = ttk.Frame(outer)
        buttons.pack(fill="x")
        self.check_button = ttk.Button(buttons, text="环境检查", command=self._check)
        self.setup_button = ttk.Button(buttons, text="扩展设置", command=self._setup)
        self.close_button = ttk.Button(buttons, text="关闭两边浏览器", command=self._close_browsers)
        self.start_button = ttk.Button(buttons, text="开始迁移", command=self._start)
        self.cancel_button = ttk.Button(buttons, text="停止后续步骤", command=self._cancel, state="disabled")
        self.restore_button = ttk.Button(buttons, text="恢复备份", command=self._restore)
        self.result_button = ttk.Button(buttons, text="查看结果", command=self._view_result)
        for button in (self.check_button, self.setup_button, self.close_button, self.start_button, self.cancel_button,
                       self.restore_button, self.result_button):
            button.pack(side="left", padx=(0, 8))
        ttk.Label(outer, textvariable=self.stage, style="Note.TLabel").pack(anchor="w", pady=(18, 6))
        self.progress = ttk.Progressbar(outer, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0, 12))
        self.table = ttk.Treeview(outer, columns=("item", "status", "added", "updated", "deleted", "skipped", "failed"),
                                  show="headings", height=len(ITEMS), selectmode="browse")
        for name, label, width in (("item", "数据", 180), ("status", "状态", 140),
                                   ("added", "新增", 80), ("updated", "更新", 80),
                                   ("deleted", "删除", 80), ("skipped", "跳过", 80), ("failed", "失败", 80)):
            self.table.heading(name, text=label)
            self.table.column(name, width=width, anchor="w" if name == "item" else "center")
        for name in ITEMS:
            self.table.insert("", "end", iid=name, values=(LABELS[name], "未开始", "—", "—", "—", "—", "—"))
        self.table.pack(fill="x")
        self.table.bind("<<TreeviewSelect>>", self._selected_result)
        log_frame = ttk.Frame(outer)
        log_frame.pack(fill="both", expand=True, pady=(14, 0))
        self.log = tk.Text(log_frame, height=8, wrap="word", font=("Microsoft YaHei UI", 10),
                           bg="white", fg="#263a48", relief="solid", bd=1, padx=10, pady=8, state="disabled")
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _load_settings(self):
        self.saved = {}
        try:
            self.saved = json.loads((RUNTIME / "settings.json").read_text(encoding="utf-8"))
            if self.saved.get("source") in BROWSERS:
                self.source_browser.set(self.saved["source"])
            default_target = "Chrome" if self.source_browser.get() == "Edge" else "Edge"
            target = self.saved.get("target", default_target)
            if target in BROWSERS:
                self.target_browser.set(target)
            self.profile_choices.update(self.saved.get("profiles", {}))
            if self.saved.get("bookmarks_mode") == "archive":
                self.bookmarks_mode.set("导入到来源专用目录（备份方式）")
            self.always_on_top.set(self.saved.get("always_on_top") is True)
            for name, variable in self.selected.items():
                variable.set(name in self.saved.get("items", ITEMS))
                self.item_preferences[name] = variable.get()
        except (OSError, ValueError):
            pass
        self.root.attributes("-topmost", self.always_on_top.get())

    def _toggle_topmost(self):
        enabled = self.always_on_top.get()
        def apply(window):
            if isinstance(window, (tk.Tk, tk.Toplevel)):
                window.attributes("-topmost", enabled)
            for child in window.winfo_children():
                apply(child)
        apply(self.root)
        self.saved["always_on_top"] = enabled
        try:
            RUNTIME.mkdir(parents=True, exist_ok=True)
            write_json(RUNTIME / "settings.json", self.saved)
        except OSError:
            self._append("置顶设置已生效，但未能保存。下次启动时需重新选择。")

    def _add_window_controls(self, window):
        window.attributes("-topmost", self.always_on_top.get())
        row = ttk.Frame(window, padding=(16, 8, 16, 0))
        row.pack(fill="x")
        ttk.Checkbutton(row, text="窗口置顶", variable=self.always_on_top,
                        command=self._toggle_topmost).pack(side="right")

    def _remember_profiles(self):
        if self._current_browsers:
            for browser, widget in zip(self._current_browsers, (self.source_combo, self.target_combo)):
                index = widget.current()
                if 0 <= index < len(self.profiles[browser]):
                    self.profile_choices[browser] = str(self.profiles[browser][index].path)

    def _item_changed(self, name):
        self.item_preferences[name] = self.selected[name].get()

    def _apply_capabilities(self):
        source, target = self.source_browser.get(), self.target_browser.get()
        available = supported_items(source, target)
        for name, widget in self.checkboxes.items():
            enabled = name in available
            self.selected[name].set(self.item_preferences[name] if enabled else False)
            widget.configure(state="normal" if enabled and not self.busy else "disabled")
        same = source == target
        self.start_button.configure(state="disabled" if self.busy or same else "normal")
        self.close_button.configure(state="disabled" if self.busy or same else "normal")
        self.selection_note.set("请选择不同的导出和导入浏览器" if same else
                                "Firefox 暂不支持历史、地址与联系方式" if "Firefox" in (source, target) else "")

    def _direction_changed(self):
        self._remember_profiles()
        source = self.source_browser.get()
        target = self.target_browser.get()
        self.source_label.configure(text=f"导出配置 · {source}")
        self.target_label.configure(text=f"导入配置 · {target}")
        for browser, widget, variable in ((source, self.source_combo, self.source_choice),
                                           (target, self.target_combo, self.target_choice)):
            values = [f"{p.display_name} · {p.path}" for p in self.profiles[browser]]
            widget["values"] = values
            saved = self.profile_choices.get(browser, "Default")
            pick = next((i for i, p in enumerate(self.profiles[browser])
                         if str(p.path) == saved or p.directory == saved), 0)
            variable.set(values[pick] if values else "未找到配置")
        self._current_browsers = (source, target)
        self._apply_capabilities()

    def _profiles(self):
        source = self.source_browser.get()
        target = self.target_browser.get()
        if source == target:
            raise MigrationError("请选择不同的导出和导入浏览器。")
        def selected(browser, combo):
            index = combo.current()
            if index < 0 or not self.profiles[browser]:
                raise MigrationError(f"未找到 {browser} 配置，请先安装并运行浏览器。")
            return self.profiles[browser][index]
        return selected(source, self.source_combo), selected(target, self.target_combo)

    def _append(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", message + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_busy(self, value):
        self.busy = value
        for widget in (self.check_button, self.setup_button, self.close_button, self.start_button, self.restore_button):
            widget.configure(state="disabled" if value else "normal")
        for combo in (self.source_browser_combo, self.target_browser_combo,
                      self.source_combo, self.target_combo, self.mode_combo):
            combo.configure(state="disabled" if value else "readonly")
        self.cancel_button.configure(state="normal" if value else "disabled")
        self._apply_capabilities()
        if value:
            self.progress.start(12)
        else:
            self.progress.stop()

    def _worker(self, job):
        if self.busy:
            return
        self.cancel.clear()
        self._set_busy(True)
        def work():
            try:
                job()
            except Exception as exc:
                self.messages.put({"type": "error", "message": safe_error(exc)})
            finally:
                self.messages.put({"type": "worker_done"})
        threading.Thread(target=work, daemon=True).start()

    def _prompt(self, request):
        ready = threading.Event()
        response = {"answer": "cancel"}
        self.messages.put({"type": "prompt", "request": request, "ready": ready, "response": response})
        while not ready.wait(0.2):
            if self.cancel.is_set():
                return "cancel"
        return response["answer"]

    def _engine(self):
        return Engine(self.messages.put, self._prompt, self.cancel)

    def _start(self):
        try:
            source, target = self._profiles()
            items = [name for name in ITEMS if self.selected[name].get()]
            if not items:
                messagebox.showinfo("请选择数据", "至少勾选一个迁移项目。", parent=self.root)
                return
            private_dir(RUNTIME)
            mode = "bar" if self.bookmarks_mode.get() == "主书签栏比较" else "archive"
            self._remember_profiles()
            self.saved = {"source": source.browser, "target": target.browser, "profiles": self.profile_choices.copy(),
                          "items": [name for name in ITEMS if self.item_preferences[name]],
                          "bookmarks_mode": mode, "always_on_top": self.always_on_top.get()}
            write_json(RUNTIME / "settings.json", self.saved)
            for name in ITEMS:
                self.table.item(name, values=(LABELS[name], "等待" if name in items else "未选择", 0, 0, 0, 0, 0))
            self.report = None
            self._worker(lambda: self._engine().migrate(source, target, items, bookmarks_mode=mode))
        except Exception as exc:
            messagebox.showerror("无法开始", safe_error(exc), parent=self.root)

    def _cancel(self):
        self.cancel.set()
        self.stage.set("正在停止后续步骤；当前数据库事务或已发出的浏览器操作会先结束。")
        self._append("已请求停止后续步骤。")
        if self.prompt_reply:
            self.prompt_reply("cancel")

    def _close_browsers(self):
        try:
            profiles = list(self._profiles())
            self._worker(lambda: self._engine().close_browsers(profiles))
        except Exception as exc:
            messagebox.showerror("无法关闭", safe_error(exc), parent=self.root)

    def _check(self):
        def job():
            info = environment()
            text = f"Python 环境：{info['python_environment']}\nTk：{info['tk']}\n"
            for browser, profiles in info["profiles"].items():
                text += f"{browser}：找到 {len(profiles)} 个配置\n"
            text += "本机通信：" + ("已注册" if info["native_host_registered"] else "尚未注册，请点击扩展设置")
            if info["legacy_export_directories"]:
                text += "\n发现旧版临时导出目录，开始迁移时会清理工具生成的残留文件。"
            self.messages.put({"type": "info", "message": text})
        self._worker(job)

    def _setup(self):
        def job():
            paths = register_host()
            text = "已为当前 Windows 用户注册本机通信。\n在 Edge 和 Chrome 的扩展页面开启开发人员模式，分别加载：\n"
            text += "\n".join(f"{b}：{p}" for b, p in paths.items())
            text += "\n\nFirefox：打开 about:debugging → 此 Firefox → 临时载入附加组件，选择 Firefox 目录的 manifest.json。重启后需重新加载。"
            text += "\n不要交叉加载；注册通信不等于已经安装浏览器扩展。"
            self.messages.put({"type": "info", "message": text})
            for browser in paths:
                if self.profiles[browser] and not (browser == "Firefox" and browser_running("Firefox")):
                    launch(self.profiles[browser][0], EXTENSION_PAGES[browser])
        self._worker(job)

    def _restore(self):
        directory = filedialog.askdirectory(title="选择包含 manifest.json 的备份目录",
                                             initialdir=str(RUNTIME / "backups"), parent=self.root)
        if directory:
            self._worker(lambda: self._engine().restore(Path(directory)))

    def _view_result(self):
        try:
            report = self.report or json.loads((RUNTIME / "last-result.json").read_text(encoding="utf-8"))
            window = tk.Toplevel(self.root)
            window.transient(self.root)
            self._add_window_controls(window)
            window.title("迁移结果")
            window.geometry("740x520")
            text = tk.Text(window, wrap="word", font=("Microsoft YaHei UI", 10), padx=14, pady=14)
            text.pack(fill="both", expand=True)
            text.insert("end", json.dumps(report, ensure_ascii=False, indent=2))
            text.configure(state="disabled")
        except (OSError, ValueError):
            messagebox.showinfo("迁移结果", "还没有迁移结果。", parent=self.root)

    def _selected_result(self, _):
        selected = self.table.selection()
        if self.report and selected:
            result = self.report.get("results", {}).get(selected[0])
            if result and result.get("message"):
                self._append(f"{LABELS[selected[0]]}：{result['message']}")

    def _show_prompt(self, event):
        request = event["request"]
        if request["kind"] in {"bookmark_bars", "bookmark_compare"}:
            def reply(value):
                if event["ready"].is_set():
                    return
                event["response"]["answer"] = value
                event["ready"].set()
                self.prompt_reply = None
                self.prompt_window = None
                dialog.destroy()
            cls = BookmarkCompareDialog if request["kind"] == "bookmark_compare" else BarSelectionDialog
            dialog = cls(self.root, request, reply, window_controls=self._add_window_controls)
            self.prompt_reply, self.prompt_window = reply, dialog
            dialog.protocol("WM_DELETE_WINDOW", lambda: reply("cancel"))
            dialog.grab_set()
            return
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        self.prompt_window = dialog
        kind = request["kind"]
        dialog.title("请先保存未完成的工作" if kind == "close" else "Firefox 扩展连接" if kind == "firefox_connect" else "需要你完成一个步骤")
        dialog.transient(self.root)
        self._add_window_controls(dialog)
        dialog.resizable(False, False)
        box = ttk.Frame(dialog, padding=22)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=request["message"], wraplength=620, justify="left",
                  style="Warning.TLabel" if kind == "close" else "TLabel").pack(anchor="w", pady=(0, 12))
        if kind == "close":
            remaining = request.get("remaining")
            if remaining is not None:
                ttk.Label(box, text="剩余进程：" + "；".join(f"{b} {n}" for b, n in remaining.items())).pack(anchor="w", pady=8)
        if kind == "firefox_connect":
            for label, value in (("所选配置：", request["profile_path"]),
                                 ("临时扩展文件：", request["extension"]),
                                 ("粘贴到 Firefox 连接页的参数：", request["connection"])):
                ttk.Label(box, text=label).pack(anchor="w", pady=(6, 2))
                entry = ttk.Entry(box, width=76)
                entry.insert(0, value)
                entry.configure(state="readonly")
                entry.pack(fill="x")
            def copy_connection():
                self.root.clipboard_clear()
                self.root.clipboard_append(request["connection"])
            ttk.Button(box, text="复制连接参数", command=copy_connection).pack(anchor="w", pady=8)
        buttons = ttk.Frame(box)
        buttons.pack(fill="x", pady=(12, 0))
        def answer(value):
            if event["ready"].is_set():
                return
            event["response"]["answer"] = value
            event["ready"].set()
            self.prompt_reply = None
            self.prompt_window = None
            dialog.destroy()
        self.prompt_reply = answer
        if kind == "close":
            ttk.Button(buttons, text="已保存，强制关闭并继续", command=lambda: answer("close_force")).pack(side="left", padx=(0, 8))
        else:
            ttk.Button(buttons, text="继续", command=lambda: answer("continue")).pack(side="left")
        ttk.Button(buttons, text="取消" if kind == "close" else "取消后续步骤", command=lambda: answer("cancel")).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", lambda: answer("cancel"))
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f"+{x}+{y}")
        dialog.deiconify()
        dialog.grab_set()

    def _pump(self):
        if self.cancel.is_set() and self.prompt_reply:
            self.prompt_reply("cancel")
        while True:
            try:
                event = self.messages.get_nowait()
            except queue.Empty:
                break
            kind = event["type"]
            if kind == "prompt":
                if self.cancel.is_set():
                    event["response"]["answer"] = "cancel"
                    event["ready"].set()
                else:
                    self._show_prompt(event)
            elif kind in {"progress", "error", "info"}:
                self._append(event["message"])
                self.stage.set(event["message"].splitlines()[0])
                if kind == "info":
                    messagebox.showinfo("环境与扩展", event["message"], parent=self.root)
            elif kind == "result":
                self._row_result(event["item"], event["result"])
            elif kind == "finished":
                self.report = event["report"]
                for name, result in self.report["results"].items():
                    self._row_result(name, result)
                if self.report.get("backup"):
                    self._append("备份：" + self.report["backup"])
            elif kind == "restored":
                self.report = event["report"]
                self._append("恢复结果：" + self.report["status"])
            elif kind == "worker_done":
                self._set_busy(False)
                if self.close_requested:
                    self.root.destroy()
                    return
        self.root.after(100, self._pump)

    def _row_result(self, name, result):
        counts = result["counts"]
        values = (LABELS[name], STATUS.get(result["status"], result["status"]))
        values += tuple(counts.get(k, 0) for k in ("added", "updated", "deleted", "skipped", "failed"))
        self.table.item(name, values=values)
        self._append(f"{LABELS[name]}：{result['message']}")

    def _close(self):
        if self.busy:
            if messagebox.askyesno("停止并退出", "是否停止后续步骤并在当前操作结束后退出？", parent=self.root):
                self.close_requested = True
                self._cancel()
        else:
            self.root.destroy()


def run():
    root = tk.Tk()
    App(root)
    root.mainloop()
