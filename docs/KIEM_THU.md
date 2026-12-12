# Kiểm thử hệ thống (bảng test case)

**Quy ước cột "Kết quả thực tế / Pass/Fail":**
- Các ca **TĐ-xx** là test tự động. Trạng thái **Pass** là kết quả chạy thật trên bản sửa (`C:\DATN\GiangLT_AI_BanSua`).
  Minh chứng là lệnh chạy và tên test, ai cũng chạy lại được.
- Các ca **TC-xx** là test thủ công, **chưa chạy**. Bạn tự chạy, điền kết quả thực tế, chụp ảnh màn hình làm minh chứng.
  Không điền "Pass" khi chưa chạy.

Lệnh chạy test tự động (từ thư mục gốc; chạy lại, đặt `IRIS_FACE_REQUIRED=0` vì các test này viết cho luồng một bước; luồng hai bước được kiểm bằng ca thủ công và đăng nhập thật tại kiosk):

| Nhóm | Lệnh | Kết quả lần chạy gần nhất |
|---|---|---|
| Python (AI) | `cd ai_service` rồi `python -m unittest discover -s tests` | 151 test, OK (1 bỏ qua) |
| PHP (quyết định) | `php web_admin/tests/biometric_decision.test.php` | 12 passed |
| PHP (kho mẫu) | `php web_admin/tests/biometric_store.test.php` | 41 passed |
| PHP (mô hình đang chạy) | `php web_admin/tests/model_info.test.php` | 20 passed |
| PHP (xác minh 1:1, nhật ký) | `php web_admin/tests/access_log.test.php` | 66 passed |
| PHP (mật khẩu admin) | `php web_admin/tests/admin_auth.test.php` | 19 passed |
| PHP (dashboard, log ẩn danh cho AI) | `php web_admin/tests/security_audit.test.php` | 11 passed |
| PHP (scenario: đồng ý, xóa khi hết hạn) | `php web_admin/tests/research.test.php` | 23 passed |
| PHP (mẫu chống giả IR) | `php web_admin/tests/ir_pad_samples.test.php` | 17 passed |
| JavaScript (giao diện chụp, kiosk, đăng nhập) | `node web_admin/tests/capture.test.js` | 19 passed |
| Python (chống giả IR) | `python ai_service/tests/test_ir_pad.py`, `test_nir_optical.py`, `test_ir_fast_route.py` | OK |

## 1. Test tự động

