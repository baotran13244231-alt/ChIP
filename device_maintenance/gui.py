from __future__ import annotations

import os
import queue
import shutil
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from .cache_ops import clear_target, get_cache_targets
from .network_ops import (
    build_dns_flush_command,
    build_interfaces_command,
    build_repair_command,
    build_renew_command,
    format_command,
    normalized_platform,
)
from .network_status import NetworkAdapter, collect_network_status
from .privileges import run_windows_elevated


class MaintenanceWindow:
    monitor_interval_ms = 15_000

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.os_name = normalized_platform()
        self.log_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.action_buttons: list[ttk.Button] = []
        self.adapters: tuple[NetworkAdapter, ...] = ()
        self.selected_adapter = tk.StringVar()
        self.monitor_enabled = tk.BooleanVar(value=False)
        self._closed = False
        self._status_request_in_flight = False
        self._action_in_flight = False
        self._monitor_after_id: str | None = None
        self._last_observed_ips: dict[str, tuple[str, ...]] | None = None

        root.title("Device Maintenance")
        root.minsize(700, 560)
        root.geometry("860x720")
        root.protocol("WM_DELETE_WINDOW", self._close)

        outer = ttk.Frame(root, padding=20)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Chăm sóc mạng và cache", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="Theo dõi IPv4, gateway và DNS của card mạng. DHCP chỉ xin IP nội bộ; IP công cộng do router/nhà mạng quyết định.",
            wraplength=800,
        ).pack(anchor="w", pady=(6, 14))

        network_box = ttk.LabelFrame(outer, text="Card mạng và trạng thái hiện tại", padding=10)
        network_box.pack(fill="x", pady=(0, 12))
        selector_row = ttk.Frame(network_box)
        selector_row.pack(fill="x")
        ttk.Label(selector_row, text="Card đang chọn:").pack(side="left")
        self.adapter_combo = ttk.Combobox(selector_row, state="readonly", textvariable=self.selected_adapter)
        self.adapter_combo.pack(side="left", fill="x", expand=True, padx=(8, 8))
        self.adapter_combo.bind("<<ComboboxSelected>>", self._combo_selection_changed)
        refresh_button = ttk.Button(selector_row, text="Đọc lại", command=self.refresh_status)
        refresh_button.pack(side="right")
        self.status_table = ttk.Treeview(
            network_box,
            columns=("state", "ipv4", "ipv6", "gateway", "dns"),
            show="headings",
            height=4,
        )
        for column, heading, width in (
            ("state", "Trạng thái", 100),
            ("ipv4", "IPv4", 125),
            ("ipv6", "IPv6", 165),
            ("gateway", "Gateway", 135),
            ("dns", "DNS", 190),
        ):
            self.status_table.heading(column, text=heading)
            self.status_table.column(column, width=width, anchor="w")
        self.status_table.pack(fill="x", pady=(10, 0))
        self.status_table.bind("<<TreeviewSelect>>", self._table_selection_changed)
        monitor_row = ttk.Frame(network_box)
        monitor_row.pack(fill="x", pady=(8, 0))
        ttk.Checkbutton(
            monitor_row,
            text="Tự theo dõi mỗi 15 giây (chỉ đọc)",
            variable=self.monitor_enabled,
            command=self._monitor_toggled,
        ).pack(side="left")
        self.last_status = tk.StringVar(value="Chưa đọc trạng thái")
        ttk.Label(monitor_row, textvariable=self.last_status).pack(side="right")

        interface_row = ttk.Frame(outer)
        interface_row.pack(fill="x", pady=(0, 12))
        ttk.Label(interface_row, text="Tên card để thao tác:").pack(side="left")
        self.interface = tk.StringVar()
        self.interface_entry = ttk.Entry(interface_row, textvariable=self.interface)
        self.interface_entry.pack(side="left", fill="x", expand=True, padx=(8, 8))
        list_button = ttk.Button(interface_row, text="Liệt kê card (CLI)", command=self.list_interfaces)
        list_button.pack(side="right")

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(0, 14))
        actions = [
            ("Phục hồi mạng", self.repair_network),
            ("Gia hạn IP nội bộ", self.renew_dhcp),
            ("Flush DNS cache", self.flush_dns),
            ("Dọn cache được chọn", self.clear_caches),
        ]
        for label, callback in actions:
            button = ttk.Button(buttons, text=label, command=callback)
            button.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self.action_buttons.append(button)

        ttk.Label(outer, text="Kết quả và preview:").pack(anchor="w")
        log_frame = ttk.Frame(outer)
        log_frame.pack(fill="both", expand=True, pady=(6, 0))
        self.log = tk.Text(log_frame, height=12, wrap="word", state="disabled")
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scrollbar.set)
        self.log.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.status = tk.StringVar(value="Sẵn sàng")
        ttk.Label(outer, textvariable=self.status).pack(anchor="w", pady=(8, 0))
        if self.os_name == "linux":
            self._append("Thao tác mạng sẽ mở hộp thoại xác thực hệ thống bằng pkexec.")
            self._append("Dọn cache chạy dưới tài khoản hiện tại.")
        else:
            self._append("Thao tác mạng sẽ yêu cầu UAC riêng; dọn cache chạy dưới tài khoản hiện tại.")
        self._append("Trạng thái mạng chỉ đọc; không tự đổi IP hoặc gửi dữ liệu ra ngoài.")
        root.after(100, self._poll_logs)
        self.refresh_status()

    def _append(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _poll_logs(self) -> None:
        while True:
            try:
                kind, value = self.log_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "text":
                self._append(str(value))
            elif kind == "status":
                self._apply_adapters(value if isinstance(value, tuple) else ())
            elif kind == "refresh":
                self.refresh_status(background=True)
            elif kind == "ready":
                if value == "status":
                    self._status_request_in_flight = False
                    if not self._action_in_flight:
                        self.status.set("Sẵn sàng")
                elif value == "action":
                    self._set_busy(False, "Sẵn sàng")
        if not self._closed:
            self.root.after(100, self._poll_logs)

    def _set_busy(self, busy: bool, status: str) -> None:
        self._action_in_flight = busy
        for button in self.action_buttons:
            button.configure(state="disabled" if busy else "normal")
        self.status.set(status)

    def _run_system_command(self, command: list[str], label: str, detail: str = "") -> None:
        preview = format_command(command)
        confirmation = f"{label}\nLệnh: {preview}"
        if detail:
            confirmation += f"\n\n{detail}"
        confirmation += "\n\nTiếp tục?"
        if not messagebox.askyesno("Xác nhận thao tác", confirmation, parent=self.root):
            return
        self._append(f"PREVIEW {label}: {preview}")
        self._set_busy(True, "Đang chạy...")

        def worker() -> None:
            try:
                if self.os_name == "windows" and not self._is_windows_admin():
                    return_code = run_windows_elevated(command)
                else:
                    elevated = command
                    if self.os_name == "linux" and os.geteuid() != 0:
                        pkexec = shutil.which("pkexec")
                        if not pkexec:
                            raise RuntimeError("Máy Linux không có pkexec; hãy cài Polkit hoặc dùng CLI với quyền phù hợp.")
                        elevated = [pkexec, *command]
                    result = subprocess.run(elevated, capture_output=True, text=True, check=False, timeout=180)
                    if result.stdout.strip():
                        self.log_queue.put(("text", result.stdout.rstrip()))
                    if result.stderr.strip():
                        self.log_queue.put(("text", result.stderr.rstrip()))
                    return_code = result.returncode
                self.log_queue.put(("text", f"{label}: hoàn tất, mã thoát {return_code}."))
                self.log_queue.put(("refresh", ""))
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                self.log_queue.put(("text", f"{label}: lỗi: {error}"))
            finally:
                self.log_queue.put(("ready", "action"))

        threading.Thread(target=worker, daemon=True).start()

    def list_interfaces(self) -> None:
        command = build_interfaces_command(self.os_name)
        self._append(f"Interfaces: {format_command(command)}")
        self._set_busy(True, "Đang đọc danh sách card...")

        def worker() -> None:
            try:
                result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=15)
                output = result.stdout or result.stderr or f"Command exited with status {result.returncode}."
                self.log_queue.put(("text", output.rstrip()))
            except (OSError, subprocess.TimeoutExpired) as error:
                self.log_queue.put(("text", f"Lỗi: {error}"))
            finally:
                self.log_queue.put(("ready", "action"))

        threading.Thread(target=worker, daemon=True).start()

    def refresh_status(self, background: bool = False) -> None:
        if self._status_request_in_flight:
            return
        self._status_request_in_flight = True
        if not background:
            self.status.set("Đang đọc trạng thái mạng...")

        def worker() -> None:
            try:
                adapters = collect_network_status(self.os_name)
                self.log_queue.put(("status", adapters))
                self.log_queue.put(("text", self._status_summary(adapters)))
            except (OSError, RuntimeError, ValueError) as error:
                self.log_queue.put(("text", f"Không đọc được trạng thái mạng: {error}"))
            finally:
                self.log_queue.put(("ready", "status"))

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _status_summary(adapters: tuple[NetworkAdapter, ...]) -> str:
        if not adapters:
            return "Không tìm thấy card mạng."
        return "Đã đọc: " + "; ".join(
            f"{item.name} IPv4={','.join(item.ipv4) or '-'} gateway={','.join(item.gateways) or '-'}"
            for item in adapters
        )

    def _apply_adapters(self, adapters: tuple[NetworkAdapter, ...]) -> None:
        previous = self.selected_adapter.get()
        self.adapters = adapters
        names = [adapter.name for adapter in adapters]
        self.adapter_combo.configure(values=names)
        if previous in names:
            selected = previous
        else:
            preferred = next(
                (item.name for item in adapters if item.gateways and item.ipv4 and item.state.casefold() in {"up", "connected"}),
                None,
            )
            preferred = preferred or next((item.name for item in adapters if item.ipv4 and item.state.casefold() in {"up", "connected"}), None)
            selected = preferred or (names[0] if names else "")
        self.selected_adapter.set(selected)
        if selected:
            self.interface.set(selected)
        for item in self.status_table.get_children():
            self.status_table.delete(item)
        for adapter in adapters:
            self.status_table.insert(
                "", "end", iid=adapter.name,
                values=(adapter.state, ", ".join(adapter.ipv4) or "-", ", ".join(adapter.ipv6) or "-", ", ".join(adapter.gateways) or "-", ", ".join(adapter.dns_servers) or "-"),
            )
        current_ips = {adapter.name: (*adapter.ipv4, *adapter.ipv6) for adapter in adapters}
        if self.monitor_enabled.get() and self._last_observed_ips is not None:
            for name in sorted(set(self._last_observed_ips) | set(current_ips), key=str.casefold):
                before = self._last_observed_ips.get(name, ())
                after = current_ips.get(name, ())
                if before != after:
                    self._append(
                        f"[{datetime.now().strftime('%H:%M:%S')}] IP của {name} thay đổi: "
                        f"{', '.join(before) or '-'} → {', '.join(after) or '-'}"
                    )
        self._last_observed_ips = current_ips
        self.last_status.set("Cập nhật xong")

    def _table_selection_changed(self, _event: object) -> None:
        selected = self.status_table.selection()
        if selected:
            self.selected_adapter.set(selected[0])
            self.interface.set(selected[0])

    def _combo_selection_changed(self, _event: object) -> None:
        selected = self.selected_adapter.get().strip()
        if selected:
            self.interface.set(selected)

    def _monitor_toggled(self) -> None:
        if self.monitor_enabled.get():
            self._append("Đã bật theo dõi trạng thái mạng chỉ đọc.")
            self._schedule_monitor()
        else:
            if self._monitor_after_id is not None:
                self.root.after_cancel(self._monitor_after_id)
                self._monitor_after_id = None
            self._append("Đã tắt theo dõi trạng thái mạng.")

    def _schedule_monitor(self) -> None:
        if self._closed:
            return
        if self.monitor_enabled.get():
            self.refresh_status(background=True)
            self._monitor_after_id = self.root.after(self.monitor_interval_ms, self._schedule_monitor)

    def repair_network(self) -> None:
        self._run_renew_or_repair(repair=True)

    def renew_dhcp(self) -> None:
        self._run_renew_or_repair(repair=False)

    def _run_renew_or_repair(self, repair: bool) -> None:
        interface = self.interface.get().strip() or self.selected_adapter.get().strip()
        if not interface:
            messagebox.showwarning("Chưa chọn card", "Hãy chọn card mạng trước.", parent=self.root)
            return
        try:
            command = build_repair_command(self.os_name, interface) if repair else build_renew_command(self.os_name, interface)
        except (FileNotFoundError, RuntimeError, ValueError) as error:
            messagebox.showerror("Không thể chuẩn bị lệnh", str(error), parent=self.root)
            return
        label = "Phục hồi mạng (DHCP + DNS)" if repair else "Gia hạn DHCP"
        detail = "Gia hạn DHCP rồi flush DNS; router có thể cấp lại cùng IP nội bộ." if repair else "Router có thể cấp lại cùng IP nội bộ."
        self._run_system_command(command, label, detail)

    def flush_dns(self) -> None:
        try:
            command = build_dns_flush_command(self.os_name)
        except (FileNotFoundError, RuntimeError, ValueError) as error:
            messagebox.showerror("Không thể chuẩn bị lệnh", str(error), parent=self.root)
            return
        self._run_system_command(command, "Flush DNS cache")

    def clear_caches(self) -> None:
        if self.os_name == "windows" and self._is_windows_admin():
            messagebox.showwarning(
                "Mở ứng dụng dưới tài khoản thường",
                "Đóng ứng dụng rồi mở lại bình thường để dọn cache đúng hồ sơ người dùng.",
                parent=self.root,
            )
            return
        try:
            targets = get_cache_targets()
        except (RuntimeError, ValueError) as error:
            messagebox.showerror("Không thể đọc cache", str(error), parent=self.root)
            return
        preview_lines: list[str] = []
        for target in targets:
            clear_target(target, apply=False, output=preview_lines.append)
        preview = "\n".join(preview_lines) or "Không có thư mục cache được chọn."
        if not messagebox.askyesno("Dọn cache người dùng", f"{preview}\n\nTiếp tục?", parent=self.root):
            return
        self._set_busy(True, "Đang dọn cache...")

        def worker() -> None:
            successful = True
            for target in targets:
                if not clear_target(target, apply=True, output=lambda text: self.log_queue.put(("text", text))):
                    successful = False
            self.log_queue.put(("text", "Dọn cache hoàn tất." if successful else "Dọn cache hoàn tất nhưng có lỗi."))
            self.log_queue.put(("ready", "action"))

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _is_windows_admin() -> bool:
        try:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False

    def _close(self) -> None:
        self._closed = True
        if self._monitor_after_id is not None:
            self.root.after_cancel(self._monitor_after_id)
            self._monitor_after_id = None
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    MaintenanceWindow(root)
    root.mainloop()
    return 0
