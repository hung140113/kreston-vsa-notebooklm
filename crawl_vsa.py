#!/usr/bin/env python3
"""
Crawl Vietnamese Auditing Standards (VSA/VSQC/VSRE/VSAE/VSRS/Ethics) and Glossary
from https://thuvien.kreston.vn/kiem-toan/chuan-muc-kiem-toan/
and convert them into clean Markdown files ready for NotebookLM import.

Outputs:
  - individual/*.md   (47 standards + glossary = 48 files; fits NotebookLM's 50-source limit)
  - grouped/*.md      (10 category-grouped files; ideal for NotebookLM free tier)
  - 00_MUC_LUC_TONG_HOP.md (master index with metadata & word counts)
"""

import concurrent.futures
import html as html_lib
import os
import re
import time
import urllib.request
import zipfile
from html.parser import HTMLParser
from pathlib import Path

BASE_URL = "https://thuvien.kreston.vn"
INDEX_URL = f"{BASE_URL}/kiem-toan/chuan-muc-kiem-toan/"
GLOSSARY_URL = f"{BASE_URL}/kiem-toan/thuat-ngu/"
OUT_DIR = Path(__file__).resolve().parent
INDIV_DIR = OUT_DIR / "individual"
GROUP_DIR = OUT_DIR / "grouped"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; NotebookLM-StudyCrawler/1.0)"
}

# Category definitions matching thuvien.kreston.vn grouping
CATEGORIES = [
    ("01_VSQC1_Kiem_soat_chat_luong", "Kiểm soát chất lượng (VSQC 1)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsqc-1/",
    ]),
    ("02_VSA_200-299_Nguyen_tac_chung_va_trach_nhiem", "Nguyên tắc chung và trách nhiệm (VSA 200–299)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsa-200/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-210/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-220/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-230/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-240/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-250/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-260/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-265/",
    ]),
    ("03_VSA_300-499_Danh_gia_va_xu_ly_rui_ro", "Đánh giá rủi ro và xử lý rủi ro (VSA 300–499)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsa-300/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-315/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-320/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-330/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-402/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-450/",
    ]),
    ("04_VSA_500-599_Bang_chung_kiem_toan", "Bằng chứng kiểm toán (VSA 500–599)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsa-500/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-501/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-505/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-510/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-520/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-530/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-540/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-550/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-560/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-570/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-580/",
    ]),
    ("05_VSA_600-699_Su_dung_cong_viec_nguoi_khac", "Sử dụng công việc của người khác (VSA 600–699)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsa-600/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-610/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-620/",
    ]),
    ("06_VSA_700-799_Ket_luan_va_bao_cao_kiem_toan", "Kết luận và báo cáo kiểm toán (VSA 700–799)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsa-700/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-705/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-706/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-710/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-720/",
    ]),
    ("07_VSA_800-899_Linh_vuc_chuyen_biet", "Lĩnh vực chuyên biệt (VSA 800–899)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsa-800/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-805/",
        "/kiem-toan/chuan-muc-kiem-toan/vsa-810/",
    ]),
    ("08_VSA_1000_Kiem_toan_quyet_toan_du_an", "Kiểm toán báo cáo quyết toán dự án (VSA 1000)", [
        "/kiem-toan/chuan-muc-kiem-toan/vsa-1000/",
    ]),
    ("09_Chuan_muc_khac_va_Dao_duc_nghe_nghiep", "Chuẩn mực khác & Đạo đức nghề nghiệp", [
        "/kiem-toan/chuan-muc-khac/khuon-kho-viet-nam-ve-hop-dong-dich-vu-dam-bao/",
        "/kiem-toan/chuan-muc-khac/vsre-2400/",
        "/kiem-toan/chuan-muc-khac/vsre-2410/",
        "/kiem-toan/chuan-muc-khac/vsae-3000/",
        "/kiem-toan/chuan-muc-khac/vsae-3400/",
        "/kiem-toan/chuan-muc-khac/vsae-3420/",
        "/kiem-toan/chuan-muc-khac/vsrs-4400/",
        "/kiem-toan/chuan-muc-khac/vsrs-4410/",
        "/kiem-toan/chuan-muc-khac/chuan-muc-dao-duc-nghe-nghiep-ke-toan-kiem-toan/",
    ]),
]

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SKIP_TAGS = {"script", "style", "svg", "button", "select", "option", "textarea", "form", "input", "noscript"}


