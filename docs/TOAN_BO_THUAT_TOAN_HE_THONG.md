# Tài liệu Đặc tả Toàn bộ Thuật toán Hệ thống Phát hiện URL Độc hại Đa tầng (`web-evidence-v4`)

Tài liệu này mô tả đầy đủ kiến trúc, công thức toán học, siêu tham số, mã giả (pseudocode) và ánh xạ mã nguồn cho toàn bộ **3 tầng phân tích**, **bộ tổng hợp Stacking**, **cơ chế giải thích cục bộ (XAI)** và **quy trình huấn luyện – đánh giá chống rò rỉ dữ liệu**.

---

## 1. Tổng quan Kiến trúc Hệ thống (End-to-End Pipeline)

Hệ thống kết hợp **Học máy đa phương thức (URL + HTML/TLS + Hình ảnh/Ngữ nghĩa)** với **Luật an ninh có kiểm soát**, chạy theo cơ chế **lọc theo tầng có điều kiện (Conditional Cascade)** để tối ưu cả độ chính xác lẫn độ trễ.

```mermaid
flowchart TD
    U["URL đầu vào"] --> V["validate_url_input()\nKiểm tra cú pháp, IDNA, IP, cổng"]
    V -->|Không hợp lệ| ERR["Trả về lỗi đầu vào"]
    V -->|Hợp lệ| L1["Tầng 1: URLDetector\n(src/features.py + src/evidence_models.py)"]
    L1 --> P1["Điểm URL p1 ∈ [0, 1]"]

    P1 --> M{"Chế độ kiểm tra?"}
    M -->|"Chỉ URL"| OUT1["Kết luận theo p1"]
    M -->|"Tự động / Chỉ hai tầng / Kiểm tra sâu"| L2["Tầng 2: inspect_url_layer2()\nDNS dual-stack + Pin IP + TLS + HTML tĩnh"]

    L2 --> HAS{"Có HTTP 2xx\n& HTML hợp lệ?"}
    HAS -->|Không| UNV["Mức: unverified\n(giữ điểm dự phòng p1)"]
    HAS -->|Có| WML["WebDetector\n(Voting RF+ET+HGB hoặc MonotoneContent)"]
    WML --> STACK["combine_two_layers()\nMeta-Stacker + Luật an ninh bảo vệ"]
    STACK --> BASE["Điểm nền hai tầng (base)"]

    BASE --> TRIG{"Kích hoạt Tầng 3?\n(chế độ auto/full & có lý do nghi vấn)"}
    TRIG -->|Không| VERD["verdict_level()\nPhân mức 4 trạng thái"]
    TRIG -->|Có| L3["Tầng 3: inspect_layer3()\nChromium Sandbox + Visual Hash + MiniLM ONNX"]
    L3 --> REW["Điều chỉnh điểm có đối chứng\n(assess)"]
    REW --> VERD
    VERD --> UI["Hiển thị kết quả + Biểu đồ XAI cục bộ\n(app.py)"]
```

### Ánh xạ Mô-đun Mã nguồn
| Thành phần | Tệp mã nguồn |
| :--- | :--- |
| Chuẩn hóa URL & 23 đặc trưng từ vựng/bảo mật | `src/features.py` |
| Lớp mô hình `URLDetector`, `WebDetector`, `MonotoneContent`, `root_domain_weights` | `src/evidence_models.py` |
| Thanh tra Tầng 2 (DNS/IPv6, Pin IP, TLS, HTML/JS, Stacking, `verdict_level`) | `src/layer2_inspector.py` |
| Định tuyến có điều kiện sang Tầng 3 | `src/decision.py` |
| Trình dựng Chromium ngoại tuyến chống Prototype Pollution | `src/render_worker.py` |
| Tải tài nguyên cùng nguồn & đối chiếu chữ ký hình ảnh (Visual Hash) | `src/visual.py` |
| Phân tích ngữ nghĩa MiniLM ONNX & tổng hợp bằng chứng Tầng 3 | `src/layer3.py` |
| Huấn luyện, kiểm định chéo theo miền gốc eTLD+1 & đánh giá | `scripts/train_and_eval.py`, `scripts/train_layer3.py` |
| Giao diện Web Demo & Biểu đồ giải thích cục bộ (XAI) | `app.py` |

---

## 2. Tiền xử lý & Chuẩn hóa Dữ liệu (Canonicalization & Zero-Conflict)

### 2.1. Thuật toán Chuẩn hóa Canonical URL (`canonicalize_url_for_ml`)
Mục tiêu là làm mô hình **bất biến hoàn toàn** với giao thức (`http://` vs `https://`), chữ hoa/thường, tiền tố `www.`, dấu chấm/gạch cuối và các tham số theo dõi quảng cáo:

