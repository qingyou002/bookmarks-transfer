from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.parse import urlencode

from .backup import Backup, bookmark_files, migration_files, write_json
from .bookmarks import Comparison, StateStore, fingerprint, select_bar
from .bridge import Broker, EXTENSION_IDS, RunLock, host_registered
from .database import merge_autofill, merge_history
from .models import Cancelled, Counts, ITEMS, LABELS, MigrationError, Profile, PROJECT, RUNTIME, Result, supported_items
from .windows import EXTENSION_PAGES, assert_closed, browser_processes, close_browser_processes, launch, private_dir


def safe_error(exc: BaseException) -> str:
    if isinstance(exc, MigrationError):
        return str(exc)
    return f"操作失败（{type(exc).__name__}）。未输出敏感内容，请检查数据库锁、配置和备份。"


class Engine:
    def __init__(self, emit=lambda event: None, prompt=lambda request: "cancel",
                 cancelled: threading.Event | None = None):
        self.emit, self.prompt = emit, prompt
        self.cancelled = cancelled or threading.Event()
        self.broker = None
        self.bridge_info = {}

    def event(self, message: str, **fields):
        self.emit({"type": "progress", "message": message, **fields})

    def check_cancel(self):
        if self.cancelled.is_set():
            raise Cancelled("已停止后续步骤；已完成的迁移仍然保留。")

    def ask(self, kind: str, message: str, **fields):
        self.check_cancel()
        answer = self.prompt({"kind": kind, "message": message, **fields})
        if answer == "cancel":
            self.cancelled.set()
            self.check_cancel()
        return answer

    def close_browsers(self, profiles: list[Profile]):
        browsers = list(dict.fromkeys(p.browser for p in profiles))
        remaining = None
        while True:
            self.check_cancel()
            if not any(browser_processes(browsers).values()):
                assert_closed(*profiles)
                return
            answer = self.ask("close", "请先保存浏览器中未完成的工作！\n确认后将直接强制结束当前 Windows 会话中 " +
                              "、".join(browsers) + " 的所有配置窗口及后台进程，未保存的内容可能丢失。",
                              profiles=[p.to_dict() for p in profiles], remaining=remaining)
            if answer != "close_force":
                raise Cancelled("未确认保存工作，已停止后续步骤。")
            try:
                self.check_cancel()
                self.event("正在强制结束已确认的浏览器进程。")
                remaining = close_browser_processes(browsers, force=True, cancelled=self.cancelled)
                self.check_cancel()
                self.event("剩余进程：" + "；".join(f"{b} {n}" for b, n in remaining.items()))
                assert_closed(*profiles)
                return
            except MigrationError as exc:
                if isinstance(exc, Cancelled):
                    raise
                self.event(str(exc))
                try:
                    remaining = {b: len(pids) for b, pids in browser_processes(browsers).items()}
                except MigrationError:
                    remaining = None

    def prepare_bookmark_bar(self, source: Profile, target: Profile) -> dict:
        for profile in (source, target):
            if self.bridge_info.get(profile.browser, {}).get("bookmarkBarVersion") != 1:
                raise MigrationError(f"请在 {profile.browser} 的扩展页面重新加载本工具 0.3.0 扩展，然后重试主书签栏比较。")
        left = self.broker.rpc(source.browser, "bookmarks_bar_export")
        right = self.broker.rpc(target.browser, "bookmarks_bar_export")
        if not left.get("bars") or not right.get("bars"):
            raise MigrationError("没有找到双方可识别的主书签栏，未开始迁移。")
        if len(left["bars"]) > 1 or len(right["bars"]) > 1:
            answer = self.ask("bookmark_bars", "请选择本次比较的来源和目标书签栏。",
                              source_bars=left["bars"], target_bars=right["bars"],
                              source_browser=source.browser, target_browser=target.browser)
            if not isinstance(answer, dict):
                raise MigrationError("未选择参与比较的书签栏。")
        else:
            answer = {"source": left["bars"][0]["id"], "target": right["bars"][0]["id"]}
        source_bar, target_bar = select_bar(left, answer["source"]), select_bar(right, answer["target"])
        store = StateStore(RUNTIME / "bookmark-state")
        key = store.key(source, target, source_bar["id"], target_bar["id"])
        state = store.read(key)
        comparison = Comparison(source_bar, target_bar, source.key, target.key, state, target_browser=target.browser)
        decision = self.ask("bookmark_compare", "选择整栏基准，再设置需要保留的逐项例外。应用只修改目标主书签栏。",
                            comparison=comparison, source_browser=source.browser, target_browser=target.browser)
        if not isinstance(decision, dict):
            raise MigrationError("尚未确认书签栏差异，未开始迁移。")
        return {"comparison": comparison, "plan": comparison.resolve(decision),
                "store": store, "key": key, "before": state}

    def apply_bookmark_bar(self, source: Profile, target: Profile, prepared: dict) -> Result:
        comparison, plan = prepared["comparison"], prepared["plan"]
        for profile, before in ((source, comparison.source), (target, comparison.target)):
            current = select_bar(self.broker.rpc(profile.browser, "bookmarks_bar_export"), before["id"])
            if fingerprint(current) != fingerprint(before):
                return Result("failed", Counts(failed=1), "书签栏在确认后发生变化，未写入；请重新比较后迁移。")
        response = self.broker.rpc(target.browser, "bookmarks_bar_apply", plan)
        counts = Counts(**response["counts"])
        if not response.get("complete") or counts.failed:
            message = ("书签栏在执行前发生变化，未写入；请重新比较。" if response.get("reason") == "stale-snapshot"
                       else "书签栏部分操作未完成，比较基线未更新；请重新比较或恢复备份。")
            return Result("partial" if counts.added or counts.updated or counts.deleted else "failed", counts, message)
        try:
            prepared["store"].write(prepared["key"], comparison.state_after(response["bar"], response["nodeIds"]))
        except Exception as exc:
            counts.failed += 1
            return Result("partial", counts, "目标书签栏已更新，但比较状态保存失败；请恢复备份或重新比较。" + safe_error(exc))
        return Result("success", counts, "已按确认的选择更新目标主书签栏。")

    def open_bridges(self, profiles: list[Profile]):
        if not host_registered([p.browser for p in profiles]):
            raise MigrationError("尚未注册本机通信，请先点击“扩展设置”或执行 setup 命令。")
        if self.broker is None:
            firefox = next((p for p in profiles if p.browser == "Firefox"), None)
            if firefox is not None:
                # Start the selected profile in an isolated instance, never reuse another profile's window.
                self.close_browsers([firefox])
            self.broker = Broker(profiles, self.cancelled)
        for profile in profiles:
            query = urlencode({"session": self.broker.run, "profile": profile.connection_id})
            if profile.browser == "Firefox":
                launch(profile, EXTENSION_PAGES["Firefox"])
                self.ask("firefox_connect",
                         "请在所选 Firefox 配置中打开 about:debugging → 此 Firefox，加载下方 manifest.json。\n"
                         "浏览器重启后需要重新加载临时扩展。点击扩展图标打开连接页，将下方连接参数粘贴到页面，点击连接。\n"
                         "请核对当前配置路径，连接后保持页面打开，再点击继续；页面可重新连接。",
                         extension=str(PROJECT / "extensions/firefox/manifest.json"),
                         profile_path=str(profile.path), connection=query)
            else:
                launch(profile, f"chrome-extension://{EXTENSION_IDS[profile.browser]}/bridge.html?{query}")
        self.event("等待扩展连接，请保持浏览器连接页面打开。")
        while True:
            try:
                self.broker.wait_ready([p.browser for p in profiles])
                break
            except Cancelled:
                raise
            except MigrationError:
                firefox = next((p for p in profiles if p.browser == "Firefox"), None)
                if firefox is None:
                    raise
                self.ask("firefox_connect", "扩展连接超时。请确认双方扩展已加载；Firefox 可重新加载临时扩展并在连接页重试。\n"
                         "完成连接后点击继续重试等待，或取消后续步骤。",
                         extension=str(PROJECT / "extensions/firefox/manifest.json"), profile_path=str(firefox.path),
                         connection=urlencode({"session": self.broker.run, "profile": firefox.connection_id}))
        firefox_involved = any(p.browser == "Firefox" for p in profiles)
        for profile in profiles:
            self.bridge_info[profile.browser] = self.broker.rpc(profile.browser, "ping")
            if firefox_involved and self.bridge_info[profile.browser].get("crossBrowserVersion") != 1:
                raise MigrationError(f"请重新加载 {profile.browser} 的 0.3.0 扩展后重试 Firefox 互传。")

    def _cleanup_stale(self):
        tmp = RUNTIME / "tmp"
        if not tmp.is_dir():
            return
        private_dir(tmp)
        # Remove only flat, tool-owned exports left by versions with password migration.
        for directory in tmp.glob("run-*"):
            if directory.is_dir() and not directory.is_symlink():
                for path in directory.iterdir():
                    if path.is_file() and path.suffix.casefold() in {".csv", ".tmp"}:
                        path.unlink()
                if not any(directory.iterdir()):
                    directory.rmdir()

    def migrate(self, source: Profile, target: Profile, items: list[str], *, bookmarks_mode="bar") -> dict:
        if source.browser == target.browser:
            raise MigrationError("请选择不同的源浏览器和目标浏览器。")
        if not items or not set(items) <= set(ITEMS):
            raise MigrationError("至少选择一个有效迁移项目。")
        if not set(items) <= set(supported_items(source.browser, target.browser)):
            raise MigrationError("Firefox 本版仅支持收藏夹和 Cookie 互传，暂不支持历史、地址与联系方式。")
        if bookmarks_mode not in {"bar", "archive"}:
            raise MigrationError("收藏夹模式不受支持。")
        report = {"version": 2, "direction": f"{source.browser} → {target.browser}", "bookmarks_mode": bookmarks_mode,
                  "results": {name: Result().to_dict() for name in items}, "backup": None}
        results = {name: Result() for name in items}
        backup = None
        snapshots = {}
        with RunLock():
            self._cleanup_stale()
            try:
                self.check_cancel()
                self.event(f"准备 {source.browser} → {target.browser}。")
                online = {"bookmarks", "cookies"} & set(items)
                if online:
                    self.open_bridges([source, target])
                    if "bookmarks" in items:
                        if bookmarks_mode == "bar":
                            snapshots["bar"] = self.prepare_bookmark_bar(source, target)
                        else:
                            snapshots["bookmarks"] = self.broker.rpc(source.browser, "bookmarks_export")
                        snapshots["mappings"] = self.broker.rpc(target.browser, "mappings_export")
                    if "cookies" in items:
                        exported = self.broker.rpc(source.browser, "cookies_export")
                        snapshots["source_cookies"] = exported["cookies"]
                        snapshots["cookie_unsupported"] = exported.get("unsupported", 0)
                        snapshots["target_cookies"] = self.broker.rpc(target.browser, "cookies_export")["cookies"]
                    self.broker.disconnect()
                self.close_browsers([source, target])
                self.check_cancel()
                files = migration_files(target.browser, items)
                self.event("正在备份目标数据。")
                backup = Backup.create(target, files, guard=lambda: assert_closed(source, target))
                report["backup"] = str(backup.directory)
                backup.manifest["direction"] = report["direction"]
                if "mappings" in snapshots:
                    backup.manifest["bookmark_mappings"] = snapshots["mappings"].get("bookmarkMappings", {})
                if "bookmarks" in items:
                    backup.manifest["bookmark_bar_states"] = StateStore(RUNTIME / "bookmark-state").for_profile(target.key)
                backup.save()
                if "cookies" in items:
                    backup.save_cookies(snapshots["target_cookies"], snapshots["source_cookies"])
                for name, merger, file in (("history", merge_history, "History"),
                                            ("autofill", merge_autofill, "Web Data")):
                    if name not in items:
                        continue
                    self.check_cancel()
                    self.event(f"正在合并{LABELS[name]}。", item=name)
                    try:
                        results[name].counts = merger(source.path / file, target.path / file,
                                                     guard=lambda: assert_closed(source, target))
                        results[name].status = "partial" if results[name].counts.failed else "success"
                        results[name].message = ("部分地址包含不支持的字段，已跳过这些地址。" if
                                                 results[name].counts.failed else "已合并；重复运行不会重复导入。")
                    except Exception as exc:
                        results[name] = Result("failed", Counts(failed=1), safe_error(exc))
                    self.emit({"type": "result", "item": name, "result": results[name].to_dict()})
                if online:
                    self.check_cancel()
                    self.open_bridges([source, target])
                    for name, operation, payload in (
                        ("bookmarks", "bookmarks_import", {**snapshots.get("bookmarks", {}),
                          "namespace": source.key, "sourceBrowser": source.browser}),
                        ("cookies", "cookies_import", {"cookies": snapshots.get("source_cookies", [])}),
                    ):
                        if name not in items:
                            continue
                        self.check_cancel()
                        self.event(f"正在合并{LABELS[name]}。", item=name)
                        try:
                            if name == "bookmarks" and bookmarks_mode == "bar":
                                results[name] = self.apply_bookmark_bar(source, target, snapshots["bar"])
                            else:
                                response = self.broker.rpc(target.browser, operation, payload)
                                counts = Counts(**response["counts"])
                                if name == "cookies":
                                    unsupported = snapshots.get("cookie_unsupported", 0)
                                    counts.skipped += unsupported
                                    counts.failed += unsupported
                                results[name] = Result("partial" if counts.failed else "success", counts,
                                                       "已处理；不兼容的 Cookie 会跳过并计入失败，网站是否保持登录请在浏览器中验证。" if
                                                       name == "cookies" else "已合并到来源浏览器专用目录。")
                        except Exception as exc:
                            results[name] = Result("failed", Counts(failed=1), safe_error(exc))
                        self.emit({"type": "result", "item": name, "result": results[name].to_dict()})
                else:
                    launch(source)
                    launch(target)
                self.event("迁移流程结束，请查看各项目结果。")
            except Cancelled as exc:
                report["message"] = str(exc)
                for name in items:
                    if results[name].status == "pending":
                        results[name] = Result("cancelled", message="未执行。")
                self.event(str(exc))
            except Exception as exc:
                report["message"] = safe_error(exc)
                for name in items:
                    if results[name].status == "pending":
                        results[name] = Result("failed", Counts(failed=1), safe_error(exc))
                self.event(report["message"])
            finally:
                if self.broker:
                    self.broker.close()
                    self.broker = None
                report["results"] = {name: results[name].to_dict() for name in items}
                report_file = RUNTIME / "last-result.json"
                write_json(report_file, report)
                if backup:
                    write_json(backup.directory / "result.json", report)
                self.emit({"type": "finished", "report": report})
        return report

    def restore(self, directory: Path) -> dict:
        with RunLock():
            backup = Backup.load(directory)
            target = Profile.from_dict(backup.manifest["target"])
            extra = (" Firefox 收藏夹与历史共用 places.sqlite，恢复该文件也会撤回备份后的相关历史变化。"
                     if target.browser == "Firefox" and "places.sqlite" in backup.manifest["files"] else "")
            if {"Login Data", "Login Data For Account", "logins.json", "key4.db"} & set(backup.manifest["files"]):
                extra += " 此旧版备份包含密码文件，恢复时也会回退这些文件。"
            self.ask("restore", "将恢复此备份中的目标本地数据；备份之后的相关修改会被撤回。当前数据会先另存备份。"
                     " 已同步到云端的修改不能保证撤销。" + extra, target=target.to_dict(), directory=str(directory))
            cookies = backup.read_cookies()  # Check DPAPI before any changes.
            restore_bookmarks = bool(set(bookmark_files(target.browser)) & set(backup.manifest["files"]))
            bar_states = backup.manifest.get("bookmark_bar_states", {})
            store = StateStore(RUNTIME / "bookmark-state")
            if restore_bookmarks:
                store.validate_profile_states(target.key, bar_states)
                current_states = store.for_profile(target.key)
            if (cookies is not None or "bookmark_mappings" in backup.manifest) and not host_registered([target.browser]):
                raise MigrationError("恢复此备份需要扩展通信，请先完成扩展设置。尚未恢复文件。")
            self.close_browsers([target])
            self.check_cancel()
            self.event("正在恢复目标本地文件。")
            rollback = backup.restore_files(guard=lambda: assert_closed(target),
                                            extra_manifest={"bookmark_bar_states": current_states} if restore_bookmarks else None)
            report = {"restored": str(directory), "target": target.browser, "status": "success"}
            try:
                if restore_bookmarks:
                    store.restore_profile(target.key, bar_states)
                if cookies is not None or "bookmark_mappings" in backup.manifest:
                    self.open_bridges([target])
                    if "bookmark_mappings" in backup.manifest:
                        self.broker.rpc(target.browser, "mappings_restore",
                                        {"bookmarkMappings": backup.manifest["bookmark_mappings"]})
                    if cookies is not None:
                        response = self.broker.rpc(target.browser, "cookies_restore", cookies)
                        report["cookies"] = response["counts"]
                        if response["counts"]["failed"]:
                            report["status"] = "partial"
                else:
                    launch(target)
                self.event("恢复流程结束。")
            except Exception as exc:
                report["status"] = "partial"
                report["message"] = "本地文件已恢复，但比较状态或扩展阶段未全部完成：" + safe_error(exc)
            finally:
                if self.broker:
                    self.broker.close()
                    self.broker = None
            write_json(RUNTIME / "last-result.json", report)
            self.emit({"type": "restored", "report": report})
            return report