def fetch(url: str, retries: int = 3) -> str:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


def slug_to_filename(path: str) -> str:
    slug = path.rstrip("/").split("/")[-1]
    special = {
        "vsqc-1": "VSQC_1",
        "khuon-kho-viet-nam-ve-hop-dong-dich-vu-dam-bao": "Khuon_kho_hop_dong_dich_vu_dam_bao",
        "chuan-muc-dao-duc-nghe-nghiep-ke-toan-kiem-toan": "Chuan_muc_dao_duc_nghe_nghiep",
    }
    if slug in special:
        return special[slug] + ".md"
    m = re.match(r"^(vsa|vsre|vsae|vsrs)-(\d+)$", slug)
    if m:
        return f"{m.group(1).upper()}_{m.group(2)}.md"
    return slug.replace("-", "_") + ".md"


def strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    s = html_lib.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def extract_metadata(article_html: str) -> dict:
    meta = {
        "title": "",
        "code": "",
        "issuer": "",
        "issue_date": "",
        "effective_date": "",
        "status": "",
    }
    m_h1 = re.search(r"<h1[^>]*>(.*?)</h1>", article_html, re.S)
    if m_h1:
        meta["title"] = strip_tags(m_h1.group(1))
    m_eye = re.search(r'class="std-eyebrow"[^>]*>(.*?)</p>', article_html, re.S)
    if m_eye:
        eye = strip_tags(m_eye.group(1))
        meta["code"] = eye.split("·")[0].strip()
    m_pop = re.search(r'class="std-info-pop"[^>]*>(.*?)</div>', article_html, re.S)
    if m_pop:
        pairs = re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", m_pop.group(1), re.S)
        for k, v in pairs:
            key = strip_tags(k).lower()
            val = strip_tags(v)
            if "văn bản ban hành" in key:
                meta["issuer"] = val
            elif "ngày ban hành" in key:
                meta["issue_date"] = val
            elif "ngày hiệu lực" in key:
                meta["effective_date"] = val
            elif "tình trạng" in key:
                meta["status"] = val
    return meta


