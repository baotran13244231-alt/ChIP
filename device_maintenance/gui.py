from __future__ import annotations

import os
import queue
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from .cache_ops import clear_target, get_cache_targets
from .network_ops import (
    build_dns_flush_command,
    build_interfaces_command,
    build_renew_command,
    format_command,
    normalized_platform,
)


class MaintenanceWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.os_name = normalized_platform()
        self.log_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.action_buttons: list[ttk.Button] = []

        root.title("Device Maintenance")
        root.minsize(620, 480)
        root.geometry("700x560")

        outer = ttk.Frame(root, padding=20)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Chăm sóc mạng và cache", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="Gia hạn DHCP chỉ yêu cầu IP nội bộ mới; router có thể cấp lại IP cũ. IP công cộng không được đổi ở đây.",
            wraplength=650,
        ).pack(anchor="w", pady=(6, 16))

        interface_row = ttk.Frame(outer)
        interface_row.pack(fill="x", pady=(0, 12))
        ttk.Label(interface_row, text="Tên card mạng:").pack(side="left")
        self.interface = tk.StringVar()
        self.interface_entry = ttk.Entry(interface_row, textvariable=self.interface)
        self.interface_entry.pack(side="left", fill="x", expand=True, padx=(8, 8))
        refresh_button = ttk.Button(interface_row, text="Liệt kê card", command=self.list_interfaces)
        refresh_button.pack(side="right")

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(0, 14))
        actions = [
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
        self.log = tk.Text(log_frame, height=14, wrap="word", state="disabled")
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
        root.after(100, self._poll_logs)

    def _append(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _poll_logs(self) -> None:
        while True:
            try:
                message = self.log_queue.get_nowait()
            except queue.Empty:
                break
            kind, value = message
            if kind == "text":
                self._append(value)
            elif kind == "ready":
                self._set_busy(False, "Sẵn sàng")
        self.root.after(100, self._poll_logs)

    def _set_busy(self, busy: bool, status: str) -> None:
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

        if self.os_name == "windows" and not self._is_windows_admin():
            self._launch_windows_elevated(command, label)
            return

        elevated_command = command
        if self.os_name == "linux" and os.geteuid() != 0:
            pkexec = shutil.which("pkexec")
            if not pkexec:
                messagebox.showerror("Thiếu pkexec", "Máy Linux không có pkexec. Cài polkit hoặc chạy thao tác này từ CLI.", parent=self.root)
                return
            elevated_command = [pkexec, *command]
        self._set_busy(True, "Đang chạy...")

        def worker() -> None:
            try:
                result = subprocess.run(elevated_command, capture_output=True, text=True, check=False, timeout=180)
                if result.stdout.strip():
                    self.log_queue.put(("text", result.stdout.rstrip()))
                if result.stderr.strip():
                    self.log_queue.put(("text", result.stderr.rstrip()))
                self.log_queue.put(("text", f"Hoàn tất, mã thoát {result.returncode}."))
            except (OSError, subprocess.TimeoutExpired) as error:
                self.log_queue.put(("text", f"Lỗi: {error}"))
            finally:
                self.log_queue.put(("ready", ""))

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
                self.log_queue.put(("ready", ""))

        threading.Thread(target=worker, daemon=True).start()

    def renew_dhcp(self) -> None:
        interface = self.interface.get().strip()
        if self.os_name == "linux" and not interface:
            messagebox.showwarning("Thiếu tên card", "Chọn hoặc nhập tên card mạng Linux trước.", parent=self.root)
            return
        try:
            command = build_renew_command(self.os_name, interface or None)
        except (FileNotFoundError, RuntimeError, ValueError) as error:
            messagebox.showerror("Không thể chuẩn bị lệnh", str(error), parent=self.root)
            return
        self._run_system_command(
            command,
            "Gia hạn DHCP",
            "Router có thể cấp lại cùng IP. Tác vụ này chỉ xin IP nội bộ mới.",
        )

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
                "Để tránh xóa cache nhầm hồ sơ, hãy đóng ứng dụng rồi mở lại bình thường, không chọn Run as administrator.",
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
        if not messagebox.askyesno(
            "Dọn cache người dùng",
            f"{preview}\n\nChỉ nội dung cache trong các đường dẫn trên sẽ bị xóa. Tiếp tục?",
            parent=self.root,
        ):
            return

        self._set_busy(True, "Đang dọn cache...")

        def worker() -> None:
            successful = True
            for target in targets:
                if not clear_target(
                    target,
                    apply=True,
                    output=lambda text: self.log_queue.put(("text", text)),
                ):
                    successful = False
            self.log_queue.put(("text", "Dọn cache hoàn tất." if successful else "Dọn cache hoàn tất nhưng có lỗi."))
            self.log_queue.put(("ready", ""))

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _is_windows_admin() -> bool:
        try:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False

    def _launch_windows_elevated(self, command: list[str], label: str) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            shell_execute = ctypes.windll.shell32.ShellExecuteW
            shell_execute.argtypes = [
                wintypes.HWND,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                wintypes.LPCWSTR,
                ctypes.c_int,
            ]
            shell_execute.restype = ctypes.c_void_p
            parameters = subprocess.list2cmdline(command[1:])
            result = shell_execute(None, "runas", command[0], parameters or None, None, 1)
        except (AttributeError, OSError, TypeError) as error:
            messagebox.showerror("Không thể mở UAC", str(error), parent=self.root)
            return

        code = int(result or 0)
        if code <= 32:
            messagebox.showerror(
                "Không chạy được lệnh mạng",
                f"Windows không khởi chạy được lệnh (mã {code}). Có thể hộp thoại UAC đã bị hủy.",
                parent=self.root,
            )
            return
        self._append(f"Đã gửi {label} qua UAC. Kết quả hiện trong cửa sổ lệnh Windows.")


def main() -> int:
    root = tk.Tk()
    MaintenanceWindow(root)
    root.mainloop()
    return 0