1. Chuyển toàn bộ URL về chữ thường, loại khoảng trắng hai đầu.
2. Loại bỏ tiền tố giao thức `https://`, `http://`, `ftp://` (ghi nhớ `scheme` để xử lý cổng mặc định).
3. Tách phần authority `user@host:port`:
   - Xóa cổng mặc định (`443` với `https`, `80` với `http`, `21` với `ftp`, `80/443` khi không có scheme); **giữ nguyên** cổng phi chuẩn (ví dụ `:8443`).
   - Xóa dấu `.` cuối tên miền và tiền tố `www.`.
4. Lọc bỏ tham số theo dõi thuần túy (`utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, `utm_content`, `utm_id`, `gclid`, `fbclid`, `mc_cid`, `mc_eid`, `igshid`) **trừ khi** giá trị của chúng chứa `://`, `@`, `http` hoặc `//` (để không xóa nhầm dấu hiệu open-redirect).
5. Xóa dấu `/` ở cuối chuỗi.

### 2.2. Tách Tên miền & Miền gốc eTLD+1 (`split_domain_parts`, `extract_registered_domain`)
- Sử dụng `PublicSuffixList(only_icann=True)` (có danh sách dự phòng 42 hậu tố đa cấp như `.com.vn`, `.co.uk`, `.co.in`, `.com.br`, `.co.id`...) để tách chính xác `(subdomain, sld, tld, subdomain_count)`.
- Trích xuất **miền gốc đăng ký (eTLD+1)**:
  - `include_private=False`: dùng để nhóm Group-CV và tính trọng số `root_domain_weights` (gom toàn bộ subdomain như `0efbd9f.wcomhost.com`, `000o8dc.wcomhost.com` về cùng một nhóm `wcomhost.com`, tránh rò rỉ giữa các fold).
  - `include_private=True`: dùng trong `external_destination()` ở Tầng 2–3 để phân biệt các miền thuê bao dùng chung (ví dụ `a.github.io` $\neq$ `b.github.io`).

### 2.3. Khử Trùng & Cô lập Dữ liệu
1. Hợp nhất `phishing_site_urls.csv` (549.346 dòng) và `malicious_phish.csv` (651.191 dòng) → tổng 1.200.537 dòng.
2. Ánh xạ về `canon = canonicalize_url_for_ml(url)`. Bất kỳ `canon` nào có từ 2 nhãn nhị phân khác nhau trở lên (`nunique(y) > 1`) bị loại bỏ hoàn toàn (**94.743** URL mâu thuẫn đã bị loại).
3. Cô lập **100% miền gốc eTLD+1** của tập Tầng 2 (`layer2_dataset.csv`) ra khỏi tập huấn luyện Tầng 1, đảm bảo độ trùng lặp host/miền gốc giữa Tầng 1 và Tầng 2 bằng **0%**.

---

## 3. Thuật toán Tầng 1: Phân loại Chuỗi URL (`URLDetector`)

### 3.1. Kiến trúc Trích xuất Đặc trưng Lai 173 chiều (`FeatureUnion`)

Tầng 1 kết hợp song song hai nhánh đặc trưng từ chuỗi URL đã chuẩn hóa:

#### Nhánh A — 23 Đặc trưng Từ vựng & Bảo mật (`URLLexicalTransformer` → `StandardScaler`)
| STT | Tên đặc trưng | Định nghĩa / Công thức |
| :-: | :--- | :--- |
| 1–3 | `url_length`, `hostname_length`, `path_length` | Độ dài URL chuẩn hóa, hostname và path |
| 4–12 | `num_dots`, `num_hyphens`, `num_underscores`, `num_slashes`, `num_question_marks`, `num_equals`, `num_at`, `num_ampersands`, `num_percent` | Số lần xuất hiện của từng ký tự cấu trúc URL |
| 13–14 | `num_digits`, `digit_ratio` | Số chữ số và tỷ lệ $\frac{\text{num\_digits}}{\max(1, \text{url\_length})}$ |
| 15, 20 | `domain_entropy`, `url_entropy` | Entropy Shannon: $H(s) = -\sum_{c} p(c)\log_2 p(c)$ |
| 16 | `has_ip_address` | $1$ nếu hostname là IPv4 hoặc IPv6 hợp lệ, ngược lại $0$ |
| 17 | `subdomain_count` | Số cấp tên miền con tính từ `split_domain_parts` |
| 18 | `suspicious_keyword_count` | Số từ khóa nhạy cảm xuất hiện trong URL (25 từ khóa Anh/Việt: `login`, `verify`, `otp`, `xacthuc`, `sinhtrachoc`, `ekyc`...) |
| 19 | `has_shortener` | $1$ nếu hostname thuộc 10 dịch vụ rút gọn (`bit.ly`, `tinyurl.com`, `t.co`...) |
| 21 | `typosquat_similarity` | Độ tương đồng nhái thương hiệu $\in [0, 1]$ (mô tả bên dưới) |
| 22 | `brand_in_subdomain_or_path` | $1$ nếu `sld` không phải thương hiệu gốc nhưng subdomain/path chứa tên thương hiệu khớp **biên từ** (`(?<![a-z0-9])brand(?![a-z0-9])`) hoặc SLD ghép tên thương hiệu |
| 23 | `suspicious_tld` | $1$ nếu TLD thuộc 17 hậu tố rủi ro cao (`xyz`, `top`, `tk`, `ml`, `ga`, `cf`, `gq`, `click`, `icu`...) |

**Thuật toán Phát hiện Nhái mặt chữ (`_find_typosquat_match`):**
1. Bỏ qua nếu `len(sld) < 4` hoặc `sld` trùng khớp chính xác danh sách `POPULAR_BRANDS` (56 thương hiệu toàn cầu và ngân hàng/cơ quan Việt Nam).
2. **Gấp ký tự đồng hình (Homoglyph Folding):** biến đổi `0→o`, `1→l`, `3→e`, `5→s`, `$→s`, `cl→d`, `rn→m`, `vv→w`. Nếu sau khi gấp trùng khớp thương hiệu `b` (ví dụ `claucle` → `claude`, `g00gle` → `google`), trả về `(b, 1.0)`.
3. Nếu không khớp tuyệt đối, tính tỷ số tương đồng Ratcliff/Obershelp (`SequenceMatcher`) với mọi thương hiệu có $|\text{len}(\text{sld}) - \text{len}(b)| \le 2$. Nhận kết quả nếu $\text{ratio} \ge 0.84$ hoặc ($\text{ratio} \ge 0.80$ và cùng ký tự đầu tiên).

#### Nhánh B — 150 Đặc trưng Ký tự N-gram (`TfidfVectorizer` + `TruncatedSVD` + `StandardScaler`)
- Biến đổi chuỗi URL chuẩn hóa qua `TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=10000, sublinear_tf=True)`.
- Giảm chiều thưa xuống 150 chiều đặc bằng `TruncatedSVD(n_components=150, random_state=42)` rồi chuẩn hóa `StandardScaler` và ép kiểu `float32`.

### 3.2. Bộ Phân loại Dual-Boosting (`VotingClassifier`)
Hai mô hình `HistGradientBoostingClassifier` học trên cùng không gian 173 chiều và kết hợp bằng **Soft Voting** (trung bình xác suất):

$$p_{\text{pipe}}(x) = \frac{1}{2}\Big(P_{\text{HGB-tuned}}(y=1 \mid x) + P_{\text{HGB-reg}}(y=1 \mid x)\Big)$$

| Siêu tham số | `hgb_tuned` (chọn qua 3-Fold Group-CV) | `hgb_reg` (điều chuẩn hóa mạnh hơn) |
| :--- | :---: | :---: |
| `max_iter` | 450 | 450 |
| `learning_rate` | 0.08 | 0.04 |
| `max_leaf_nodes` | 63 | 63 |
| `min_samples_leaf` | 20 | 30 |
| `l2_regularization` | 0.3 | 1.0 |
| `class_weight` | `"balanced"` | `"balanced"` |
| `early_stopping` | `True` (`val=0.1`, `patience=25`) | `True` (`val=0.1`, `patience=25`) |

- **Tăng cường dữ liệu chống né tránh query:** Trong quá trình huấn luyện `train_and_eval.py`, 10% mẫu tập train (giữ nguyên nhãn, chỉ thực hiện trong `tr_df`) được nhân bản có nối thêm chuỗi query vô hại (`?ref=home&lang=vi`, `?source=share&page=1`...) để giảm suy giảm Recall khi gặp query padding.

### 3.3. Nhánh Bổ trợ Tên miền Gốc & Sàn Rủi ro (`URLDetector`)
Do một số hậu tố quốc gia/ngành nghề hiếm (như `.google`, `.app`, `.vn`) có tần suất nhãn lệch trong dữ liệu lịch sử, `URLDetector` bao bọc pipeline chính bằng hai quy tắc:

1. **Sàn rủi ro nhái ký tự tuyệt đối:** Nếu `detect_domain_typosquat(host)` có độ tương đồng $\ge 0.99$, ép $p_1 \leftarrow \max(p_1, 0.80)$.
2. **Nhánh hồi quy tên miền gốc độc lập hậu tố (`roots_`):**
   - Chỉ kích hoạt khi URL thỏa `simple_root(url)` (chỉ gồm chữ cái, không có subdomain, không chứa từ khóa yêu cầu nhạy cảm, không thuộc TLD rủi ro/free hosting, không thiếu nguyên âm kiểu DGA, không mạo danh thương hiệu) **và** hậu tố thuộc `supported_` (có ít nhất 1 host lành tính trong train hoặc 411 host Tranco đối chứng) **nhưng** số mẫu gốc trong train $< 10$.
   - Khi kích hoạt, dùng `StandardScaler` + `LogisticRegression(C=0.01)` trên 2 đặc trưng hình thái SLD: $[\text{len}(\text{sld}),\; \frac{|\text{set}(\text{sld})|}{\text{len}(\text{sld})}]$.

**Ngưỡng quyết định Tầng 1:** $\tau = 0.47$ (tối ưu F1 trên tập validation tách theo miền gốc trong lưới $[0.35, 0.65]$).

---

## 4. Thuật toán Tầng 2: Thanh tra Web An toàn & Học máy Hạ tầng

### 4.1. Quy trình Thu thập An toàn (Chống SSRF, DNS Rebinding & Zip Bomb)
```text
Algorithm INSPECT_LAYER2(raw_url, timeout=3.0):
  1. Kiểm tra validate_url_input(raw_url): độ dài <= 4096, scheme ∈ {http, https}, IDNA hợp lệ,
     không chứa userinfo (username@), cổng thuộc _ALLOWED_WEB_PORTS = {80, 443, 8000, 8080, 8443}.
  2. Phân giải DNS toàn diện bằng socket.getaddrinfo(hostname, type=SOCK_STREAM):
     - Duyệt TẤT CẢ bản ghi IPv4 (A) và IPv6 (AAAA).
     - Nếu BẤT KỲ IP nào thuộc vùng không công khai (private/loopback/link-local/multicast/reserved):
       trả về trạng thái chặn ngay (fetch_error).
     - Lưu cặp {hostname: pinned_ip} vào bảng pinned_ips.
  3. Kiểm tra chứng chỉ TLS bằng socket.create_connection((pinned_ip, tls_port)) +
     ctx.wrap_socket(sock, server_hostname=hostname):
     - SSLCertVerificationError -> ssl_valid = False (phân biệt rõ với Timeout -> ssl_valid = None).
     - Trích xuất issuer, ssl_age_days, ssl_days_remaining.
  4. Gửi HTTP GET qua opener có ProxyHandler({}), _PublicRedirect(pinned_ips, max=5),
     _PinnedHTTPHandler(pinned_ips), _PinnedHTTPSHandler(pinned_ips):
     - Mọi bước redirect đều kiểm tra lại cổng, DNS dual-stack và ghim IP mới vào pinned_ips.
     - Nếu final_host != hostname sau redirect: kiểm tra lại TLS và typosquatting/mạo danh trên final_host.
  5. Đọc tối đa MAX_HTML_BYTES = 512,000 byte (cả trước và sau giải nén gzip/deflate).
     Từ chối dữ liệu nhị phân (byte 0x00) hoặc không chứa thẻ HTML.
  6. Phân tích tĩnh HTML/CSS/JS bằng _PageStructureParser (KHÔNG thực thi JS).
```

### 4.2. Phân tích Nội dung Tĩnh & Điểm Luật (`layer2_rule_risk`)
Trình phân tích HTML/CSS/JS tĩnh trích xuất 21 đặc trưng số (`LAYER2_FEATURE_NAMES`) và tính điểm luật cộng dồn $r_{\text{rule}} = \min(1.0, \sum w_i)$:

| Tín hiệu bảo mật | Điều kiện kích hoạt | Trọng số cộng vào $r_{\text{rule}}$ |
| :--- | :--- | :---: |
| Nhái thương hiệu SLD | `typosquat_similarity >= 0.95` / `>= 0.76` | `+0.45` / `+0.30` |
| Mạo danh thương hiệu trong tên miền | `detect_brand_impersonation_in_domain(host)` | `+0.45` (gán `typo = 0.90`) |
| Chứng chỉ TLS lỗi | `ssl_valid is False` | `+0.25` |
| Chứng chỉ TLS mới cấp | `ssl_valid is True` và `ssl_age_days <= 30` | `+0.20` |
| Tiêu đề mạo danh thương hiệu | `<title>` nhắc thương hiệu (không phải bài báo/tin tức) nhưng tên miền không khớp | `+0.35` |
| Form mật khẩu gửi miền ngoài | Có `<input type="password">` và `<form action>` hoặc `fetch`/`XHR`/`sendBeacon` gửi dữ liệu sang miền đăng ký khác | `+0.60` |
| Form mật khẩu trên HTTP | Có `<input type="password">` và không dùng HTTPS | `+0.25` |
| Thẻ `<iframe>` ẩn | Kích thước `0`/`1px` hoặc CSS ẩn (bỏ qua Google Tag Manager `/ns.html`) | `+0.25` |
| Chuyển hướng khác miền gốc | `root(orig_host) != root(final_host)` | `+0.20` |
| Mẫu JS đáng ngờ | `eval(`, `atob(`, `fromCharCode`, `unescape(`, `window.location`, `oncontextmenu` | `min(0.10, 0.04 × số mẫu)` |
| CSS ẩn phần tử nhiều / Favicon ngoài | `hidden_css_hits >= 5` / `external_favicon` | `+0.03` / `+0.03` |

**Cờ cảnh báo cứng (`hard_security_alert`):** Bật `True` khi `typosquat_similarity >= 0.76` **hoặc** `brand_title_mismatch` **hoặc** (`has_password_form` và `external_form_action`).  
**Tín hiệu nhạy cảm mở rộng (phục vụ định tuyến Tầng 3):** Bắt cả ô `<input type="text">` có thuộc tính chứa `password`, `passwd`, `pwd`, `mật khẩu`, `otp`, `cvv`, `cvc`, `số thẻ` (`has_sensitive_input`) và văn bản yêu cầu nhập mật khẩu/OTP/số thẻ (`sensitive_request`).

### 4.3. Mô hình Học máy Tầng 2 (`WebDetector` & `MonotoneContent`)

#### A. Trọng số Cân bằng theo Miền gốc (`root_domain_weights`)
Để tránh một chiến dịch có hàng trăm subdomain (ví dụ 63 subdomain của `wcomhost.com`) áp đảo quá trình huấn luyện, mỗi miền gốc $g = \text{eTLD+1}(h)$ trong lớp $c \in \{0, 1\}$ được gán tổng trọng số bằng nhau trong khi giữ nguyên tổng khối lượng lớp:

$$w_i = \frac{N_c}{G_c \cdot n_{g_i, c}}$$

trong đó $N_c$ là tổng số mẫu lớp $c$, $G_c$ là số miền gốc duy nhất trong lớp $c$, và $n_{g_i, c}$ là số mẫu thuộc miền gốc $g_i$ trong lớp $c$.

#### B. Nhánh chính (Có thông tin TLS): `Ensemble Voting (RF + ET + HGB)`
Từ vector 21 đặc trưng, loại bỏ 4 cột dễ gây shortcut theo thời điểm thu thập: `ssl_age_days` (1), `ssl_days_remaining` (2), `ssl_is_young` (3), `html_length` (15) → còn **17 đặc trưng ổn định** (có thể mở rộng thành `STRICT_DROP_INDICES` bỏ thêm proxy độ giàu trang khi huấn luyện lại).

Kết hợp 3 mô hình bằng Soft Voting có trọng số $[2, 1, 2]$:

$$p_2(x) = \frac{2 P_{\text{RF}}(x) + 1 P_{\text{ET}}(x) + 2 P_{\text{HGB}}(x)}{5}$$

- `RandomForestClassifier(n_estimators=300, max_depth=16, min_samples_leaf=2, class_weight="balanced")`
- `ExtraTreesClassifier(n_estimators=300, max_depth=18, min_samples_leaf=2, class_weight="balanced")`
- `HistGradientBoostingClassifier(max_iter=300, lr=0.05, max_leaf_nodes=31, min_samples_leaf=12, class_weight="balanced")`

#### C. Nhánh Dự phòng khi Thiếu TLS (`MonotoneContent`)
Khi không xác minh được chứng chỉ (`ssl_valid_flag < 0` hoặc `ssl_valid_flag == 1` nhưng thiếu cả tuổi và hạn), `WebDetector` chuyển sang mô hình Logistic Regression **đơn điệu có ràng buộc dương** trên 4 cờ nhị phân $z \in \{0, 1\}^4$ (`typosquat_similarity > 0`, `brand_title_mismatch`, `has_password_form`, `external_form_action`):

$$\min_{\theta_0 \in \mathbb{R},\; \theta_j \ge 0.10} \sum_{i \in \text{OK}} w_i \Big(\log(1 + e^{\eta_i}) - y_i \eta_i\Big) + 5 \|\theta_{1:4}\|_2^2, \quad \eta_i = \theta_0 + z_i^\top \theta_{1:4}$$

Giải bằng thuật toán tối ưu `L-BFGS-B` với đạo hàm giải tích chính xác. Nhờ ràng buộc $\theta_j \ge 0.10$, việc bật thêm bất kỳ cờ rủi ro nào **đảm bảo tăng nghiêm ngặt** xác suất $p_2$ (hiện tại hệ số là $[0.1000, 0.6998, 0.7998, 0.1000]$, xác suất tăng đơn điệu từ $24{,}32\%$ lên $63{,}75\%$).

---

## 5. Thuật toán Tổng hợp Meta-Stacking & Ra Quyết định (`combine_two_layers`, `verdict_level`)

### 5.1. Stacking Meta-Learner (Nested 5-Fold Group-OOF)
Đầu vào của Meta-Learner gồm 3 chiều: $v = [p_1,\; p_2,\; r_{\text{rule}}]^\top$.  
Trong từng outer fold (tách theo miền gốc eTLD+1), điểm $p_2$ của tập train được sinh bằng **inner 4-Fold Group-CV** dùng cùng kiến trúc `Ensemble Voting (RF+ET+HGB)` để tránh overfitting. Meta-Learner là `StandardScaler` + `LogisticRegression(C=1.0, class_weight="balanced")` với trọng số `root_domain_weights`.

Phương trình chuẩn hóa đang triển khai (`web-evidence-v4`):

$$P_{\text{stack}}(v) = \sigma\!\Big(1.5516 \cdot \tilde{p}_1 + 2.5971 \cdot \tilde{p}_2 + 0.0136 \cdot \tilde{r}_{\text{rule}} - 0.5422\Big)$$

*(Tỷ trọng đóng góp độ lớn trọng số: Tầng 2 ML **62,4%**, Tầng 1 URL **37,3%**, Luật cứng **0,3%**.)*

### 5.2. Các Luật Bảo vệ Sau Stacking (`combine_two_layers`)
Nếu không có HTML hợp lệ (`not l2.has_web_data`), trả về nguyên điểm Tầng 1 $p_1$. Khi có HTML:
1. **Xử lý thiếu TLS:** Nếu `ssl_valid is None`, dùng trung bình có trọng số $\text{score} = 0.70\,p_1 + 0.30\,p_2$ thay vì tin hoàn toàn vào nền `MonotoneContent`.
2. **Bảo toàn tín hiệu web mạnh:** Nếu có TLS, $\text{score} \leftarrow \max\!\big(\text{score},\; p_2 \cdot \min(1, 2p_2)\big)$.
3. **Cảnh báo thương hiệu & bảo mật cứng** (kiểm tra trên **cả** `l2.hostname` và miền đích `l2.final_url`):
   - Miền chứa thương hiệu sai trang chính thức (`unexpected_brand_site`): $\text{score} \leftarrow \max(\text{score}, \min(0.80, p_1))$.
   - Nhái ký tự $\ge 0.99$: $\text{score} \leftarrow \max(\text{score}, 0.80)$.
   - Form mật khẩu gửi miền ngoài: $\text{score} \leftarrow \max(\text{score}, 0.60)$.
   - `hard_security_alert`: $\text{score} \leftarrow \max(\text{score}, r_{\text{rule}})$.
   - Dịch vụ hosting miễn phí dùng chung (`pages.dev`, `vercel.app`, `github.io`, `netlify.app`, `blogspot.com`...): $\text{score} \leftarrow \max(\text{score}, p_1, r_{\text{rule}})$.

### 5.3. Phân mức Cảnh báo 4 Trạng thái (`verdict_level`)
Với ngưỡng nguy cơ cao $\tau = 0.47$ và ngưỡng cảnh báo $\tau_{\text{warn}} = 0.35$:
- **`unverified`**: Khi đã bật Tầng 2 nhưng không lấy được HTTP 2xx + HTML hợp lệ.
- **`high`**: Khi $\text{score} \ge \tau$.
- **`review`**: Khi $\tau_{\text{warn}} \le \text{score} < \tau$, **hoặc** có mâu thuẫn giữa hai tầng ($p_1 \ge \tau$ hoặc $p_2 \ge \tau$), **hoặc** $r_{\text{rule}} \ge 0.60$, **hoặc** `hard_security_alert`, **hoặc** `ssl_valid is False`.
- **`low`**: Các trường hợp còn lại.

---

## 6. Thuật toán Tầng 3: Kiểm tra Sâu Có Điều kiện (Visual + Semantic)

### 6.1. Điều kiện Kích hoạt Tự động (`deep_check_reasons`)
Ở chế độ **Tự động (`auto`)**, Tầng 3 chỉ chạy khi có HTML hợp lệ và thỏa ít nhất 1 trong 4 tiêu chí:
1. **Mâu thuẫn hai tầng:** $(p_1 \ge \tau) \neq (p_2 \ge \tau)$.
2. **Dấu hiệu mạo danh:** `brand_title_mismatch` hoặc `typosquat_similarity >= 0.76`.
3. **Thu thập thông tin nhạy cảm:** `has_password_form` hoặc `has_sensitive_input` hoặc `sensitive_request`.
4. **Vùng xám / cần đối chiếu:** $\tau_{\text{warn}} \le \text{base} < \tau$ hoặc `verdict_level == "review"`.

### 6.2. Dựng trang Cách ly & Chống Qua mặt JS (`render_worker.py`, `visual.py`)
- Chạy tiến trình con độc lập `python -B -I src/render_worker.py` có timer cưỡng bức 18 giây (`os._exit(124)`).
- Khởi chạy Chromium headless với `chromium_sandbox=True`, `offline=True`, `service_workers="block"`, `--host-resolver-rules=MAP * ~NOTFOUND`, và header CSP nghiêm ngặt:
  `sandbox allow-scripts; default-src 'none'; form-action 'none'; connect-src 'none'; frame-src 'none'; worker-src 'none'; base-uri 'none'`.
- **Chế độ `auto`:** Ngoại tuyến 100%, không tải thêm bất kỳ tài nguyên mạng nào.  
  **Chế độ `full`:** Tải tối đa 3 script, 3 CSS và 6 ảnh cùng nguồn HTTPS cổng 443 ($\le 480\text{ KB}$/tệp) qua `urllib3.HTTPSConnectionPool` đã **ghim IP** sau `_check_dns()` dual-stack.
- **Chống JS Prototype Pollution & Trễ dựng DOM:** Trước khi JS trang chạy, `page.add_init_script()` sao lưu cố định mọi hàm DOM/RegExp gốc vào closure đóng băng gắn dưới khóa ngẫu nhiên theo phiên (`__pt_snap_<24-hex>`). Sau `550ms`, nếu trang chưa có ô nhạy cảm và văn bản `< 300` ký tự, đợi thêm `700ms` rồi quét lại nhằm bắt phishing kit dựng giao diện bằng `setTimeout`.

### 6.3. Thuật toán Nhận diện Hình ảnh Thương hiệu (`visual.py`)
1. Cắt tối đa 18 vùng đồ họa ứng viên (`img`, `svg`, `canvas`, `[class*="logo"]`) nằm trong vùng phía trên (`y < 440`, khung `1280 × 800`) và chụp toàn màn hình bố cục.
2. Tạo chữ ký nhị phân thô (`signature`): chuyển ảnh xám, thu phóng `24 × 16` (384 bit cho logo) hoặc `32 × 24` (768 bit cho bố cục), loại ảnh phẳng (`std < 12` hoặc `< 8` mức sáng), nhị phân hóa theo trung bình $b_k = \mathbb{I}(a_k < \bar{a})$ (loại nếu tỷ lệ bit $< 8\%$).
3. Tính **độ tương đồng bit đối xứng nền/tiền cảnh** giữa hai chữ ký $n$-bit $a, b$:

$$\text{sim}(a, b) = 1 - \frac{\text{popcount}(a \oplus b)}{\max\Big(1,\; \min\big(\text{popcount}(a) + \text{popcount}(b),\; 2n - \text{popcount}(a) - \text{popcount}(b)\big)\Big)}$$

4. Khớp thương hiệu tham chiếu (`brand_signatures.json`) nếu:
   - Logo có tỷ lệ khung hình tương thích ($0.78 \le \frac{r_x}{r_y} \le 1.28$) và $\text{sim}_{\text{logo}} \ge 0.90$, **hoặc**
   - Bố cục toàn trang có $\text{sim}_{\text{layout}} \ge 0.96$.

### 6.4. Thuật toán Phân tích Ý định Ngữ nghĩa (`layer3.py` — MiniLM ONNX)
1. Tách văn bản hiển thị (tối đa 64.000 ký tự) thành các đoạn trượt dài 300 ký tự (bước nhảy 240). Nếu số đoạn $> 64$, chọn tối đa 40 đoạn chứa từ khóa gợi ý (`otp`, `mật khẩu`, `xác minh`, `suspend`, `khóa`...) kết hợp lấy mẫu đều toàn trang cho đủ 64 đoạn.
2. Mã hóa bằng mô hình đa ngôn ngữ `paraphrase-multilingual-MiniLM-L12-v2` lượng tử hóa INT8 ONNX chạy cục bộ trên CPU (`max_length=128`), áp dụng Attention-Masked Mean Pooling và chuẩn hóa $L_2$:

$$e(s) = \frac{\sum_{t} m_t h_t}{\max\!\big(\|\sum_t m_t h_t\|_2,\; 10^{-9}\big)}$$

3. Tính độ tương đồng cosine lớn nhất với 6 câu neo rủi ro (`RISK`) là $r_i$ và với 6 câu neo đối chứng/cảnh báo an toàn (`CONTROL`) là $c_i$. Đoạn $i$ kích hoạt ý định lừa đảo khi:

$$r_i \ge 0.64 \quad \land \quad (r_i - c_i) \ge \delta_i \quad \land \quad \neg \text{guidance}(s_i)$$

với $\delta_i = 0.04$ nếu đoạn vừa có tính khẩn cấp (`ngay`, `lập tức`, `immediately`) vừa có đe dọa (`khóa`, `đình chỉ`, `suspend`), ngược lại $\delta_i = 0.08$.  
4. Chạy song song luật `direct_pressure(text)` trên toàn bộ 64.000 ký tự (có kiểm tra phủ định `không/đừng/never` và loại trừ câu hướng dẫn an toàn trong phạm vi câu chứa yêu cầu).

### 6.5. Quy tắc Điều chỉnh Điểm Có Đối chứng (`assess`)
- **Nâng điểm mạnh:** Nếu có ô nhập nhạy cảm (`sensitive > 0`) **kèm** ít nhất 1 bằng chứng (`urgent` ngữ nghĩa **hoặc** khớp logo/bố cục trên miền lạ `foreign` **hoặc** form hành động trỏ sang miền đăng ký ngoài `external`):
  $$\text{score} \leftarrow \max(\text{base},\; 0.80,\; p_{\text{fused}})$$
- **Nâng lên vùng cảnh báo:** Nếu `urgent` **hoặc** (`foreign` và khớp bố cục $\ge 0.96$):
  $$\text{score} \leftarrow \max(\text{base},\; 0.35)$$
- **Giảm điểm thận trọng (chỉ cho trang chính chủ đã xác thực):** Chỉ giảm khi khớp thương hiệu chính thức (`official` & không `foreign`), không có ô nhạy cảm, MiniLM hoạt động, HTTPS + SSL hợp lệ, `host` trùng `report.hostname` (đã bỏ `www.`), không có `hard_security_alert`, không thuộc shared hosting, $r_{\text{rule}} < 0.35$ và $\text{base} < \tau$:
  $$\text{score} \leftarrow \min\!\left(\text{base},\; \max\!\left(p_2,\; \frac{\text{base} + p_{\text{fused}}}{2}\right)\right)$$
- **An toàn khi lỗi dựng trang:** Nếu bản dựng lỗi, bị chặn bot (`BLOCKED`) hoặc thiếu MiniLM, giữ nguyên `base` và nâng mọi mức `low` lên `review`.

*(Ghi chú: $p_{\text{fused}} = \sigma(b + \beta^\top [p_1, p_2, r_{\text{rule}}])$ lấy từ `models/layer3_fusion.json` huấn luyện bằng `scripts/train_layer3.py` với `root_domain_weights`.)*

---

## 7. Thuật toán Giải thích Cục bộ (Local XAI trong `app.py`)

Để tránh hiện tượng đảo ngược dấu khi phương sai lớp độc hại lớn hơn lớp lành tính:
1. **Nhóm đặc trưng chỉ tăng rủi ro** (`typosquat_similarity`, `has_ip_address`, `has_shortener`, `brand_in_subdomain_or_path`, `suspicious_tld`, `num_at`, `suspicious_keyword_count`): khi giá trị $v > 0$, đóng góp luôn mang dấu **dương (Đỏ — tăng rủi ro)**:
   $$c_f = \min(3.5,\; v \cdot s_f)$$
2. **Nhóm đặc trưng liên tục** (`url_length`, `hostname_length`, `domain_entropy`, `digit_ratio`...): dùng **z-score có hướng với độ lệch chuẩn gộp đối xứng** quanh trung điểm hai lớp:
   $$\sigma_{\text{pool}} = \sqrt{\frac{\sigma_0^2 + \sigma_1^2}{2}}, \qquad m = \frac{\mu_0 + \mu_1}{2}, \qquad c_f = \operatorname{clip}\!\left(\frac{v - m}{\max(\sigma_{\text{pool}}, 10^{-3})} \cdot \operatorname{sign}(\mu_1 - \mu_0),\; -3.0,\; 3.0\right)$$
3. Bổ sung các thanh bằng chứng trực tiếp từ Tầng 1 (`(p1 - 0.5) × 5`), Tầng 2 ML (`(p2 - 0.5) × 6`), SSL, typosquatting và form mật khẩu ngoài miền; sắp xếp theo $|c_f|$ giảm dần và hiển thị Top 9 yếu tố chi phối mạnh nhất.

---

## 8. Quy trình Đánh giá & Kiểm định Thống kê (`scripts/train_and_eval.py`)

1. **Chia tập chống rò rỉ theo miền gốc (eTLD+1):** Dùng `StratifiedGroupKFold(n_splits=5)` nhóm theo `root_domain` cho cả Tầng 1 (Thí nghiệm 1 & 2) và Tầng 2 + Nested Stacking (Thí nghiệm 3), đảm bảo **0% trùng miền gốc** giữa train và test/validation.
2. **Độ hiệu chuẩn xác suất (Calibration):**
   - **Brier Score:** $\text{Brier} = \frac{1}{N}\sum_{i=1}^N (p_i - y_i)^2$
   - **Expected Calibration Error (ECE, 10 bins):** $\text{ECE} = \sum_{m=1}^{10} \frac{|B_m|}{N}\left|\text{acc}(B_m) - \text{conf}(B_m)\right|$
3. **Khoảng tin cậy Bootstrap 95%:** Lấy mẫu lại có hoàn lại $B = 1.000$ lần trên tập kiểm thử để tính phân vị $[2.5\%, 97.5\%]$ cho Accuracy, F1 và Recall.
4. **Kiểm định McNemar (có hiệu chỉnh liên tục Edwards):** So sánh cặp mô hình $A$ vs $B$ trên cùng tập OOF với $b$ là số mẫu chỉ $A$ đúng, $c$ là số mẫu chỉ $B$ đúng:
   $$\chi^2 = \frac{(|b - c| - 1)^2}{b + c}, \qquad p = P(\chi^2_1 \ge \chi^2)$$
5. **Kiểm thử Độ bền (Robustness Study):** Đánh giá trên 4.000 URL miền mới dưới 6 kịch bản: URL gốc, Đổi giao thức `http↔https`, Đổi hoa/thường & dấu `/`, Biến đổi nhái mặt chữ/subdomain, Nối query vô hại toàn bộ, và Tấn công né tránh chỉ nối query vô hại vào URL độc hại.
