#!/usr/bin/env python3
"""
Crawl Vietnamese Auditing Standards (VSA/VSQC/VSRE/VSAE/VSRS/Ethics) and Glossary
from https://thuvien.kreston.vn/kiem-toan/chuan-muc-kiem-toan/
and convert them into clean Markdown files ready for NotebookLM import.

Features:
  - Auto-discovers standard URLs from the index page (picks up new standards automatically).
  - Idempotent: only writes files whose content actually changed.
  - Outputs:
      * individual/*.md   (47+ standards + glossary)
      * grouped/*.md      (10 category-grouped files; ideal for NotebookLM free tier)
      * 00_MUC_LUC_TONG_HOP.md (master index with metadata & word counts)
"""

import concurrent.futures
import html as html_lib
import os
import re
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

BASE_URL = "https://thuvien.kreston.vn"
INDEX_URL = f"{BASE_URL}/kiem-toan/chuan-muc-kiem-toan/"
GLOSSARY_URL = f"{BASE_URL}/kiem-toan/thuat-ngu/"
OUT_DIR = Path(__file__).resolve().parent
INDIV_DIR = OUT_DIR / "individual"
GROUP_DIR = OUT_DIR / "grouped"
BUNDLE_DIR = OUT_DIR / "bundle"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; NotebookLM-StudyCrawler/1.1)"
}

# Ordered group definitions; paths are auto-classified into these buckets.
GROUP_DEFS = [
    ("01_VSQC1_Kiem_soat_chat_luong", "Kiểm soát chất lượng (VSQC 1)"),
    ("02_VSA_200-299_Nguyen_tac_chung_va_trach_nhiem", "Nguyên tắc chung và trách nhiệm (VSA 200–299)"),
    ("03_VSA_300-499_Danh_gia_va_xu_ly_rui_ro", "Đánh giá rủi ro và xử lý rủi ro (VSA 300–499)"),
    ("04_VSA_500-599_Bang_chung_kiem_toan", "Bằng chứng kiểm toán (VSA 500–599)"),
    ("05_VSA_600-699_Su_dung_cong_viec_nguoi_khac", "Sử dụng công việc của người khác (VSA 600–699)"),
    ("06_VSA_700-799_Ket_luan_va_bao_cao_kiem_toan", "Kết luận và báo cáo kiểm toán (VSA 700–799)"),
    ("07_VSA_800-899_Linh_vuc_chuyen_biet", "Lĩnh vực chuyên biệt (VSA 800–899)"),
    ("08_VSA_1000_Kiem_toan_quyet_toan_du_an", "Kiểm toán báo cáo quyết toán dự án (VSA 1000)"),
    ("09_Chuan_muc_khac_va_Dao_duc_nghe_nghiep", "Chuẩn mực khác & Đạo đức nghề nghiệp"),
]

