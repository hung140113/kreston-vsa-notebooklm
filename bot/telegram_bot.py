#!/usr/bin/env python3
"""
Telegram Bot tra cứu nhanh Chuẩn mực Kiểm toán Việt Nam (VSA).
- Chỉ dùng Python stdlib (không cần cài thư viện ngoài).
- Tự động đồng bộ dữ liệu Markdown từ GitHub repo public (lệnh /sync).
- Tìm kiếm nhanh bằng BM25 (hỗ trợ tiếng Việt không dấu/có dấu + ưu tiên mã VSA).
- Trả lời ngắn gọn, trích dẫn chính xác qua Gemini REST API.
"""

import html as html_lib
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

# --- Cấu hình ---
GITHUB_REPO = os.environ.get("GITHUB_REPO", "hung140113/kreston-vsa-notebooklm")
GITHUB_BRANCH = os.environ.get("GITHUB_BRANCH", "main")
RAW_BASE = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}"

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

# Danh sách Telegram user ID được phép dùng (phân tách bằng dấu phẩy). Bỏ trống = cho phép tất cả.
ALLOWED_USER_IDS = {
    s.strip() for s in os.environ.get("ALLOWED_USER_IDS", "").split(",") if s.strip()
}

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCAL_INDIV_DIR = REPO_ROOT / "individual"
LOCAL_INDEX_FILE = REPO_ROOT / "00_MUC_LUC_TONG_HOP.md"

SYSTEM_PROMPT = """Bạn là trợ lý tra cứu nhanh Chuẩn mực Kiểm toán Việt Nam (VSA) trên Telegram.
Nguyên tắc bắt buộc:
1. Chỉ trả lời dựa trên phần TÀI LIỆU THAM KHẢO được cung cấp bên dưới. Tuyệt đối không bịa thêm quy định không có trong tài liệu.
2. Trả lời NGẮN GỌN, súc tích, dễ đọc trên điện thoại (khoảng 120–280 từ trừ khi người dùng yêu cầu chi tiết hơn).
3. Cách trình bày ĐẸP và THOÁNG:
   - Mở đầu bằng 1 câu tóm tắt ngắn gọn (có mã chuẩn mực và số Thông tư).
   - Chia thành 2–4 mục rõ ràng, mỗi mục cách nhau 1 dòng trống.
   - Tiêu đề mục viết in đậm: **Tên mục** (không thêm dấu * hay # trước tiêu đề).
   - Dưới mỗi mục dùng gạch đầu dòng đơn giản bắt đầu bằng "• " (KHÔNG lồng bullet con, KHÔNG dùng dấu * làm bullet).
   - Ghi trích dẫn đoạn ở cuối ý trong ngoặc đơn, ví dụ: (Đoạn 03, A2).
   - Không dùng bảng Markdown, không chèn URL (hệ thống sẽ tự gắn link chuẩn mực).
4. Nếu tài liệu cung cấp không đủ để trả lời, nói thẳng: "Trong các đoạn trích tìm được chưa thấy quy định cụ thể về vấn đề này."
"""

STD_CODE_RE = re.compile(
    r"\b(vsqc|vsa|vsre|vsae|vsrs)\s*[-_]?\s*(\d{1,4})\b", re.IGNORECASE
)
WORD_RE = re.compile(r"[a-z0-9_]+")
VI_WORD_RE = re.compile(r"[^\s\.,;:!?()\[\]{}\"'/\\|]+")
# Lọc stopword TRƯỚC khi bỏ dấu để không làm mất từ khóa như "cơ" (trong "cơ sở dẫn liệu") vì nhầm với "có"!
STOPWORDS_ACCENTED = {
    "là", "và", "của", "cho", "trong", "khi", "với", "như", "các", "những", "một",
    "có", "không", "được", "theo", "này", "kia", "gì", "nào", "sao", "thế",
    "về", "từ", "đến", "tại", "để", "ra", "vào", "hay", "hoặc", "nếu", "thì",
    "mà", "đã", "sẽ", "đang", "còn", "bị", "bởi", "trên", "dưới", "sau", "trước",
    "bao", "nhiêu", "kể", "tên", "gồm", "mấy", "hỏi", "mình", "em", "anh", "chị",
    "bạn", "nhé", "vậy", "đi", "ở", "tôi", "t", "m",
}
STOPWORDS = {
    "la", "va", "cua", "cho", "trong", "khi", "voi", "nhu", "cac", "nhung", "mot",
    "khong", "duoc", "theo", "nay", "kia", "gi", "nao", "sao", "the", "ve", "tu",
    "den", "tai", "de", "ra", "vao", "hay", "hoac", "neu", "thi", "ma", "da", "se",
    "dang", "con", "bi", "boi", "tren", "duoi", "sau", "truoc",
    "quy", "dinh", "chuan", "muc", "viet", "nam", "hoi", "minh", "em", "anh",
}