| Mã | Chức năng | Điều kiện trước | Dữ liệu vào | Các bước | Kết quả mong đợi | Kết quả thực tế | Pass/Fail | Minh chứng |
|---|---|---|---|---|---|---|---|---|
| TĐ-01 | Kích thước vector (lỗi Gabor 64/256, mục 3.10.1) | Không | Dải mống mắt tổng hợp 64×512 | Trích đặc trưng | CNN 1280, quanh mắt 1280, Gabor 64, khớp `config.py` | Đúng kích thước | Pass | `test_vector_dimensions_match_config`, `test_template_payload_has_configured_dimensions` |
| TĐ-02 | PHP nhận Gabor 64 | SQLite trong bộ nhớ | 3 mẫu, Gabor 64 phần tử | `iris_validate_templates` | Chấp nhận | Chấp nhận | Pass | biometric_store: "Hồi quy 3.10.1" |
| TĐ-03 | PHP từ chối kích thước sai | như trên | Gabor 256, thiếu vector, 2 mẫu | Kiểm tra mẫu | Báo lỗi, không ghi CSDL | Báo lỗi | Pass | biometric_store (các ca expect_error) |
| TĐ-04 | Đăng ký ghi MySQL + bộ đệm JSON | SQLite | 2 nhân viên × 3 mẫu | `iris_save_templates`, `iris_sync_store` | 6 mẫu, khóa `EMPx_Ty`, đủ 3 vector | Đúng | Pass | biometric_store |
| TĐ-05 | Đăng ký lại thay mẫu cũ | Đã có 3 mẫu | 3 mẫu mới | Lưu lại | Vẫn 3 mẫu, bộ đệm là mẫu mới | Đúng | Pass | biometric_store: "Đăng ký lại thay thế mẫu cũ" |
| TĐ-06 | Lỗi giữa chừng không làm mất mẫu cũ | Đã có 3 mẫu | Ghi lỗi giữa transaction | Lưu | Rollback, còn 3 mẫu cũ | Đúng | Pass | biometric_store |
| TĐ-07 | Tạm khóa / thu hồi / xóa nhân viên | Nhân viên đã đăng ký | Đổi trạng thái | Đồng bộ bộ đệm | Mẫu biến mất khỏi bộ đệm AI; mở khóa thì trở lại | Đúng | Pass | biometric_store |
| TĐ-08 | Phục hồi file JSON hỏng | File JSON hỏng | MySQL còn dữ liệu | `iris_sync_store` | Dựng lại đầy đủ, ghi nguyên tử, không để file tạm | Đúng | Pass | biometric_store |
| TĐ-09 | Quyền vào phòng | Phòng 1 được gán | Phòng 1, phòng 2, quyền có/không hạn, hết hạn, thu hồi, nhân viên khóa | `iris_lab_access_allowed` | Chỉ cho phép phòng được gán hoặc quyền còn hạn | Đúng | Pass | biometric_store (6 ca cuối) |
| TĐ-10 | Quyết định mở cửa (PHP) | Không | Kết quả AI giả lập | `biometric_decision` | Chỉ mở khi khớp và qua liveness | Đúng | Pass | biometric_decision.test.php (12 ca) |
| TĐ-11 | Gọi API xác thực không có proof | Không | Ảnh tĩnh, mắt mở, không proof | `POST /api/verify` | Từ chối `LIVENESS_REQUIRED`, không chạy phân đoạn/so khớp | Đúng | Pass | `test_open_eyes_without_any_proof_never_reach_matching` |
| TĐ-12 | Proof giả, proof dùng lại, ảnh khác proof | Không | Proof sai / hết hạn / dùng 2 lần / khung khác | Xác thực | Từ chối | Đúng | Pass | `test_both_verify_aliases_reject_invalid_legacy_proof`, `test_proof_is_bound_to_exact_frame_and_single_use`, `test_different_image_cannot_use_a_valid_proof`, `test_unknown_and_expired_proofs_fail_closed` |
| TĐ-13 | Nhắm mắt | Không | Ảnh mắt nhắm | Xác thực | `EYES_CLOSED`, không so khớp | Đúng | Pass | `test_missing_proof_and_closed_eyes_never_reach_matching` |
| TĐ-14 | Ảnh in / ảnh tĩnh qua thử thách chớp mắt | Không | Ảnh tĩnh, ảnh in dịch chuyển cứng, đổi độ sáng | Gửi chuỗi khung | Không cấp proof | Đúng | Pass | `test_static_photo_cannot_complete_actual_challenge_endpoint`, `test_static_and_rigidly_moved_print_do_not_count_as_local_motion`, `test_actual_motion_rejects_exposure_change` |
| TĐ-15 | Chớp mắt thật | Không | Chuỗi khung có chớp mắt cục bộ | Gửi chuỗi khung | Cấp proof sau khi mở mắt lại | Đúng | Pass | `test_real_pixel_motion_and_eye_ratios_complete_a_single_blink`, `test_natural_blink_preserves_sequence_and_passes_only_after_reopening` |
| TĐ-16 | Đổi người giữa thử thách | Đang thử thách | Khuôn mặt khác | Gửi khung | Reset thử thách | Đúng | Pass | `test_swapping_person_resets_challenge` |
| TĐ-17 | Màn hình / ảnh quang học giả | Không | Kết quả quang học `SCREEN_REPLAY` | Gửi khung | Từ chối, không cấp proof | Đúng | Pass | `test_passive_endpoint_rejects_optical_attack_without_issuing_proof` |
| TĐ-18 | Người lạ / CSDL rỗng | Có proof hợp lệ | Ảnh không khớp | Xác thực | `UNKNOWN_PERSON`, cửa khóa | Đúng | Pass | `test_verification_matches_only_with_camera_proof` |
| TĐ-19 | Ảnh chất lượng kém khi đăng ký | Không | Ảnh mờ, tối, mống mắt nhỏ, bị cắt mép | Đăng ký | Từ chối, không ghi mẫu | Đúng | Pass | `test_unfocused_native_image_rejected`, `test_dark_native_image_rejected`, `test_small_native_iris_rejected_even_with_upscaled_hd_crop`, `test_iris_cut_off_at_frame_edge_rejected`, `test_rejected_capture_cannot_write_enrollment` |
| TĐ-20 | Khung hình hỏng | Không | Rỗng / không phải ảnh | Gửi kiểm tra | HTTP 400, không chụp | Đúng | Pass | `test_corrupt_inspection_frame_fails_closed`, `test_empty_inspection_frame_fails_closed` |
| TĐ-21 | Toán tử vi tích phân (dự phòng Hough) | Không | Ảnh mắt tổng hợp | Tìm biên ngoài | Sai số bán kính nhỏ; ghi phương pháp dùng | Đúng | Pass | `test_integro_differential_finds_outer_boundary`, `test_segmentation_reports_boundary_method` |
| TĐ-22 | Mặt nạ nhiễu | Không | Ảnh có mí che, điểm phản sáng | `build_noise_mask` | Loại mí và phản sáng, giữ mống mắt | Đúng | Pass | `test_noise_mask_removes_upper_eyelid`, `test_noise_mask_removes_reflection_and_keeps_iris`, `test_normalized_mask_matches_strip`, `test_mask_fills_occluded_pixels` |
| TĐ-23 | Bù xoay | Không | Dải bị dịch vòng | So khớp | Điểm phục hồi như ảnh không xoay | Đúng | Pass | `test_rotation_compensation_recovers_shifted_strip`, `test_iriscode_rotation_and_different_eyes` |
| TĐ-24 | Ngưỡng nạp từ file | `thresholds.json` | Ngưỡng mới | Khởi tạo | Dùng ngưỡng từ file | Đúng | Pass | `test_thresholds_loaded_from_file` |
| TĐ-25 | Mẫu cũ (vector phẳng) | Mẫu định dạng cũ | Vector phẳng | So khớp | Vẫn so khớp được | Đúng | Pass | `test_legacy_flat_vectors_still_match` |
| TĐ-26 | Bộ thực nghiệm chạy trọn | Không | Ảnh tổng hợp 8 người × 3 ảnh | evaluate → select_threshold → feature_analysis → segmentation_eval → finetune | Sinh đủ file kết quả (số liệu **không** dùng cho báo cáo) | Đúng | Pass | `test_full_experiment_pipeline_runs` |
| TĐ-27 | Kiosk/đăng nhập gửi proof | Không | Giả lập camera | `captureVerified` | Khung gửi đi đúng khung gắn với proof; lỗi hiển thị, cho thử lại | Đúng | Pass | capture.test.js (11 ca) |
| TĐ-28 | Xác minh 1:1 | Hai người đã đăng ký | Mã người A, mắt người B | Xác thực | Từ chối "không khớp với mã đã nhập"; mã sai/chưa đăng ký nhận cùng thông báo | Đúng | Pass | test_capture_routes (1:1), access_log.test.php |
| TĐ-29 | Mật khẩu admin băm | Bảng admin_users | Đúng/sai mật khẩu, admin123 mặc định, tên chứa ký tự SQL | `iris_admin_verify` | Chỉ mật khẩu đúng qua; không có tài khoản mặc định; login.php không còn mật khẩu cứng | Đúng | Pass | admin_auth.test.php |
| TĐ-30 | Log gửi AI đã ẩn danh | access_logs có họ tên trong lý do, ảnh | Log 7 ngày | `iris_audit_records` | Chỉ NV#/LAB#, không họ tên, không ảnh | Đúng | Pass | security_audit.test.php |
| TĐ-31 | Báo cáo AI khi Gemini lỗi | Gemini lỗi/không cấu hình | Log có tỷ lệ từ chối cao | `/api/security-audit` | Phân tích theo luật, ghi nguồn, phát hiện tỷ lệ từ chối cao | Đúng | Pass | test_gemini_helper |
| TĐ-32 | U-Net / backbone | Không | Mặt nạ lý tưởng, checkpoint tạm | `circles_from_mask`, `train_unet.py`, `build_backbone` | Ra đúng tâm/bán kính, có Dice/IoU, nạp ResNet18 (512) / MobileNetV3 (960) | Đúng (dữ liệu tổng hợp, **không** dùng số liệu) | Pass | test_unet_backbones |
| TĐ-33 | Dữ liệu scenario | SQLite + thư mục tạm | Mã/đường dẫn sai, hết hạn lưu, rút đồng ý | Các hàm `iris_research_*` | Chặn mã/đường dẫn sai; xóa ảnh + bản ghi khi hết hạn hoặc rút đồng ý | Đúng | Pass | research.test.php |

