# Báo cáo phát hành 0.110.0 — Đồng bộ đa nền tảng và kiểm định mức full {#report-bumpver-0-110-0}

@meta locale=en

Đồng bộ toàn bộ nguồn TDQ-Workflow, ba bản nhị phân Rust và gói Antigravity từ mốc 0.109.0 lên 0.110.0.

## 1. Đồng bộ phiên bản, nhị phân 3 hệ điều hành và Master Map {#bump-build-sync}

@workflow id=rel-before title="Trước: dev mang bản vá UI nhưng phiên bản và nhị phân ở 0.109.0"
| v1 | Nhánh dev mang 8 commit mới | frontend |
| v2 | Manifest và Cargo ở 0.109.0 | backend |
| v3 | Gói AGY và cục bộ chưa đồng bộ | security |
| v4 | Master Map stale 10 lý do | database |
| v1 > v2 | |
| v2 > v3 | |
| v3 > v4 | |

Trước yêu cầu, mã nguồn đã có bản vá giao diện nhưng nhãn phiên bản và nhị phân vẫn dừng ở bản cũ.

@workflow id=rel-after title="Sau: Đồng bộ 0.110.0, build 3 hệ điều hành thật và Master Map sạch"
| n1 | Nâng 8 nguồn sang 0.110.0 | frontend |
| n2 | Build Win Linux macOS | backend |
| n3 | Đồng bộ AGY và máy cục bộ | security |
| n4 | Master Map về current 0 lỗi | database |
| n1 > n2 | |
| n2 > n3 | |
| n3 > n4 | |

Sau đồng bộ, ba hệ điều hành thật đều vượt toàn bộ bài kiểm Rust và khớp SHA ba chiều.

## 2. Kiểm thử toàn diện mức full và cổng phát hành GitHub {#qc-publish-flow}

@workflow id=pub-check title="Kiểm định độc lập: full suite, bảo mật và đạt toàn bộ DoD Q1–Q5"
| q1 | smoke-e2e 430 ca xanh | frontend |
| q2 | tron-bo 5136 ca sạch lỗi | backend |
| q3 | Hai đặc vụ QC đều sạch | security |
| q4 | ls-remote 4 ref và Release xanh | external |
| q1 > q2 | |
| q2 > q3 | |
| q3 > q4 | |

Kiểm toán bảo mật, kiểm định độc lập và toàn bộ năm tiêu chí chấp nhận đều đạt trạng thái sạch.

@workflow id=pub-release title="Xuất bản hoàn tất: merge dev, main/release, tag v0.110.0 và GitHub Release"
| p1 | Merge chore vào dev 70d | messagebus |
| p2 | Xuất main và release | cloud |
| p3 | Đẩy tag v0.110.0 lên origin | external |
| p4 | Tạo Release v0.110.0 bằng gh | external |
| p1 > p2 | |
| p2 > p3 | |
| p3 > p4 | |

Sau xác nhận người dùng, toàn bộ bốn tham chiếu và trang phát hành GitHub đã được xuất bản đồng bộ.
