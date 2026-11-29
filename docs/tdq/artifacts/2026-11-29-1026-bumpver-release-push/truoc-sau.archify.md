# Thiết kế Trước và Sau — Phát hành đồng bộ 0.110.0 {#spec-bumpver-0-110-0}

@meta locale=en

So sánh hiện trạng dev mang bản sửa hook duyệt UI nhưng chuỗi phiên bản, binary và nhánh release dừng ở 0.109.0 với trạng thái đồng bộ 0.110.0.

## 1. Đồng bộ phiên bản, Rust 3 OS và đóng gói Antigravity {#release-sync-flow}

@workflow id=ver-before title="Trước: dev có vá UI mới nhưng phiên bản và binary giữ 0.109.0"
| b1 | dev mang 8 commit mới | frontend |
| b2 | Manifest và Cargo ở 0.109.0 | backend |
| b3 | Plugin và cục bộ ở 0.109.0 | security |
| b4 | Master Map stale 10 lý do | database |
| b1 > b2 | |
| b2 > b3 | |
| b3 > b4 | |

Trước nâng cấp, dev đã gộp bản vá duyệt UI nhưng mọi manifest, binary đa OS, CHANGELOG và Master Map vẫn ở 0.109.0.

@workflow id=ver-after title="Sau: Đồng bộ 0.110.0 qua manifest, 3 OS thật và gói AGY"
| a1 | Nâng toàn bộ sang 0.110.0 | frontend |
| a2 | Build 3 OS Win Linux macOS | backend |
| a3 | Gói AGY 0 lỗi và đồng bộ máy | security |
| a4 | Graphify và Master Map current | database |
| a1 > a2 | |
| a2 > a3 | |
| a3 > a4 | |

Sau nâng cấp, cả 3 binary thật và gói cài đặt cục bộ đều khớp SHA-256 ở bản 0.110.0 và Master Map sạch.

## 2. Xuất bản nhánh phát hành, tag và GitHub Release {#github-publish-flow}

@workflow id=pub-before title="Trước: Nhánh main, release và origin dừng ở v0.109.0"
| p1 | origin thiếu 8 commit mới | external |
| p2 | main và release ở 0.109.0 | cloud |
| p3 | Chưa có tag và Release mới | messagebus |
| p1 > p2 | |
| p2 > p3 | |

Trước khi xuất bản, người dùng cài từ GitHub hoặc release/antigravity chưa nhận được bản vá hook duyệt UI mới.

@workflow id=pub-after title="Sau: Merge dev, xuất main, release, push 4 ref và tạo GitHub Release"
| r1 | Merge chore vào dev và test | messagebus |
| r2 | Xuất main và release antigravity | cloud |
| r3 | Gắn tag v0.110.0 push 4 ref | external |
| r4 | Tạo GitHub Release qua gh | external |
| r1 > r2 | |
| r2 > r3 | |
| r3 > r4 | |

Quy trình plumbing giữ cây làm việc dev sạch, đẩy đồng bộ 4 ref lên origin và phát hành bản v0.110.0 chính thức.
