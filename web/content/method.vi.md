# Phương pháp & giới hạn

Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.

## Công thức
Xem `docs/FORMULAS.md` — Module A (ΔNFV, z, CUSUM), B (pull/wall/sweep, 3 mức), C (walk L1–L3, impact √, limit gate).

## Nguồn dữ liệu
- **NEO**: nguồn chính cho analytics, alert, risk, execution số liệu.
- **SSI**: lịch sử `ref.daily_bar`, reference, reconciliation (F010 ngoài phạm vi console).

## Giới hạn đã biết
- Sổ lệnh chỉ 3 mức snapshot; không thấy iceberg / lệnh đơn lẻ.
- Ước lượng open-loop: mô phỏng không phản hồi lại sổ lệnh thị trường.
- Không đặt lệnh thật; chỉ lệnh mô phỏng.
