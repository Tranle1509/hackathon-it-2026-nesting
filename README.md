# IT Hackathon 2026 – Xếp mảnh rập lên vải (bản thử nghiệm)

Bản nghiên cứu sơ khởi: checker chính xác, solver nền (baseline), solver dùng động cơ sparrow, công cụ đo trên bộ train
và công cụ chuyển đáp án sang định dạng trang demo của cuộc thi.

> **Lưu ý thể lệ (Điều 9, 10, 22):** mã vòng chung kết phải viết trong 24 giờ thi. Mã này chỉ dùng lại được
> nếu đã công khai trước 26/12/2026 và khai báo, và phần đó không được tính điểm sáng tạo/kỹ thuật.
> Mã được viết với sự hỗ trợ của Claude (Anthropic) – nhớ khai báo công cụ AI.
> sparrow (MIT) và jagua-rs (MPL-2.0) là mã nguồn mở của bên thứ ba – phải khai báo nếu dùng.

## Cài đặt

```
python -m pip install numpy scipy shapely
python -m pip install numba xgboost   # chỉ cần cho note/ (3 model theo NOTE của nhóm)
git clone https://github.com/miqua2308/ITHackathon.git dataset
```

Động cơ sparrow (cần Rust). Trên Windows dùng bộ công cụ GNU; `dlltool` lấy từ llvm-tools của Rust:

```
rustup-init.exe -y --default-host x86_64-pc-windows-gnu --profile minimal
rustup component add llvm-tools
mkdir engines\llvm-dlltool
copy %USERPROFILE%\.rustup\toolchains\stable-x86_64-pc-windows-gnu\lib\rustlib\x86_64-pc-windows-gnu\bin\llvm-ar.exe engines\llvm-dlltool\dlltool.exe
git clone https://github.com/JeroenGar/sparrow.git engines\sparrow
cd engines\sparrow
git checkout 6186a79
git apply ..\..\patches\sparrow-target-width.patch
set PATH=..\llvm-dlltool;%PATH%
cargo build --release --features only_final_svg
```

`patches/sparrow-target-width.patch` là phần đội sửa trong sparrow: thêm tùy chọn `--target-width` để sparrow **dừng ngay khi dải
đã vừa tấm vải** (≤ 6000 mm) thay vì nén tiếp vô ích; nhờ vậy CPU được chuyển sang thử thêm bộ. Patch cũng thêm 2 tùy chọn chỉ
dùng để đo: `--simpl-tolerance` (đơn giản hoá hình mảnh) và `--concavity-cutoff` (lấp khe hẹp); solver không dùng chúng.

## Chạy

```
# solver mạnh (v8, xếp theo khối): solver nền làm mức sàn, sparrow xếp các khối vài bộ rồi ghép sát nhau dọc tấm vải; tổng 110 giây
python -m nest.solve_sparrow dataset/train/set_000000.json -o out/sol.json --svg out/sol.svg --time 110

# solver nền (chỉ cần Python)
python -m nest.solve dataset/train/set_000000.json -o out/sol.json --svg out/sol.svg --time 60

# kiểm tra một đáp án bất kỳ (theo đúng luật trong đề)
python -m nest.checker dataset/train/set_000000.json out/sol.json

# đo trên 20 bộ train
python scripts/bench.py --count 20 --time 30 --angles 4 --jobs 10 --tag baseline_a4
python scripts/bench_sparrow.py --count 20 --time 110 --parallel-sets 1 --tag sparrow_v8   # thêm --only set_000400 ... để chạy vài bộ
python scripts/bench_sparrow.py --tag thu --set PHASE_B_CHUNK=30   # đổi tạm một hằng số của solve_sparrow khi đo
python scripts/tune_sparrow.py --sets set_000000 set_000400 --time 50 --configs cold_5x4 inc_2x10

# test checker với ví dụ trong đề
python scripts/test_checker.py

# chuyển đáp án sang file nạp được trên trang demo
python scripts/to_site.py dataset/train/set_000000.json out/sol.json out/sol_site.json

# ablation theo NOTE: Model 1 (Bottom-Left), Model 2 (BLF + Best-Fit + multi-start + SA), Model 3 (Model 2 + XGBoost)
python scripts/ablation.py --models 1 2 3 --time 110      # 20 bộ đo, ~75 phút; chạy dở thì chạy lại để làm tiếp
python -m note.ml data --sets 120                         # tạo lại dữ liệu huấn luyện từ bộ train ngoài 20 bộ đo
python -m note.ml train                                   # huấn luyện lại 2 mô hình XGBoost -> note/models/*.json
```

