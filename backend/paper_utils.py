import hashlib
import re
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

from docx import Document
from pypdf import PdfReader


MAIN_HEADING_RE = re.compile(
    r"^(abstract|摘要|keywords|key words|关键词|introduction|related work|background|preliminaries|method|methods|methodology|approach|"
    r"experiment|experiments|experimental setup|evaluation|results|discussion|conclusion|references|acknowledgements?|appendix|"
    r"引言|绪论|相关工作|背景|预备知识|方法|实验|评估|结果|讨论|结论|参考文献|附录)\b",
    re.IGNORECASE,
)
NUMBERED_HEADING_RE = re.compile(r"^(\d+(?:\.\d+)*\.?)\s+(.{2,140})$", re.IGNORECASE)
ROMAN_HEADING_RE = re.compile(r"^([IVX]+\.)\s+(.{2,120})$")
APPENDIX_HEADING_RE = re.compile(r"^([A-Z]\.)\s+([A-Z][A-Za-z0-9 ,:/()\-]{2,120})$")
BAD_NUMBERED_HEADING_STARTS = {
    "we", "our", "this", "these", "the", "a", "an", "to", "in", "for", "by",
    "from", "with", "using", "show", "shows", "propose", "design", "investigate",
}


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def normalize_multiline(text: str) -> str:
    lines = [normalize_text(line) for line in (text or "").splitlines()]
    return "\n".join(line for line in lines if line)


def is_noise_block(text: str) -> bool:
    text = normalize_text(text)
    if not text:
        return True
    if re.fullmatch(r"\d{1,4}", text):
        return True
    if re.fullmatch(r"[ivxlcdmIVXLCDM]{1,6}", text):
        return True
    return False


def safe_filename(filename: str) -> str:
    stem = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", filename or "paper").strip("._")
    return stem or "paper"


def title_from_filename(filename: str) -> str:
    title = re.sub(r"\.[^.]+$", "", filename or "untitled")
    title = re.sub(r"[_-]+", " ", title).strip()
    return title or "Untitled paper"


def is_title_candidate(text: str) -> bool:
    text = normalize_text(text)
    if not 8 <= len(text) <= 220:
        return False
    lower = text.lower()
    if lower.startswith(("abstract", "keywords", "key words", "arxiv:", "doi:", "http")):
        return False
    if re.search(r"@|www\.|https?://", lower):
        return False
    if is_heading(text) and re.match(r"^(\d+(\.\d+)*|[IVX]+)\s+", text, re.IGNORECASE):
        return False
    if len(re.findall(r"[A-Za-z\u4e00-\u9fff]", text)) < 6:
        return False
    return True


def infer_title_from_chunks(chunks: list[dict], filename: str) -> str:
    fallback = title_from_filename(filename)
    for chunk in chunks[:4]:
        content = chunk.get("content", "")
        for line in content.splitlines()[:8]:
            candidate = normalize_text(line).strip(" -|")
            if is_title_candidate(candidate):
                return candidate[:256]
    return fallback[:256]


def infer_publish_year(*values: str) -> int | None:
    for value in values:
        match = re.search(r"\b(19\d{2}|20\d{2})\b", value or "")
        if match:
            return int(match.group(1))
    return None


def infer_document_type(filename: str, content_type: str = "") -> str:
    lower = (filename or "").lower()
    if lower.endswith(".pdf") or "pdf" in content_type:
        return "pdf"
    if lower.endswith(".docx") or "word" in content_type or "officedocument" in content_type:
        return "docx"
    return "unknown"


