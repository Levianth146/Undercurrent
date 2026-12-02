# Hạn chế

🇻🇳 Tiếng Việt · [🇬🇧 English](LIMITATIONS.en.md)

Hạn chế được ghi ngay cạnh kết quả bị ảnh hưởng. Kết quả là *dấu hiệu*, không phải bằng chứng: với số phiên ít và sổ lệnh chỉ 3 mức, luôn áp dụng cảnh báo về mẫu nhỏ.

> **Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** Không có lệnh thật nào được đặt.

**Cách đọc trang này.** Mỗi mục nêu *điều gì bị giới hạn*, *ảnh hưởng thế nào đến kết quả*, và *điều gì sẽ khắc phục được*. Mục đánh dấu **[tiếp theo]** là việc đã dự kiến. Mục đánh dấu **[cố hữu]** xuất phát từ dữ liệu, không khắc phục được bằng phần mềm.

## Tổng quan

| # | Lĩnh vực | Hạn chế | Loại |
|---|---|---|---|
| 1 | Dữ liệu | Số phiên ghi nhận còn ít: thống kê là mẫu nhỏ | [tiếp theo] thêm phiên |
| 2 | Dữ liệu | Sổ lệnh chỉ có 3 mức hiển thị, dạng ảnh chụp | [cố hữu] |
| 3 | Dữ liệu | Bên chủ động của giao dịch chỉ là ước lượng | [cố hữu] |
| 4 | Module A | Baseline luôn là trong cùng phiên (`WARMUP_SAME_SESSION`) | **[tiếp theo]** |
| 5 | Module A | Dòng ngoại cả ngày là tạm tính tới khi SSI chốt | theo thiết kế |
| 6 | Module B | `LIQUIDITY_TRAP` là dấu hiệu, không phải bằng chứng thao túng | theo thiết kế |
| 7 | Module B | Một số chi tiết phát hiện (độ trễ, cắt cụt, suy luận REPRICE) | theo thiết kế |
| 8 | Module C | κ chưa hiệu chỉnh trên dữ liệu thực hiện của hệ thống | [tiếp theo] |
| 9 | Module C | Profile khối lượng phẳng khi chưa đủ 5 phiên trước | [tiếp theo] |
| 10 | Mô phỏng | Chỉ taker, không có vị trí hàng đợi, vòng hở (TCA thiên thấp) | theo thiết kế |
| 11 | Phí | Biểu phí là giá trị minh hoạ | [tiếp theo] trước khi dùng thật |
| 12 | SSI | Phát hiện lịch sử bị viết lại sau sự kiện doanh nghiệp còn kẽ hở | đã biết |
| 13 | Bar | Dòng trong bar không phải tổng cả ngày; chưa quan sát reset bộ đếm thật | đã biết |
| 14 | Web | Hai cảnh báo phụ thuộc hoãn xử lý (ECharts, KaTeX) | hoãn |

---

## 1. Dữ liệu

### 1.1 Số phiên còn ít
- **Hạn chế:** N phiên đã ghi nhận (10 phiên được khoá, 2026-11-16 đến 2026-11-30). Baseline và mẫu nghiên cứu sự kiện đều nhỏ.
- **Ảnh hưởng:** kết quả mang tính chỉ dẫn, chưa đủ kết luận thống kê. Luôn nêu n, trung vị và khoảng; dùng chữ "dấu hiệu", không dùng "chứng minh".
- **Khắc phục:** tiếp tục thu dữ liệu; mở rộng cửa sổ kiểm chứng.

### 1.2 Sổ lệnh: 3 mức, dạng ảnh chụp
- **Hạn chế:** chỉ 3 mức hiển thị, lấy theo ảnh chụp. Không quan sát được sự kiện theo từng lệnh, lệnh ẩn/iceberg, và việc rút lệnh nằm ngoài cửa sổ hiển thị.
- **Ảnh hưởng:** mọi chỉ số sổ lệnh (FORMULAS §B6–B11). Không truy ra bên nào đã huỷ một bức tường.
- **Loại:** [cố hữu] của nguồn NEO.