def load_dotenv(env_path: Path):
    """Đọc file .env đơn giản nếu tồn tại."""
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        os.environ.setdefault(k, v)


def strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    low = text.lower()
    out = []
    for raw_w in VI_WORD_RE.findall(low):
        if raw_w in STOPWORDS_ACCENTED:
            continue
        norm = strip_accents(raw_w)
        for t in WORD_RE.findall(norm):
            if len(t) > 1 and t not in STOPWORDS:
                out.append(t)
    return out


def extract_query_phrases(query: str) -> tuple[list[str], list[str]]:
    """Tách các cụm từ có dấu & không dấu (2..5 từ) sau khi bỏ stopword câu hỏi."""
    words = [w for w in VI_WORD_RE.findall(query.lower()) if w and w not in STOPWORDS_ACCENTED]
    # Bỏ thêm từ nối 'quy', 'định', 'chuẩn', 'mực' khi tạo phrase chỉ mục phụ
    accented = []
    unaccented = []
    max_n = min(5, len(words))
    for n in range(max_n, 1, -1):
        for i in range(len(words) - n + 1):
            ph = " ".join(words[i : i + n])
            if ph not in accented:
                accented.append(ph)
            uph = strip_accents(ph)
            if uph not in unaccented:
                unaccented.append(uph)
    return accented, unaccented


