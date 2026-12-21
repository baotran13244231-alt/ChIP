<img src="assets/icon.svg" width="64" height="64" alt="">

# ChIP

Created in [T3 Code](https://t3.codes).

## Device Maintenance

Ứng dụng có cửa sổ với nút Liệt kê card, Gia hạn IP nội bộ, Flush DNS cache và Dọn cache được chọn. Mỗi thay đổi đều hiện lệnh hoặc đường dẫn preview rồi hỏi xác nhận. Ứng dụng không đổi IP công cộng do nhà mạng cấp; router có thể cấp lại cùng IP nội bộ.

### Chạy trên Windows

1. Cài Python 3.10 trở lên nếu chạy từ mã nguồn.
2. Nhấp đúp launch-windows.bat để mở GUI.
3. Nút gia hạn IP và Flush DNS sẽ mở hộp thoại UAC riêng. Dọn cache chạy theo hồ sơ hiện tại; đừng mở cả ứng dụng bằng Run as administrator nếu muốn dọn cache hồ sơ người dùng.
4. Nhấp đúp build-windows.bat để build bản EXE. File sẽ xuất hiện tại dist\windows\DeviceMaintenance.exe; sau đó nhấp đúp file này. Có thể chạy trực tiếp .\build-windows.ps1 trong PowerShell.

### Chạy trên Linux

1. Cài Python 3.10 trở lên cùng Tkinter (gói thường tên python3-tk).
2. Mở Terminal tại thư mục dự án và chạy ./launch-linux.sh.
3. Gia hạn DHCP cần tên card Linux, ví dụ enp1s0; bấm Liệt kê card để xem. Thao tác mạng dùng hộp thoại xác thực pkexec; máy cần Polkit.
4. Bấm Dọn cache được chọn để xem thư mục trước khi xóa. Ứng dụng chỉ dọn ~/.cache trên Linux hoặc %LOCALAPPDATA%\D3DSCache trên Windows, giữ lại thư mục gốc và bỏ qua symlink/mount point.
5. Để thêm mục vào menu ứng dụng desktop, chạy python3 install-linux-shortcut.py một lần.
6. Để đóng gói Linux, chạy ./build-linux.sh; đầu ra là dist/linux/DeviceMaintenance.

Các script build tạo virtualenv riêng và cài PyInstaller, nên cần internet lúc build. Build EXE trên Windows và bản Linux trên Linux. Bản đóng gói đi kèm Python nên máy chạy không cần cài Python.

CLI vẫn có sẵn cho người muốn dùng Terminal: python3 -m device_maintenance plan trên Linux hoặc py -3 -m device_maintenance plan trên Windows. Thay đổi qua CLI cần thêm --apply; xóa cache chỉ chạm các thư mục allowlist nêu trên, không đụng đến log, lịch sử trình duyệt, cookie, session, mật khẩu hay mã định danh máy.
