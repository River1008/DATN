# Hệ thống kiểm soát ra vào phòng thí nghiệm bằng khuôn mặt và mống mắt

Đồ án tốt nghiệp: *Phát triển kỹ thuật nhận diện tròng mắt trong xác thực sinh trắc học, ứng dụng vào hệ thống kiểm soát ra vào phòng thí nghiệm*.

- Sinh viên: Lê Trường Giang, MSSV 0850080068, lớp 08_ĐH_THMT
- Giảng viên hướng dẫn: ThS. Từ Thanh Trí

Mô hình và thư viện bên thứ ba: FaceNet (MIT, timesler/facenet-pytorch), MediaPipe Face Mesh bản ONNX (Apache-2.0). Giấy phép nằm trong `ai_service/models/`.

## Cài đặt và chạy

Yêu cầu: Windows 10/11 64-bit, camera (màu, và hồng ngoại nếu có), Internet ở lần chạy đầu để tải Python, PHP, MariaDB và thư viện.

1. **Tải mô hình FaceNet** (107 MB, không nằm trong repo vì vượt giới hạn GitHub):
   [20180402-114759-vggface2.pt](https://github.com/timesler/facenet-pytorch/releases/download/v2.2.9/20180402-114759-vggface2.pt)
   rồi đặt vào `ai_service\models\` với tên `facenet_vggface2-281cebca8662.pt`.
2. Bấm đúp `CAI_DAT_VA_CHAY.bat` ở thư mục gốc, chờ đến khi hiện "Hệ thống sẵn sàng".
3. Trình duyệt mở `http://127.0.0.1:3000/web_admin/login.php`. Tài khoản `admin`, mật khẩu ban đầu nằm ở `.runtime\MAT_KHAU_ADMIN_BAN_DAU.txt`.
4. Cho phép trình duyệt dùng camera.

Các tệp hỗ trợ:

- `CAM_IR.bat`: chạy trước khi mở trang quét nếu dùng camera hồng ngoại trên Windows.
- `KIEM_TRA_MOI_TRUONG.bat`: kiểm tra môi trường, không cài đặt.
- Cổng dùng: web 3000, AI 8000, cầu nối camera hồng ngoại 8765, MariaDB 3306.