def http_get_text(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "VSA-Telegram-Bot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def http_post_json(url: str, payload: dict, timeout: int = 60) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class VSAIndex:
    """Chỉ mục BM25 gọn nhẹ trên toàn bộ chuẩn mực VSA + bảng thuật ngữ."""

    def __init__(self):
        self.chunks: list[dict] = []
        self.doc_freqs: Counter = Counter()
        self.avgdl: float = 1.0
        self.standards_meta: dict[str, dict] = {}
        self.glossary_entries: dict[str, str] = {}
        self.last_synced: str = "Chưa đồng bộ"

    def _split_document(self, filename: str, text: str):
        lines = text.splitlines()
        title = ""
        code = ""
        issuer = ""
        status = ""
        source_url = ""
        for ln in lines[:15]:
            if ln.startswith("# ") and not title:
                title = ln[2:].strip()
            elif ln.startswith("- **Mã chuẩn mực**:"):
                code = ln.split(":", 1)[1].strip()
            elif ln.startswith("- **Văn bản ban hành**:"):
                issuer = ln.split(":", 1)[1].strip()
            elif ln.startswith("- **Tình trạng**:"):
                status = ln.split(":", 1)[1].strip()
            elif ln.startswith("- **Nguồn**:"):
                source_url = ln.split(":", 1)[1].strip()

        norm_code = re.sub(r"\s+", " ", code).upper() if code else filename.replace(".md", "").replace("_", " ").upper()
        key_code = re.sub(r"[^A-Z0-9]", "", norm_code)
        if not source_url:
            source_url = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/individual/{filename}"

        if filename != "Thuat_ngu_kiem_toan.md":
            self.standards_meta[key_code] = {
                "code": norm_code,
                "title": title,
                "issuer": issuer,
                "status": status,
                "filename": filename,
                "url": source_url,
                "github_url": f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/individual/{filename}",
            }

        # Tách bảng thuật ngữ riêng để tra cứu nhanh /dinhnghia
        if filename == "Thuat_ngu_kiem_toan.md":
            sections = re.split(r"\n(?=##\s+)", text)
            for sec in sections:
                sec = sec.strip()
                if sec.startswith("## "):
                    first_line = sec.splitlines()[0][3:].strip()
                    self.glossary_entries[strip_accents(first_line.lower())] = sec

        # Chunking theo heading hoặc nhóm đoạn (~1.400 ký tự/chunk)
        header_ctx = f"[{norm_code}] {title}" + (f" ({issuer})" if issuer else "")
        body_start = text.find("\n---\n")
        body = text[body_start + 5 :].strip() if body_start != -1 else text

        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        buf = []
        buf_len = 0
        current_heading = ""

        def flush():
            nonlocal buf, buf_len
            if not buf:
                return
            chunk_text = "\n\n".join(buf)
            full_label = f"{header_ctx}" + (f" — {current_heading}" if current_heading else "")
            combined = full_label + " " + chunk_text
            raw_lower = combined.lower()
            norm_text = strip_accents(raw_lower)
            tokens = tokenize(combined)
            if tokens:
                self.chunks.append({
                    "code": norm_code,
                    "key_code": key_code,
                    "label": full_label,
                    "text": chunk_text,
                    "raw_lower": raw_lower,
                    "norm_text": norm_text,
                    "tokens": Counter(tokens),
                    "len": len(tokens),
                })
            buf = []
            buf_len = 0

        for p in paragraphs:
            if p.startswith("## ") or p.startswith("### "):
                flush()
                current_heading = re.sub(r"^#+\s*|\*\*", "", p).strip()
                buf.append(p)
                buf_len = len(p)
                continue
            if buf_len + len(p) > 2400 and buf:
                flush()
            buf.append(p)
            buf_len += len(p)
        flush()

    def build_from_docs(self, docs: list[tuple[str, str]]):
        self.chunks = []
        self.doc_freqs = Counter()
        self.standards_meta = {}
        self.glossary_entries = {}

        for fn, text in docs:
            self._split_document(fn, text)

        for ch in self.chunks:
            for term in ch["tokens"].keys():
                self.doc_freqs[term] += 1

        total_len = sum(ch["len"] for ch in self.chunks)
        self.avgdl = (total_len / len(self.chunks)) if self.chunks else 1.0
        self.last_synced = time.strftime("%d/%m/%Y %H:%M:%S")

    def load_from_local(self) -> int:
        if not LOCAL_INDIV_DIR.exists():
            return 0
        docs = []
        for fp in sorted(LOCAL_INDIV_DIR.glob("*.md")):
            docs.append((fp.name, fp.read_text(encoding="utf-8")))
        if docs:
            self.build_from_docs(docs)
        return len(docs)

    def sync_from_github(self) -> int:
        """Tải danh sách file từ 00_MUC_LUC_TONG_HOP.md trên GitHub và rebuild index."""
        idx_md = http_get_text(f"{RAW_BASE}/00_MUC_LUC_TONG_HOP.md")
        filenames = sorted(set(re.findall(r"`([A-Za-z0-9_]+\.md)`", idx_md)))
        # Chỉ lấy file chuẩn mực + thuật ngữ (loại file nhóm 01_..10_)
        indiv_files = [fn for fn in filenames if not re.match(r"^\d{2}_", fn)]
        if not indiv_files:
            raise RuntimeError("Không tìm thấy danh sách file individual/ trong mục lục GitHub.")

        docs = []
        for fn in indiv_files:
            content = http_get_text(f"{RAW_BASE}/individual/{fn}")
            docs.append((fn, content))
            # Cập nhật cache local nếu thư mục tồn tại
            if LOCAL_INDIV_DIR.exists():
                (LOCAL_INDIV_DIR / fn).write_text(content, encoding="utf-8")

        self.build_from_docs(docs)
        return len(docs)

    def search(self, query: str, top_k: int = 14) -> list[dict]:
        if not self.chunks:
            return []

        q_tokens = tokenize(query)
        accented_phrases, unaccented_phrases = extract_query_phrases(query)
        q_low = query.lower()
        is_list_query = any(w in q_low for w in ("nào", "gồm", "những", "phân loại", "kể tên", "loại"))
        mentioned_codes = {
            (m.group(1) + m.group(2)).upper() for m in STD_CODE_RE.finditer(query)
        }
        n_docs = len(self.chunks)
        k1 = 1.5
        b = 0.75

        scored = []
        for idx, ch in enumerate(self.chunks):
            score = 0.0
            dl = ch["len"]
            tf_map = ch["tokens"]
            for t in q_tokens:
                tf = tf_map.get(t, 0)
                if tf == 0:
                    continue
                df = self.doc_freqs.get(t, 1)
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = tf + k1 * (1.0 - b + b * dl / self.avgdl)
                score += idf * (tf * (k1 + 1.0)) / denom

            raw_l = ch["raw_lower"]
            norm_t = ch["norm_text"]

            # Ưu tiên RẤT MẠNH cho cụm từ chính xác có dấu tiếng Việt (VD: "cơ sở dẫn liệu")
            for ph in accented_phrases:
                w_cnt = len(ph.split())
                if ph in raw_l:
                    occ = min(raw_l.count(ph), 5)
                    score += (w_cnt ** 2) * (4.0 + 1.2 * occ)
                elif strip_accents(ph) in norm_t:
                    occ = min(norm_t.count(strip_accents(ph)), 4)
                    score += (w_cnt ** 2) * (1.5 + 0.4 * occ)

            # Nếu người dùng hỏi liệt kê/phân loại ("có những ... nào"), ưu tiên đoạn liệt kê (a), (i), "chia thành"...
            if is_list_query and score > 0:
                if any(m in raw_l for m in ("chia thành", "bao gồm:", "gồm:", "dạng sau:", "sau đây:")):
                    score += 6.0
                if "(a)" in raw_l and "(b)" in raw_l:
                    score += 5.0
                if "(i)" in raw_l and "(ii)" in raw_l:
                    score += 5.0

            # Ưu tiên mạnh nếu người dùng nhắc đúng mã chuẩn mực (VD: VSA 530)
            if mentioned_codes and ch["key_code"] in mentioned_codes:
                score = score * 2.5 + 12.0

            if score > 0:
                scored.append((score, idx, ch))

        scored.sort(key=lambda x: x[0], reverse=True)

        # Lấy top chunks và tự kèm đoạn liền kề (+1) cho 2 kết quả mạnh nhất để không bị cắt mất danh sách dài
        selected_indices = []
        seen = set()
        for _, idx, _ in scored:
            if idx not in seen:
                selected_indices.append(idx)
                seen.add(idx)
            if len(selected_indices) >= top_k:
                break

        extras = []
        for _, idx, ch in scored[:2]:
            nxt = idx + 1
            if nxt < len(self.chunks) and nxt not in seen and self.chunks[nxt]["key_code"] == ch["key_code"]:
                extras.append(nxt)
                seen.add(nxt)

        # Ghép extra ngay sau top-2 (giữ tổng tối đa top_k + 2)
        final_indices = selected_indices[:2] + extras + selected_indices[2:]
        return [self.chunks[i] for i in final_indices[: top_k + 2]]

    def lookup_standard(self, raw_code: str) -> dict | None:
        key = re.sub(r"[^A-Z0-9]", "", raw_code.upper())
        if key in self.standards_meta:
            return self.standards_meta[key]
        # Cho phép gõ tắt số (VD: /tra 240 -> VSA240)
        if key.isdigit():
            for prefix in ("VSA", "VSRE", "VSAE", "VSRS", "VSQC"):
                if prefix + key in self.standards_meta:
                    return self.standards_meta[prefix + key]
        for k, meta in self.standards_meta.items():
            if key in k:
                return meta
        return None

    def lookup_glossary(self, term: str) -> list[str]:
        q = strip_accents(term.lower()).strip()
        if not q:
            return []
        exact = [v for k, v in self.glossary_entries.items() if k == q]
        if exact:
            return exact[:3]
        partial = [v for k, v in self.glossary_entries.items() if q in k]
        return partial[:3]


def ask_gemini(question: str, chunks: list[dict]) -> str:
    if not GEMINI_API_KEY:
        return "⚠️ Chưa cấu hình `GEMINI_API_KEY`."

    context_parts = []
    for i, ch in enumerate(chunks, 1):
        context_parts.append(f"--- Trích đoạn {i}: {ch['label']} ---\n{ch['text']}")
    context = "\n\n".join(context_parts)

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": f"TÀI LIỆU THAM KHẢO:\n{context}\n\nCÂU HỎI: {question}"
                    }
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 1500,
        },
    }

    models_to_try = [GEMINI_MODEL]
    for fb in ("gemini-3.5-flash-lite", "gemini-2.5-flash-lite"):
        if fb not in models_to_try:
            models_to_try.append(fb)

    last_error = ""
    for model_name in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}"
        try:
            res = http_post_json(url, payload, timeout=60)
            candidates = res.get("candidates", [])
            if not candidates:
                return "Không nhận được phản hồi từ Gemini (có thể bị giới hạn an toàn hoặc lỗi quota)."
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            return text or "Gemini trả về nội dung rỗng."
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")[:350]
            last_error = f"❌ Lỗi Gemini API ({e.code}, model={model_name}): {body}"
            # Nếu model bị deprecated / không tồn tại (404) thì tự thử model fallback
            if e.code == 404:
                continue
            return last_error
        except Exception as e:
            return f"❌ Lỗi khi gọi Gemini API: {e}"
    return last_error