### 1.3 Xác định bên chủ động của giao dịch
- **Hạn chế:** chỉ ước lượng (Lee–Ready trên ảnh chụp). NEO thường phát `cum_vol` trước khi sổ lệnh phản ánh các giao dịch đó; §B5 dùng sổ lệnh ảo để cập nhật sổ lệnh chậm không bị tính nhầm thành huỷ.
- **Ảnh hưởng:** phân bổ khớp theo từng mức giá là xấp xỉ; khoảng không giải thích được bị gắn `AMBIGUOUS_EXEC` và không ghi huỷ.

### 1.4 Dữ liệu khối ngoại
- **Hạn chế:** định nghĩa và độ trễ của nhà cung cấp có thể khác; nếu truy vấn bằng REST thì gần thời gian thực (~15 giây).

---

## 2. Module A: dòng tiền ngoại

### 2.1 Baseline luôn là trong cùng phiên  **[tiếp theo]**
- **Hạn chế:** engine không truyền mẫu ΔNFV hay FShare của các phiên trước vào module A, nên baseline cùng khung giờ qua các phiên trước (§A9) không bao giờ được dùng. (§A9 chỉ cho phép dùng cửa sổ trong cùng phiên khi có dưới 5 phiên trước.)
- **Ảnh hưởng:** `zA` và phân vị FShare so một bar với lịch sử *cùng phiên*, không so với cùng thời điểm trong ngày của các phiên trước. Mọi cảnh báo như vậy mang cờ `WARMUP_SAME_SESSION` và mức nghiêm trọng bị chặn ở INFO. Một bar đầu phiên có thể làm lệch `zA` của phần còn lại trong ngày.
- **Khắc phục:** nối mẫu của các phiên trước vào module A. Việc này **làm đổi đầu ra của module A** nên cần tăng phiên bản logic và khoá lại.

### 2.2 Ghi chú khác
- ΔNFV chỉ dùng Δ khối lượng × VWAP của bar F003 (bỏ qua các trường giá trị ngoại của NEO).
- Khởi động nguội: `WARMUP_SAME_SESSION` / `SIGMA_FROM_DAILY` giới hạn mức nghiêm trọng.
- Giá trị room tính tại thời điểm từng bar (`foreign-flow-v6`): chỉ các cập nhật nhận trước khi bar kết thúc, trống tới cập nhật đầu tiên, không mang từ phiên trước sang.
- Dòng ngoại ròng cả ngày là PROVISIONAL tới khi SSI chốt.
- Dòng ngoại trên hợp đồng tương lai chỉ là bối cảnh giải thích, không bao giờ là điều kiện kích hoạt.

---

## 3. Module B: toàn vẹn sổ lệnh

- **`LIQUIDITY_TRAP` mang tính mô tả**, là quy tắc "dấu hiệu thanh khoản ảo" (số PULL + zCR), không phải bằng chứng thao túng (spoofing).
- Baseline đang khởi động hoặc suy biến sẽ chặn hoặc hạ mức cờ.
- Hợp đồng tương lai có chỉ số sổ lệnh nhưng không bao giờ có cờ bẫy hay sự kiện.
- Thời gian hồi phục τ bị cắt tại 120 giây hoặc khi hết pha khớp liên tục.
- §B8a `STALE_BOOK` cần nhìn trước một ảnh chụp, nên độ trễ phát hiện khoảng một ảnh chụp cổ phiếu.
- PULL dùng huỷ ròng + xác nhận ở ảnh chụp sau, để sổ lệnh nhấp nháy không cộng dồn thành rút tổng.
- §B8 REPRICE được suy ra từ việc lượng tích cực cùng phía xuất hiện; không phân biệt được cùng một bên dời giá với một lệnh mới đến.
- Sự kiện L1 / `at_touch` đo việc huỷ tại giá tốt nhất, không phải "tường bị rút khi giá đến gần".
- `MULTI_LEVEL_PULL` chỉ là bản tóm tắt (thử nghiệm, mặc định tắt) và không đưa vào §B11, vì các trạng thái sổ lệnh xen kẽ của NEO làm việc quy gán nhiều mức không đáng tin.

