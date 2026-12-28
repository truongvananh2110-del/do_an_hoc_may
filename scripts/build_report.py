"""Regenerate the paired v3/v4 Word and Markdown report from clean_eval outputs."""
import csv
from pathlib import Path
import json
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Inches, RGBColor

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "outputs/clean_eval"
REPORT = ROOT / "docs" / "Tong_Hop_Tat_Ca_Bang_Thong_So"
s = json.loads((DATA/"summary.json").read_text(encoding="utf8"))
a = s["data_audit"]
l = s["layer1_unseen_host_eval"]
meta = s["layer2_stacking_meta"]
live = s["live_ood_meta"]
is_paired = live.get("scope") == "paired_static" and "paired_live" in s
doc = Document(REPORT.with_suffix(".docx")) if REPORT.with_suffix(".docx").exists() else Document()
body = doc._element.body
for child in list(body):
    if child.tag != qn("w:sectPr"):
        body.remove(child)
md = []
normal = doc.styles["Normal"]
normal.font.name = "Arial"
normal.font.size = Pt(10)
normal.paragraph_format.space_after = Pt(5)
normal.paragraph_format.line_spacing = 1.1


def read(file):
    with (DATA / (file+".csv")).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def fmt(value, digits=4):
    return f"{float(value):.{digits}f}".replace(".", ",")


def n(value):
    return f"{int(value):,}".replace(",", ".")


def pct(value):
    return fmt(float(value)*100,2) + "%"


def ci(values):
    return "–".join(fmt(x) for x in values)


def text(line):
    p=doc.add_paragraph(line)
    p.paragraph_format.space_before=Pt(4)
    md.extend([line,""])


def heading(line, new=False):
    p = doc.add_paragraph(line,style="Heading 1")
    p.paragraph_format.space_before=Pt(8)
    p.paragraph_format.space_after=Pt(5)
    if new:
        p.paragraph_format.page_break_before=True
    md.extend(["## "+line,""])


def table(headers, rows, widths, left=1):
    rows=[list(map(str,r)) for r in rows]
    md.extend(["| "+" | ".join(headers)+" |","| "+" | ".join(["---"]*len(headers))+" |"])
    md.extend("| "+" | ".join(r)+" |" for r in rows)
    md.append("")
    t = doc.add_table(rows=len(rows)+1,cols=len(headers))
    margins=OxmlElement("w:tblCellMar")
    for which in ("left","right"):
        value=OxmlElement("w:"+which)
        value.set(qn("w:w"),"65")
        value.set(qn("w:type"),"dxa")
        margins.append(value)
    t._tbl.tblPr.append(margins)
    t.autofit=False
    borders=OxmlElement("w:tblBorders")
    for edge in ("top","bottom","left","right","insideH","insideV"):
        item=OxmlElement("w:"+edge)
        for prop,val in (("val","single"),("sz","4"),("color","CBD5E1")):
            item.set(qn("w:"+prop),val)
        borders.append(item)
    t._tbl.tblPr.append(borders)
    sizes=[Inches(7.45*x/sum(widths)) for x in widths]
    for col,width in zip(t.columns,sizes):
        col.width=width
    for i,row in enumerate([headers]+rows):
        tr=t.rows[i]._tr.get_or_add_trPr()
        tr.append(OxmlElement("w:cantSplit"))
        if i==0:
            tr.append(OxmlElement("w:tblHeader"))
        for j,(cell,value) in enumerate(zip(t.rows[i].cells,row)):
            cell.width=sizes[j]
            prop=cell._tc.get_or_add_tcPr()
            sh=OxmlElement("w:shd")
            sh.set(qn("w:fill"),"1F4E79" if not i else ("EFF5FA" if i%2==0 else "FFFFFF"))
            prop.append(sh)
            p=cell.paragraphs[0]
            p.paragraph_format.space_before=Pt(3)
            p.paragraph_format.space_after=Pt(3)
            p.paragraph_format.line_spacing=1.0
            p.paragraph_format.keep_with_next=not i
            p.alignment=WD_ALIGN_PARAGRAPH.LEFT if j<left else WD_ALIGN_PARAGRAPH.RIGHT
            r=p.add_run(value)
            r.font.size=Pt(9)
            r.bold=not i
            if not i:
                r.font.color.rgb=RGBColor.from_string("FFFFFF")