def tg_call(method: str, payload: dict | None = None, timeout: int = 40) -> dict:
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    return http_post_json(url, payload or {}, timeout=timeout)


def markdown_to_tg_html(text: str) -> str:
    """Chuyển Markdown (Gemini trả về) thành Telegram HTML sạch, dễ đọc."""
    lines = []
    for raw_line in text.splitlines():
        ln = raw_line.rstrip()
        if not ln.strip():
            lines.append("")
            continue
        # Bỏ dấu heading Markdown (#, ##, ###)
        m_head = re.match(r"^#{1,6}\s+(.*)$", ln)
        if m_head:
            title = html_lib.escape(m_head.group(1).strip().strip("*").strip())
            if lines and lines[-1] != "":
                lines.append("")
            lines.append(f"<b>{title}</b>")
            continue
        # Chuẩn hoá bullet (*, -, •) và bỏ lồng dấu sao xấu (* **)
        m_bullet = re.match(r"^\s*[\*\-•]\s+(.*)$", ln)
        if m_bullet:
            content = m_bullet.group(1).strip()
            # Nếu là bullet dạng **Tiêu đề:** ở riêng 1 dòng thì tách thành tiêu đề mục thoáng mắt
            if re.match(r"^\*\*[^*]+:?\*\*$", content):
                title = html_lib.escape(content.strip("*").strip())
                if lines and lines[-1] != "":
                    lines.append("")
                lines.append(f"<b>{title}</b>")
                continue
            prefix = "• "
        else:
            content = ln
            prefix = ""
        # Escape HTML trước khi chuyển bold/italic
        esc = html_lib.escape(content)
        # **bold** -> <b>bold</b>
        esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
        # *italic* -> <i>italic</i> (tránh ăn nhầm dấu *)
        esc = re.sub(r"(?<!\*)\*([^\s*][^*]*?[^\s*]|[^\s*])\*(?!\*)", r"<i>\1</i>", esc)
        # `code` -> <code>code</code>
        esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
        # Dọn ** hoặc * còn sót lẻ
        esc = esc.replace("**", "")
        # Nếu dòng chỉ là <b>Tiêu đề</b> thì chèn dòng trống phía trên cho thoáng
        if not prefix and re.match(r"^<b>[^<]+</b>$", esc.strip()) and lines and lines[-1] != "":
            lines.append("")
        lines.append(f"{prefix}{esc}")

    # Gộp nhiều dòng trống liên tiếp thành 1 dòng trống
    cleaned = []
    blanks = 0
    for ln in lines:
        if ln == "":
            blanks += 1
            if blanks <= 1:
                cleaned.append("")
        else:
            blanks = 0
            cleaned.append(ln)
    return "\n".join(cleaned).strip()


