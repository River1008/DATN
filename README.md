# HỆ THỐNG KIỂM SOÁT RA VÀO PHÒNG THÍ NGHIỆM BẰNG KHUÔN MẶT VÀ MỐNG MẮT (IRIS BIOMETRICS LAB SECURITY)

Đồ án tốt nghiệp: *Phát triển kỹ thuật nhận diện tròng mắt trong xác thực sinh trắc học, ứng dụng vào hệ thống kiểm soát ra vào phòng thí nghiệm*.

Cửa phòng chỉ mở khi người đứng trước camera là nhân viên đã đăng ký và có quyền vào phòng đó. Xác thực hai bước: **khuôn mặt** (kiểm tra người thật bằng nháy mắt + FaceNet), rồi **mống mắt cận cảnh** (U-Net phân vùng + IrisCode Gabor + khoảng cách Hamming, CNN MobileNetV3-Large hỗ trợ).

* **Sinh viên**: Lê Trường Giang, MSSV 0850080068, lớp 08_ĐH_THMT
* **Giảng viên hướng dẫn**: ThS. Từ Thanh Trí

---

## Giấy phép

Thành phần bên thứ ba: FaceNet (MIT, timesler/facenet-pytorch), MediaPipe Face Mesh bản ONNX (Apache-2.0). Giấy phép nằm trong `ai_service/models/`.

---

## 🚀 HƯỚNG DẪN CÀI ĐẶT & CHẠY TRÊN MÁY MỚI