class HTMLToMarkdown(HTMLParser):
    """Lightweight, clean HTML-to-Markdown converter using only Python stdlib."""

    def __init__(self, skip_ui: bool = True, skip_std_header: bool = True):
        super().__init__(convert_charrefs=True)
        self.skip_ui = skip_ui
        self.skip_std_header = skip_std_header
        self.out = []
        self.skip_stack = []  # tag names being skipped
        self.list_stack = []  # ('ul' | 'ol', counter)
        self.in_pre = False
        self.in_table = False
        self.table_rows = []
        self.current_row = None
        self.current_cell = None
        self.current_cell_is_header = False
        self.blockquote_depth = 0
        self.inline_prefix = []  # stack for bold/italic markers
        self.heading_level = 0
        self.in_dt = False
        self.in_dd = False

    def _emit(self, text: str):
        if not text:
            return
        if self.current_cell is not None:
            self.current_cell.append(text)
        else:
            self.out.append(text)

    def _ensure_blank_line(self):
        if self.current_cell is not None:
            if self.current_cell and not self.current_cell[-1].endswith("\n"):
                self.current_cell.append("\n")
            return
        if not self.out:
            return
        tail = "".join(self.out[-4:])
        prefix = "> " * self.blockquote_depth
        if tail.endswith("\n\n") or (prefix and tail.endswith(f"\n{prefix}\n")):
            return
        if tail.endswith("\n"):
            self.out.append((prefix + "\n") if prefix else "\n")
        else:
            self.out.append(("\n" + prefix + "\n") if prefix else "\n\n")

    def _ensure_newline(self):
        if self.current_cell is not None:
            if self.current_cell and not self.current_cell[-1].endswith(" "):
                self.current_cell.append(" ")
            return
        if self.out and not "".join(self.out[-2:]).endswith("\n"):
            self.out.append("\n")

    def _should_skip_element(self, tag: str, attr_dict: dict) -> bool:
        if tag in SKIP_TAGS:
            return True
        if self.skip_ui and "data-ui" in attr_dict:
            return True
        if self.skip_std_header and tag == "header" and "std-reader-head" in attr_dict.get("class", ""):
            return True
        if tag == "nav" and "std-prev-next" in attr_dict.get("class", ""):
            return True
        if "hidden" in attr_dict:
            return True
        return False

    def handle_starttag(self, tag: str, attrs):
        tag = tag.lower()
        attr_dict = {k.lower(): (v if v is not None else "") for k, v in attrs}

        if self.skip_stack:
            if tag not in VOID_TAGS:
                self.skip_stack.append(tag)
            return

        if self._should_skip_element(tag, attr_dict):
            if tag not in VOID_TAGS:
                self.skip_stack.append(tag)
            return

        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag[1])
            self.heading_level = level
            self._ensure_blank_line()
            self._emit("#" * level + " ")
        elif tag == "p":
            self._ensure_blank_line()
            if self.blockquote_depth:
                self._emit("> " * self.blockquote_depth)
        elif tag == "br":
            if self.current_cell is not None:
                self._emit(" ")
            else:
                self._emit("\n" + ("> " * self.blockquote_depth))
        elif tag == "hr":
            self._ensure_blank_line()
            self._emit("---\n")
        elif tag in ("strong", "b"):
            self._emit("**")
            self.inline_prefix.append("**")
        elif tag in ("em", "i"):
            self._emit("*")
            self.inline_prefix.append("*")
        elif tag == "code":
            self._emit("`")
        elif tag == "pre":
            self.in_pre = True
            self._ensure_blank_line()
            self._emit("```\n")
        elif tag == "blockquote":
            self.blockquote_depth += 1
            self._ensure_blank_line()
        elif tag in ("ul", "ol"):
            if not self.list_stack:
                self._ensure_blank_line()
            else:
                self._ensure_newline()
            self.list_stack.append([tag, 0])
        elif tag == "li":
            self._ensure_newline()
            indent = "  " * max(0, len(self.list_stack) - 1)
            if self.list_stack:
                kind, count = self.list_stack[-1]
                count += 1
                self.list_stack[-1][1] = count
                bullet = f"{count}. " if kind == "ol" else "- "
            else:
                bullet = "- "
            prefix = ("> " * self.blockquote_depth) + indent + bullet
            self._emit(prefix)
        elif tag == "dl":
            self._ensure_blank_line()
        elif tag == "dt":
            self.in_dt = True
            self._ensure_blank_line()
            self._emit("**")
        elif tag == "dd":
            self.in_dd = True
            self._ensure_newline()
            self._emit(": ")
        elif tag == "table":
            self.in_table = True
            self.table_rows = []
            self._ensure_blank_line()
        elif tag == "tr" and self.in_table:
            self.current_row = []
        elif tag in ("th", "td") and self.in_table and self.current_row is not None:
            self.current_cell = []
            self.current_cell_is_header = (tag == "th")
        elif tag in ("div", "section", "article"):
            self._ensure_blank_line()

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if self.skip_stack:
            if tag == self.skip_stack[-1]:
                self.skip_stack.pop()
            elif tag in self.skip_stack:
                # defensive unwind
                while self.skip_stack and self.skip_stack[-1] != tag:
                    self.skip_stack.pop()
                if self.skip_stack:
                    self.skip_stack.pop()
            return

        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.heading_level = 0
            self._ensure_blank_line()
        elif tag == "p":
            self._ensure_blank_line()
        elif tag in ("strong", "b"):
            self._emit("**")
            if self.inline_prefix:
                self.inline_prefix.pop()
        elif tag in ("em", "i"):
            self._emit("*")
            if self.inline_prefix:
                self.inline_prefix.pop()
        elif tag == "code":
            self._emit("`")
        elif tag == "pre":
            self.in_pre = False
            self._emit("\n```\n")
            self._ensure_blank_line()
        elif tag == "blockquote":
            self.blockquote_depth = max(0, self.blockquote_depth - 1)
            self._ensure_blank_line()
        elif tag in ("ul", "ol"):
            if self.list_stack:
                self.list_stack.pop()
            if not self.list_stack:
                self._ensure_blank_line()
        elif tag == "li":
            self._ensure_newline()
        elif tag == "dt":
            self.in_dt = False
            self._emit("**")
        elif tag == "dd":
            self.in_dd = False
            self._ensure_blank_line()
        elif tag in ("th", "td") and self.in_table and self.current_cell is not None:
            cell_txt = "".join(self.current_cell)
            cell_txt = re.sub(r"\s+", " ", cell_txt).strip()
            cell_txt = cell_txt.replace("|", "\\|")
            self.current_row.append((cell_txt, self.current_cell_is_header))
            self.current_cell = None
        elif tag == "tr" and self.in_table and self.current_row is not None:
            if any(c[0] for c in self.current_row):
                self.table_rows.append(self.current_row)
            self.current_row = None
        elif tag == "table" and self.in_table:
            self.in_table = False
            self._flush_table()
        elif tag in ("div", "section", "article"):
            self._ensure_blank_line()

    def _flush_table(self):
        if not self.table_rows:
            return
        max_cols = max(len(r) for r in self.table_rows)
        lines = []
        for idx, row in enumerate(self.table_rows):
            cells = [c[0] for c in row] + [""] * (max_cols - len(row))
            lines.append("| " + " | ".join(cells) + " |")
            if idx == 0:
                lines.append("| " + " | ".join(["---"] * max_cols) + " |")
        self.out.append("\n".join(lines) + "\n\n")
        self.table_rows = []

    def handle_data(self, data: str):
        if self.skip_stack:
            return
        if self.in_pre:
            self._emit(data)
            return
        # Collapse internal whitespace while keeping single boundary spaces
        text = re.sub(r"\s+", " ", data)
        if not text:
            return
        # Avoid leading spaces at the very beginning of a line
        if text.startswith(" "):
            tail = "".join(self.current_cell[-1:]) if self.current_cell is not None else ("".join(self.out[-1:]) if self.out else "\n")
            if not tail or tail.endswith(("\n", " ", "> ", "- ", "* ")):
                text = text.lstrip(" ")
        if text:
            self._emit(text)

    def get_markdown(self) -> str:
        raw = "".join(self.out)
        # Clean up empty bold/italic artifacts like **** or ** **
        raw = re.sub(r"\*\*\s*\*\*", "", raw)
        # Clean trailing spaces on lines
        lines = [ln.rstrip() for ln in raw.splitlines()]
        # Collapse 3+ consecutive blank lines into at most 2
        cleaned = []
        blanks = 0
        for ln in lines:
            if not ln.strip():
                blanks += 1
                if blanks <= 1:
                    cleaned.append("")
            else:
                blanks = 0
                cleaned.append(ln)
        return "\n".join(cleaned).strip() + "\n"