title="Tổng hợp kết quả phát hiện URL độc hại"
p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=p.add_run(title)
r.bold=True
r.font.size=Pt(17)
r.font.color.rgb=RGBColor.from_string("1F4E79")
md.extend(["# "+title,""])
if is_paired:
    v3, v4 = s["paired_live"]["v3"], s["paired_live"]["v4"]
    text(f"{s['policy_version']} đạt độ chính xác {pct(l['Accuracy'])} trên {n(l['Test_Rows'])} URL kiểm thử. "
         f"Trên {live['n_live_ood']} phản hồi HTTPS, v3 và v4 cùng đạt {pct(v4['full_system_metrics']['Accuracy'])}. "
         f"Bản v4 có {v4['full_system_metrics']['FP']} báo nhầm và {v4['full_system_metrics']['FN']} mẫu bỏ sót, so với "
         f"{v3['full_system_metrics']['FP']} và {v3['full_system_metrics']['FN']} ở v3. Phép đo này chỉ gồm hai tầng đầu.")
else:
    text(f"{s['policy_version']} đạt độ chính xác {pct(l['Accuracy'])} trên {n(l['Test_Rows'])} URL kiểm thử. "
         f"Kết quả được tạo tự động từ `scripts/train_and_eval.py`.")
heading("Bảng 1. Dữ liệu và phạm vi đánh giá")
table(["Hạng mục","Số lượng"],[
    ["Dòng gốc từ hai nguồn URL",n(a["raw_combined_rows"])],
    ["URL chuẩn hóa duy nhất theo nguồn",n(a["old_canonical_unique"])+" / "+n(a["new_canonical_unique"])],
    ["URL bị loại do mâu thuẫn nhãn",n(a["total_canonical_conflicts_removed"])],
    ["URL sau làm sạch",n(a["clean_canonical_urls"])+" trên "+n(a["clean_unique_hosts"])+" host"],
    ["URL tách riêng vì trùng host với tập web",n(a["l1_rows_excluded_for_zero_l2_host_overlap"])],
    ["Kho URL sau tách host",n(a["l1_isolated_pool_urls"])],
    ["Tập huấn luyện nền và host Tranco bổ sung",n(l["Train_Rows"])+" URL và "+n(l["Extra_Reference_Hosts"])+" host"],
    ["Trang có HTTP 2xx và HTML trong dữ liệu web",n(meta["n_total_oof_pages"])+" / "+n(a["layer2_clean_rows"])],
],[65,35])
text("Host là tên máy chủ đã chuẩn hóa. Bản cập nhật giữ bộ phân loại URL nền và cách chia tập ban đầu. Hai bảng sau mô tả quá trình chọn mô hình nền.")
heading("Bảng 2. So sánh cách chia tập qua 5 lượt kiểm định")
rv=s["random_vs_host_meta"]
text(f"Trong {n(rv['sample_size'])} URL, tỷ lệ trùng host trung bình là {fmt(rv['random_mean_host_overlap_pct'],2)}% khi chia ngẫu nhiên và {fmt(rv['host_disjoint_mean_host_overlap_pct'],0)}% khi chia theo host. Các cột ghi trung bình và độ lệch chuẩn.")
def pm(x):
    return x.replace(".",",").replace(" ± "," ± ")
table(["Cách chia","Thuật toán","Accuracy","F1","ROC-AUC","Giây"],
      [["Ngẫu nhiên" if row["Che_Do_Chia"].startswith("Random") else "Theo host",
        row["Thuat_Toan"].replace("HistGradientBoosting","HistGradientBoost").replace(" (150 cây)",""),
        *[pm(row[k]) for k in ("Acc_Mean_Std","F1_Mean_Std","AUC_Mean_Std")],fmt(row["Avg_Train_Sec"],2)]
       for row in read("random_vs_host_5fold")],[15,23,18,18,18,8],2)
heading("Bảng 3. Chọn siêu tham số trong tập huấn luyện")
table(["Tốc độ học","Số lá tối đa","Mẫu/lá","L2","F1","Recall","ROC-AUC"],
      [[pm(row[k]) for k in ("learning_rate","max_leaf_nodes","min_samples_leaf","l2_reg","GroupCV3_F1","GroupCV3_Rec","GroupCV3_AUC")]
       for row in read("hyperparameter_tuning")],[12,11,10,7,20,20,20])
text("Cấu hình được chọn qua 3 lượt kiểm định theo host là "+l["Best_Tuned_Config"]+".")