## 2. Test thủ công (bạn chạy và điền)

| Mã | Chức năng | Điều kiện trước | Dữ liệu vào | Các bước | Kết quả mong đợi | Kết quả thực tế | Pass/Fail | Minh chứng |
|---|---|---|---|---|---|---|---|---|
| TC-01 | Đăng nhập admin | MySQL + AI chạy | Tài khoản admin đúng / sai | Đăng nhập | Đúng → dashboard; sai → báo lỗi | | Chưa chạy | |
| TC-02 | Trang quản trị chặn người chưa đăng nhập | Đã đăng xuất | URL `employee_manager.php`, `alter.php`... | Mở trực tiếp | Chuyển về trang đăng nhập | | Chưa chạy | |
| TC-03 | Thêm nhân viên + đăng ký 3 mẫu | Đăng nhập admin | Người thật, webcam | Thêm, chụp 3 lần | Lưu 3 mẫu; `rebuild_biometric_store.php --check` báo khớp | | Chưa chạy | |
| TC-04 | Xác thực đúng người tại kiosk | TC-03 xong | Người đã đăng ký | Đứng trước kiosk, chớp mắt | Mở cửa, ghi log, hiện tên | | Chưa chạy | Ghi thời gian xử lý |
| TC-05 | Người chưa đăng ký | Có ≥1 người đã đăng ký | Người lạ | Như TC-04 | Từ chối, `UNKNOWN_PERSON` | | Chưa chạy | |
| TC-06 | Sai phòng | Nhân viên gán phòng A | Kiosk phòng B | Xác thực | Từ chối do không có quyền | | Chưa chạy | |
| TC-07 | Quyền tạm có thời hạn | Cấp quyền phòng B tới T | Trước và sau T | Xác thực | Trước T vào được, sau T bị chặn | | Chưa chạy | |
| TC-08 | Tạm khóa nhân viên | Nhân viên đã đăng ký | Đổi trạng thái | Xác thực ngay sau đó | Bị chặn ngay, không cần khởi động lại AI | | Chưa chạy | |
| TC-09 | Xóa nhân viên | như trên | Xóa | Xác thực | Bị chặn; không còn trong bộ đệm | | Chưa chạy | |
| TC-10 | Ảnh in | Nhân viên đã đăng ký | Ảnh in khuôn mặt/mắt của họ | Đưa trước camera | Không mở cửa | | Chưa chạy | Ghi số lần thử / số lần lọt |
| TC-11 | Ảnh trên điện thoại | như trên | Ảnh/video trên điện thoại | như trên | Không mở cửa | | Chưa chạy | |
| TC-12 | Ảnh trên laptop / màn hình lớn | như trên | Ảnh/video | như trên | Không mở cửa | | Chưa chạy | |
| TC-13 | Nhắm mắt / che mắt | Người đã đăng ký | Nhắm, che 1 mắt | Xác thực | Không mở cửa | | Chưa chạy | |
| TC-14 | Không có ai | Kiosk bật | Phòng trống | Để 1 phút | Không gửi yêu cầu xác thực | | Chưa chạy | |
| TC-15 | Đeo kính / ánh sáng yếu | Người đã đăng ký | Kính, tắt bớt đèn | Xác thực 10 lần | Ghi tỷ lệ thành công | | Chưa chạy | |
| TC-16 | Xuất báo cáo PDF | Có log | Khoảng ngày | Xuất PDF | File mở được, đúng dữ liệu | | Chưa chạy | |
| TC-17 | Xuất Excel | Có log | Khoảng ngày | Xuất Excel | File mở được, đúng dữ liệu | | Chưa chạy | |
| TC-18 | Mất kết nối AI | Tắt dịch vụ AI | Xác thực | Thử tại kiosk | Báo lỗi, cửa khóa | | Chưa chạy | |
| TC-19 | Đồng bộ sau sự cố | Xóa `.runtime/iris_database.json` | | Chạy `php web_admin\tools\rebuild_biometric_store.php` | File được dựng lại, xác thực hoạt động | | Chưa chạy | |