## Web demo của đội

```
python web/server.py --port 8000
```

Mở http://127.0.0.1:8000 rồi:

1. **Bộ rập:** chọn 1 trong 1000 bộ train, mở tệp JSON hoặc dán JSON. Trang hiện kích thước vải, số loại mảnh, diện tích 1 bộ,
   trần theo diện tích và hình từng loại mảnh.
2. **Thuật toán:** "Nhanh" (solver nền) hoặc "Mạnh" (sparrow), chỉnh thời gian tối đa (≤ 115 giây), bấm **Xếp vải**.
3. **Kết quả:** số bộ, % dùng vải, vải thừa, thời gian, trạng thái checker; sơ đồ phóng to/kéo được, rê chuột xem mảnh,
   bấm vào mảnh để làm nổi cả bộ.
4. **Các lần chạy:** bảng so sánh các lần chạy (vd. Nhanh vs Mạnh trên cùng bộ), tải JSON đáp án hoặc JSON cho trang BTC.
5. **Chấm tệp đáp án:** tải lên một JSON đầu ra bất kỳ để chấm bằng checker; nếu sai, trang liệt kê từng vi phạm
   (mảnh ra ngoài vải, khe < 1 mm, thiếu mảnh, mảnh bị méo/lật…).

Máy chủ Python dùng NumPy và Shapely cho solver/checker (`web/requirements.txt`); giao diện là HTML/CSS/JS thuần
(`web/static/`). Mỗi lần chỉ chạy một tác vụ xếp vì cả hai thuật toán dùng gần hết nhân CPU.

## Deploy Vercel

Ứng dụng cần Python server chạy nền để xử lý API, solver và luồng cập nhật trực tiếp; vì vậy Vercel chỉ phục vụ giao diện,
còn backend chạy trên Render.

1. Đẩy repository lên GitHub.
2. Trên Render, tạo **Blueprint** từ repository này và deploy cấu hình trong `render.yaml`. Quá trình build cài các thư viện
   cần thiết và tải bộ train công khai vào `dataset/`.
3. Trên Vercel, import cùng repository. `vercel.json` đã build giao diện và chuyển tiếp `/api/*` tới backend Render.
4. Chờ Render báo backend healthy, sau đó mở URL Vercel để kiểm tra.

Render Free có tài nguyên CPU hạn chế và có thể ngủ khi không hoạt động; lần gọi đầu có thể chậm và solver chạy chậm hơn máy
cá nhân. Backend trên Linux dùng solver dự phòng cho chế độ **Mạnh** nếu chưa build engine Sparrow cho Linux.

## Kiểm tra trên trang demo (https://it-hackathon-2026.vercel.app/)

1. Mở file đầu vào (ví dụ `dataset/train/set_000000.json`) bằng Notepad, copy toàn bộ, **dán vào ô "JSON đầu vào"**.
   Đừng dùng nút "Mở tệp JSON": nút này đổi tên mảnh thành A, B, C… và trùng tên với bộ mẫu, khiến bước sau báo "Không tìm thấy mảnh".
2. Bấm **"Nạp bố trí"**, chọn file `*_site.json` tạo bằng `scripts/to_site.py`.
3. Xem số **"Vi phạm"**, rồi bấm **"Nộp"** để xem số bộ, vải thừa và trạng thái.

Điểm khác của trang demo so với đề (đã kiểm tra mã nguồn trang):
- Chỉ tự nhận ra góc xoay 0/90/180/270°; góc khác phải kèm trường `rotation` (độ, 0–<360), `x`, `y` (`to_site.py` đã thêm).
- Giới hạn tối đa **400 mảnh** trên tấm vải.
- Khi xuất, trang ghi `piece_id` dạng `A1`, `A2`… (tên loại + số thứ tự), khác với đề (`piece_id` = tên loại).

Đã đối chiếu: đáp án 29 bộ của `set_000000` được trang chấm **HỢP LỆ, 29 bộ, vải thừa 1.723.078,985 mm²**,
trùng khớp tuyệt đối với `nest/checker.py`.

## Cấu trúc

