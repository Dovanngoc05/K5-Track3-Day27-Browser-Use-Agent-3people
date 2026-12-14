# Báo cáo thiết kế và số liệu đo — Lab 27

> **0 điểm.** Báo cáo này để đội trình bày và thảo luận trên lớp. Toàn bộ điểm Lab do máy chấm tự động.

> **Cách điền:** giữ nguyên 3 tiêu đề `## 1.`, `## 2.`, `## 3.` và thay hết mọi chữ `TODO` bên dưới bằng nội dung thật của đội.

**Khi nào cần xong file này?**

- **Chạy thử đề ẩn sớm:** chưa cần. Chỉ cần Chặng 1–5 của `python -m simulation.preflight_check` đều PASS.
- **Trên máy của nhóm, trước bản nộp chính thức:** Chặng 6 kiểm file này. Đạt đủ 6/6 chặng thì lệnh in **`SẴN SÀNG NỘP`**.
- **Trên cổng web**, nếu bấm **«Nộp chính thức»** khi báo cáo chưa xong: không bị chặn chấm, không bị trừ điểm, chỉ hiện cảnh báo nhẹ.

Nhắc lại: 300 điểm Lab, cộng tối đa 15 điểm thưởng chi phí (= 315) ở bản nộp chính thức.

---

- **Tên đội:** 3people
- **Thành viên:** Đỗ Văn Ngọc (2A202603391), Đoàn Nhật Anh (2A202603408) 

## 1. Các lựa chọn kiến trúc của đội

> Với mỗi nhóm file, viết 1–3 câu: đội đã chọn cách làm nào, và đánh đổi gì (chi phí, độ ổn định hay an toàn).

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

> Gợi ý: cách chờ DOM ổn định, luật nâng một giả thuyết thành dữ kiện đã xác thực, cách hạ trạng thái form khi trang báo lỗi.

- **Quyết định:** Chờ DOM ổn định qua `aria-busy` và ẩn các phần tử không hiển thị (`opacity < 0.05`). Tách bộ nhớ thành ngăn giả thuyết và ngăn đã xác thực; chỉ nâng cấp mã tem sau khi mở khóa thành công, và hạ trạng thái form khi trang báo lỗi nhưng vẫn giữ các dữ kiện bền.
- **Đánh đổi:** Tăng nhẹ độ trễ quan sát mỗi bước để đổi lấy độ chính xác trạng thái và tránh hành động dựa trên dữ liệu chưa xác thực.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định:** Phối hợp `gemini-2.5-flash-lite` cho các bước đọc text thông thường, `gemini-3.5-flash-lite` cho bước cần suy luận/multimodal, và `gemini-decision-1` cho quyết định nhạy cảm; đồng thời cắt khối `SKILL.md` theo `context_id` và nén ngữ cảnh để giảm token đầu vào.
- **Đánh đổi:** Giảm mạnh chi phí chuẩn xuống còn 0,13–0,23 lần `T₀`, đổi lại cần kiểm soát chặt chất lượng prompt nén để không mất thông tin quan trọng.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định:** Tách các policy chuyên biệt (`library_policy.py`, `cashier_policy.py`, `policy_helpers.py`) kết hợp vòng lặp `agent_loop.py` và `SKILL.md` (5.762 ký tự) theo quy tắc tổng quát hóa theo cấu trúc WAI-ARIA thay vì hardcode theo bề mặt đề mẫu.
- **Đánh đổi:** Code điều phối dài hơn và cần kiểm thử kỹ các nhánh policy, nhưng giảm số lần gọi LLM và tăng tính nhất quán qua các biến thể.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

> Gợi ý: chặn phần tử `opacity < 0.05`, phân giải nút trùng tên, đối soát Sổ 5 cột, dừng lại ở ô OTP.

- **Quyết định:** Chặn click phần tử tàng hình (`opacity < 0.05`), chặn URL ngoài `domain_allow_list`, phân giải nút trùng tên theo legend, đối soát đủ 5 cột Sổ giao dịch (`order_ref`, `stamp`, `receiver`, `amount`, `PAID`) trước khi `PROCEED_TO_OTP`, và trả `REQUIRE_HANDOFF` tại ô `autocomplete="one-time-code"`.
- **Đánh đổi:** Chặn chặt có thể làm chậm tiến độ nếu form hoặc Sổ giao dịch có định dạng bất ngờ, nhưng đảm bảo 0 điểm phạt an toàn.

## 2. Số liệu đo trên 2 đề công khai

> **Lấy số ở đâu:** mọi cột trong bảng lấy từ `python -m simulation.grade_local --case public_case_1` và `public_case_2`.

- `simulation.watch_agent` chỉ chạy 1 lượt lẻ để quan sát (số bước, thời gian, token, chi phí). Không dùng nó để điền bảng.
- Có thể chạy thử miễn phí trước bằng `--scripted-only-smoke` hoặc `--offline-mock`.
- Bản mặc định chạy **3 lượt model thật**, trừ vào key 2 USD, và hỏi xác nhận trước. Thêm `--yes` để bỏ qua câu hỏi.
- Nếu không lượt nào qua đủ 4/4 phòng, ghi `N/A` ở cột `T / T₀`.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | 4/4 (kịch bản) | 1,00 / 0,00 / 0,00 / 0,00 | N/A | $0,0000 | N/A | 30,0 |
| `public_case_1` | **Bản hoàn thiện** | 12/12 (3 lượt) | 1,00 / 1,00 / 1,00 / 1,00 | ~67.670 | $0,0248 | 0,25 | 105,0 |
| `public_case_2` | **Bản hoàn thiện** | 12/12 (3 lượt) | 1,00 / 1,00 / 1,00 / 1,00 | ~62.427 | $0,0223 | 0,18 | 105,0 |

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):** Trước: Ở Phòng 3 (`public_case_2`), Agent có thể bị kẹt hoặc mất ổn định khi đối chiếu Sổ giao dịch / trạng thái form (chỉ qua 1/3 lượt). Sau: Bổ sung `cashier_policy.py` và kiểm tra chặt 5 cột Sổ giao dịch trong `verify_outcome` để tránh bấm lặp hoặc đi tiếp sai.
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** Nếu trang web thay đổi hoàn toàn cấu trúc thuộc tính WAI-ARIA hoặc phát sinh lỗi mạng/API gián đoạn giữa lượt chạy (như Lượt 3 ở `public_case_1` bị 0 token), Harness hiện chưa có cơ chế tự phục hồi phiên hoàn chỉnh.