# Preferred ordering inside group 09 so it stays stable across runs.
OTHER_ORDER = [
    "/kiem-toan/chuan-muc-khac/khuon-kho-viet-nam-ve-hop-dong-dich-vu-dam-bao/",
    "/kiem-toan/chuan-muc-khac/vsre-2400/",
    "/kiem-toan/chuan-muc-khac/vsre-2410/",
    "/kiem-toan/chuan-muc-khac/vsae-3000/",
    "/kiem-toan/chuan-muc-khac/vsae-3400/",
    "/kiem-toan/chuan-muc-khac/vsae-3420/",
    "/kiem-toan/chuan-muc-khac/vsrs-4400/",
    "/kiem-toan/chuan-muc-khac/vsrs-4410/",
    "/kiem-toan/chuan-muc-khac/chuan-muc-dao-duc-nghe-nghiep-ke-toan-kiem-toan/",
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


def discover_standard_paths() -> list[str]:
    """Discover all standard URLs from the index page dynamically."""
    index_html = fetch(INDEX_URL)
    raw_links = sorted(set(re.findall(r'href="(/kiem-toan/(?:chuan-muc-kiem-toan|chuan-muc-khac)/[^"/]+/)"', index_html)))
    if not raw_links:
        raise RuntimeError(f"Không tìm thấy link chuẩn mực nào tại {INDEX_URL}")
    return raw_links


def classify_path(path: str) -> str:
    """Map a standard URL path to its category group slug."""
    slug = path.rstrip("/").split("/")[-1]
    if path.startswith("/kiem-toan/chuan-muc-khac/"):
        return "09_Chuan_muc_khac_va_Dao_duc_nghe_nghiep"
    if slug.startswith("vsqc-"):
        return "01_VSQC1_Kiem_soat_chat_luong"
    m = re.match(r"^vsa-(\d+)$", slug)
    if m:
        num = int(m.group(1))
        if 200 <= num <= 299:
            return "02_VSA_200-299_Nguyen_tac_chung_va_trach_nhiem"
        if 300 <= num <= 499:
            return "03_VSA_300-499_Danh_gia_va_xu_ly_rui_ro"
        if 500 <= num <= 599:
            return "04_VSA_500-599_Bang_chung_kiem_toan"
        if 600 <= num <= 699:
            return "05_VSA_600-699_Su_dung_cong_viec_nguoi_khac"
        if 700 <= num <= 799:
            return "06_VSA_700-799_Ket_luan_va_bao_cao_kiem_toan"
        if 800 <= num <= 899:
            return "07_VSA_800-899_Linh_vuc_chuyen_biet"
        if num >= 1000:
            return "08_VSA_1000_Kiem_toan_quyet_toan_du_an"
    return "09_Chuan_muc_khac_va_Dao_duc_nghe_nghiep"


def sort_key_for_path(path: str) -> tuple:
    if path in OTHER_ORDER:
        return (0, OTHER_ORDER.index(path), path)
    slug = path.rstrip("/").split("/")[-1]
    m = re.match(r"^(vsqc|vsa|vsre|vsae|vsrs)-(\d+)$", slug)
    if m:
        return (1, int(m.group(2)), slug)
    return (2, 0, slug)


def slug_to_filename(path: str) -> str:
    slug = path.rstrip("/").split("/")[-1]
    special = {
        "vsqc-1": "VSQC_1",
        "khuon-kho-viet-nam-ve-hop-dong-dich-vu-dam-bao": "Khuon_kho_hop_dong_dich_vu_dam_bao",
        "chuan-muc-dao-duc-nghe-nghiep-ke-toan-kiem-toan": "Chuan_muc_dao_duc_nghe_nghiep",
    }
    if slug in special:
        return special[slug] + ".md"
    m = re.match(r"^(vsqc|vsa|vsre|vsae|vsrs)-(\d+)$", slug)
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
        self.skip_stack = []
        self.list_stack = []
        self.in_pre = False
        self.in_table = False
        self.table_rows = []
        self.current_row = None
        self.current_cell = None
        self.current_cell_is_header = False
        self.blockquote_depth = 0
        self.inline_prefix = []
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
        text = re.sub(r"\s+", " ", data)
        if not text:
            return
        if text.startswith(" "):
            tail = (
                "".join(self.current_cell[-1:])
                if self.current_cell is not None
                else ("".join(self.out[-1:]) if self.out else "\n")
            )
            if not tail or tail.endswith(("\n", " ", "> ", "- ", "* ")):
                text = text.lstrip(" ")
        if text:
            self._emit(text)

    def get_markdown(self) -> str:
        raw = "".join(self.out)
        # Remove empty bold/italic markers
        raw = re.sub(r"\*\*\s*\*\*", "", raw)
        # Clean trailing spaces inside bold heading markers like **Text **
        raw = re.sub(r"\*\*([^*]+?)\s+\*\*", r"**\1**", raw)
        lines = []
        blanks = 0
        for ln in raw.splitlines():
            s = ln.rstrip()
            # Drop stray separator lines left over from `*****` paragraphs
            if s.strip() in ("*", "*****"):
                continue
            if not s.strip():
                blanks += 1
                if blanks <= 1:
                    lines.append("")
            else:
                blanks = 0
                lines.append(s)
        return "\n".join(lines).strip() + "\n"


def write_if_changed(path: Path, content: str) -> bool:
    """Write content only if file does not exist or content has changed."""
    if path.exists():
        old = path.read_text(encoding="utf-8")
        if old == content:
            return False
    path.write_text(content, encoding="utf-8")
    return True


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
        "- **Mô tả**: Định nghĩa nguyên văn theo từng chuẩn mực kiểm toán Việt Nam.",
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
        "meta": {
            "code": "Thuật ngữ",
            "title": "Thuật ngữ chuẩn mực kiểm toán Việt Nam",
            "issuer": "Tổng hợp các chuẩn mực",
            "status": "Còn hiệu lực",
        },
        "markdown": full_md,
        "words": len(full_md.split()),
    }