| File | Nội dung |
|---|---|
| `nest/geometry.py` | Đọc JSON, diện tích, phép xoay + dời, khớp cứng (rigid fit) như checker của BTC |
| `nest/checker.py` | Checker vector: bản sao cứng (ε = 1e-6), nằm trong vải, khe ≥ 1 mm, đủ bộ |
| `nest/blf.py` | Solver nền: nở mảnh 0,5 mm, chia dải 1 mm, xếp tham lam theo "biên phải" (frontier) |
| `nest/solve.py` | Lệnh giải 1 bộ bằng solver nền; luôn tự kiểm tra lại và bỏ bộ lỗi trước khi xuất |
| `nest/sparrow_bridge.py` | Chuyển đề sang định dạng sparrow (khe 1,02 mm, xoay tự do), chạy/dừng tiến trình sparrow, đọc kết quả về float64; trượt "cửa sổ" 6000 mm dọc dải để giữ nhiều bộ đủ nhất |
| `nest/blocks.py` | Xếp theo khối: chọn cỡ khối, ghép khối bằng knapsack, trượt khối sát nhau / xoay 180° (`Lineups`), lắp khối thành đáp án |
| `scripts/tune_blocks.py` | So sánh cỡ khối / cách chia luồng bằng "số bộ lẻ" |
| `scripts/tune_phaseb.py` | So sánh lịch pha 2: 1 lượt dài hay nhiều lượt ngắn nối tiếp, chạy tiếp từ khối tốt nhất hay chạy lại từ đầu |
| `scripts/tune_restart.py` | So sánh lịch pha 1: 1 lượt dài hay nhiều lượt ngắn (nhiều seed) |
| `scripts/tune_sparrow_cfg.py` | So sánh cài đặt của sparrow: chia thời gian khám phá/nén, đơn giản hoá hình, lấp khe hẹp |
| `nest/solve_sparrow.py` | `solve()` = v8 (mức sàn, chạy song song với pha 1 → pha 1 xếp các cỡ khối ~30 mảnh song song → ghép sát nhau → pha 2 nén đúng các khối cần cho n+1 bộ, lượt ~20 s); `solve_strip()` = v5: mức sàn bằng solver nền → pha 1 dò các số bộ có cửa (≤ 84% trần) song song → pha 2 mọi lượt đua vào số bộ kế tiếp: lượt "tiếp" (từ dải n+1 ngắn nhất) và lượt "nối" (từ n bộ + 1 bộ) |
| `scripts/tune_sparrow.py` | So sánh cách chia luồng / kiểu khởi đầu bằng độ dài dải cho n+1 bộ |
| `patches/sparrow-target-width.patch` | Phần sửa trong sparrow: `--target-width` (dừng sớm khi dải vừa tấm vải); `--simpl-tolerance`, `--concavity-cutoff` để đo |
| `nest/render.py` | Vẽ SVG (trục y hướng lên như đề) |
| `scripts/bench.py`, `scripts/bench_sparrow.py` | Đo n, tỉ lệ dùng vải, thời gian trên nhiều bộ train |
| `nest/site_format.py`, `scripts/to_site.py` | Chuyển đáp án sang file nạp được trên trang demo |
| `web/server.py`, `web/static/` | Web demo: chọn bộ rập, xếp, xem sơ đồ, so sánh, chấm và tải đáp án |
| `note/engine.py` | Máy xếp theo NOTE (numba): dải 1 mm, Bottom-Left / Bottom-Left-Fill, vị trí ứng viên theo lưới Y 2 mm, chấm điểm Bottom-Left, Best-Fit, mép phải hoặc bằng cây XGBoost |
| `note/solver.py` | Model 1 (Bottom-Left), Model 2 (multi-start 10 chiến lược + SA/local search trên thứ tự và góc xoay), Model 3 (Model 2 + ML) |
| `note/ml.py`, `note/models/*.json` | Giai đoạn 3: tạo dữ liệu, huấn luyện XGBoost chấm vị trí ứng viên và chọn chiến lược theo đặc trưng bộ đề |
| `scripts/ablation.py` | Chạy 3 model trên 20 bộ đo, kiểm tra bằng checker, in tổng n, vải thừa, % dùng vải, thời gian, số đáp án hợp lệ |

## Kết quả

Solver nền (20 bộ train, 30 giây/bộ):

