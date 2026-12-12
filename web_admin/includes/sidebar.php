<?php
if (!isset($currentPage)) {
    $currentPage = '';
}
$currentUser = current_user();
$isAdmin = $currentUser && $currentUser['is_admin'];
?>
<aside class="sidebar-wrapper" id="appSidebar">
    <div class="brand-header">
        <a href="<?= $isAdmin ? 'dashboard.php' : 'user_portal.php' ?>" class="d-flex align-items-center gap-3 text-decoration-none">
            <div class="brand-icon">
                <i class="fas fa-eye"></i>
            </div>
            <div>
                <div class="fw-bold text-primary font-mono" style="letter-spacing: 1px;">IRIS LAB AI</div>
                <div class="small text-muted font-mono" style="font-size: 0.7rem;">BIOMETRIC SECURITY</div>
            </div>
        </a>
    </div>

    <div class="sidebar-menu">
        <?php if ($isAdmin): ?>
            <div class="menu-category">
                TỔNG QUAN HỆ THỐNG
            </div>

            <a href="dashboard.php" class="nav-link-custom <?= $currentPage === 'dashboard' ? 'active' : '' ?>">
                <i class="fas fa-chart-pie"></i>
                <span>Bảng Điều Khiển</span>
            </a>

            <div class="menu-category mt-3">
                NHÂN SỰ & SINH TRẮC
            </div>

            <a href="employees.php" class="nav-link-custom <?= $currentPage === 'employees' ? 'active' : '' ?>">
                <i class="fas fa-users"></i>
                <span>Danh Sách Nhân Viên</span>
            </a>

            <a href="enroll.php" class="nav-link-custom <?= $currentPage === 'enroll' ? 'active' : '' ?>">
                <i class="fas fa-user-plus"></i>
                <span>Đăng Ký Mống Mắt Mới</span>
            </a>

            <div class="menu-category mt-3">
                PHÂN TÍCH & BÁO CÁO
            </div>

            <a href="tracking.php" class="nav-link-custom <?= $currentPage === 'tracking' ? 'active' : '' ?>">
                <i class="fas fa-microchip"></i>
                <span>Luồng AI Pipeline</span>
                <span class="badge bg-primary bg-opacity-10 text-primary ms-auto" style="font-size: 0.65rem;">THỰC TẾ</span>
            </a>

            <a href="ir_collect.php" class="nav-link-custom <?= $currentPage === 'ir_collect' ? 'active' : '' ?>">
                <i class="fas fa-shield-halved"></i>
                <span>Thu mẫu chống giả IR</span>
            </a>

            <a href="calibrate.php" class="nav-link-custom <?= $currentPage === 'calibrate' ? 'active' : '' ?>">
                <i class="fas fa-sliders"></i>
                <span>Hiệu chỉnh ngưỡng webcam</span>
            </a>

            <a href="reports.php" class="nav-link-custom <?= $currentPage === 'reports' ? 'active' : '' ?>">
                <i class="fas fa-file-lines"></i>
                <span>Báo Cáo & Xuất Dữ Liệu</span>
            </a>

            <div class="menu-category mt-3">
                TRẠM QUÉT & PHÒNG LAB
            </div>

            <a href="labs.php" class="nav-link-custom <?= $currentPage === 'labs' ? 'active' : '' ?>">
                <i class="fas fa-door-open"></i>
                <span>Phòng Thí Nghiệm & Cửa</span>
            </a>

            <a href="research_capture.php" class="nav-link-custom <?= $currentPage === 'research' ? 'active' : '' ?>">
                <i class="fas fa-flask"></i>
                <span>Thu Dữ Liệu Scenario</span>
            </a>

            <a href="kiosk.php" target="_blank" class="nav-link-custom">
                <i class="fas fa-camera"></i>
                <span>Trạm Quét Kiosk Cửa</span>
                <i class="fas fa-arrow-up-right-from-square ms-auto small text-muted"></i>
            </a>

            <a href="demo_test.php" class="nav-link-custom <?= $currentPage === 'demo_test' ? 'active' : '' ?>">
                <i class="fas fa-images"></i>
                <span>Thử Bằng Ảnh Mẫu</span>
            </a>

            <a href="user_portal.php" class="nav-link-custom <?= $currentPage === 'user_portal' ? 'active' : '' ?>">
                <i class="fas fa-id-badge"></i>
                <span>Hồ Sơ Cá Nhân</span>
            </a>

        <?php else: ?>
            <div class="menu-category">
                CỔNG NHÂN VIÊN
            </div>

            <a href="user_portal.php" class="nav-link-custom <?= $currentPage === 'user_portal' ? 'active' : '' ?>">
                <i class="fas fa-id-badge"></i>
                <span>Hồ Sơ Sinh Trắc & Thẻ</span>
            </a>

            <a href="kiosk.php" target="_blank" class="nav-link-custom">
                <i class="fas fa-camera"></i>
                <span>Quét Mắt Ra/Vào Cửa</span>
                <span class="badge bg-success bg-opacity-10 text-success ms-auto small">KIOSK</span>
            </a>

            <div class="p-3 my-3 rounded-3 small text-muted border bg-light">
                <i class="fas fa-circle-info text-primary me-1"></i> Bạn đang đăng nhập vai trò <strong class="text-dark"><?= htmlspecialchars($currentUser['role'] ?? 'Nhân viên') ?></strong>.
            </div>
        <?php endif; ?>
    </div>

    <div class="sidebar-user-card">
        <div class="d-flex align-items-center justify-content-between">
            <div class="d-flex align-items-center gap-2 overflow-hidden">
                <div class="rounded-circle d-flex align-items-center justify-content-center fw-bold" 
                     style="width: 38px; height: 38px; background: <?= $isAdmin ? 'linear-gradient(135deg, var(--color-amber), var(--color-rose))' : 'linear-gradient(135deg, var(--color-primary), var(--color-indigo))' ?>; color: var(--bg-body); flex-shrink: 0; box-shadow: <?= $isAdmin ? 'var(--shadow-glow-rose)' : 'var(--shadow-glow-cyan)' ?>;">
                    <?= strtoupper(substr($currentUser['name'] ?? 'U', 0, 1)) ?>
                </div>
                <div class="overflow-hidden">
                    <div class="text-truncate fw-semibold small" style="color: var(--text-primary);"><?= htmlspecialchars($currentUser['name'] ?? 'Người dùng') ?></div>
                    <div>
                        <?php if ($isAdmin): ?>
                            <span class="badge badge-role badge-role-admin" style="font-size: 0.65rem;">
                                <i class="fas fa-crown"></i> ADMIN
                            </span>
                        <?php else: ?>
                            <span class="badge badge-role badge-role-user" style="font-size: 0.65rem;">
                                <i class="fas fa-user"></i> <?= htmlspecialchars($currentUser['role'] ?? 'USER') ?>
                            </span>
                        <?php endif; ?>
                    </div>
                </div>
            </div>
            <a href="logout.php" class="btn btn-sm border-0 p-2" style="background: rgba(251,113,133,0.2); color: var(--color-rose);" title="Đăng xuất khỏi hệ thống">
                <i class="fas fa-arrow-right-from-bracket"></i>
            </a>
        </div>
    </div>
</aside>