---

## 4. Module C: trước giao dịch

- **Mô hình tác động:** luật căn bậc hai với khoảng κ lấy từ văn liệu, **chưa hiệu chỉnh trên dữ liệu thực hiện của chính hệ thống** **[tiếp theo]**. Việc đi qua sổ lệnh hiển thị chỉ gồm 3 mức.
- **Lịch thực thi:** khi một mã có dưới 5 phiên F003 trước, lịch dùng profile **phẳng** ADV20/225 (`FLAT_PROFILE`). Khối lượng trong ngày thật có hình chữ U; khối lượng 1 phút của SSI có thể được dùng để bổ sung sau.
- **Phí và thuế:** các mức trong `configs/fees.yaml` là giá trị minh hoạ theo hình dạng biểu phí bán lẻ VPBankS NEO (phí môi giới + thuế bán 0,1%). **Phải thay bằng biểu phí công bố trước khi dùng ngoài mục đích minh hoạ.**

---

## 5. Mô phỏng và TCA

- **Chỉ khớp kiểu taker**, không có vị trí trong hàng đợi, không có phản ứng của thị trường với lệnh mô phỏng của ta.
- **Thiên lệch vòng hở của TCA (FORMULAS §S4):** phát lại không làm giá thị trường sau đó dịch chuyển, nên IS thực hiện thiếu tác động vĩnh viễn và thiên **thấp** so với dự báo căn bậc hai (vốn đã gồm tác động này). Phản hồi duy nhất được mô hình hoá là việc sổ lệnh ảo bị cạn. Các bảng độ chính xác phải ghi chú điều này và gắn nhãn độ phủ/độ lệch tương ứng.

---

## 6. Lịch sử SSI

**Phát hiện `CORPORATE_ACTION_REBASE` còn kẽ hở.**

- Việc viết lại chỉ được phát hiện trên các dòng được tải lại (≥ 2 giá đóng cửa dịch theo cùng một hệ số), hoặc từ giá tham chiếu của dòng mới trên HOSE/HNX khi chênh lệch vượt max(0,3%, 1,5 tick) so với phiên ngay trước.
- Sự kiện nhỏ hơn trên các dòng không bao giờ được tải lại, sự kiện trên UPCoM, và phiên công bố muộn có thể bị bỏ sót; lịch sử đã lưu mà không được tải lại có thể vẫn ở cơ sở giá cũ.
- Khi dấu rebase của một mã đang mở (tải toàn bộ lịch sử chưa đủ hoặc bị gián đoạn), ingest không áp dụng dòng nào đã tải cho mã đó, nên lịch sử ngày của mã dừng cập nhật và chu trình chưa "sạch" cho tới khi một lần tải lại đầy đủ được ghi nhận.
- Nếu một lần tải lỗi sau khi chỉ trả về một giá đóng cửa bị viết lại, dòng đó được coi là một hiệu chỉnh thông thường.

---

## 7. Bar và bộ đếm