| Phiên bản | Tỉ lệ dùng vải TB | Tổng n | Hợp lệ |
|---|---|---|---|
| Baseline, 4 góc (0/90/180/270°) | **71,5%** | 342 | 20/20 |
| Baseline, 8 góc | 71,0% | 339 | 20/20 |
| Baseline, 16 góc | 66,1% | 306 | 20/20 |

Solver mạnh (20 bộ train như trên, máy 16 nhân / 22 luồng):

| Phiên bản | Thời gian/bộ | Tỉ lệ dùng vải TB | Tổng n | Hợp lệ |
|---|---|---|---|---|
| Solver nền, 4 góc | 30 s | 71,5% | 342 | 20/20 |
| sparrow v1: thử 4 số bộ song song, 2 bộ đề chạy cùng lúc | 90 s | 75,8% | 363 | 20/20 |
| sparrow v4: mức sàn + "đua" + dừng sớm khi vừa vải | ≤ 108 s | 76,8% | 369 | 20/20 |
| sparrow v5: v4 + lượt "nối" + bỏ số bộ vô vọng | ≤ 108 s | 77,3% | 370 | 20/20 |
| sparrow v6: xếp theo khối + ghép bằng knapsack | ≤ 108 s | 81,4% | 390 | 20/20 |
| sparrow v7: v6 với khối ~30 mảnh, pha 2 thử thêm khối lớn | ≤ 108 s | 81,4% | 390 | 20/20 |
| **sparrow v8: pha 2 nhắm thẳng n+1 bộ + trượt các khối sát vào nhau** | ≤ 108 s | **81,9%** | **393** | 20/20 |

v6 không kém v5 ở bộ nào, hơn ở 17/20 bộ (`set_000250` +3, `set_000600` +2). So với solver nền: +48 bộ trên 20 bộ đề.

v7 cho kết quả trùng v6 ở cả 20 bộ (lợi ~1% về mm/bộ khi tinh chỉnh chưa đủ để thêm trọn 1 bộ); giữ v7 vì đa dạng hơn.

v8 hơn v7 ở 3 bộ (`set_000400` 31 → 32, `set_000600` 31 → 32, `set_000950` 23 → 24), không kém ở bộ nào. Hai thay đổi:

- **Trượt khối sát nhau.** Trước đây các khối đứng cạnh nhau như hộp chữ nhật, cách nhau 1,02 mm từ "tường" tới "tường".
  Nhưng mép các mảnh không phẳng, nên khối sau còn trượt sang trái được vài mm cho tới khi các *mảnh* (không phải
  tường) cách nhau 1,02 mm; một khối cũng có thể xoay 180° nếu mép khớp hơn. Mỗi đường nối lấy lại ~2–5 mm, cả tấm
  10–58 mm (`blocks.Lineups`: so mép hai khối theo từng dải ngang 0,25 mm, rồi quy hoạch động chọn dãy khối + hướng).
- **Pha 2 nhắm thẳng n+1 bộ.** Sau pha 1, tính dãy khối ngắn nhất chứa n+1 bộ và nó dư bao nhiêu mm so với tấm vải;
  mọi luồng nén đúng các cỡ khối trong dãy đó, mỗi lượt ~20 giây (khởi đầu từ khối tốt nhất, seed mới, có đích độ
  dài). Hết mỗi lượt thì tính lại dãy và đích. v8 cũng bỏ lượt "nối" cả tấm (bỏ đi không làm giảm bộ nào) và không để trống
  luồng ở pha 1 khi bộ có ít cỡ khối.

Lịch pha 2 (`scripts/tune_phaseb.py`, 3 bộ, 50 giây, 5 luồng, khởi đầu từ cùng một khối): 1 lượt 50 s nén được 1,80%,
3 lượt 16 s 1,88%, 5 lượt 10 s 1,37%. Cùng một cỡ khối, chỉ đổi seed mà độ dài đã chênh ~3%, nên v8 chia lượt ~20 s để
mỗi lượt sau bắt đầu từ khối tốt nhất.

**Đã thử sau v8 nhưng không giữ** (đều nằm trong mức may rủi, nên solver vẫn là v8):

| Thử nghiệm | Tổng n (20 bộ) | Ghi chú |
|---|---|---|
| v8 | **393** | |
| Pha 2 gộp 2 khối đã trượt thành 1 khối rồi cho sparrow chạy tiếp | 392 | `set_000450` +1, `set_000400` và `set_000950` −1 (thiếu 17 mm; pha 1 kém may) |
| Pha 1 dài hơn: 70% thời gian thay vì 45% | 392 | `set_000600` −1 (đạt 31,93 "bộ lẻ") |