def is_heading(text: str) -> bool:
    text = normalize_text(text)
    if not text or len(text) > 140:
        return False
    if re.match(r"^(figure|fig\.|table)\s+\d+", text, re.IGNORECASE):
        return False
    if re.fullmatch(r"[\d\s.,;:()\-–—]+", text):
        return False

    if is_appendix_heading(text):
        return True
    numbered = NUMBERED_HEADING_RE.match(text) or ROMAN_HEADING_RE.match(text)
    if numbered:
        title = numbered.group(2).strip()
        if title[:1] in {"+", "-", "−", "×", "*", "/", "=", "(", "[", "{"}:
            return False
        first_word_match = re.match(r"([A-Za-z]+)", title)
        first_word = first_word_match.group(1).lower() if first_word_match else ""
        if first_word in BAD_NUMBERED_HEADING_STARTS:
            return False
        if not re.search(r"[A-Za-z\u4e00-\u9fff]", title):
            return False
        if re.search(r"\(\w+ et al\.,?\s*\d{4}\)", title, re.IGNORECASE):
            return False
        if title.endswith((",", ";", "，", "；")):
            return False
        return True

    main = MAIN_HEADING_RE.match(text)
    if not main:
        return False
    rest = text[main.end():].strip(" .:-–—：")
    if not rest:
        return True
    if len(rest.split()) <= 5 and not re.search(r"[.!?。！？]$", rest):
        return True
    return False


def heading_level(text: str) -> int:
    text = normalize_text(text)
    if re.match(
        r"^(abstract|摘要|keywords|key words|关键词|introduction|related work|background|preliminaries|method|methods|methodology|approach|"
        r"experiment|experiments|experimental setup|evaluation|results|discussion|conclusion|references|acknowledgements?|appendix|"
        r"引言|绪论|相关工作|背景|预备知识|方法|实验|评估|结果|讨论|结论|参考文献|附录)\b",
        text,
        re.IGNORECASE,
    ):
        return 1
    match = re.match(r"^(\d+(\.\d+)*)\.?\s*", text)
    if match:
        return min(match.group(1).count(".") + 1, 4)
    if APPENDIX_HEADING_RE.match(text):
        return 1
    return 2


def is_appendix_heading(text: str) -> bool:
    text = normalize_text(text)
    if re.match(r"^(appendix|附录)\b", text, re.IGNORECASE):
        return True
    match = APPENDIX_HEADING_RE.match(text)
    if not match:
        return False
    title = match.group(2).lower()
    appendix_keywords = [
        "implementation",
        "details",
        "experimental",
        "experiment",
        "setup",
        "algorithm",
        "algorithms",
        "results",
        "ablation",
        "additional",
        "supplement",
        "hyperparameter",
        "architecture",
        "training",
        "visualization",
        "analysis",
    ]
    return any(keyword in title for keyword in appendix_keywords)


def split_inline_headings(text: str) -> list[str]:
    text = normalize_text(text)
    if not text:
        return []
    combined = re.match(r"^(Abstract|摘要)\s+(\d+(?:\.\d+)*\.?\s+[A-Z][A-Za-z][A-Za-z \-/]{2,80})$", text, re.IGNORECASE)
    if combined:
        return [combined.group(1), combined.group(2)]

    leading = MAIN_HEADING_RE.match(text)
    if leading and not is_heading(text):
        first = text[0]
        if not (first.isupper() or "\u4e00" <= first <= "\u9fff"):
            return [text]
        heading = text[:leading.end()].strip()
        rest = text[leading.end():].strip(" .:-–—：")
        return [heading, rest] if rest else [heading]

    marker_pattern = re.compile(
        r"(?=(?:^|\s)(?:\d+(?:\.\d+)*\.?\s+"
        r"(?:Introduction|Related Work|Background|Preliminaries|Method|Methods|Methodology|Approach|Experiments?|Experimental Setup|Evaluation|Results|Discussion|Conclusion|References|Appendix)"
        r"))",
        re.IGNORECASE,
    )
    positions = [match.start() for match in marker_pattern.finditer(text)]
    positions = sorted(set(pos for pos in positions if pos > 0))
    if not positions:
        return [text]
    parts = []
    start = 0
    for pos in positions:
        part = normalize_text(text[start:pos])
        if part:
            parts.append(part)
        start = pos
    tail = normalize_text(text[start:])
    if tail:
        parts.append(tail)
    return parts