- **Dòng trong bar (`bars-v2`, FORMULAS §0.4a):** với mỗi mã và phiên, Σ dòng trong các bar (khối lượng, giá trị, khối lượng ngoại mua và bán; bar 15 giây và 60 giây) bằng thay đổi của tổng cộng dồn của sàn trong giờ khớp liên tục. Đã kiểm trên chín phiên 2026-11-16 → 27 (`tests/integration/test_bar_flow_acceptance.py`, chạy chậm).
- **Đó không phải tổng cả ngày:** ATO (hạt giống), ATC, thoả thuận và khối lượng sau đóng cửa không nằm trong bar nào.
- Thay đổi công bố trong giờ nghỉ trưa rơi vào bar đầu tiên của buổi chiều có bản tin của mã đó, nên bar này có thể trông lớn hơn.
- Giá trị khác null đầu tiên của một phía ngoại là hạt giống và không được hạch toán; `FOREIGN_SEED_LATE` chỉ báo lần thấy đầu tiên của mỗi mã, không báo phía thứ hai xuất hiện muộn hơn.
- Giá trị ngoại tính bằng VND là số cổ phiếu × giá khớp cuối, không dùng các trường giá trị của NEO.
- **Reset bộ đếm thật:** chưa xảy ra trong chín phiên đó, nên quy tắc reset chỉ được kiểm trên dữ liệu tổng hợp, và một reset thật chỉ được xác nhận sau 20 khung thấp và 60 giây. Các khung có tổng khối lượng tụt lùi đã bị loại sớm hơn (`STALE_REGRESS`, so với mức cao nhất của phiên), nên một reset thật của tổng khối lượng sẽ không tới được bộ dựng bar: mã sẽ ngừng cập nhật cho tới khi khối lượng vượt mức cũ.

---

## 8. Cảnh báo phụ thuộc hoãn xử lý (web)

### ECharts XSS, [GHSA-fgmj-fm8m-jvvx](https://github.com/advisories/GHSA-fgmj-fm8m-jvvx)
Mức vừa; `echarts` < 6.1.0, đang cài 5.6.0; `npm audit` vẫn báo.

- **Vì sao không khai thác được:** cần một chuỗi `lines` có tooltip, không có `tooltip.formatter` tuỳ chỉnh, và HTML trong `series.data[i].name`. Không có mã nguồn nào dưới `web/src` dùng chuỗi `lines` (hay `lines3D`, bị cấm bởi cùng quy tắc). Mã dễ tổn thương vẫn nằm trong bản đóng gói; `web/src/charts/echartsSeriesGuard.test.ts` sẽ lỗi nếu một trong hai loại xuất hiện dưới dạng chuỗi ký tự. Test không phát hiện tên loại được ghép khi chạy hoặc nhận từ dữ liệu.
- **Điều kiện thoát:** nâng cấp lên `echarts` ^6.1.0 (phiên bản chính: phải kiểm từng biểu đồ, gồm cả bề mặt 3D) trước khi dùng một trong hai loại chuỗi; khi đó có thể bỏ test chặn.

### KaTeX bỏ qua kiểm soát tin cậy, [GHSA-238p-pmpm-9mq7](https://github.com/advisories/GHSA-238p-pmpm-9mq7)
Mức thấp; `katex` < 0.18.2. `katex` trực tiếp là 0.19.1 (ứng dụng nạp CSS của nó), nhưng `rehype-katex` và `micromark-extension-math` yêu cầu `^0.16.0`, nên bản đóng gói vẽ công thức bằng 0.16.47. `npm audit` cũng liệt kê `rehype-katex`, `remark-math` và `micromark-extension-math` vì lý do này.

- **Vì sao không khai thác được:** khai thác cần thêm một lỗ hổng prototype-pollution riêng, và ta không biết lỗ nào trong ứng dụng. Nguồn công thức duy nhất là `web/content/method.{vi,en}.md` đi kèm ứng dụng, điền từ `configs/analytics.yaml` và `configs/limits.yaml` đi kèm; văn bản từ API và người dùng không bao giờ tới bộ vẽ Markdown, ứng dụng không đặt tuỳ chọn `trust`, và các nguồn này không dùng lệnh `\href`, `\url`, `\includegraphics` hay `\html*`. Đầu ra KaTeX không được làm sạch riêng, nên việc hoãn xử lý dựa trên chính các điều kiện này.
- **Điều kiện thoát:** các bản `rehype-katex` và `micromark-extension-math` chấp nhận `katex` ≥ 0.18.2, hoặc một npm override đã kiểm trên trang Phương pháp. Phải xử lý trước khi bộ vẽ Markdown nhận bất kỳ văn bản nào không đi kèm ứng dụng.