Pha 2 chỉ thêm được 1 bộ ở ~2/20 bộ đề; phần lớn kết quả đến từ pha 1. Nhiều bộ đề nằm sát ngưỡng (vd. `set_000600`
31,93, `set_000350` 9,95, `set_000700` 28,95 "bộ lẻ"), nên chạy lại có thể lệch ±1 bộ chỉ vì seed. Log của solver giờ in
"số bộ lẻ của các khối" (n + phần bộ tiếp theo đã vừa chỗ trống) để so cài đặt mượt hơn so với n.

Khởi động lại ở pha 1 (`scripts/tune_restart.py`, 4 trường hợp, 40 giây, 5 luồng cùng một cỡ khối; độ dư so với khối
ngắn nhất từng thấy, thấp hơn là tốt hơn): 1 lượt 40 s **0,89%**, 2 lượt 20 s 1,95%, 3 lượt 13 s 2,12%, 1 lượt 20 s rồi
khởi đầu ấm 20 s 1,13%. Lượt dài thắng rõ, nên pha 1 giữ một lượt dài cho mỗi cỡ khối.

Cài đặt của sparrow (`scripts/tune_sparrow_cfg.py`, 40 giây, 5 seed, độ dư của khối tốt nhất / trung vị):

| Cài đặt | 4 trường hợp lượt 1 | 4 trường hợp lượt 2 |
|---|---|---|
| Mặc định (80% khám phá, 20% nén) | 0,91% / 2,30% | 0,70% / 1,82% |
| 60% khám phá | 0,79% / 2,19% | 0,73% / 1,96% |
| 40% khám phá | | 0,62% / 1,77% |
| 90% khám phá | 0,88% / 2,48% | |
| Không đơn giản hoá hình mảnh | 1,36% / 2,92% | |
| Không lấp khe hẹp | 0,84% / 2,61% | |
| Tắt cả hai | 1,47% / 2,90% | |

Chia thời gian khám phá/nén không đổi gì rõ (±0,1%, đổi chiều giữa hai lượt). Đơn giản hoá hình (phình mảnh ≤ 0,1% diện
tích) nên giữ: tắt nó thì sparrow chậm hẳn (36–51 đỉnh/mảnh) và khối dài hơn ~0,5%. Đo trên đáp án v8, khoảng cách tới mảnh
gần nhất có trung vị 1,07–1,18 mm (luật: ≥ 1 mm), nên phần vải mất vì mảnh phình chỉ cỡ 0,2%.

Lấp lỗ: xếp xong vẫn còn ~15% vải trống, nên đã thử đặt thêm một bộ, mảnh lớn vào dải cuối tấm, mảnh nhỏ vào lỗ giữa
các mảnh (lưới 0,5 mm, tìm chỗ bằng tích chập FFT, 72 góc xoay). Không thêm được bộ nào. Các lỗ chỉ chứa ~3% diện tích một
bộ, toàn mảnh nhỏ. Ở các bộ đề sát ngưỡng, mảnh lớn nhất xoay kiểu gì cũng rộng hơn dải cuối: `set_000700` 190,8 mm so
với 155 mm còn lại, `set_000000` 177,9 so với 154, còn `set_000600` chỉ dư 1,7 mm. Trượt mối nối theo hình chính xác (thay
cho dải 0,25 mm) chỉ được thêm ~0,13 mm mỗi mối nối, nên cũng không giữ.

Pha 2 chạy lại từ đầu (seed mới, tới hết giờ) thay vì chạy tiếp từ khối tốt nhất: thử riêng thì nén được nhiều hơn
(`scripts/tune_phaseb.py`, 6 trường hợp, 55 giây, khởi đầu từ khối trung vị: chạy lại 1,46%, chạy tiếp 1,04%, nửa nọ nửa
kia 1,19%), nhưng chạy cả 20 bộ chỉ được **392** (`set_000350` +1, `set_000400` và `set_000600` −1). Trong solver thật,
khối của pha 1 là khối tốt nhất trong 5 cỡ (đã "may"), nên lượt mới khó thắng nó; nên giữ cách chạy tiếp.