heading("Bảng 4. Tầng URL trên các host chưa gặp",True)
text(f"Tập kiểm thử gồm {n(l['Test_Rows'])} URL của {n(l['Test_Unique_Hosts'])} host, với {l['Host_Overlap_With_Train']} host trùng tập huấn luyện. "
     f"Ngưỡng nguy cơ cao là {pct(l['Tuned_Threshold'])}. Có {n(l['FP'])} báo nhầm và {n(l['FN'])} mẫu độc hại dưới ngưỡng.")
table(["Nhóm URL","Số mẫu","Số host","Đúng","Sai","Tỷ lệ đúng"],
      [[row["Nhom_URL"],*[n(row[k]) for k in ("So_Mau_Test","So_Host_Duy_Nhat","Doan_Dung","Doan_Sai")],fmt(row["Ty_Le_Dung_Pct"],2)+"%"] for row in read("layer1_per_type")],
      [24,15,15,15,13,18])
text(f"Precision {fmt(l['Precision'])}, recall {fmt(l['Recall'])}, F1 {fmt(l['F1_Score'])}, ROC-AUC {fmt(l['ROC_AUC'])}, ECE {fmt(l['ECE'])}. Khoảng tin cậy bootstrap 95% cho accuracy là {ci(l['Bootstrap_95CI']['accuracy_ci95'])} và cho F1 là {ci(l['Bootstrap_95CI']['f1_ci95'])}.")
heading("Bảng 5. Độ lệch trong dữ liệu web")
table(["Nhãn","Trang","Host","HTML trung vị","HTML < 1.000","Thiếu tuổi TLS","TLS ≤ 30 ngày"],
      [["Lành tính" if not r["label"] else "Độc hại",n(r["n"]),n(r["hosts"]),n(r["median_html"]),n(r["short_html"]),n(r["unknown_age"]),n(r["young"])+" / "+n(r["known_age"])] for r in s["distribution"]],
      [15,10,10,15,16,15,19])
bad=s["distribution"][1]
text(f"Host có nhiều mẫu độc hại nhất chiếm {bad['max_rows_host']}/{bad['n']} dòng. {pct(bad['short_html']/bad['n'])} trang độc hại có dưới 1.000 ký tự HTML. "
     f"Trong {bad['known_age']} ca có tuổi chứng chỉ, {pct(bad['young']/bad['known_age'])} có tuổi từ 0 đến 30 ngày. Giá trị −1 chỉ thông tin thiếu.")
text("Khi huấn luyện, mỗi host trong cùng lớp có tổng trọng số bằng nhau. Bộ phân loại web bỏ độ dài HTML, tuổi chứng chỉ, số ngày còn lại và cờ chứng chỉ mới. Luật riêng vẫn xét tuổi chứng chỉ khi có dữ liệu.")
heading("Bảng 5a. Kiểm định theo host trên các trang có HTML")
table(["Mô hình web","Accuracy","Recall","F1","ROC-AUC"],
      [[r["Thuat_Toan"].replace("Ensemble Voting (RF+ET+HGB)","Voting RF, ET, HGB"),*[pm(r[k]) for k in ("GroupCV5_Acc","GroupCV5_Rec","GroupCV5_F1","GroupCV5_AUC")]] for r in read("layer2_group_cv")],[25,19,18,19,19])
text(f"Kết quả là trung bình và độ lệch chuẩn qua 5 lượt trên {n(meta['n_unique_hosts'])} host. Khi không biết TLS, nhánh nội dung có bốn hệ số dương. Điểm tăng từ {pct(s['weak_tls_p2'][0])} lên {pct(s['weak_tls_p2'][1])} khi bật cả bốn cờ.")
if "strata" in s and "v3" in s["strata"] and "v4" in s["strata"]:
    heading("Bảng 5b. Recall của stacking theo từng nhóm")
    table(["Nhóm","Độc hại","v3 theo dòng","v4 theo dòng","v3 theo host","v4 theo host"],
          [[label,n(s["strata"]["v4"][k]["malicious"]),*[pct(s["strata"][v][k][metric]) for metric in ("Recall","macro_host_recall") for v in ("v3","v4")]] for label,k in [("Tất cả","all"),("HTML < 1.000","html_lt_1000"),("HTML ≥ 1.000","html_ge_1000"),("Thiếu tuổi TLS","age_unknown"),("TLS 0–30 ngày","age_0_30"),("TLS > 30 ngày","age_gt_30")]],[21,12,17,17,16,17])
    text("Recall theo host là trung bình tỷ lệ phát hiện trên từng host có mẫu độc hại. Phân nhóm HTML và tuổi chứng chỉ là hai cách chia riêng.")