def autolink_standard_codes(html_text: str, standards_meta: dict[str, dict]) -> str:
    """Tự gắn link web gốc thuvien.kreston.vn cho các mã chuẩn mực (VD: VSA 500)."""
    def repl(match: re.Match) -> str:
        label = match.group(0)
        key = re.sub(r"[^A-Z0-9]", "", label.upper())
        meta = standards_meta.get(key)
        if not meta or not meta.get("url"):
            return label
        safe_url = html_lib.escape(meta["url"], quote=True)
        return f'<a href="{safe_url}">{label}</a>'

    # Chỉ thay thế ở phần text ngoài thẻ HTML (<...>)
    parts = re.split(r"(<[^>]+>)", html_text)
    in_anchor = False
    out = []
    for part in parts:
        if part.startswith("<"):
            low = part.lower()
            if low.startswith("<a "):
                in_anchor = True
            elif low.startswith("</a>"):
                in_anchor = False
            out.append(part)
        elif in_anchor:
            out.append(part)
        else:
            out.append(STD_CODE_RE.sub(repl, part))
    return "".join(out)


def _para_token_to_anchor(token: str) -> str | None:
    """Chuyển mã đoạn ('03', 'A2', 'A26', '5a', '5(a)') thành anchor Kreston ('doan-3', 'doan-a2', 'doan-5-a')."""
    t = token.strip().lower().replace("(", "").replace(")", "")
    # A-paragraph: A2, A02, A26, A26a
    m_a = re.match(r"^a0*(\d+)([a-z])?$", t)
    if m_a:
        num, sub = m_a.group(1), m_a.group(2)
        return f"doan-a{num}-{sub}" if sub else f"doan-a{num}"
    # Numbered paragraph: 03, 3, 5a, 11b
    m_n = re.match(r"^0*(\d+)([a-z])?$", t)
    if m_n:
        num, sub = m_n.group(1), m_n.group(2)
        return f"doan-{num}-{sub}" if sub else f"doan-{num}"
    return None