Chia 20 luồng CPU cho sparrow (`scripts/tune_sparrow_cfg.py --slots --workers`, 6 trường hợp, 40 giây, độ dư của khối
tốt nhất so với khối ngắn nhất từng thấy ở mọi cách chia): 5 lượt × 4 luồng **0,75%**, 3 × 7 0,79%, 4 × 5 1,06%, 7 × 3
1,82%, 2 × 10 1,89%. Giữ 5 × 4.

Giữ lại một thay đổi nhỏ: solver nền (mức sàn, ~6 giây) giờ chạy trên luồng chính trong lúc sparrow xếp các khối, nên
sparrow có thêm ~6 giây.

Khối tuần hoàn (không giữ). Đo trên khối của sparrow, mép trái và mép phải mỗi khối hở trung bình ~10 mm so với thành
thẳng; trượt các khối sát nhau chỉ lấy lại 2–4 mm, nên mỗi mối nối còn ~15–26 mm gần như trống (2,6–5% chiều dài khối).
Đã sửa sparrow để xếp "tuần hoàn": mỗi mảnh phải tránh cả bản sao của mọi mảnh lệch đúng một chu kỳ, nên các khối lặp lại
khớp vào nhau, không còn mép thẳng. Đáp án hợp lệ (khe ≥ 1,02 mm cả giữa các bản sao), nhưng sparrow tìm kém hơn hẳn:
sau 38 giây, chu kỳ dài hơn khối thường 0–8% (`set_000000`, `set_000100`, `set_000600`, `set_000850`); cho gấp 3 thời gian
vẫn dài hơn 0,9–2,5%. Bắt đầu từ khối thường rồi ép tuần hoàn thêm 20 giây: ngắn thêm ~0,2%, so với ~0,1% khi chạy tiếp
như cũ, vẫn trong mức may rủi. Nên bỏ hướng này; sparrow giữ nguyên bản vá cũ.

Giới hạn góc xoay (`scripts/tune_sparrow_cfg.py --configs base d4 d8 aligned`, 6 trường hợp, 40 giây, 5 seed, 2 lượt;
độ dư của khối tốt nhất / trung vị): xoay tự do **0,77% / 2,56%**, căn cạnh dài nhất theo mép vải (`aligned`: 2 cạnh dài
nhất × 4 góc vuông) 1,32% / 2,61%, 8 góc 2,75% / 4,11%, 4 góc 2,99% / 4,06%. Giữ xoay tự do: sparrow cần các góc lệch
nhỏ (các mảnh trong đề vốn lệch 0–2° so với trục) để mảnh khớp chặt.

Các hướng trong tab NOTE của nhóm:

- **Giai đoạn 1** (Bottom-Left, kiểm tra va chạm, kiểm tra hợp lệ) đã có trong `nest/blf.py` (solver nền) và
  `nest/checker.py`.
- **BLF và multi-start** đã có: solver nền thử lại với thứ tự xáo trộn, pha 1 chạy 5 lượt sparrow song song. Local
  search chính là sparrow (guided local search có trọng số).
- **Simulated Annealing trên thứ tự mảnh** (`scripts/try_sa_order.py`, 60 giây, giải mã bằng Bottom-Left): mục tiêu là
  xếp hơn solver nền một bộ. SA làm dải ngắn đi 1,8–2,9% nhưng vẫn dài hơn tấm vải 2,5–13%:
  `set_000450` 6889 → 6767 mm, `set_000000` 6338 → 6152, `set_000700` 6466 → 6286, `set_000250` 6308 → 6191.
  Mỗi lần xếp thử bằng Python mất ~1 giây, nên SA chỉ thử được 41–84 cách xếp, không thêm được bộ nào.
- **Chọn chiến lược thích nghi** (giai đoạn 3, ML), tức chọn cỡ khối cho từng bộ đề (`scripts/block_choice.py`,
  509 lượt pha 1 trong log cũ của 20 bộ đề). Kết quả là khối tốt nhất ngắn đi bao nhiêu so với hiện tại:
  - biết trước cỡ tốt nhất và dồn cả 5 luồng vào đó: chỉ ngắn hơn 0,18%;
  - mô hình học (đoán từng bộ đề từ 19 bộ còn lại): −0,03% và −0,06%, một cách còn dài hơn 0,23%.
  
  Nhiễu seed của một lượt là ~0,38%; muốn thêm 1 bộ ở các bộ đề sát ngưỡng cần ngắn hơn ~0,5–1%. Nên giữ cách
  hiện tại: một lượt cho mỗi cỡ khối.