def convert_standard(path: str) -> dict:
    url = BASE_URL + path
    page_html = fetch(url)
    m_art = re.search(r"<article[^>]*>(.*?)</article>", page_html, re.S)
    if not m_art:
        raise ValueError(f"No <article> tag found on {url}")
    art_html = m_art.group(1)
    meta = extract_metadata(art_html)

    parser = HTMLToMarkdown(skip_ui=True, skip_std_header=True)
    parser.feed(art_html)
    body_md = parser.get_markdown()

    # Build clean header for NotebookLM RAG grounding
    header_lines = [f"# {meta['title'] or meta['code']}", ""]
    if meta["code"]:
        header_lines.append(f"- **Mã chuẩn mực**: {meta['code']}")
    if meta["issuer"]:
        header_lines.append(f"- **Văn bản ban hành**: {meta['issuer']}")
    if meta["issue_date"]:
        header_lines.append(f"- **Ngày ban hành**: {meta['issue_date']}")
    if meta["effective_date"]:
        header_lines.append(f"- **Ngày hiệu lực**: {meta['effective_date']}")
    if meta["status"]:
        header_lines.append(f"- **Tình trạng**: {meta['status']}")
    header_lines.append(f"- **Nguồn**: {url}")
    header_lines.extend(["", "---", "", body_md])

    full_md = "\n".join(header_lines)
    words = len(full_md.split())
    filename = slug_to_filename(path)
    return {
        "path": path,
        "url": url,
        "filename": filename,
        "meta": meta,
        "markdown": full_md,
        "words": words,
    }


