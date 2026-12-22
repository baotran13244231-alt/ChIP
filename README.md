<img src="assets/icon.svg" width="64" height="64" alt="">

# ChIP

Created in [T3 Code](https://t3.codes).

## Device Maintenance

Ứng dụng hiển thị IPv4/IPv6, gateway và DNS theo card; có thể tự cập nhật trạng thái mỗi 15 giây và ghi lại IP khi nó thay đổi. Trên Linux, DNS lấy theo từng liên kết từ resolvectl nếu có; nếu không, DNS hệ thống trong resolv.conf chỉ hiện ở card có default route. Nút Phục hồi mạng xin gia hạn DHCP trên card đã chọn rồi flush DNS cache; người dùng xem lệnh và xác nhận một lần. Có thêm nút riêng để gia hạn DHCP, flush DNS hoặc dọn các cache đã chọn.

Gia hạn DHCP chỉ xin một địa chỉ IP nội bộ mới, và router có thể cấp lại IP cũ. Ứng dụng không điều khiển IP công cộng của router/nhà mạng; theo dõi IP cũng không tự ngắt hoặc đổi kết nối.

### Chạy trên Windows

1. Cài Python 3.10 trở lên nếu chạy từ mã nguồn.
2. Nhấp đúp launch-windows.bat để mở GUI.
3. Chọn card đang kết nối rồi bấm Phục hồi mạng; xác nhận trong hộp thoại trước khi lệnh chạy. UAC chỉ áp dụng cho lệnh mạng. Dọn cache chạy theo hồ sơ hiện tại; đừng mở cả ứng dụng bằng Run as administrator nếu muốn dọn cache hồ sơ người dùng.
4. Nhấp đúp build-windows.bat để build bản EXE. File sẽ xuất hiện tại dist\windows\DeviceMaintenance.exe; sau đó nhấp đúp file này. Có thể chạy trực tiếp .\build-windows.ps1 trong PowerShell.

### Chạy trên Linux

1. Cài Python 3.10 trở lên cùng Tkinter (gói thường tên python3-tk).
2. Mở Terminal tại thư mục dự án và chạy ./launch-linux.sh.
3. Chọn card Linux, ví dụ enp1s0. Thao tác mạng dùng hộp thoại xác thực pkexec; máy cần Polkit và card phải được quản lý bởi systemd-networkd để gia hạn DHCP.
4. Bấm Dọn cache được chọn để xem thư mục trước khi xóa. Ứng dụng chỉ dọn ~/.cache trên Linux hoặc %LOCALAPPDATA%\D3DSCache trên Windows, giữ lại thư mục gốc và bỏ qua symlink/mount point.
5. Để thêm mục vào menu ứng dụng desktop, chạy python3 install-linux-shortcut.py một lần.
6. Để đóng gói Linux, chạy ./build-linux.sh; đầu ra là dist/linux/DeviceMaintenance.

Các script build tạo virtualenv riêng và cài PyInstaller, nên cần internet lúc build. Build EXE trên Windows và bản Linux trên Linux. Bản đóng gói đi kèm Python nên máy chạy không cần cài Python.

CLI vẫn có sẵn cho người muốn dùng Terminal: python3 -m device_maintenance network status trên Linux hoặc py -3 -m device_maintenance network status trên Windows để xem trạng thái chỉ đọc. Dùng python3 -m device_maintenance plan để xem giới hạn. Thay đổi qua CLI cần thêm --apply; xóa cache chỉ chạm các thư mục allowlist nêu trên, không đụng đến log, lịch sử trình duyệt, cookie, session, mật khẩu hay mã định danh máy.