**Ablation study theo NOTE** (`note/`, `scripts/ablation.py`). Làm đủ 3 giai đoạn của NOTE trên một máy xếp mới (numba,
không dùng sparrow), rồi so 3 model trên 20 bộ đo, cùng 110 giây/bộ; mọi đáp án đều qua checker.

- **Model 1** (giai đoạn 1): Bottom-Left, mảnh xếp theo diện tích giảm dần, 4 góc xoay, không lấp lỗ.
- **Model 2** (giai đoạn 2): Bottom-Left-Fill (lấp cả lỗ giữa các mảnh) với điểm Best-Fit = X + bề rộng mảnh +
  β·khe hở trung bình bên trái. Multi-start 10 chiến lược (thứ tự mảnh × cách chấm) song song, rồi Simulated Annealing
  trên thứ tự mảnh + góc xoay từng mảnh để xếp n+1 bộ; 25% thời gian cuối là local search (không nhận bước tệ hơn).
- **Model 3** (giai đoạn 3): Model 2 + 2 mô hình XGBoost học trên 120 bộ train khác (không trùng 20 bộ đo):
  - chấm vị trí ứng viên (25 470 mẫu; nhãn = độ dài dải khi đặt mảnh ở đó rồi xếp nốt bằng Best-Fit). Dùng riêng thì
    xếp kém Best-Fit 3,1%, cộng thêm vào điểm Best-Fit thì tốt hơn 0,9% (20 bộ train chưa thấy), nên Model 3 dùng cách cộng;
  - chọn chiến lược theo đặc trưng bộ đề (1 200 mẫu): chỉ thử 6 chiến lược được xếp hạng cao nhất.

| Model | Tổng n | Vải thừa (m²) | % dùng vải TB | Thời gian/bộ | Hợp lệ |
|---|---|---|---|---|---|
| Model 1: Bottom-Left | 316 | 61,29 | 66,0% | 0,8 s | 20/20 |
| Model 2: BLF + Best-Fit + multi-start + SA | 381 | 37,87 | 79,0% | 108 s | 20/20 |
| Model 3: Model 2 + XGBoost | 382 | 37,63 | 79,1% | 109 s | 20/20 |
| v8 (sparrow + khối) | **393** | **32,62** | **81,9%** | 105 s | 20/20 |

- Giai đoạn 2 mang lại gần hết: +65 bộ so với Model 1, hơn ở cả 20 bộ đề. Chủ yếu nhờ lấp lỗ và Best-Fit; SA chỉ thêm được
  bộ ở 6/20 bộ đề.
- ML: Model 3 hơn Model 2 đúng **1 bộ** (`set_000600` 30 → 31), bằng ở 19 bộ còn lại. Chiến lược có ML cho đáp án tốt nhất ở
  9/20 bộ đề, nhưng chỉ ở 1 bộ đề nó thêm được trọn 1 bộ. 1 bộ vẫn nằm trong mức may rủi của SA, nên đây là bằng chứng yếu; bằng chứng
  rõ hơn là phép đo trên bộ train chưa thấy ở trên (+0,9% độ dài dải).
- Model 3 vẫn kém v8 11 bộ: xếp tham lam theo luật, dù có học, không nén chặt bằng sparrow (tối ưu liên tục,
  xoay tự do). Solver chính vẫn là v8.

Tinh chỉnh khối (`scripts/tune_blocks.py`, 6 bộ, 45 giây, đo "số bộ lẻ" = 6000 mm ÷ mm/bộ tốt nhất):

| Cấu hình | Tổng n (6 bộ) | Số bộ lẻ so với cấu hình tốt nhất từng bộ |
|---|---|---|
| 5 lượt × 4 luồng, khối ~30 mảnh | **91** | **99,8%** |
| 5 × 4, khối ~60 mảnh (v6) | 90 | 98,9% |
| 5 × 4, khối ~120 mảnh | 88 | 98,9% (nhưng tốt nhất ở `set_000950`) |
| 10 × 2, 5 cỡ khối × 2 seed | 89 | 98,8% |
| 10 × 2, 10 cỡ khối | 89 | 98,1% |