def update_section_stack(stack: list[str], heading: str) -> list[str]:
    if stack and stack[0].lower() in {"references", "参考文献"} and not is_appendix_heading(heading):
        return stack
    level = heading_level(heading)
    next_stack = stack[:max(level - 1, 0)]
    next_stack.append(heading)
    return next_stack


def escape_markdown_cell(value: str) -> str:
    return normalize_text(value).replace("|", "\\|")


def rows_to_markdown_table(rows: list[list[str]]) -> str:
    clean_rows = []
    for row in rows:
        clean_row = [escape_markdown_cell(cell) for cell in row]
        if any(clean_row):
            clean_rows.append(clean_row)
    if not clean_rows:
        return ""

    width = max(len(row) for row in clean_rows)
    clean_rows = [row + [""] * (width - len(row)) for row in clean_rows]
    header = clean_rows[0]
    separator = ["---"] * width
    body = clean_rows[1:]
    markdown_rows = [header, separator, *body]
    return "\n".join("| " + " | ".join(row) + " |" for row in markdown_rows)


def extract_pdf_table_blocks(data: bytes) -> list[dict]:
    try:
        import pdfplumber
    except Exception:
        return []

    blocks = []
    with pdfplumber.open(BytesIO(data)) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            try:
                tables = page.extract_tables() or []
            except Exception:
                tables = []
            for table_index, table in enumerate(tables, start=1):
                rows = [
                    [normalize_text(cell or "") for cell in row]
                    for row in table
                    if row and any(normalize_text(cell or "") for cell in row)
                ]
                content = rows_to_markdown_table(rows)
                if content:
                    blocks.append({
                        "page": page_index,
                        "content": content,
                        "block_type": "table",
                        "section_title": "",
                        "section_path": "",
                        "table_index": table_index,
                    })
    return blocks


def extract_pdf_blocks(data: bytes) -> list[dict]:
    reader = PdfReader(BytesIO(data))
    blocks = []
    section_stack: list[str] = []
    for page_index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        raw_parts = re.split(r"\n\s*\n|\r?\n", text)
        for raw in raw_parts:
            for content in split_inline_headings(raw):
                if is_noise_block(content):
                    continue
                block_type = "heading" if is_heading(content) else "paragraph"
                if block_type == "heading":
                    section_stack = update_section_stack(section_stack, content)
                blocks.append({
                    "page": page_index,
                    "content": content,
                    "block_type": block_type,
                    "section_title": section_stack[-1] if section_stack else "",
                    "section_path": " > ".join(section_stack),
                })

    table_blocks = extract_pdf_table_blocks(data)
    if table_blocks:
        section_by_page = {}
        for block in blocks:
            if block.get("section_path"):
                section_by_page[block["page"]] = (block["section_title"], block["section_path"])
        for block in table_blocks:
            section_title, section_path = section_by_page.get(block["page"], ("", ""))
            block["section_title"] = section_title
            block["section_path"] = section_path
        blocks.extend(table_blocks)
        blocks.sort(key=lambda item: (item["page"], 1 if item["block_type"] == "table" else 0))
    return blocks


def iter_docx_blocks(document: Document):
    body = document.element.body
    paragraph_map = {paragraph._p: paragraph for paragraph in document.paragraphs}
    table_map = {table._tbl: table for table in document.tables}
    for child in body.iterchildren():
        if child in paragraph_map:
            yield "paragraph", paragraph_map[child]
        elif child in table_map:
            yield "table", table_map[child]