def convert_glossary() -> dict:
    page_html = fetch(GLOSSARY_URL)
    # Glossary is inside <main>
    m_main = re.search(r"<main[^>]*>(.*?)</main>", page_html, re.S)
    if not m_main:
        raise ValueError("No <main> tag found on glossary page")
    main_html = m_main.group(1)
    parser = HTMLToMarkdown(skip_ui=True, skip_std_header=False)
    parser.feed(main_html)
    body_md = parser.get_markdown()

    header_lines = [
        "# Thuật ngữ Chuẩn mực Kiểm toán Việt Nam",
        "",
        f"- **Nguồn**: {GLOSSARY_URL}",
        "- **Mô tả**: Định nghĩa nguyên văn theo từng chuẩn mực kiểm toán Việt Nam (gồm 151 thuật ngữ từ 47 chuẩn mực).",
        "",
        "---",
        "",
        body_md,
    ]
    full_md = "\n".join(header_lines)
    return {
        "path": "/kiem-toan/thuat-ngu/",
        "url": GLOSSARY_URL,
        "filename": "Thuat_ngu_kiem_toan.md",
        "meta": {"code": "Thuật ngữ", "title": "Thuật ngữ chuẩn mực kiểm toán Việt Nam", "issuer": "Tổng hợp 47 chuẩn mực", "status": "Còn hiệu lực"},
        "markdown": full_md,
        "words": len(full_md.split()),
    }