heading("Bảng 6. So sánh các cách kết hợp trên dữ liệu web",True)
text(f"Kiểm định lồng theo host sử dụng {n(meta['n_total_oof_pages'])} dự đoán ngoài mẫu ở ngưỡng 50%. Các chỉ số gộp tính trên từng dòng. Việc tách host không loại bỏ khác biệt về cấu trúc trang giữa hai lớp.")
ab=read("layer2_and_stacking_ablation")
names=["Luật","URL","Web","Trung bình","Stacking"]
table(["Phương pháp","Accuracy","Precision","Recall","F1","ROC-AUC","FP","FN"],
      [[name,*[fmt(row[k]) for k in ("Accuracy","Precision","Recall","F1_Score","ROC_AUC")],row["FP"],row["FN"]] for name,row in zip(names,ab)],[20,13,13,11,11,14,9,9])
table(["Phương pháp","F1 theo lượt","PR-AUC","Brier","ECE"],
      [[name,pm(row["GroupCV5_F1_Mean_Std"]),*[fmt(row[k]) for k in ("PR_AUC","Brier","ECE")]] for name,row in zip(names,ab)],[23,26,17,17,17])
mw=meta["meta_weights"]
text("Stacking dùng đầu vào đã chuẩn hóa. Hệ số URL, web, luật và hệ số chặn lần lượt là "+", ".join(fmt(mw[k]) for k in ("p1_url","p2_web_ml","rule_risk","intercept"))+".")
heading("Bảng 6a. Kiểm định McNemar cho stacking")
table(["So với","Chỉ stacking đúng","Chỉ đối chiếu đúng","χ²","Giá trị p"],
      [[name,r["a_better"],r["b_better"],fmt(r["chi2"]),f"{r['p_value']:.3g}".replace(".",",")] for name,k in (("URL","l1"),("Web","l2"),("Trung bình","avg")) for r in [meta["mcnemar_stacking_vs_"+k]]],[19,22,23,18,18])
text("Stacking bỏ sót ít mẫu hơn mô hình web nhưng báo nhầm nhiều hơn. Chênh lệch giữa hai mô hình chưa đạt mức ý nghĩa 5% theo McNemar. Các dòng cùng host có thể phụ thuộc nhau.")
if "strata" in s and "v3" in s["strata"] and "v4" in s["strata"]:
    old,new=[s["strata"][v]["all"] for v in ("v3","v4")]
    text(f"So với v3 trên cùng tập web, stacking v4 giảm số mẫu bỏ sót từ {old['FN']} xuống {new['FN']}, "
         f"nhưng số báo nhầm tăng từ {old['FP']} lên {new['FP']}. Độ chính xác giảm từ {pct(old['Accuracy'])} xuống {pct(new['Accuracy'])}.")
heading("Bảng 7. Độ bền của tầng URL")
table(["Biến thể","Accuracy","Precision","Recall","F1","Δ F1","ROC-AUC"],
      [[name,*[fmt(row[k]) for k in ("Accuracy","Precision","Recall","F1_Score","Delta_F1","ROC_AUC")]] for name,row in zip(["Gốc","Đổi giao thức","Đổi chữ và dấu /","Biến đổi tên miền","Thêm truy vấn","Né tránh (query độc hại)"],read("robustness_unseen_host"))],[25,13,13,12,12,11,14])
text("Thí nghiệm trên 4.000 URL giữ nguyên F1 khi đổi giao thức hoặc đổi chữ và dấu gạch cuối. Thêm tham số truy vấn làm giảm recall rõ nhất.")
text("Quy ước trong các bảng gồm FP là báo nhầm, FN là bỏ sót. Precision đo tỷ lệ đúng trong các cảnh báo cao. Recall đo tỷ lệ mẫu độc hại được phát hiện.")