### Cách nhanh (khuyến nghị, Windows 10/11 64-bit)
1. Tải tệp FaceNet (107 MB, không nằm trong repo vì vượt giới hạn GitHub): [20180402-114759-vggface2.pt](https://github.com/timesler/facenet-pytorch/releases/download/v2.2.9/20180402-114759-vggface2.pt), đặt vào `ai_service\models\` với tên `facenet_vggface2-281cebca8662.pt`.
2. Bấm đúp `CAI_DAT_VA_CHAY.bat` ở thư mục gốc. Lần đầu cần Internet để tải Python, PHP, MariaDB và thư viện, chờ đến khi hiện "Hệ thống sẵn sàng".
3. Trình duyệt mở `http://127.0.0.1:3000/web_admin/login.php`. Tài khoản `admin`, mật khẩu ngẫu nhiên lúc cài nằm ở `.runtime\MAT_KHAU_ADMIN_BAN_DAU.txt`.
4. Cho phép trình duyệt dùng camera.

### Cách thủ công

**1. Chuẩn bị môi trường**
* **PHP** 8.0 trở lên (XAMPP / Laragon).
* **MySQL / MariaDB**, cổng 3306.
* **Python** 3.10 hoặc 3.11.
* **Camera**: webcam thường (kiểm tra người thật, so khuôn mặt) và camera hồng ngoại (quét mống mắt cận cảnh).

**2. Cơ sở dữ liệu**
```bash
mysql -u root -p < database/DB_Create.sql
```
Tệp tạo CSDL `iris_lab_security` gồm 13 bảng và 2 phòng mẫu, không có dữ liệu nhân viên. Mẫu mống mắt không nằm trong CSDL mà trong kho mã hóa ở `.runtime/`.

**3. Dịch vụ AI (FastAPI, cổng 8000)**
```bash
pip install -r requirements.txt
python -X utf8 ai_service/main.py
```
Dịch vụ sẵn sàng tại `http://127.0.0.1:8000` (Swagger: `/docs`).

**4. Giao diện web (PHP, cổng 3000)** — mở cửa sổ terminal khác tại thư mục dự án:
```bash
php -S 127.0.0.1:3000 deployment/router.php
```

**5. Tạo tài khoản admin**
```bash
php web_admin/tools/set_admin_password.php admin
```

### Truy cập hệ thống
* **Đăng nhập quản trị**: `http://127.0.0.1:3000/web_admin/login.php`
* **Kiosk cổng quét cửa ra vào**: `http://127.0.0.1:3000/web_admin/kiosk.php`
* **Dashboard**: `http://127.0.0.1:3000/web_admin/dashboard.php`
* **Sơ đồ AI Pipeline**: `http://127.0.0.1:3000/web_admin/tracking.php`
* **Báo cáo kỹ thuật**: `http://127.0.0.1:3000/web_admin/reports.php`

Tệp hỗ trợ: `CAM_IR.bat` (chạy trước khi quét nếu dùng camera hồng ngoại trên Windows), `KIEM_TRA_MOI_TRUONG.bat` (kiểm tra môi trường, không cài đặt). Cổng dùng: web 3000, AI 8000, cầu nối camera hồng ngoại 8765, MariaDB 3306.

### Đăng ký nhân viên
Đăng nhập admin → Nhân viên → Đăng ký mống mắt: chụp khuôn mặt, sau đó chụp cận cảnh từng mắt. Mỗi mắt cần 3 mẫu khớp nhau thì mới được nhận. Khi đổi mô hình AI, nhân viên phải đăng ký lại.

---

## 🔍 QUY TRÌNH XÁC THỰC

1. **Camera thường**: yêu cầu nháy mắt (chống ảnh in, màn hình), rồi so khuôn mặt với mẫu đã đăng ký bằng FaceNet (ngưỡng 0,5612).
2. **Camera hồng ngoại cận cảnh**: chụp vài ảnh mống mắt, U-Net tách mống mắt và đồng tử, trải phẳng 64×512, mã hóa IrisCode bằng log-Gabor, so khoảng cách Hamming (đạt khi ≤ 0,3734), lấy theo đa số phiếu.
3. Cả hai bước đạt thì ghi nhận cho vào. Mọi lần quét đều ghi nhật ký. Mẫu được mã hóa AES-256-GCM, không lưu ảnh gốc.

## 📊 KẾT QUẢ ĐO

| Thành phần | Kết quả |
|---|---|
| U-Net tách mống mắt và đồng tử | Dice 0,987 (mống mắt), 0,983 (đồng tử) |
| IrisCode | EER 0,30%; ở ngưỡng cửa: FAR 0%, FRR 2,47% |
| CNN MobileNetV3-Large (CUST + GMBAMU) | EER 2,45%; ở ngưỡng cửa: FAR 0,14%, FRR 11,9% |
| FaceNet | FAR 0,09%, FRR 6,7% trên LFW |

Đo trên bộ dữ liệu công khai, chưa phải trên nhiều người thật. **Hạn chế**: camera hồng ngoại cầm tay độ phân giải thấp nên IrisCode dao động gần ngưỡng, mắt đúng đôi khi bị từ chối.

---

## 📂 DỮ LIỆU HUẤN LUYỆN VÀ ĐO KIỂM

CUST-Iris: 396 mắt, 1.584 ảnh.
GMBAMU: 509 mắt, 4.320 ảnh.
Phần còn lại của CUST (108 người, 216 mắt) giữ riêng làm tập kiểm tra, không dùng để huấn luyện.

Nằm dưới link GitHub trong file txt

Giải nén vào `C:\DATN\datasets\<tên>\raw`, chạy `ai_service/experiments/prepare_cust_iris.py` và `prepare_gmbamu.py` để tạo thư mục `by_subject/` (mỗi mắt một lớp).

---

## 🧪 KIỂM THỬ

```powershell
$env:IRIS_FACE_REQUIRED="0"
python -X utf8 -m unittest discover -s ai_service\tests
```
Đặt `IRIS_FACE_REQUIRED=0` để các kiểm thử không đòi mẫu khuôn mặt. Kiểm thử PHP nằm ở `web_admin/tests/`.

---

## 🛠 CÁC CÔNG NGHỆ CHÍNH
* **Frontend**: HTML5, CSS, Bootstrap 5, SweetAlert2, FontAwesome 6, MediaPipe Face Mesh (nháy mắt).
* **Backend web**: PHP PDO kết nối MySQL / MariaDB.
* **AI**: Python, FastAPI, Uvicorn, PyTorch (U-Net, MobileNetV3-Large, FaceNet), ONNX Runtime, OpenCV, NumPy, cryptography (AES-256-GCM).

## 📁 CẤU TRÚC THƯ MỤC
* `web_admin/`: giao diện web và quản trị (PHP)
* `ai_service/`: dịch vụ AI (`core/` xử lý ảnh, `models/` trọng số, `tests/`, `experiments/` huấn luyện và đo kiểm)
* `database/`: lệnh tạo CSDL
* `deployment/`: trình cài đặt và chạy hệ thống