def extract_docx_blocks(data: bytes) -> list[dict]:
    document = Document(BytesIO(data))
    blocks = []
    section_stack: list[str] = []
    pseudo_page = 1
    block_count = 0

    for kind, item in iter_docx_blocks(document):
        block_count += 1
        if block_count > 14:
            pseudo_page += 1
            block_count = 1

        if kind == "paragraph":
            content = normalize_text(item.text)
            if is_noise_block(content):
                continue
            style_name = (item.style.name if item.style else "").lower()
            block_type = "heading" if style_name.startswith("heading") or is_heading(content) else "paragraph"
            if block_type == "heading":
                section_stack = update_section_stack(section_stack, content)
            blocks.append({
                "page": pseudo_page,
                "content": content,
                "block_type": block_type,
                "section_title": section_stack[-1] if section_stack else "",
                "section_path": " > ".join(section_stack),
            })
        elif kind == "table":
            rows = []
            for row in item.rows:
                cells = [normalize_text(cell.text) for cell in row.cells]
                if any(cells):
                    rows.append(cells)
            content = rows_to_markdown_table(rows)
            if content:
                blocks.append({
                    "page": pseudo_page,
                    "content": content,
                    "block_type": "table",
                    "section_title": section_stack[-1] if section_stack else "",
                    "section_path": " > ".join(section_stack),
                })
    return blocks


def blocks_to_chunks(blocks: list[dict], max_chars: int = 1100, overlap: int = 160) -> list[dict]:
    chunks = []
    chunk_index = 0
    current_parts: list[str] = []
    current_meta = {"page": 1, "section_title": "", "section_path": "", "block_type": "paragraph"}

    def append_chunk(content: str, meta: dict):
        nonlocal chunk_index
        if not content:
            return
        chunks.append({
            "page": meta["page"],
            "chunk_index": chunk_index,
            "section_title": meta["section_title"],
            "section_path": meta["section_path"],
            "block_type": meta["block_type"],
            "content": content,
        })
        chunk_index += 1

    def flush():
        nonlocal current_parts, current_meta
        content = normalize_multiline("\n".join(current_parts))
        if not content:
            current_parts = []
            return
        start = 0
        while start < len(content):
            end = min(start + max_chars, len(content))
            boundary = max(
                content.rfind("。", start, end),
                content.rfind(".", start, end),
                content.rfind("\n", start, end),
            )
            if boundary > start + max_chars // 2:
                end = boundary + 1
            chunk_content = normalize_multiline(content[start:end])
            append_chunk(chunk_content, current_meta)
            if end >= len(content):
                break
            start = max(end - overlap, start + 1)
        current_parts = []

    for block in blocks:
        block_content = block["content"]
        if block["block_type"] == "heading":
            flush()
            section_path = block["section_path"]
            section_title = block["section_title"]
            if (
                current_meta.get("section_title", "").lower() in {"references", "参考文献"}
                and not is_appendix_heading(block_content)
            ):
                section_title = current_meta["section_title"]
                section_path = current_meta["section_path"]
            current_meta = {
                "page": block["page"],
                "section_title": section_title,
                "section_path": section_path,
                "block_type": "paragraph",
            }
            current_parts.append(block_content)
            continue

        if block["block_type"] == "table":
            flush()
            append_chunk(normalize_multiline(block_content), {
                "page": block["page"],
                "section_title": block.get("section_title", ""),
                "section_path": block.get("section_path", ""),
                "block_type": "table",
            })
            continue

        if current_parts and len("\n".join(current_parts)) + len(block_content) > max_chars:
            flush()
        current_meta = {
            "page": block["page"],
            "section_title": block.get("section_title", ""),
            "section_path": block.get("section_path", ""),
            "block_type": block.get("block_type", "paragraph"),
        }
        current_parts.append(block_content)
    flush()
    return chunks