Gợi ý cho TC-10..TC-12: mỗi loại tấn công thử ít nhất 10 lần, báo **APCER** = số lần lọt / số lần thử,
và BPCER trên người thật (TC-04 lặp lại 20 lần). Đây là con số đưa được vào báo cáo.


## Camera hồng ngoại (NIR): kiểm thử và giới hạn

- Ảnh IR thật từ Lenovo 510 IR Camera đi qua cầu nối `CAM_IR.bat` (khung xám 640x480). Đã kiểm chứng đọc được luồng và đưa vào trang web.
- Lỗi đã phát hiện và sửa: kiểm tra quang học cũ dựa vào màu da nên kết luận **mọi khung IR là "ảnh in đơn sắc"**. Nay khung xám thật (R=G=B) bỏ qua các kiểm tra theo màu và dùng chống giả IR (test_nir_optical.py).
- Đường nhanh IR chỉ cấp proof khi: chống giả IR **đã hiệu chuẩn** (đủ 30 mẫu người thật, 20 mẫu mỗi loại tấn công), cả 3 khung nằm trong dải người thật, cùng một khuôn mặt, qua kiểm tra quang học. Thiếu một điều kiện thì quay về thử thách chớp mắt (không yếu hơn trước).
- **Chưa làm / chưa đo:** phát hiện mặt và mắt trên khung IR có mặt người thật chưa được thử (lúc kiểm thử camera chỉ thấy căn phòng); chưa có mẫu để hiệu chuẩn nên APCER/BPCER của IR **chưa có số liệu**. Thu mẫu bằng `ir_collect.php`, tính bằng `ai_service\experiments\ir_pad_calibrate.py --write`, rồi ghi số vào báo cáo. Đây là sàng lọc, không tuyên bố đạt PAD theo ISO/IEC 30107-3.

- Cập nhật sau lần thử camera IR thật: phân đoạn U-Net đặt vòng lên má (ảnh IR khác miền huấn luyện) nên thêm kiểm tra vị trí đồng tử so với tâm ô cắt và quay về phương pháp cổ điển (test_segmentation.py, 6 test). Bước CNN trong luồng AI nay vẽ phổ độ lớn embedding đã gộp 64 nhóm (không khôi phục được vector); lưới Daugman dùng toạ độ vòng thật.

- Phân đoạn ảnh IR (core/nir_segment.py): tâm = điểm sáng giác mạc của đèn hồng ngoại, bán kính = trung vị biên tối→sáng quét ở cung không bị mí che; kiểm tra tương phản, không đạt thì quay về U-Net/cổ điển. Thử trên 6 ảnh mắt thật: vòng ôm đúng mống mắt (r 23-31 / ô 256). test_segmentation.py: 8 test.
