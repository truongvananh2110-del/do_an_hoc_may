# Tổng hợp kết quả phát hiện URL độc hại

web-evidence-v4 đạt độ chính xác 90,69% trên 40.001 URL kiểm thử. Kết quả được tạo tự động từ `scripts/train_and_eval.py`.

## Bảng 1. Dữ liệu và phạm vi đánh giá

| Hạng mục | Số lượng |
| --- | --- |
| Dòng gốc từ hai nguồn URL | 1.200.537 |
| URL chuẩn hóa duy nhất theo nguồn | 501.408 / 632.883 |
| URL bị loại do mâu thuẫn nhãn | 94.742 |
| URL sau làm sạch | 599.096 trên 183.633 host |
| URL tách riêng vì trùng host với tập web | 103.734 |
| Kho URL sau tách host | 495.362 |
| Tập huấn luyện nền và host Tranco bổ sung | 159.999 URL và 424 host |
| Trang có HTTP 2xx và HTML trong dữ liệu web | 1.762 / 3.977 |

Host là tên máy chủ đã chuẩn hóa. Bản cập nhật giữ bộ phân loại URL nền và cách chia tập ban đầu. Hai bảng sau mô tả quá trình chọn mô hình nền.

## Bảng 2. So sánh cách chia tập qua 5 lượt kiểm định

Trong 60.000 URL, tỷ lệ trùng host trung bình là 59,57% khi chia ngẫu nhiên và 0% khi chia theo host. Các cột ghi trung bình và độ lệch chuẩn.

| Cách chia | Thuật toán | Accuracy | F1 | ROC-AUC | Giây |
| --- | --- | --- | --- | --- | --- |
| Ngẫu nhiên | Logistic Regression | 0,8572 ± 0,0021 | 0,8337 ± 0,0027 | 0,9335 ± 0,0018 | 0,16 |
| Ngẫu nhiên | Decision Tree | 0,8452 ± 0,0044 | 0,8233 ± 0,0050 | 0,8977 ± 0,0060 | 5,89 |
| Ngẫu nhiên | Random Forest | 0,9015 ± 0,0040 | 0,8833 ± 0,0050 | 0,9650 ± 0,0024 | 5,36 |
| Ngẫu nhiên | HistGradientBoost | 0,9144 ± 0,0035 | 0,9002 ± 0,0043 | 0,9744 ± 0,0014 | 18,03 |
| Theo host | Logistic Regression | 0,8493 ± 0,0070 | 0,8250 ± 0,0066 | 0,9267 ± 0,0023 | 0,18 |
| Theo host | Decision Tree | 0,8025 ± 0,0048 | 0,7772 ± 0,0019 | 0,8578 ± 0,0030 | 6,22 |
| Theo host | Random Forest | 0,8715 ± 0,0064 | 0,8470 ± 0,0067 | 0,9388 ± 0,0035 | 5,65 |
| Theo host | HistGradientBoost | 0,8861 ± 0,0048 | 0,8665 ± 0,0058 | 0,9548 ± 0,0029 | 19,36 |

## Bảng 3. Chọn siêu tham số trong tập huấn luyện

| Tốc độ học | Số lá tối đa | Mẫu/lá | L2 | F1 | Recall | ROC-AUC |
| --- | --- | --- | --- | --- | --- | --- |
| 0,1 | 31 | 20 | 0,1 | 0,8608 ± 0,0077 | 0,8494 ± 0,0050 | 0,9505 ± 0,0050 |
| 0,05 | 63 | 30 | 1,0 | 0,8597 ± 0,0059 | 0,8459 ± 0,0089 | 0,9517 ± 0,0034 |
| 0,05 | 127 | 20 | 0,3 | 0,8595 ± 0,0057 | 0,8451 ± 0,0036 | 0,9506 ± 0,0047 |
| 0,04 | 127 | 30 | 1,0 | 0,8594 ± 0,0063 | 0,8458 ± 0,0025 | 0,9504 ± 0,0048 |
| 0,08 | 63 | 20 | 0,3 | 0,8572 ± 0,0031 | 0,8436 ± 0,0055 | 0,9504 ± 0,0046 |

Cấu hình được chọn qua 3 lượt kiểm định theo host là HGB_shallow_lr0.10.

## Bảng 4. Tầng URL trên các host chưa gặp

Tập kiểm thử gồm 40.001 URL của 16.437 host, với 0 host trùng tập huấn luyện. Ngưỡng nguy cơ cao là 64,00%. Có 882 báo nhầm và 2.844 mẫu độc hại dưới ngưỡng.

