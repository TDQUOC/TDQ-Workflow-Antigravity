# Phát hành TDQ Workflow v2.0.1 (AGY-Native 3 OS) {#report-v201}

@meta locale=en

Đối chiếu trạng thái kho mã nguồn và bản cài đặt trước và sau đợt nâng phiên bản `v2.0.1`.

## 1. Hiện trạng trước đợt phát hành (Trước) {#truoc-release}

@workflow id=before-v201-flow title="Trước: dev ở 2.0.0 chưa xuất bản, 4 tệp còn 0.111.0, origin dừng ở v0.111.0"
| b1 | Nhánh dev: 2.0.0 với 4 chỗ sót 0.111.0 | frontend |
| b2 | Nhánh main & release/antigravity: còn bản đa-host 0.111.0 | security |
| b3 | Local ~/.gemini: mới có 2.0.0, chưa sync 2.0.1 | backend |
| b1 > b2 | |
| b2 > b3 | |

Kho từ xa và trang phát hành GitHub đang dừng ở mốc `v0.111.0` trước khi tái thiết kế AGY-Native.

## 2. Trạng thái sau phát hành v2.0.1 (Sau) {#sau-release}

@workflow id=after-v201-flow title="Sau: Đồng bộ 2.0.1 toàn repo, 3 OS binary, local giữ GEMINI.md/Caveman, main sạch AGY-Native"
| a1 | Đồng bộ 2.0.1 toàn repo & test (0 chỗ sót 0.111.0) | frontend |
| a2 | Rebuild 3 OS thật: Win x64, Linux musl, macOS arm64 | security |
| a3 | Local ~/.gemini v2.0.1 giữ 100% GEMINI.md & Caveman | cloud |
| a4 | Push dev, main (AGY-Native), release/antigravity & Release v2.0.1 | database |
| a1 > a2 | |
| a2 > a3 | |
| a3 > a4 | |

Toàn bộ bộ kiểm thử `pytest`, `cargo test` đa hệ điều hành và `agy plugin validate --strict` đều đạt xanh `100%`.