def abstract_from_content(content: str) -> str:
    content = normalize_text(content)
    if not content:
        return ""
    match = re.search(r"\b(?:abstract|摘要)\b\s*[:：]?\s*(.+)", content, re.IGNORECASE)
    if not match:
        return ""
    abstract = match.group(1).strip()
    abstract = re.split(
        r"\b(?:keywords|key words|关键词|introduction|references)\b\s*[:：]?",
        abstract,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return normalize_text(abstract)


def meaningful_chunk_content(chunks: list[dict]) -> str:
    for chunk in chunks:
        content = normalize_text(chunk.get("content", ""))
        if len(content) >= 80 and not is_noise_block(content):
            return content
    return ""


def infer_abstract_from_chunks(chunks: list[dict]) -> str:
    for chunk in chunks[:8]:
        extracted = abstract_from_content(chunk.get("content", ""))
        if len(extracted) >= 80:
            return extracted

    abstract_parts: list[str] = []
    for chunk in chunks:
        section_text = f"{chunk.get('section_title', '')} {chunk.get('section_path', '')}".lower()
        content = normalize_text(chunk.get("content", ""))
        if "abstract" in section_text or "摘要" in section_text:
            if len(content) >= 40 and not is_noise_block(content):
                abstract_parts.append(content)
        elif abstract_parts:
            break
    if abstract_parts:
        return normalize_multiline("\n".join(abstract_parts))
    return meaningful_chunk_content(chunks)


def extract_document_chunks(data: bytes, filename: str, content_type: str = "") -> tuple[list[dict], str]:
    document_type = infer_document_type(filename, content_type)
    if document_type == "pdf":
        blocks = extract_pdf_blocks(data)
    elif document_type == "docx":
        blocks = extract_docx_blocks(data)
    else:
        raise ValueError("Only PDF and DOCX files are supported")
    chunks = blocks_to_chunks(blocks)
    return chunks, document_type


def extract_paper_metadata(
        chunks: list[dict],
        filename: str,
        source_url: str = "",
        arxiv_id: str = "",
        title_hint: str = "",
        authors_hint: str = "",
        abstract_hint: str = "",
        publish_year_hint: int | None = None,
) -> dict:
    title = normalize_text(title_hint)[:256] or infer_title_from_chunks(chunks, filename)
    authors = normalize_text(authors_hint)[:512]
    abstract = normalize_text(abstract_hint)
    keywords = ""
    venue = ""
    publish_year = publish_year_hint or infer_publish_year(filename, source_url)

    for chunk in chunks:
        section_text = f"{chunk.get('section_title', '')} {chunk.get('section_path', '')}".lower()
        content = chunk.get("content", "")
        if not keywords:
            match = re.search(r"(?:keywords|key words|关键词)\s*[:：]\s*(.+)", content, re.IGNORECASE)
            if match:
                keywords = match.group(1).strip()[:500]
        if abstract and keywords:
            break

    if not abstract:
        abstract = infer_abstract_from_chunks(chunks)

    metadata_parts = [
        f"Title: {title}",
        f"Authors: {authors}",
        f"Abstract: {abstract}",
    ]
    if keywords:
        metadata_parts.append(f"Keywords: {keywords}")
    if venue:
        metadata_parts.append(f"Venue: {venue}")
    if publish_year:
        metadata_parts.append(f"Year: {publish_year}")
    if arxiv_id:
        metadata_parts.append(f"arXiv: {arxiv_id}")
    if source_url:
        metadata_parts.append(f"Source URL: {source_url}")

    return {
        "title": title,
        "authors": authors,
        "abstract": abstract,
        "keywords": keywords,
        "venue": venue,
        "publish_year": publish_year,
        "metadata_text": "\n".join(metadata_parts),
    }


def stored_filename(original_filename: str, data: bytes) -> str:
    digest = hashlib.sha256(data).hexdigest()[:16]
    safe = safe_filename(original_filename)
    return f"{digest}_{safe}"


def arxiv_id_from_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.strip("/")
    match = re.search(r"(?:abs|pdf)/([^/]+?)(?:\.pdf)?$", path)
    return match.group(1) if match else ""


def normalize_paper_url(url: str) -> tuple[str, str]:
    arxiv_id = arxiv_id_from_url(url)
    if arxiv_id and "arxiv.org" in urlparse(url).netloc:
        return f"https://arxiv.org/pdf/{arxiv_id}.pdf", arxiv_id
    return url, ""