if is_paired:
    heading("Bảng 8. Đối chiếu trực tiếp trên cùng phản hồi HTTPS",True)
    text(f"Lượt kiểm tra bắt đầu lúc {live['scanned_at'].replace('T',' ')} trên {live['n_benign']} trang đối chứng từng được kiểm tra và {live['n_malicious']} URL do OpenPhish Community Feed gắn nhãn. "
         "Cả hai phiên bản dùng cùng phản hồi, không chạy JavaScript hoặc theo chuyển hướng. Nhãn nguồn chưa được xác minh thủ công.")
    rows=[]
    for k,scope in [("layer1_only_metrics","Chỉ URL"),("full_system_metrics","Gồm dự phòng"),("verified_metrics","Có HTML")]:
        for v,item in s["paired_live"].items():
            m=item[k]
            rows.append([scope,v,sum(m[x] for x in ("FP","FN","TP","TN")),*[fmt(m[x]) for x in ("Accuracy","Precision","Recall","F1_Score")],m["FP"],m["FN"]])
    table(["Phạm vi","Bản","n","Accuracy","Precision","Recall","F1","FP","FN"],rows,[23,7,6,14,14,11,11,7,7],2)
    verified=live["verified_metrics"]
    text(f"Ở ngưỡng {pct(live['threshold_used'])}, phép đo nhị phân dùng điểm URL cho {live['n_unverified']} ca chưa xác minh. "
         f"Trong {live['n_live_ood']-live['n_unverified']} trang có HTML, v4 phân loại đúng {verified['TP']+verified['TN']} trang và phát hiện "
         f"{verified['TP']}/{verified['TP']+verified['FN']} mẫu phishing. Mẫu nhỏ chưa đủ để kết luận hiệu năng chung tăng.")
    table(["Nhãn nguồn","Cao","Cần kiểm tra","Thấp","Chưa xác minh"],
          [[name,*[live["label_by_verdict"][k][str(i)] for k in ("high","review","low","unverified")]] for i,name in enumerate(["Lành tính","Phishing"])],[24,12,22,14,28])
    rev_mal = live["label_by_verdict"]["review"]["1"]
    low_mal = live["label_by_verdict"]["low"]["1"]
    text(f"Bảng phân mức hiển thị của v4 tách riêng các ca chưa xác minh. Có {rev_mal} mẫu phishing có HTML được chuyển sang diện cần kiểm tra và {low_mal} mẫu bị xếp rủi ro thấp.")
elif live.get("n_live_ood", 0) > 0:
    heading("Bảng 8. Kiểm chứng trực tiếp Live OOD", True)
    m1, mf = live["layer1_only_metrics"], live["full_system_metrics"]
    table(["Phạm vi","n","Accuracy","Precision","Recall","F1","FP","FN"],[
        ["Chỉ URL",live["n_live_ood"],*[fmt(m1[x]) for x in ("Accuracy","Precision","Recall","F1_Score")],m1["FP"],m1["FN"]],
        ["Hệ thống",live["n_live_ood"],*[fmt(mf[x]) for x in ("Accuracy","Precision","Recall","F1_Score")],mf["FP"],mf["FN"]],
    ],[25,9,13,13,12,12,8,8])
heading("Bảng 9. Ví dụ phân loại sai trên tập URL cố định")
errs=read("error_analysis")
table(["Dòng CSV","Nhóm","Nhãn","Dự đoán","Điểm"],
      [[idx+2,r["sub_type"],"Độc hại" if r["y"]=="1" else "Lành tính","Độc hại" if r["pred"]=="1" else "Lành tính",pct(r["prob"])] for idx,r in enumerate(errs) if idx in (0,1,2,15,16,17)],[17,25,20,20,18])
text("Số dòng tính cả tiêu đề trong error_analysis.csv. Bảng dùng số dòng thay cho liên kết trực tiếp. Mẫu lỗi cực trị không đại diện cho tần suất lỗi.")
heading("Phạm vi áp dụng và nguồn số liệu")
text("Tầng 3 đã kiểm tra việc phân biệt tên miền nhận biểu mẫu và nội dung yêu cầu OTP trong trang dài. Các ca kiểm thử chức năng này chưa đo độ chính xác trên web thực tế.")
text("Dữ liệu nằm trong outputs/clean_eval, gồm summary.json, các bảng CSV, dự đoán ngoài mẫu và hai tệp đối chiếu live_ood_v3_matched.csv, live_ood_verified.csv. Mã mẫu thay cho URL trong lượt kiểm tra trực tiếp.")
doc.save(REPORT.with_suffix(".docx"))
REPORT.with_suffix(".md").write_text("\n".join(md)+"\n",encoding="utf8")
print("Updated",len(doc.tables),"tables")