def main():
    INDIV_DIR.mkdir(parents=True, exist_ok=True)
    GROUP_DIR.mkdir(parents=True, exist_ok=True)

    all_paths = [p for _, _, paths in CATEGORIES for p in paths]
    print(f"Crawling {len(all_paths)} auditing standards + glossary...")

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        fut_map = {ex.submit(convert_standard, p): p for p in all_paths}
        for fut in concurrent.futures.as_completed(fut_map):
            p = fut_map[fut]
            res = fut.result()
            results[p] = res
            out_file = INDIV_DIR / res["filename"]
            out_file.write_text(res["markdown"], encoding="utf-8")
            print(f"  [OK] {res['filename']:<40} {res['words']:>7,} words")

    glossary = convert_glossary()
    (INDIV_DIR / glossary["filename"]).write_text(glossary["markdown"], encoding="utf-8")
    print(f"  [OK] {glossary['filename']:<40} {glossary['words']:>7,} words")

    # Build grouped Markdown files (10 files total for NotebookLM free tier)
    print("\nBuilding grouped Markdown files...")
    group_stats = []
    for group_slug, group_title, paths in CATEGORIES:
        parts = [
            f"# {group_title}",
            "",
            f"Tổng hợp **{len(paths)} chuẩn mực** từ Thư viện Kreston (VN) — {INDEX_URL}",
            "",
            "## Mục lục trong tập tài liệu này",
        ]
        for p in paths:
            r = results[p]
            parts.append(f"- **{r['meta']['code']}** — {r['meta']['title']}")
        parts.extend(["", "---", ""])

        for p in paths:
            r = results[p]
            # Demote H1 to H2 inside grouped file for clean hierarchy
            md_content = re.sub(r"^# ", "## ", r["markdown"], count=1, flags=re.M)
            parts.append(md_content)
            parts.append("\n\n---\n\n")

        grouped_text = "\n".join(parts).strip() + "\n"
        g_file = GROUP_DIR / f"{group_slug}.md"
        g_file.write_text(grouped_text, encoding="utf-8")
        g_words = len(grouped_text.split())
        group_stats.append((f"{group_slug}.md", group_title, len(paths), g_words))
        print(f"  [GROUP] {group_slug}.md: {len(paths)} stds, {g_words:,} words")

    # Copy glossary as group 10
    g_gloss = GROUP_DIR / "10_Thuat_ngu_kiem_toan.md"
    g_gloss.write_text(glossary["markdown"], encoding="utf-8")
    group_stats.append(("10_Thuat_ngu_kiem_toan.md", "Thuật ngữ chuẩn mực kiểm toán (151 thuật ngữ)", 1, glossary["words"]))
    print(f"  [GROUP] 10_Thuat_ngu_kiem_toan.md: {glossary['words']:,} words")

    # Build master index
    total_words = sum(r["words"] for r in results.values()) + glossary["words"]
    idx_lines = [
        "# Mục lục Tổng hợp — Chuẩn mực Kiểm toán Việt Nam (Kreston VN)",
        "",
        f"- **Nguồn gốc**: {INDEX_URL}",
        f"- **Số lượng**: 47 chuẩn mực + 1 bảng thuật ngữ (151 thuật ngữ)",
        f"- **Tổng số từ (ước tính)**: {total_words:,} từ",
        "- **Giới hạn NotebookLM**: Mỗi file đều dưới ngưỡng 500.000 từ/nguồn của NotebookLM.",
        "",
        "## Cách import vào NotebookLM (khuyên dùng)",
        "",
        "1. **Dùng bộ `grouped/` (10 file)** — khuyên dùng nhất cho NotebookLM bản miễn phí (giới hạn 50 nguồn/notebook), vẫn dư 40 slot để bạn upload thêm VAS, Thông tư, giáo trình hoặc ghi chú học tập.",
        "2. **Dùng bộ `individual/` (48 file)** — nếu muốn trích dẫn chính xác từng chuẩn mực riêng lẻ (48/50 nguồn).",
        "",
        "## Danh sách 10 file nhóm (`grouped/`)",
        "",
        "| File | Nhóm nội dung | Số chuẩn mực | Số từ |",
        "| --- | --- | ---: | ---: |",
    ]
    for fn, title, cnt, w in group_stats:
        idx_lines.append(f"| `{fn}` | {title} | {cnt} | {w:,} |")

    idx_lines.extend([
        "",
        "## Danh sách 47 chuẩn mực + Thuật ngữ (`individual/`)",
        "",
        "| File | Mã | Tên chuẩn mực | Văn bản ban hành | Tình trạng | Số từ |",
        "| --- | --- | --- | --- | --- | ---: |",
    ])
    for p in all_paths:
        r = results[p]
        m = r["meta"]
        idx_lines.append(
            f"| `{r['filename']}` | {m['code']} | {m['title']} | {m['issuer']} | {m['status']} | {r['words']:,} |"
        )
    idx_lines.append(
        f"| `{glossary['filename']}` | Thuật ngữ | Thuật ngữ chuẩn mực kiểm toán Việt Nam | Tổng hợp 47 chuẩn mực | Còn hiệu lực | {glossary['words']:,} |"
    )

    (OUT_DIR / "00_MUC_LUC_TONG_HOP.md").write_text("\n".join(idx_lines) + "\n", encoding="utf-8")

    # Create zip archive
    zip_path = OUT_DIR.parent / "kreston_vsa_notebooklm.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(OUT_DIR.rglob("*")):
            if fp.is_file():
                zf.write(fp, arcname=f"kreston_vsa_notebooklm/{fp.relative_to(OUT_DIR)}")
    print(f"\nDONE! Total words: {total_words:,}")
    print(f"Zip created: {zip_path} ({zip_path.stat().st_size / 1024 / 1024:.2f} MB)")


if __name__ == "__main__":
    main()