| Nhóm URL | Số mẫu | Số host | Đúng | Sai | Tỷ lệ đúng |
| --- | --- | --- | --- | --- | --- |
| benign | 22.635 | 9.424 | 21.753 | 882 | 96,10% |
| phishing | 7.631 | 5.930 | 5.983 | 1.648 | 78,40% |
| defacement | 7.209 | 384 | 6.093 | 1.116 | 84,52% |
| malware | 2.526 | 703 | 2.446 | 80 | 96,83% |

Precision 0,9427, recall 0,8362, F1 0,8863, ROC-AUC 0,9694, ECE 0,0239. Khoảng tin cậy bootstrap 95% cho accuracy là 0,9040–0,9096 và cho F1 là 0,8826–0,8899.

## Bảng 5. Độ lệch trong dữ liệu web

| Nhãn | Trang | Host | HTML trung vị | HTML < 1.000 | Thiếu tuổi TLS | TLS ≤ 30 ngày |
| --- | --- | --- | --- | --- | --- | --- |
| Lành tính | 1.588 | 1.580 | 177.336 | 34 | 2 | 535 / 1.586 |
| Độc hại | 174 | 144 | 19.904 | 20 | 49 | 74 / 125 |

Host có nhiều mẫu độc hại nhất chiếm 5/174 dòng. 11,49% trang độc hại có dưới 1.000 ký tự HTML. Trong 125 ca có tuổi chứng chỉ, 59,20% có tuổi từ 0 đến 30 ngày. Giá trị −1 chỉ thông tin thiếu.

Khi huấn luyện, mỗi host trong cùng lớp có tổng trọng số bằng nhau. Bộ phân loại web bỏ độ dài HTML, tuổi chứng chỉ, số ngày còn lại và cờ chứng chỉ mới. Luật riêng vẫn xét tuổi chứng chỉ khi có dữ liệu.

## Bảng 5a. Kiểm định theo host trên các trang có HTML

| Mô hình web | Accuracy | Recall | F1 | ROC-AUC |
| --- | --- | --- | --- | --- |
| Voting RF, ET, HGB | 0,9166 ± 0,0078 | 0,4990 ± 0,0999 | 0,5363 ± 0,0705 | 0,8780 ± 0,0178 |
| HistGradientBoosting (Monotone) | 0,9183 ± 0,0073 | 0,4815 ± 0,1190 | 0,5289 ± 0,0839 | 0,8301 ± 0,0494 |
| Random Forest | 0,9024 ± 0,0125 | 0,5625 ± 0,1123 | 0,5288 ± 0,0663 | 0,8659 ± 0,0209 |
| Extra Trees | 0,8734 ± 0,0262 | 0,6728 ± 0,0700 | 0,5157 ± 0,0663 | 0,8949 ± 0,0167 |

Kết quả là trung bình và độ lệch chuẩn qua 5 lượt trên 1.724 host. Khi không biết TLS, nhánh nội dung có bốn hệ số dương. Điểm tăng từ 22,63% lên 88,00% khi bật cả bốn cờ.

## Bảng 6. So sánh các cách kết hợp trên dữ liệu web

Kiểm định lồng theo host sử dụng 1.762 dự đoán ngoài mẫu ở ngưỡng 50%. Các chỉ số gộp tính trên từng dòng. Việc tách host không loại bỏ khác biệt về cấu trúc trang giữa hai lớp.

| Phương pháp | Accuracy | Precision | Recall | F1 | ROC-AUC | FP | FN |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Luật | 0,8513 | 0,1333 | 0,0920 | 0,1088 | 0,6010 | 104 | 158 |
| URL | 0,7491 | 0,2641 | 0,8621 | 0,4043 | 0,8769 | 418 | 24 |
| Web | 0,9166 | 0,5918 | 0,5000 | 0,5421 | 0,8758 | 60 | 87 |
| Trung bình | 0,9081 | 0,5231 | 0,7816 | 0,6267 | 0,9257 | 124 | 38 |
| Stacking | 0,9449 | 0,7484 | 0,6667 | 0,7052 | 0,9218 | 39 | 58 |

| Phương pháp | F1 theo lượt | PR-AUC | Brier | ECE |
| --- | --- | --- | --- | --- |
| Luật | 0,1092 ± 0,0926 | 0,1498 | 0,1216 | 0,1315 |
| URL | 0,4053 ± 0,0276 | 0,5682 | 0,2092 | 0,3438 |
| Web | 0,5363 ± 0,0705 | 0,6271 | 0,0655 | 0,0683 |
| Trung bình | 0,6273 ± 0,0272 | 0,7752 | 0,0961 | 0,2145 |
| Stacking | 0,7039 ± 0,0449 | 0,7781 | 0,0461 | 0,0421 |

