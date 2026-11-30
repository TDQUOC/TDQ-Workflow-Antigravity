# Luồng Phát Hành TDQ Workflow v2.0.1 {#plan-flow-v201}

@meta locale=en

Dây chuyền đồng bộ phiên bản, biên dịch đa nền tảng, cập nhật local an toàn và phát hành GitHub Release `v2.0.1`.

## 1. Dây chuyền thực thi v2.0.1 {#release-flow}

@workflow id=release-v201-flow title="Bump 2.0.1 -> Rebuild 3 OS -> Full QC -> Local Sync -> Publish Git & GitHub Release"
| s1 | T1.1: Bump 2.0.1 trên Cargo, Plugin, Config & Tests | frontend |
| s2 | T1.2: Rebuild Rust tdq-dispatch 2.0.1 trên 3 OS thật | security |
| s3 | T2.1: Docs, Full Pytest, Validate & Master Archify | backend |
| s4 | T2.2: Install local (--skip-rtk/caveman) + SHA-256 check | cloud |
| s5 | T3.1–T3.2: Report, Dev/Main/AGY Release, Push & GH Release | database |
| s1 > s2 | |
| s2 > s3 | |
| s3 > s4 | |
| s4 > s5 | |

Mọi bước tuân thủ ràng buộc không dùng `--force`, không thêm `Co-Authored-By:` và bảo toàn nguyên vẹn cấu hình cá nhân.
