#!/usr/bin/env python3
"""
OCAC Google Drive → Hugo 同步腳本（雙語版）

Drive 結構：
  OCAC網站更新與協作/
  ├── archive/<slug 資料夾>/content（Google Doc）+ images/
  ├── artists/<slug 資料夾>/content（Google Doc）+ images/
  └── artspaces/<slug 資料夾>/content（Google Doc）+ images/

每篇文章以中英文同框格式撰寫，同步時拆為：
  content/zh/<section>/<slug>.md
  content/en/<section>/<slug>.md

用法：
  python scripts/gdrive_sync.py                  # 同步全部
  python scripts/gdrive_sync.py --dry-run        # 預覽，不寫入
  python scripts/gdrive_sync.py --section archive
"""

import argparse
import io
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

# ── 設定區 ────────────────────────────────────────────────────────────────────

REPO_ROOT = Path(__file__).parent.parent
CONTENT_DIR = REPO_ROOT / "content"
STATIC_IMAGES_DIR = REPO_ROOT / "static" / "images" / "gdrive"
CREDENTIALS_FILE = REPO_ROOT / "scripts" / "gdrive_credentials.json"
TOKEN_FILE = REPO_ROOT / "scripts" / "gdrive_token.json"

# 必須與 gdrive_auth.py 授權的範圍一致，否則 token 過期後無法自動更新（invalid_scope）
SCOPES = ["https://www.googleapis.com/auth/drive"]

# Google Drive 根資料夾 ID，預設為「OCAC網站更新與協作」（可用環境變數 GDRIVE_ROOT_FOLDER_ID 覆寫）
GDRIVE_ROOT_FOLDER_ID = (
    os.environ.get("GDRIVE_ROOT_FOLDER_ID") or "179KnBYYrge8Ki8HooHE7eqP2q4AayRIp"
)

SECTIONS = ["archive", "artists", "artspaces"]
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# 跳過這些前綴開頭的資料夾或文件（範本、說明）
SKIP_PREFIXES = ("📋", "📌", "_")


# ── Google Drive 授權 ─────────────────────────────────────────────────────────

def get_drive_service():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_FILE.exists():
                print(
                    f"[錯誤] 找不到 {CREDENTIALS_FILE}\n"
                    "請先執行 python scripts/gdrive_auth.py 完成授權設定。"
                )
                sys.exit(1)
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json())
    return build("drive", "v3", credentials=creds)


# ── Drive 檔案操作 ────────────────────────────────────────────────────────────