PARA_GROUP_RE = re.compile(
    r"(Đoạn\s+)([Aa]?\d+(?:\s*\([a-zA-Z]\)|[a-zA-Z])?(?:\s*(?:,|;|và)\s*[Aa]?\d+(?:\s*\([a-zA-Z]\)|[a-zA-Z])?)*)"
)
PARA_ITEM_RE = re.compile(r"[Aa]?\d+(?:\s*\([a-zA-Z]\)|[a-zA-Z])?")


def autolink_paragraphs(html_text: str, base_url: str) -> str:
    """Gắn deep-link trực tiếp tới từng đoạn (#doan-...) trên thuvien.kreston.vn."""
    if not base_url or not base_url.startswith("https://thuvien.kreston.vn/"):
        return html_text
    clean_base = base_url.split("#", 1)[0]

    def repl_group(match: re.Match) -> str:
        prefix = match.group(1)  # "Đoạn "
        body = match.group(2)    # "A26, A34" hoặc "03"
        first_used = False

        def repl_item(im: re.Match) -> str:
            nonlocal first_used
            tok = im.group(0)
            anchor = _para_token_to_anchor(tok)
            if not anchor:
                return (prefix + tok) if not first_used else tok
            safe_url = html_lib.escape(f"{clean_base}#{anchor}", quote=True)
            if not first_used:
                first_used = True
                return f'<a href="{safe_url}">{prefix}{tok}</a>'
            return f'<a href="{safe_url}">{tok}</a>'

        return PARA_ITEM_RE.sub(repl_item, body)

    parts = re.split(r"(<[^>]+>)", html_text)
    in_anchor = False
    out = []
    for part in parts:
        if part.startswith("<"):
            low = part.lower()
            if low.startswith("<a "):
                in_anchor = True
            elif low.startswith("</a>"):
                in_anchor = False
            out.append(part)
        elif in_anchor:
            out.append(part)
        else:
            out.append(PARA_GROUP_RE.sub(repl_group, part))
    return "".join(out)


def build_sources_footer(chunks: list[dict], index: VSAIndex, max_links: int = 5) -> str:
    """Tạo phần nguồn tham khảo có link bấm mở trực tiếp trên thuvien.kreston.vn."""
    seen = set()
    items = []
    for ch in chunks:
        k = ch.get("key_code", "")
        if not k or k in seen:
            continue
        meta = index.standards_meta.get(k)
        if not meta or not meta.get("url"):
            continue
        seen.add(k)
        safe_url = html_lib.escape(meta["url"], quote=True)
        short_title = meta["title"]
        if ":" in short_title:
            short_title = short_title.split(":", 1)[1].strip()
        short_title = html_lib.escape(short_title)
        items.append(f'• <a href="{safe_url}">{html_lib.escape(meta["code"])}</a> — {short_title}')
        if len(items) >= max_links:
            break
    if not items:
        return ""
    return "\n\n<b>🔗 Đọc bản gốc trên web:</b>\n" + "\n".join(items)


def _strip_html_tags(text: str) -> str:
    return html_lib.unescape(re.sub(r"<[^>]+>", "", text))