Stacking dùng đầu vào đã chuẩn hóa. Hệ số URL, web, luật và hệ số chặn lần lượt là 1,3252, 1,1686, 0,2478, -2,7925.

## Bảng 6a. Kiểm định McNemar cho stacking

| So với | Chỉ stacking đúng | Chỉ đối chiếu đúng | χ² | Giá trị p |
| --- | --- | --- | --- | --- |
| URL | 392 | 47 | 269,5581 | 1,42e-60 |
| Web | 69 | 19 | 27,2841 | 1,76e-07 |
| Trung bình | 85 | 20 | 39,0095 | 4,22e-10 |

Stacking bỏ sót ít mẫu hơn mô hình web nhưng báo nhầm nhiều hơn. Chênh lệch giữa hai mô hình chưa đạt mức ý nghĩa 5% theo McNemar. Các dòng cùng host có thể phụ thuộc nhau.

## Bảng 7. Độ bền của tầng URL

| Biến thể | Accuracy | Precision | Recall | F1 | Δ F1 | ROC-AUC |
| --- | --- | --- | --- | --- | --- | --- |
| Gốc | 0,9107 | 0,9463 | 0,8423 | 0,8913 | 0,0000 | 0,9693 |
| Đổi giao thức | 0,9107 | 0,9463 | 0,8423 | 0,8913 | 0,0000 | 0,9693 |
| Đổi chữ và dấu / | 0,9100 | 0,9468 | 0,8400 | 0,8902 | -0,0011 | 0,9691 |
| Biến đổi tên miền | 0,9385 | 0,9499 | 0,9062 | 0,9275 | 0,0362 | 0,9837 |
| Thêm truy vấn | 0,9285 | 0,9589 | 0,8728 | 0,9138 | 0,0225 | 0,9762 |
| Né tránh (query độc hại) | 0,9240 | 0,9481 | 0,8728 | 0,9089 | 0,0176 | 0,9758 |

Thí nghiệm trên 4.000 URL giữ nguyên F1 khi đổi giao thức hoặc đổi chữ và dấu gạch cuối. Thêm tham số truy vấn làm giảm recall rõ nhất.

Quy ước trong các bảng gồm FP là báo nhầm, FN là bỏ sót. Precision đo tỷ lệ đúng trong các cảnh báo cao. Recall đo tỷ lệ mẫu độc hại được phát hiện.

## Bảng 8. Kiểm chứng trực tiếp Live OOD

| Phạm vi | n | Accuracy | Precision | Recall | F1 | FP | FN |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Chỉ URL | 88 | 0,8068 | 0,8649 | 0,7273 | 0,7901 | 5 | 12 |
| Hệ thống | 88 | 0,8636 | 0,9706 | 0,7500 | 0,8462 | 1 | 11 |

## Bảng 9. Ví dụ phân loại sai trên tập URL cố định

| Dòng CSV | Nhóm | Nhãn | Dự đoán | Điểm |
| --- | --- | --- | --- | --- |
| 2 | benign | Lành tính | Độc hại | 99,44% |
| 3 | benign | Lành tính | Độc hại | 99,41% |
| 4 | benign | Lành tính | Độc hại | 99,37% |
| 17 | phishing | Độc hại | Lành tính | 0,73% |
| 18 | phishing | Độc hại | Lành tính | 0,96% |
| 19 | defacement | Độc hại | Lành tính | 1,22% |

Số dòng tính cả tiêu đề trong error_analysis.csv. Bảng dùng số dòng thay cho liên kết trực tiếp. Mẫu lỗi cực trị không đại diện cho tần suất lỗi.

## Phạm vi áp dụng và nguồn số liệu

Tầng 3 đã kiểm tra việc phân biệt tên miền nhận biểu mẫu và nội dung yêu cầu OTP trong trang dài. Các ca kiểm thử chức năng này chưa đo độ chính xác trên web thực tế.

Dữ liệu nằm trong outputs/clean_eval, gồm summary.json, các bảng CSV, dự đoán ngoài mẫu và hai tệp đối chiếu live_ood_v3_matched.csv, live_ood_verified.csv. Mã mẫu thay cho URL trong lượt kiểm tra trực tiếp.