**Vì sao xếp theo khối tốt hơn:** mọi bộ giống hệt nhau, nên thay vì bắt sparrow xếp một lúc 300–400 mảnh, ta xếp
khối m bộ (~60 mảnh) thật chặt rồi lặp lại dọc tấm vải. Với cùng thời gian, sparrow hội tụ tốt hơn hẳn trên bài nhỏ
(vd. `set_000000`: khối 3 bộ đạt mật độ 85,7% sau 40 giây, cả tấm chỉ ~81% sau 100 giây); đường ranh thẳng giữa các
khối gần như không tốn gì. Các khối cỡ khác nhau được ghép bằng bài toán cái túi không giới hạn (quy hoạch động theo số bộ, tính đúng tới mm lẻ).

| Bộ đề | Trần diện tích | Solver nền | v1 | v5 | v6 | v8 | % dùng vải (v8) |
|---|---|---|---|---|---|---|---|
| `set_000000` | 35,9 | 27 | 29 | 29 | **30** | **30** | 83,6% |
| `set_000050` | 23,6 | 17 | 18 | 18 | **19** | **19** | 80,7% |
| `set_000100` | 21,0 | 15 | 16 | 16 | **17** | **17** | 80,8% |
| `set_000150` | 10,8 | 7 | 8 | 8 | **9** | **9** | 83,3% |
| `set_000200` | 25,0 | 17 | 17 | 19 | **20** | **20** | 80,0% |
| `set_000250` | 42,0 | 30 | 33 | 33 | **36** | **36** | 85,7% |
| `set_000300` | 21,9 | 16 | 17 | 17 | **18** | **18** | 82,2% |
| `set_000350` | 12,1 | 9 | 9 | 9 | **9** | **9** | 74,6% |
| `set_000400` | 36,9 | 28 | 29 | 30 | 31 | **32** | 86,7% |
| `set_000450` | 36,4 | 26 | 25 | 28 | **29** | **29** | 79,8% |
| `set_000500` | 12,9 | 9 | 10 | 10 | **10** | **10** | 77,8% |
| `set_000550` | 12,5 | 9 | 9 | 9 | **10** | **10** | 80,1% |
| `set_000600` | 37,1 | 25 | 29 | 29 | 31 | **32** | 86,2% |
| `set_000650` | 18,9 | 13 | 15 | 15 | **16** | **16** | 84,8% |
| `set_000700` | 35,0 | 26 | 27 | 27 | **28** | **28** | 80,0% |
| `set_000750` | 11,0 | 8 | 8 | 9 | **9** | **9** | 81,7% |
| `set_000800` | 17,6 | 12 | 13 | 13 | **14** | **14** | 79,6% |
| `set_000850` | 16,8 | 12 | 13 | 13 | **14** | **14** | 83,3% |
| `set_000900` | 20,5 | 15 | 16 | 16 | **17** | **17** | 83,0% |
| `set_000950` | 28,8 | 21 | 22 | 22 | 23 | **24** | 83,5% |

Thử nghiệm tinh chỉnh (`scripts/tune_sparrow.py`, 6 bộ, 50 giây cho n+1 bộ, đo độ dài dải so với tấm vải):

| Cách dùng 20 luồng | Dải TB | Ghi chú |
|---|---|---|
| 5 lượt × 4 luồng, xếp từ đầu | 102,5% | tốt nhất ở bộ ít bộ (n+1 = 9, 16) |
| 2 × 10, xếp từ đầu | 103,0% | |
| 5 × 4, nối từ n bộ + 1 bộ | 102,9% | |
| 2 × 10, nối từ n bộ + 1 bộ | 102,5% | tốt nhất ở bộ nhiều bộ (n+1 = 14, 23, 30, 31) |
| 10 × 2, nối | 103,8% | chia quá vụn |

→ v5 chạy cả hai kiểu song song (3 lượt "tiếp" + 2 lượt "nối") và chỉ thử số bộ ≤ 84% trần diện tích
(v4 chưa bao giờ vượt 81,3%), các lượt thừa làm seed phụ.

Ghi chú: ở hầu hết các bộ, dải cho n+1 bộ chỉ còn dài hơn tấm vải 1–3% sau 2 phút; muốn lên thêm bộ nữa cần thuật toán
nén tốt hơn chứ không chỉ thêm thời gian (vd. `set_000000`: 30 bộ cần dải 6000 mm, tốt nhất đạt 6066 mm).
