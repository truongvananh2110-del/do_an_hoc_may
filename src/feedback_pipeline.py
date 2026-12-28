"""Active-learning feedback queue and SHA-256 model integrity verification."""
from __future__ import annotations

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import threading
from typing import Iterable

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FEEDBACK_PATH = ROOT / "data/feedback_urls.csv"
DEFAULT_MANIFEST_PATH = ROOT / "models/model_manifest.json"
MODEL_FILENAMES: tuple[str, ...] = (
    "phishing_detector.joblib",
    "layer2_detector.joblib",
    "meta_stacker.joblib",
)
_FEEDBACK_LOCK = threading.Lock()


def compute_sha256(path: Path) -> str:
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_model_manifest(
    model_dir: Path = ROOT / "models",
    policy_version: str = "web-evidence-v4",
    filenames: Iterable[str] = MODEL_FILENAMES,
) -> dict:
    """Compute and persist SHA-256 checksums for all serialized .joblib models."""
    files: dict[str, dict] = {}
    for fname in filenames:
        p = model_dir / fname
        if p.exists():
            files[fname] = {
                "sha256": compute_sha256(p),
                "size_bytes": int(p.stat().st_size),
            }
    manifest = {
        "policy_version": policy_version,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "files": files,
    }
    manifest_path = model_dir / "model_manifest.json"
    tmp = manifest_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, manifest_path)
    return manifest


def verify_model_integrity(model_path: Path, manifest_path: Path | None = None) -> tuple[bool, str]:
    """Verify SHA-256 digest of a .joblib file against model_manifest.json before deserialization."""
    if not model_path.exists():
        return False, f"Không tìm thấy tệp mô hình: {model_path.name}"
    mpath = manifest_path or (model_path.parent / "model_manifest.json")
    if not mpath.exists():
        return True, "Chưa có tệp model_manifest.json (bỏ qua kiểm tra chữ ký)."
    try:
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"Lỗi đọc model_manifest.json: {exc}"
    entry = manifest.get("files", {}).get(model_path.name)
    if not entry:
        return False, f"Tệp {model_path.name} không có trong model_manifest.json."
    actual = compute_sha256(model_path)
    if actual != entry.get("sha256"):
        return False, (
            f"Cảnh báo toàn vẹn SHA-256: {model_path.name} không khớp chữ ký lưu trong manifest. "
            "Từ chối giải tuần tự pickle để tránh mã độc."
        )
    return True, "SHA-256 hợp lệ"


def safe_load_joblib(model_path: Path, manifest_path: Path | None = None):
    """Verify SHA-256 integrity before calling joblib.load()."""
    ok, msg = verify_model_integrity(model_path, manifest_path)
    if not ok:
        raise ValueError(msg)
    return joblib.load(model_path)


def _normalize_feedback_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "source" not in out.columns:
        out["source"] = "unknown"
    if "status" not in out.columns:
        # Curated seeds (tranco, openphish, phishing_database) default to 'curated';
        # user UI submissions enter as 'pending' until explicitly approved.
        out["status"] = out["source"].map(lambda s: "pending" if s == "user_feedback" else "curated")
    else:
        out["status"] = out["status"].fillna(
            out["source"].map(lambda s: "pending" if s == "user_feedback" else "curated")
        )
    if "saved_at" not in out.columns:
        out["saved_at"] = ""
    return out[["url", "sub_type", "source", "status", "saved_at"]]


def load_feedback_df(path: Path = DEFAULT_FEEDBACK_PATH) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["url", "sub_type", "source", "status", "saved_at"])
    return _normalize_feedback_df(pd.read_csv(path))


def _atomic_write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def add_user_feedback(url: str, sub_type: str, path: Path = DEFAULT_FEEDBACK_PATH) -> int:
    """Queue a user-submitted label as status='pending' without overwriting curated seeds."""
    clean_sub = sub_type.strip().lower()
    if clean_sub not in {"benign", "phishing", "defacement", "malware"}:
        raise ValueError(f"Nhãn không hợp lệ: {sub_type}")
    new_row = pd.DataFrame(
        [
            {
                "url": url.strip(),
                "sub_type": clean_sub,
                "source": "user_feedback",
                "status": "pending",
                "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        ]
    )
    with _FEEDBACK_LOCK:
        old = load_feedback_df(path)
        curated = old[old["source"] != "user_feedback"]
        user_rows = pd.concat([old[old["source"] == "user_feedback"], new_row], ignore_index=True)
        user_rows = user_rows.drop_duplicates(subset=["url"], keep="last")
        merged = pd.concat([curated, user_rows], ignore_index=True)
        _atomic_write_csv(merged, path)
        return len(merged)


def update_feedback_status(url: str, status: str, path: Path = DEFAULT_FEEDBACK_PATH) -> bool:
    """Approve or reject a user_feedback item for active-learning retraining."""
    if status not in {"pending", "approved", "rejected"}:
        raise ValueError(f"Trạng thái không hợp lệ: {status}")
    with _FEEDBACK_LOCK:
        df = load_feedback_df(path)
        mask = (df["source"] == "user_feedback") & (df["url"] == url.strip())
        if not mask.any():
            return False
        df.loc[mask, "status"] = status
        _atomic_write_csv(df, path)
        return True


def get_approved_user_feedback(path: Path = DEFAULT_FEEDBACK_PATH) -> pd.DataFrame:
    """Return only explicitly approved user_feedback rows ready for retraining."""
    df = load_feedback_df(path)
    mask = (df["source"] == "user_feedback") & (df["status"] == "approved")
    return df.loc[mask, ["url", "sub_type", "saved_at"]].reset_index(drop=True)
