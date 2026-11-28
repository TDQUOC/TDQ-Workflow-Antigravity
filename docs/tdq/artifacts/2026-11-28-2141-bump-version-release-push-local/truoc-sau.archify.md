# Thiết kế Trước và Sau — Nâng phiên bản 0.109.0, phát hành đa nhánh và đồng bộ cục bộ {#spec-bump-version-0-109-0}

@meta locale=en

So sánh hiện trạng phát hành 0.108.0 đang lệch giữa mã nguồn mới trên nhánh phát triển, tài liệu, nhánh release và máy cục bộ với trạng thái sau khi hoàn tất phát hành đồng bộ 0.109.0.

## 1. Phiên bản, Nhị phân Rust 3 OS & Kiểm định {#version-rust-before-after}

@workflow id=rust-before title="Trước: Khai báo 0.108.0 cũ và binary chưa đóng dấu lô mới"
| mn | Manifest host, Cargo.toml và tdq_rust_cli giữ 0.108.0 | cloud |
| bn | Binary 3 OS mang nhãn 0.108.0 trên nhánh dev | backend |
| ts | test_agy_plugin_validate hardcode chuỗi 0.108.0 | security |
| dv | Máy phát triển chạy code mới dưới nhãn cũ | database |
| mn > bn | |
| bn > ts | |
| ts > dv | |

Trên nhánh phát triển đã có hai đợt tối ưu Rust và ưu tiên giao diện hỏi native nhưng toàn bộ nhãn phiên bản, `DEFAULT_PLUGIN_VERSION` và 3 file nhị phân vẫn ở `0.108.0`.

@workflow id=rust-after title="Sau: Đồng bộ 0.109.0 xuyên manifest, test động và Rust 3 OS thật"
| mn | Toàn bộ manifest, Cargo.toml và tdq_rust_cli nâng 0.109.0 | cloud |
| bn | Build và test thật trên Windows, Linux serverai và macOS | backend |
| ts | test_agy_plugin_validate đọc động PLUGIN_VERSION | security |
| dv | Plugin AGY đóng gói 0.109.0 với 0 findings validate | database |
| mn > bn | |
| bn > ts | |
| ts > dv | |

Cả ba máy thật đều biên dịch và chạy `cargo test --locked` ở bản `0.109.0` để `build_agy_plugin.py` và `tdq_rust_cli.py` khớp chặt `--version` không bị fallback về Python.

## 2. Tài liệu, Master Map, Nhánh Phát hành & Đồng bộ Cục bộ {#release-local-before-after}

@workflow id=rel-before title="Trước: Tài liệu lệch, Master Map stale và origin chậm 48 commit"
| dc | CHANGELOG chưa gộp 2 đợt mới; README cấm popup | cloud |
| mp | Master Map stale 49 lý do sau tối ưu Rust và UI | backend |
| br | main, release/antigravity và origin dừng ở v0.108.0 | security |
| lc | Cài đặt Antigravity cục bộ đang dùng bản 0.108.0 | database |
| dc > mp | |
| mp > br | |
| br > lc | |

Nhánh phát triển đi trước remote `48` commit, tài liệu `README.md` chưa cập nhật mô tả giao diện hỏi mới, và Master Architecture chưa băm lại theo mã nguồn hiện tại.

@workflow id=rel-after title="Sau: Master Map current, 4 ref khớp trên origin và local chạy 0.109.0"
| dc | CHANGELOG 0.109.0 và README phản ánh đúng luồng mới | cloud |
| mp | graphify extract và sync-master đưa Master Map về current | backend |
| br | Merge dev, xuất main + release/antigravity, tag v0.109.0 và push | security |
| lc | Cài đặt ~/.gemini/ đạt 0.109.0 giữ nguyên RTK và Caveman | database |
| dc > mp | |
| mp > br | |
| br > lc | |

Toàn bộ tài liệu, đồ thị, hai nhánh phát hành sạch và bản cài trên máy cá nhân đều đồng bộ về `0.109.0` mà vẫn giữ nguyên cấu hình RTK và Caveman.