def list_children(service, folder_id: str) -> List[dict]:
    results, page_token = [], None
    while True:
        resp = (
            service.files()
            .list(
                q=f"'{folder_id}' in parents and trashed = false",
                fields="nextPageToken, files(id, name, mimeType)",
                pageToken=page_token,
            )
            .execute()
        )
        results.extend(resp.get("files", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return results


def find_folder_id(service, parent_id: str, name: str) -> Optional[str]:
    for item in list_children(service, parent_id):
        if item["name"] == name and item["mimeType"] == "application/vnd.google-apps.folder":
            return item["id"]
    return None


def download_bytes(service, file_id: str) -> bytes:
    req = service.files().get_media(fileId=file_id)
    buf = io.BytesIO()
    dl = MediaIoBaseDownload(buf, req)
    done = False
    while not done:
        _, done = dl.next_chunk()
    return buf.getvalue()


def export_doc_as_text(service, file_id: str) -> str:
    """Export a Google Doc as plain text (UTF-8)."""
    req = service.files().export_media(fileId=file_id, mimeType="text/plain")
    buf = io.BytesIO()
    dl = MediaIoBaseDownload(buf, req)
    done = False
    while not done:
        _, done = dl.next_chunk()
    # Strip BOM if present
    return buf.getvalue().decode("utf-8").lstrip("﻿")


def get_content_text(service, file: dict) -> str:
    if file["mimeType"] == "application/vnd.google-apps.document":
        return export_doc_as_text(service, file["id"])
    return download_bytes(service, file["id"]).decode("utf-8").lstrip("﻿")


def find_content_file(children: List[dict]) -> Optional[dict]:
    """Find the main content file in an article folder (Google Doc or content.md)."""
    for f in children:
        name = f["name"]
        if (
            f["mimeType"] == "application/vnd.google-apps.document"
            and not any(name.startswith(p) for p in SKIP_PREFIXES)
        ):
            return f
    for f in children:
        if f["name"].lower() == "content.md":
            return f
    return None


# ── Slug 工具 ─────────────────────────────────────────────────────────────────

def to_slug(name: str) -> str:
    slug = Path(name).stem.lower().strip()
    slug = re.sub(r"[^\w一-鿿\-]+", "-", slug)
    return re.sub(r"-{2,}", "-", slug).strip("-")


def img_web_path(section: str, slug: str, filename: str) -> str:
    return f"/images/gdrive/{section}/{slug}/{filename}"


def yaml_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


# ── 模板解析 ──────────────────────────────────────────────────────────────────

# Google Docs 匯出純文字時，有時會把空白欄位與下一行合併。
# 若擷取到的值以已知欄位標籤開頭，視為欄位出血（label bleed），直接拒絕。
_FIELD_LABEL_PREFIXES: tuple = (
    "標題", "Title", "開始日期", "結束日期", "年份標籤", "標籤",
    "首圖檔名", "卡片縮圖", "內文圖片", "參與人員", "相關計畫",
    "姓名", "Name", "國籍", "個人照", "新增日期",
    "空間名稱", "Space", "封面圖", "相關人員",
    "━", "基本資訊", "圖片", "中文", "English", "提示", "Tip",
)


def parse_field(text: str, *labels: str) -> str:
    """Extract a single-line field value. Strips parenthetical hints like （格式：…）.
    Rejects values that start with a known field label (Google Docs line-merging artifact)."""
    for label in labels:
        m = re.search(rf"^{re.escape(label)}\s*[：:]\s*(.+)?$", text, re.MULTILINE)
        if m:
            value = (m.group(1) or "").strip()
            # Remove inline hint text in full-width parentheses
            value = re.sub(r"（[^）]{0,30}）", "", value).strip()
            # Reject label bleed: value that starts with another field label
            if value and any(value.startswith(p) for p in _FIELD_LABEL_PREFIXES):
                continue
            if value:
                return value
    return ""


def parse_multiline_field(text: str, *labels: str) -> List[str]:
    """Extract a list of image filenames from a multi-line field."""
    for label in labels:
        m = re.search(rf"^{re.escape(label)}\s*[：:]\s*(.*)$", text, re.MULTILINE)
        if not m:
            continue
        lines = []
        first = re.sub(r"（[^）]{0,30}）", "", m.group(1)).strip()
        if first and Path(first).suffix.lower() in IMAGE_EXTENSIONS:
            lines.append(first)
        for line in text[m.end():].splitlines():
            s = re.sub(r"（[^）]{0,30}）", "", line).strip()
            if not s:
                continue
            if re.match(r"^[━─]{3}", s) or re.search(r"[：:]\s*", s):
                break
            if Path(s).suffix.lower() in IMAGE_EXTENSIONS:
                lines.append(s)
        return lines
    return []


def parse_section_content(text: str, header: str) -> str:
    """
    Extract free-form content under a named section header.

    Template format:
      ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
      中文內容                            ← header
      ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━  ← skip this closing divider
                                         ← then read content...
      ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━  ← stop at next section divider

    Skips hint lines starting with '提示：' or 'Tip:'.
    """
    m = re.search(rf"^{re.escape(header)}\s*$", text, re.MULTILINE)
    if not m:
        return ""

    lines = text[m.end():].splitlines()
    content_lines: List[str] = []
    started = False
    skipped_header_divider = False  # 跳過緊接在標題後面的那條分隔線

    for line in lines:
        stripped = line.strip()
        if re.match(r"^━{3,}", stripped):
            if not skipped_header_divider:
                skipped_header_divider = True  # 跳過標題閉合分隔線
                continue
            else:
                break  # 遇到下一個區塊的分隔線，停止
        if re.match(r"^(提示|Tip)[：:]", stripped):
            skipped_header_divider = True  # 確保分隔線視為已處理
            started = True
            continue
        if not started and not stripped:
            continue
        started = True
        content_lines.append(line)

    while content_lines and not content_lines[-1].strip():
        content_lines.pop()

    return "\n".join(content_lines).strip()


def expand_image_paths(content: str, section: str, slug: str) -> str:
    """
    將內文中的短檔名圖片引用補全為完整的 Hugo 路徑。
    ![](photo.jpg) → ![](/images/gdrive/section/slug/photo.jpg)
    已是完整路徑（/ 開頭）的引用保持不變。
    """
    def replace(m: re.Match) -> str:
        alt = m.group(1)
        src = m.group(2).strip()
        if src.startswith("/") or src.startswith("http"):
            return m.group(0)  # 已是完整路徑，不動
        ext = Path(src).suffix.lower()
        if ext not in IMAGE_EXTENSIONS:
            return m.group(0)  # 不是圖片副檔名，不動
        return f"![{alt}]({img_web_path(section, slug, src)})"

    return re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", replace, content)


# ── Hugo Markdown 生成 ────────────────────────────────────────────────────────

def make_archive_md(text: str, slug: str, section: str, lang: str, available_images: Optional[List[str]] = None) -> str:
    available_images = available_images or []
    available_set = {f.lower() for f in available_images}
    zh_title = parse_field(text, "標題（中文）", "標題")
    en_title = parse_field(text, "Title（English）", "Title")
    _date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    date_str = parse_field(text, "開始日期")
    if not _date_pattern.match(date_str):
        date_str = ""
    end_date_str = parse_field(text, "結束日期（跨日才填）", "結束日期")
    if not _date_pattern.match(end_date_str):
        end_date_str = ""
    year_tag = parse_field(text, "年份標籤")
    extra_tags_str = parse_field(text, "標籤")
    people_str = parse_field(text, "參與人員")
    projects_str = parse_field(text, "相關計畫")
    def valid_img(val: str) -> str:
        """只接受有圖片副檔名的值，過濾掉誤抓到的欄位標籤。"""
        return val if val and Path(val).suffix.lower() in IMAGE_EXTENSIONS else ""

    cover = (
        valid_img(parse_field(text, "首圖檔名"))
        or ("cover.jpg" if "cover.jpg" in available_set else "")
        or next((f for f in available_images if valid_img(f)), "")  # 第一張圖作 fallback
    )
    thumbnail = valid_img(parse_field(text, "卡片縮圖檔名")) or ("thumb.jpg" if "thumb.jpg" in available_set else "")
    body_images = parse_multiline_field(text, "內文圖片")

    title = (zh_title if lang == "zh" else en_title) or slug
    content_header = "中文內容" if lang == "zh" else "English Content"
    content = parse_section_content(text, content_header)
    content = expand_image_paths(content, section, slug)

    if body_images:
        img_md = "\n\n".join(f"![]({img_web_path(section, slug, f)})" for f in body_images)
        content = f"{content}\n\n{img_md}".strip()

    fm = f'---\ntitle: "{yaml_escape(title)}"\n'
    if date_str:
        fm += f'date: "{date_str}T00:00:00+08:00"\n'
    if end_date_str:
        fm += f'endDate: "{end_date_str}T00:00:00+08:00"\n'
    fm += 'draft: false\nsection: "archive"\n'
    if cover:
        fm += f'image: "{img_web_path(section, slug, cover)}"\n'
    if thumbnail:
        fm += f'thumbnail: "{img_web_path(section, slug, thumbnail)}"\n'
    all_tags = [year_tag] if year_tag else []
    if extra_tags_str:
        all_tags += [t.strip() for t in re.split(r"[,，、]", extra_tags_str) if t.strip()]
    tags_yaml = "[" + ", ".join(f'"{yaml_escape(t)}"' for t in all_tags) + "]"
    fm += f"tags: {tags_yaml}\n"
    if people_str:
        people = [t.strip() for t in re.split(r"[,，、]", people_str) if t.strip()]
        fm += "people: [" + ", ".join(f'"{yaml_escape(p)}"' for p in people) + "]\n"
    if projects_str:
        projects = [t.strip() for t in re.split(r"[,，、]", projects_str) if t.strip()]
        fm += "projects: [" + ", ".join(f'"{yaml_escape(p)}"' for p in projects) + "]\n"
    fm += "---\n\n"

    return fm + content


def make_artists_md(text: str, slug: str, section: str, lang: str, available_images: Optional[List[str]] = None) -> str:
    available_images = available_images or []
    available_set = {f.lower() for f in available_images}
    zh_name = parse_field(text, "姓名（中文）", "姓名")
    en_name = parse_field(text, "Name（English）", "Name")
    nationality = parse_field(text, "國籍 / Nationality", "國籍", "Nationality")
    def valid_img(val: str) -> str:
        return val if val and Path(val).suffix.lower() in IMAGE_EXTENSIONS else ""

    portrait = (
        valid_img(parse_field(text, "個人照檔名"))
        or ("cover.jpg" if "cover.jpg" in available_set else "")
        or next((f for f in available_images if valid_img(f)), "")
    )
    thumbnail = valid_img(parse_field(text, "卡片縮圖檔名")) or ("thumb.jpg" if "thumb.jpg" in available_set else "")
    date_str = parse_field(text, "新增日期")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        date_str = ""
    extra_tags_str = parse_field(text, "標籤")
    projects_str = parse_field(text, "相關計畫")

    title = (zh_name if lang == "zh" else en_name) or slug
    content_header = "中文介紹" if lang == "zh" else "English Bio"
    content = parse_section_content(text, content_header)
    content = expand_image_paths(content, section, slug)

    fm = f'---\ntitle: "{yaml_escape(title)}"\n'
    if date_str:
        fm += f'date: "{date_str}T00:00:00+08:00"\n'
    fm += f'draft: false\nsection: "artists"\nalias: "{slug}"\n'
    if nationality:
        fm += f'nationality: "{yaml_escape(nationality)}"\n'
    if portrait:
        fm += f'image: "{img_web_path(section, slug, portrait)}"\n'
    if thumbnail:
        fm += f'thumbnail: "{img_web_path(section, slug, thumbnail)}"\n'
    if extra_tags_str:
        extra_tags = [t.strip() for t in re.split(r"[,，、]", extra_tags_str) if t.strip()]
        tags_yaml = "[" + ", ".join(f'"{yaml_escape(t)}"' for t in extra_tags) + "]"
        fm += f"tags: {tags_yaml}\n"
    # 藝術家自身帶上自己的 slug 作為 people，讓 archive 文章能找到此頁
    fm += f'people: ["{slug}"]\n'
    if projects_str:
        projects = [t.strip() for t in re.split(r"[,，、]", projects_str) if t.strip()]
        fm += "projects: [" + ", ".join(f'"{yaml_escape(p)}"' for p in projects) + "]\n"
    fm += "---\n\n"

    return fm + content


def make_artspaces_md(text: str, slug: str, section: str, lang: str, available_images: Optional[List[str]] = None) -> str:
    available_images = available_images or []
    available_set = {f.lower() for f in available_images}
    zh_name = parse_field(text, "空間名稱（中文）", "空間名稱")
    en_name = parse_field(text, "Space Name（English）", "Space Name")
    country = parse_field(text, "國家 / Country", "國家", "Country")
    city = parse_field(text, "城市 / City", "城市", "City")
    def valid_img(val: str) -> str:
        return val if val and Path(val).suffix.lower() in IMAGE_EXTENSIONS else ""

    cover = (
        valid_img(parse_field(text, "封面圖檔名"))
        or ("cover.jpg" if "cover.jpg" in available_set else "")
        or next((f for f in available_images if valid_img(f)), "")
    )
    thumbnail = valid_img(parse_field(text, "卡片縮圖檔名")) or ("thumb.jpg" if "thumb.jpg" in available_set else "")
    date_str = parse_field(text, "新增日期")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        date_str = ""
    extra_tags_str = parse_field(text, "標籤")
    people_str = parse_field(text, "相關人員")
    projects_str = parse_field(text, "相關計畫")

    title = (zh_name if lang == "zh" else en_name) or slug
    content_header = "中文介紹" if lang == "zh" else "English Description"
    content = parse_section_content(text, content_header)
    content = expand_image_paths(content, section, slug)

    fm = f'---\ntitle: "{yaml_escape(title)}"\n'
    if date_str:
        fm += f'date: "{date_str}T00:00:00+08:00"\n'
    fm += f'draft: false\nsection: "artspaces"\nalias: "{slug}"\n'
    if country:
        fm += f'country: "{yaml_escape(country)}"\n'
    if city:
        fm += f'city: "{yaml_escape(city)}"\n'
    if cover:
        fm += f'image: "{img_web_path(section, slug, cover)}"\n'
    if thumbnail:
        fm += f'thumbnail: "{img_web_path(section, slug, thumbnail)}"\n'
    if extra_tags_str:
        extra_tags = [t.strip() for t in re.split(r"[,，、]", extra_tags_str) if t.strip()]
        tags_yaml = "[" + ", ".join(f'"{yaml_escape(t)}"' for t in extra_tags) + "]"
        fm += f"tags: {tags_yaml}\n"
    if people_str:
        people = [t.strip() for t in re.split(r"[,，、]", people_str) if t.strip()]
        fm += "people: [" + ", ".join(f'"{yaml_escape(p)}"' for p in people) + "]\n"
    if projects_str:
        projects = [t.strip() for t in re.split(r"[,，、]", projects_str) if t.strip()]
        fm += "projects: [" + ", ".join(f'"{yaml_escape(p)}"' for p in projects) + "]\n"
    fm += "---\n\n"

    return fm + content


MAKERS = {
    "archive": make_archive_md,
    "artists": make_artists_md,
    "artspaces": make_artspaces_md,
}


# ── 未填寫範本偵測 ─────────────────────────────────────────────────────────────

# 範本中的提示文字，留在文件裡代表還沒填完
PLACEHOLDER_MARKERS = ("（在此填入", "(Enter English")

CONTENT_HEADERS = {
    "archive": ("中文內容", "English Content"),
    "artists": ("中文介紹", "English Bio"),
    "artspaces": ("中文介紹", "English Description"),
}


def article_bodies(text: str, section: str) -> Tuple[str, ...]:
    """回傳（中文內文, 英文內文），空白正規化後用於比對。"""
    return tuple(
        " ".join(parse_section_content(text, header).split())
        for header in CONTENT_HEADERS[section]
    )


def exists_on_site(section: str, slug: str) -> bool:
    return any((CONTENT_DIR / lang / section / f"{slug}.md").exists() for lang in ("zh", "en"))


def find_unfilled(texts: Dict[str, str], section: str) -> Dict[str, str]:
    """
    找出還沒填寫的文章，回傳 {slug: 原因}。
    只檢查網站上還沒有的文章，既有文章一律照常同步。
    """
    bodies = {slug: article_bodies(text, section) for slug, text in texts.items()}
    counts = Counter(b for b in bodies.values() if any(b))
    unfilled = {}
    for slug, body in bodies.items():
        if exists_on_site(section, slug):
            continue
        if not any(body):
            unfilled[slug] = "沒有內文"
        elif any(marker in part for part in body for marker in PLACEHOLDER_MARKERS):
            unfilled[slug] = "仍有範本提示文字"
        elif counts[body] > 1:
            unfilled[slug] = "內文與其他文章完全相同"
    return unfilled


# ── 核心同步邏輯 ───────────────────────────────────────────────────────────────

def sync_article(service, section: str, slug: str, children: List[dict], text: str, dry_run: bool) -> bool:
    """
    同步單篇文章資料夾。Drive 結構：
      <slug-folder>/
        <Google Doc 或 content.md>   ← 必要，雙語格式
        images/                       ← 可選
    輸出：content/zh/<section>/<slug>.md 與 content/en/<section>/<slug>.md
    """
    images_folder = next(
        (
            f for f in children
            if f["name"].lower() == "images"
            and f["mimeType"] == "application/vnd.google-apps.folder"
        ),
        None,
    )
    image_files = []
    if images_folder:
        image_files = [
            f for f in list_children(service, images_folder["id"])
            if Path(f["name"]).suffix.lower() in IMAGE_EXTENSIONS
        ]

    # 排序後的圖片檔名列表（小寫），用於 fallback 邏輯
    available_images = sorted(f["name"] for f in image_files)
    maker = MAKERS[section]
    changed = False

    for lang in ("zh", "en"):
        md_text = maker(text, slug, section, lang, available_images)
        target = CONTENT_DIR / lang / section / f"{slug}.md"

        if dry_run:
            print(f"  [dry-run] 會寫入 {target.relative_to(REPO_ROOT)}")
            changed = True
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            existing = target.read_text("utf-8") if target.exists() else ""
            if existing != md_text:
                target.write_text(md_text, "utf-8")
                changed = True
                print(f"  [更新] {target.relative_to(REPO_ROOT)}")
            else:
                print(f"  [相同] {target.relative_to(REPO_ROOT)}")

    for img in image_files:
        dest = STATIC_IMAGES_DIR / section / slug / img["name"]
        if dry_run:
            print(f"  [dry-run] 會下載圖片 {dest.relative_to(REPO_ROOT)}")
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                dest.write_bytes(download_bytes(service, img["id"]))
                changed = True
                print(f"  [圖片] {dest.relative_to(REPO_ROOT)}")

    return changed


def sync_section(service, root_id: str, section: str, dry_run: bool) -> Tuple[int, Set[str]]:
    """
    同步一個 section，回傳 (有變更的文章數, Drive 上存在的 slug 集合)。
    支援年份子資料夾（4 位數字）：archive/2025/slug-folder/
    """
    print(f"\n── {section} ──")
    section_folder_id = find_folder_id(service, root_id, section)
    if not section_folder_id:
        print(f"  [跳過] Google Drive 中找不到 '{section}' 資料夾")
        return 0, set()

    article_folders = []
    for item in list_children(service, section_folder_id):
        if item["mimeType"] != "application/vnd.google-apps.folder":
            continue
        if any(item["name"].startswith(p) for p in SKIP_PREFIXES):
            continue
        # 若子資料夾名稱是 4 位數字（年份），進一層取文章資料夾
        if re.match(r"^\d{4}$", item["name"]):
            for child in list_children(service, item["id"]):
                if (
                    child["mimeType"] == "application/vnd.google-apps.folder"
                    and not any(child["name"].startswith(p) for p in SKIP_PREFIXES)
                ):
                    article_folders.append(child)
        else:
            article_folders.append(item)

    if not article_folders:
        print("  （沒有文章資料夾）")
        return 0, set()

    # 先讀取全部內容，才能比對出哪些是還沒填寫的範本
    synced_slugs: Set[str] = set()
    loaded: Dict[str, Tuple[List[dict], str]] = {}
    for af in article_folders:
        slug = to_slug(af["name"])
        synced_slugs.add(slug)
        children = list_children(service, af["id"])
        content_file = find_content_file(children)
        if content_file is None:
            print(f"  [跳過] {section}/{af['name']}：找不到內容文件")
            continue
        loaded[slug] = (children, get_content_text(service, content_file))

    unfilled = find_unfilled({slug: text for slug, (_, text) in loaded.items()}, section)

    total = 0
    for slug, (children, text) in loaded.items():
        if slug in unfilled:
            continue
        if sync_article(service, section, slug, children, text, dry_run):
            total += 1

    if unfilled:
        print(f"\n  [跳過] {len(unfilled)} 篇尚未填寫，不會發布：")
        for slug, reason in sorted(unfilled.items()):
            print(f"     {section}/{slug}（{reason}）")
    return total, synced_slugs


def report_orphans(section: str, synced_slugs: Set[str]) -> None:
    """列出 Hugo 裡有、但 Drive 上找不到的文章。只列出，不刪除。"""
    orphans = [
        f
        for lang in ("zh", "en")
        for f in (CONTENT_DIR / lang / section).glob("*.md")
        if f.stem != "_index" and f.stem not in synced_slugs
    ]
    if not orphans:
        return

    print(f"\nℹ️  {len(orphans)} 個文章檔案只存在於網站，Drive 上沒有對應資料夾（不會刪除）：")
    for f in sorted(orphans):
        print(f"   {f.relative_to(REPO_ROOT)}")


# ── Git 操作 ──────────────────────────────────────────────────────────────────

def git_commit_and_push(dry_run: bool):
    os.chdir(REPO_ROOT)
    status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    if not status.stdout.strip():
        print("\n沒有變更，不需要 commit。")
        return
    if dry_run:
        print("\n[dry-run] 有變更，實際執行時會 commit & push。")
        return
    subprocess.run(["git", "add", "content/", "static/images/gdrive/"], check=True)
    subprocess.run(["git", "commit", "-m", "sync: Google Drive 內容更新"], check=True)
    subprocess.run(["git", "push", "origin", "main"], check=True)
    print("\n已推送到 GitHub，Cloudflare Pages 部署中…")


# ── 主程式 ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="OCAC Google Drive → Hugo 同步")
    parser.add_argument("--dry-run", action="store_true", help="只列出會做的事，不實際寫入")
    parser.add_argument("--section", choices=SECTIONS, default=None, help="只同步指定 section")
    parser.add_argument("--ci", action="store_true", help="保留相容用；腳本已不會詢問或刪除文章")
    args = parser.parse_args()

    service = get_drive_service()
    sections = [args.section] if args.section else SECTIONS

    total_changed = 0

    for section in sections:
        changed, synced_slugs = sync_section(service, GDRIVE_ROOT_FOLDER_ID, section, args.dry_run)
        total_changed += changed
        report_orphans(section, synced_slugs)

    print(f"\n共有 {total_changed} 篇文章有變更。")
    if total_changed > 0:
        git_commit_and_push(args.dry_run)


if __name__ == "__main__":
    main()