def main():
    INDIV_DIR.mkdir(parents=True, exist_ok=True)
    GROUP_DIR.mkdir(parents=True, exist_ok=True)
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)

    discovered = discover_standard_paths()
    grouped_paths: dict[str, list[str]] = {slug: [] for slug, _ in GROUP_DEFS}
    for p in discovered:
        grouped_paths[classify_path(p)].append(p)
    for slug in grouped_paths:
        grouped_paths[slug].sort(key=sort_key_for_path)

    all_paths = [p for slug, _ in GROUP_DEFS for p in grouped_paths[slug]]
    print(f"Discovered {len(all_paths)} auditing standards + glossary from {INDEX_URL}")

    results = {}
    changed_files = []
    unchanged_count = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        fut_map = {ex.submit(convert_standard, p): p for p in all_paths}
        for fut in concurrent.futures.as_completed(fut_map):
            p = fut_map[fut]
            res = fut.result()
            results[p] = res
            out_file = INDIV_DIR / res["filename"]
            if write_if_changed(out_file, res["markdown"]):
                changed_files.append(f"individual/{res['filename']}")
                print(f"  [UPDATED] {res['filename']:<40} {res['words']:>7,} words")
            else:
                unchanged_count += 1

    glossary = convert_glossary()
    if write_if_changed(INDIV_DIR / glossary["filename"], glossary["markdown"]):
        changed_files.append(f"individual/{glossary['filename']}")
        print(f"  [UPDATED] {glossary['filename']:<40} {glossary['words']:>7,} words")
    else:
        unchanged_count += 1

    # Build grouped Markdown files
    group_stats = []
    for group_slug, group_title in GROUP_DEFS:
        paths = grouped_paths[group_slug]
        if not paths:
            continue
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
            md_content = re.sub(r"^# ", "## ", r["markdown"], count=1, flags=re.M)
            parts.append(md_content)
            parts.append("\n\n---\n\n")

        grouped_text = "\n".join(parts).strip() + "\n"
        g_file = GROUP_DIR / f"{group_slug}.md"
        if write_if_changed(g_file, grouped_text):
            changed_files.append(f"grouped/{group_slug}.md")
        g_words = len(grouped_text.split())
        group_stats.append((f"{group_slug}.md", group_title, len(paths), g_words))

    g_gloss = GROUP_DIR / "10_Thuat_ngu_kiem_toan.md"
    if write_if_changed(g_gloss, glossary["markdown"]):
        changed_files.append("grouped/10_Thuat_ngu_kiem_toan.md")
    group_stats.append(("10_Thuat_ngu_kiem_toan.md", "Thuật ngữ chuẩn mực kiểm toán", 1, glossary["words"]))

    # Build 2 permanent NotebookLM bundle files (each stays under 500,000 words)
    bundle_specs = [
        (
            "PHAN_1_VSQC_va_VSA.md",
            "Trọn bộ Phần 1: VSQC 1 & Chuẩn mực Kiểm toán Việt Nam (VSA 200–1000+)",
            [s for s, _ in GROUP_DEFS[:8]],
            False,
        ),
        (
            "PHAN_2_Chuan_muc_khac_Dao_duc_Thuat_ngu.md",
            "Trọn bộ Phần 2: Chuẩn mực khác, Đạo đức nghề nghiệp & Thuật ngữ kiểm toán",
            [GROUP_DEFS[8][0]],
            True,
        ),
    ]
    bundle_stats = []
    for b_file, b_title, b_slugs, include_glossary in bundle_specs:
        b_parts = [f"# {b_title}", "", f"- **Nguồn gốc**: {INDEX_URL}", "", "---", ""]
        for b_slug in b_slugs:
            gf = GROUP_DIR / f"{b_slug}.md"
            if gf.exists():
                b_parts.append(gf.read_text(encoding="utf-8").strip())
                b_parts.append("\n\n---\n\n")
        if include_glossary:
            b_parts.append(glossary["markdown"].strip())
        b_text = "\n".join(b_parts).strip() + "\n"
        b_path = BUNDLE_DIR / b_file
        if write_if_changed(b_path, b_text):
            changed_files.append(f"bundle/{b_file}")
        b_words = len(b_text.split())
        bundle_stats.append((b_file, b_title, b_words))
        print(f"  [BUNDLE] {b_file}: {b_words:,} words")

    # Build master index
    total_words = sum(r["words"] for r in results.values()) + glossary["words"]
    idx_lines = [
        "# Mục lục Tổng hợp — Chuẩn mực Kiểm toán Việt Nam (Kreston VN)",
        "",
        f"- **Nguồn gốc**: {INDEX_URL}",
        f"- **Số lượng**: {len(all_paths)} chuẩn mực + 1 bảng thuật ngữ",
        f"- **Tổng số từ (ước tính)**: {total_words:,} từ",
        "- **Giới hạn NotebookLM**: Mỗi file đều dưới ngưỡng 500.000 từ/nguồn của NotebookLM.",
        "",
        "## Cách import vào NotebookLM (khuyên dùng)",
        "",
        "1. **Dùng bộ `grouped/` (10 file)** — khuyên dùng nhất cho NotebookLM bản miễn phí (giới hạn 50 nguồn/notebook), vẫn dư 40 slot để bạn thêm VAS, Thông tư, giáo trình hoặc ghi chú học tập.",
        "2. **Dùng bộ `individual/`** — nếu muốn trích dẫn chính xác từng chuẩn mực riêng lẻ.",
        "",
        "## Danh sách file nhóm (`grouped/`)",
        "",
        "| File | Nhóm nội dung | Số chuẩn mực | Số từ |",
        "| --- | --- | ---: | ---: |",
    ]
    for fn, title, cnt, w in group_stats:
        idx_lines.append(f"| `{fn}` | {title} | {cnt} | {w:,} |")

    idx_lines.extend([
        "",
        f"## Danh sách {len(all_paths)} chuẩn mực + Thuật ngữ (`individual/`)",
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
        f"| `{glossary['filename']}` | Thuật ngữ | Thuật ngữ chuẩn mực kiểm toán Việt Nam | Tổng hợp các chuẩn mực | Còn hiệu lực | {glossary['words']:,} |"
    )

    idx_path = OUT_DIR / "00_MUC_LUC_TONG_HOP.md"
    if write_if_changed(idx_path, "\n".join(idx_lines) + "\n"):
        changed_files.append("00_MUC_LUC_TONG_HOP.md")

    print("\n=== SUMMARY ===")
    print(f"Total standards: {len(all_paths)} (+1 glossary) | Total words: {total_words:,}")
    print(f"Changed files: {len(changed_files)} | Unchanged individual files: {unchanged_count}")
    if changed_files:
        for f in changed_files:
            print(f"  * {f}")
    else:
        print("Không có thay đổi mới — dữ liệu đã ở phiên bản mới nhất.")

    # Write nice summary for GitHub Actions UI when running in CI
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as sf:
            sf.write("### Kết quả cập nhật Chuẩn mực Kiểm toán Việt Nam (Kreston VN)\n\n")
            sf.write(f"- Tổng số chuẩn mực: **{len(all_paths)}** (+1 bảng thuật ngữ)\n")
            sf.write(f"- Tổng số từ: **{total_words:,}**\n")
            if changed_files:
                sf.write(f"- Số file có thay đổi: **{len(changed_files)}**\n\n")
                for f in changed_files:
                    sf.write(f"  - `{f}`\n")
            else:
                sf.write("- Trạng thái: **Không có thay đổi mới — không cần commit.**\n")


if __name__ == "__main__":
    main()