def tg_send(chat_id: int, text: str, parse_mode: str | None = "HTML"):
    # Telegram giới hạn 4096 ký tự mỗi tin nhắn
    max_len = 3800
    parts = [text[i : i + max_len] for i in range(0, len(text), max_len)] or [text]
    for part in parts:
        payload = {
            "chat_id": chat_id,
            "text": part,
            "disable_web_page_preview": True,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        try:
            tg_call("sendMessage", payload)
        except urllib.error.HTTPError as e:
            if parse_mode and e.code == 400:
                # Dự phòng: nếu HTML lỗi tag thì gửi bản text thường
                tg_call(
                    "sendMessage",
                    {
                        "chat_id": chat_id,
                        "text": _strip_html_tags(part),
                        "disable_web_page_preview": True,
                    },
                )
            else:
                raise


def handle_message(index: VSAIndex, msg: dict):
    chat_id = msg["chat"]["id"]
    user_id = str(msg.get("from", {}).get("id", ""))
    text = (msg.get("text") or "").strip()
    if not text:
        return

    if ALLOWED_USER_IDS and user_id not in ALLOWED_USER_IDS:
        tg_send(chat_id, "⛔ Bot này đang giới hạn riêng tư. Tài khoản của bạn chưa được cấp quyền.")
        return

    if text.startswith("/start") or text.startswith("/help"):
        tg_send(
            chat_id,
            "👋 <b>Xin chào!</b> Mình là Bot tra cứu nhanh Chuẩn mực Kiểm toán Việt Nam (VSA).\n\n"
            "<b>Cách dùng:</b>\n"
            "• Nhắn câu hỏi trực tiếp, VD:\n"
            "  - <i>VSA 530 quy định gì về cỡ mẫu?</i>\n"
            "  - <i>Phân biệt ý kiến ngoại trừ và từ chối</i>\n"
            "• <code>/tra 500</code> — xem thông tin &amp; mở link web gốc\n"
            "• <code>/dinhnghia trọng yếu</code> — tra thuật ngữ kiểm toán\n"
            "• <code>/sync</code> — kéo dữ liệu mới nhất từ GitHub\n"
            "• <code>/status</code> — xem trạng thái dữ liệu\n\n"
            f"📦 Dữ liệu hiện có: <b>{len(index.standards_meta)}</b> chuẩn mực, <b>{len(index.chunks):,}</b> đoạn trích.",
        )
        return

    if text.startswith("/status"):
        tg_send(
            chat_id,
            "📊 <b>Trạng thái Bot VSA</b>\n"
            f"• Repo: <code>{html_lib.escape(GITHUB_REPO)}</code> ({html_lib.escape(GITHUB_BRANCH)})\n"
            f"• Số chuẩn mực: <b>{len(index.standards_meta)}</b>\n"
            f"• Số thuật ngữ: <b>{len(index.glossary_entries)}</b>\n"
            f"• Số đoạn trích (chunks): <b>{len(index.chunks):,}</b>\n"
            f"• Model Gemini: <code>{html_lib.escape(GEMINI_MODEL)}</code>\n"
            f"• Lần đồng bộ gần nhất: {html_lib.escape(index.last_synced)}",
        )
        return

    if text.startswith("/sync"):
        tg_send(chat_id, "🔄 Đang đồng bộ dữ liệu mới nhất từ GitHub...")
        try:
            count = index.sync_from_github()
            tg_send(
                chat_id,
                f"✅ Đồng bộ xong <b>{count}</b> file ({len(index.chunks):,} đoạn trích) lúc {html_lib.escape(index.last_synced)}.",
            )
        except Exception as e:
            tg_send(chat_id, f"❌ Đồng bộ thất bại: {html_lib.escape(str(e))}")
        return

    if text.startswith("/tra"):
        arg = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        if not arg:
            tg_send(chat_id, "Cú pháp: <code>/tra &lt;số hiệu&gt;</code>. Ví dụ: <code>/tra 500</code> hoặc <code>/tra VSQC 1</code>")
            return
        meta = index.lookup_standard(arg)
        if not meta:
            tg_send(chat_id, f"Không tìm thấy chuẩn mực khớp với '<b>{html_lib.escape(arg)}</b>'.")
            return
        safe_url = html_lib.escape(meta["url"], quote=True)
        tg_send(
            chat_id,
            f"📘 <b>{html_lib.escape(meta['code'])}</b>\n"
            f"• <b>Tên:</b> {html_lib.escape(meta['title'])}\n"
            f"• <b>Văn bản:</b> {html_lib.escape(meta['issuer'] or 'N/A')}\n"
            f"• <b>Tình trạng:</b> {html_lib.escape(meta['status'] or 'N/A')}\n"
            f'• <b>Bản gốc:</b> <a href="{safe_url}">Mở trên thuvien.kreston.vn</a>',
        )
        return

    if text.startswith("/dinhnghia"):
        arg = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        if not arg:
            tg_send(chat_id, "Cú pháp: <code>/dinhnghia &lt;từ khóa&gt;</code>. Ví dụ: <code>/dinhnghia trọng yếu</code>")
            return
        matches = index.lookup_glossary(arg)
        if not matches:
            tg_send(chat_id, f"Không tìm thấy thuật ngữ '<b>{html_lib.escape(arg)}</b>' trong bảng thuật ngữ.")
            return
        formatted = markdown_to_tg_html("\n\n".join(matches))
        formatted = autolink_standard_codes(formatted, index.standards_meta)
        formatted += '\n\n🔗 <a href="https://thuvien.kreston.vn/kiem-toan/thuat-ngu/">Xem toàn bộ thuật ngữ trên web</a>'
        tg_send(chat_id, formatted)
        return

    # Hỏi đáp tự nhiên bằng RAG + Gemini
    tg_call("sendChatAction", {"chat_id": chat_id, "action": "typing"})
    chunks = index.search(text, top_k=14)
    if not chunks:
        tg_send(chat_id, "Mình chưa tìm thấy đoạn trích phù hợp. Bạn thử ghi rõ từ khóa hoặc mã chuẩn mực (VD: <code>VSA 240</code>) nhé.")
        return
    raw_answer = ask_gemini(text, chunks)
    if raw_answer.startswith("❌") or raw_answer.startswith("⚠️"):
        tg_send(chat_id, html_lib.escape(raw_answer))
        return
    html_answer = markdown_to_tg_html(raw_answer)
    html_answer = autolink_standard_codes(html_answer, index.standards_meta)
    # Xác định URL chuẩn mực chính để gắn deep-link cho (Đoạn 03, A2, A26...)
    primary_url = ""
    mentioned = list(STD_CODE_RE.finditer(text))
    if mentioned:
        m_key = re.sub(r"[^A-Z0-9]", "", mentioned[0].group(0).upper())
        primary_url = (index.standards_meta.get(m_key) or {}).get("url", "")
    if not primary_url:
        for ch in chunks:
            u = (index.standards_meta.get(ch.get("key_code", "")) or {}).get("url", "")
            if u.startswith("https://thuvien.kreston.vn/"):
                primary_url = u
                break
    if primary_url:
        html_answer = autolink_paragraphs(html_answer, primary_url)
    html_answer += build_sources_footer(chunks, index)
    tg_send(chat_id, html_answer)


def main():
    load_dotenv(Path(__file__).resolve().parent / ".env")
    global TELEGRAM_BOT_TOKEN, GEMINI_API_KEY, GEMINI_MODEL, ALLOWED_USER_IDS
    TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    ALLOWED_USER_IDS = {
        s.strip() for s in os.environ.get("ALLOWED_USER_IDS", "").split(",") if s.strip()
    }

    if "--test-search" in sys.argv:
        idx = VSAIndex()
        loaded = idx.load_from_local()
        print(f"Loaded {loaded} local files, {len(idx.chunks)} chunks, {len(idx.glossary_entries)} glossary terms.")
        q = " ".join(a for a in sys.argv[1:] if a != "--test-search") or "VSA 530 cỡ mẫu kiểm toán"
        print(f"Query: {q}")
        for i, ch in enumerate(idx.search(q, top_k=5), 1):
            print(f"  {i}. {ch['label']} (len={ch['len']})")
        return

    if not TELEGRAM_BOT_TOKEN:
        print("Lỗi: Thiếu biến môi trường TELEGRAM_BOT_TOKEN.", file=sys.stderr)
        sys.exit(1)
    if not GEMINI_API_KEY:
        print("Lỗi: Thiếu biến môi trường GEMINI_API_KEY.", file=sys.stderr)
        sys.exit(1)

    index = VSAIndex()
    loaded = index.load_from_local()
    if loaded:
        print(f"Đã nạp {loaded} file từ local ({len(index.chunks)} chunks).")
    else:
        print("Không thấy file local — đang tải trực tiếp từ GitHub...")
        loaded = index.sync_from_github()
        print(f"Đã đồng bộ {loaded} file từ GitHub ({len(index.chunks)} chunks).")

    print("Bot Telegram VSA đang chạy (long polling)...")
    port_str = os.environ.get("PORT", "").strip()
    if port_str.isdigit():
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class HealthHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps({
                    "ok": True,
                    "standards": len(index.standards_meta),
                    "chunks": len(index.chunks),
                    "glossary_terms": len(index.glossary_entries),
                    "last_synced": index.last_synced,
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_HEAD(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()

            def log_message(self, format, *args):
                return

        port = int(port_str)
        srv = HTTPServer(("0.0.0.0", port), HealthHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        print(f"Health-check server listening on 0.0.0.0:{port}")

    offset = 0
    while True:
        try:
            data = tg_call("getUpdates", {"offset": offset, "timeout": 30}, timeout=40)
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                if "message" in upd:
                    handle_message(index, upd["message"])
        except KeyboardInterrupt:
            print("\nĐã dừng bot.")
            break
        except Exception as e:
            print(f"Lỗi polling: {e}", file=sys.stderr)
            time.sleep(3)


if __name__ == "__main__":
    main()
