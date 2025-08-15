import re
from typing import List, Dict, Any
 
from config.settings import (
    MAX_PPTX_TOKENS, MAX_DOCX_TOKENS, MAX_TXT_TOKENS,
    MAX_PDF_TOKENS, MAX_CSV_TOKENS, MAX_XLSX_TOKENS,
    MAX_DEFAULT_TOKENS
)


def count_tokens(text: str) -> int:
    """
    Simple token count estimation (4 chars per token approximation).
    For more accurate counting, consider using tiktoken library.
    
    Args:
        text: Text to count tokens for
    
    Returns:
        Estimated token count
    """
    return len(text) // 4
 
def split_sentences(paragraph: str):
    # Split on period followed by space or end of line, keep the period
    sentences = re.split(r'(?<=[.])\s+', paragraph)
    return [s for s in sentences if s.strip()]
 
def chunk_document(text: str, file_type: str, title: str) -> List[Dict[str, Any]]:
    """
    Routes to the appropriate chunker based on document.file_type.
    document.content is assumed to be the extracted text.
    """
 
    if file_type == "text/plain":
        return _chunk_txt(text, title)
    elif file_type == "text/csv":
        return _chunk_csv(text, title)
    elif file_type == "application/pdf":
        return _chunk_pdf(text, title)
    elif file_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return _chunk_docx(text, title)
    elif file_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation":
        return _chunk_pptx(text, title)
    elif file_type in {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel"
    }:
        return _chunk_xlsx(text, title)
    else:
        # TODO: Should this be invalid file type instead of chunking?
        return _chunk_default(text, title)
 
def _chunk_pptx(text: str, title: str) -> List[Dict[str, Any]]:
    """
    Chunk pptx (PowerPoint) files by slide, including both text and tables.
    Assumes text is formatted with a separator between slides and tables, e.g.:
    ---PPTX_SLIDE_SEPARATOR--- between slides
    ---PPTX_TABLE_SEPARATOR--- between tables in a slide
    Each chunk will contain one slide's content (text and tables).
    """
    SLIDE_SEP = "\n\n---PPTX_SLIDE_SEPARATOR---\n\n"
    TABLE_SEP = "\n\n---PPTX_TABLE_SEPARATOR---\n\n"
    MAX_TOKENS = MAX_PPTX_TOKENS
    slides = text.split(SLIDE_SEP)
    chunks = []
    chunk_idx = 1
    for i, slide in enumerate(slides):
        slide = slide.strip()
        if not slide:
            continue
        # Split slide into text and tables
        parts = slide.split(TABLE_SEP)
        slide_text = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            # Heuristically decide if this is a table (tab-separated, multiple lines)
            if '\t' in part and '\n' in part:
                slide_text.append("[TABLE]\n" + part)
            else:
                slide_text.append(part)
        slide_content = f"SLIDE {i+1}:\n" + '\n\n'.join(slide_text)
        tokens = count_tokens(slide_content)
        # If slide is too big, split by paragraphs
        if tokens > MAX_TOKENS:
            paras = slide_content.split('\n\n')
            para_accum = []
            para_tokens = 0
            for para in paras:
                t = count_tokens(para)
                if para_tokens + t > MAX_TOKENS and para_accum:
                    chunk_text = '\n\n'.join(para_accum)
                    chunks.append({"text": chunk_text, "title_chunk": f"{title}_slide_{i+1}_part_{chunk_idx}"})
                    chunk_idx += 1
                    para_accum = [para]
                    para_tokens = t
                else:
                    para_accum.append(para)
                    para_tokens += t
            if para_accum:
                chunk_text = '\n\n'.join(para_accum)
                chunks.append({"text": chunk_text, "title_chunk": f"{title}_slide_{i+1}_part_{chunk_idx}"})
                chunk_idx += 1
        else:
            chunks.append({"text": slide_content, "title_chunk": f"{title}_slide_{i+1}"})
    return chunks
 
 
def _chunk_txt(text: str, title: str) -> List[Dict[str, Any]]:
    MAX_TOKENS = MAX_TXT_TOKENS
    sentences = split_sentences(text)
    chunks = []
    current_chunk = []
    current_tokens = 0
    chunk_idx = 1
    for sent in sentences:
        t = count_tokens(sent)
        # If adding this sentence would exceed max tokens, start a new chunk
        if current_tokens + t > MAX_TOKENS and current_chunk:
            chunk_text = ' '.join(current_chunk)
            chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
            chunk_idx += 1
            current_chunk = [sent]
            current_tokens = t
        else:
            current_chunk.append(sent)
            current_tokens += t
    if current_chunk:
        chunk_text = ' '.join(current_chunk)
        chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
    return chunks
 
def _chunk_docx(text: str, title: str) -> List[Dict[str, Any]]:
    # Enhanced logic: keep each section (header + body) together, never break a section across chunks
    SECTION_SEP = "\n\n---DOCX_SECTION_SEPARATOR---\n\n"
    MAX_TOKENS = MAX_DOCX_TOKENS
    sections = text.split(SECTION_SEP)
    chunks = []
    current_chunk = []
    current_tokens = 0
    chunk_idx = 1
 
    for section in sections:
        section = section.strip()
        if not section:
            continue
        # If the section has a header, separate it from the body
        lines = section.split('\n', 1)
        if len(lines) == 2:
            header, body = lines[0].strip(), lines[1].strip()
        else:
            header, body = None, section
        # Split body into sentences
        sentences = split_sentences(body)
        # Reconstruct section as header + sentences
        section_text = f"{header}\n" + ' '.join(sentences) if header else ' '.join(sentences)
        section_tokens = count_tokens(section_text)
        # If section is too big, split body by sentences, but always keep header with all its body
        if section_tokens > MAX_TOKENS:
            # If header exists, try to fit as many sentences as possible with header
            sent_accum = []
            sent_tokens = count_tokens(header) if header else 0
            for sent in sentences:
                t = count_tokens(sent)
                if sent_tokens + t > MAX_TOKENS and sent_accum:
                    chunk_text = f"{header}\n" + ' '.join(sent_accum) if header else ' '.join(sent_accum)
                    chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
                    chunk_idx += 1
                    sent_accum = [sent]
                    sent_tokens = count_tokens(header) + t if header else t
                else:
                    sent_accum.append(sent)
                    sent_tokens += t
            if sent_accum:
                chunk_text = f"{header}\n" + ' '.join(sent_accum) if header else ' '.join(sent_accum)
                chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
                chunk_idx += 1
        else:
            # Try to add section to current chunk, but don't exceed MAX_TOKENS
            if current_tokens + section_tokens > MAX_TOKENS and current_chunk:
                chunk_text = SECTION_SEP.join(current_chunk)
                chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
                chunk_idx += 1
                current_chunk = [section_text]
                current_tokens = section_tokens
            else:
                current_chunk.append(section_text)
                current_tokens += section_tokens
    if current_chunk:
        chunk_text = SECTION_SEP.join(current_chunk)
        chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
    return chunks
 
def _chunk_pdf(text: str, title: str) -> List[Dict[str, Any]]:
    # Chunk PDF by full pages, max tokens per chunk, add PAGE metadata
    MAX_TOKENS = MAX_PDF_TOKENS
    PAGE_SEP = "\n\n---PDF_PAGE_SEPARATOR---\n\n"
    # Split using the explicit separator inserted by extract_text_from_binary
    pages = text.split(PAGE_SEP)
    # Remove empty pages
    pages = [p.strip() for p in pages if p.strip()]
    chunks = []
    current_chunk = []
    current_tokens = 0
    chunk_idx = 1
    for i, page in enumerate(pages):
        page_text = f"PAGE {i+1}:\n" + page
        page_tokens = count_tokens(page_text)
        # If adding this page would exceed max tokens, start a new chunk
        if current_tokens + page_tokens > MAX_TOKENS:
            if current_chunk:
                chunk_text = '\n\n'.join(current_chunk)
                chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
                chunk_idx += 1
                current_chunk = []
                current_tokens = 0
        current_chunk.append(page_text)
        current_tokens += page_tokens
    if current_chunk:
        chunk_text = '\n\n'.join(current_chunk)
        chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
    return chunks
 
def _chunk_csv(text: str, title: str) -> List[Dict[str, Any]]:
    """
    Chunk CSV files by rows, max 10K tokens per chunk.
    Each chunk will contain a set of rows, with column names included.
    """
    MAX_TOKENS = MAX_CSV_TOKENS
    rows = text.split('\n\n---CSV_ROW_SEPARATOR---\n\n')
    chunks = []
    current_chunk = []
    current_tokens = 0
    chunk_idx = 1
 
    # If the first row is header, keep it for all chunks
    if rows:
        header = rows[0]
        current_chunk.append(header)
        current_tokens += count_tokens(header)
 
    for row in rows[1:]:
        row = row.strip()
        if not row:
            continue
        row_tokens = count_tokens(row)
        # If adding this row would exceed max tokens, start a new chunk
        if current_tokens + row_tokens > MAX_TOKENS and current_chunk:
            chunk_text = '\n'.join(current_chunk)
            chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
            chunk_idx += 1
            current_chunk = [header]  # Re-add header for new chunk
            current_tokens = count_tokens(header)
        current_chunk.append(row)
        current_tokens += row_tokens
 
    if current_chunk:
        chunk_text = '\n'.join(current_chunk)
        chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
 
    return chunks
 
def _chunk_xlsx(text: str, title: str) -> List[Dict[str, Any]]:
 
    SHEET_SEP = "\n\n---SHEET_SEPARATOR---\n\n"
    ROW_SEP = "|||ROW|||"
    chunks = []
    # Split by sheets using the unique separator
    sheet_blocks = text.split(SHEET_SEP)
    sheets = {}
    for block in sheet_blocks:
        if not block.strip():
            continue
        # The first line is "Sheet: [sheet_name]"
        lines = block.split(ROW_SEP)
        if not lines:
            continue
        sheet_name = lines[0].replace("Sheet: ", "").strip()
        rows = lines[1:]
        sheets[sheet_name] = rows
 
    # 1. If 'data' tab exists, index row by row (JSON add col names in each chunk)
    if 'data' in (name.lower() for name in sheets.keys()):
        # Find the actual key (case-insensitive)
        data_tab = [k for k in sheets.keys() if k.lower() == 'data'][0]
        rows = sheets[data_tab]
        if not rows:
            return []
        # First row is column names
        col_names = rows[0].split('\t')
        for i, row in enumerate(rows[1:]):
            values = row.split('\t')
            row_dict = dict(zip(col_names, values))
            chunk_text = f"Sheet: {data_tab}\nRow {i+1}: {row_dict}"
            chunks.append({"text": chunk_text, "title_chunk": f"{title}_data_row_{i+1}"})
        return chunks
 
    # 2. Else, chunk by tabs into chunks of 10K tokens, re-add col names for subsequent chunks
    max_tokens = MAX_XLSX_TOKENS
    tab_chunks = []
    for sheet_name, rows in sheets.items():
        if not rows:
            continue
        col_names = rows[0] if rows else ''
        current_chunk = [f"##### START TAB \"{sheet_name}\"\n{col_names}"]
        current_tokens = count_tokens(col_names)
        for row in rows[1:]:
            row_tokens = count_tokens(row)
            if current_tokens + row_tokens > max_tokens:
                current_chunk.append(f"END TAB \"{sheet_name}\"#####")
                tab_chunks.append({'text': '\n'.join(current_chunk), 'title_chunk': f'{title}_{sheet_name}_chunk'})
                # Start new chunk, re-add col names
                current_chunk = [f"##### START TAB \"{sheet_name}\"\n{col_names}"]
                current_tokens = count_tokens(col_names)
            current_chunk.append(row)
            current_tokens += row_tokens
        current_chunk.append(f"END TAB \"{sheet_name}\"#####")
        tab_chunks.append({'text': '\n'.join(current_chunk), 'title_chunk': f'{title}_{sheet_name}_chunk'})
 
    # If all tabs are small (<10k tokens each), concatenate into a single chunk
    if sum(count_tokens(tc['text']) for tc in tab_chunks) < max_tokens:
        all_text = '\n'.join(tc['text'] for tc in tab_chunks)
        return [{"text": all_text, "title_chunk": f"{title}_all_tabs"}]
    else:
        return tab_chunks
 
 
def _chunk_default(text: str, title: str) -> List[Dict[str, Any]]:
    # Fallback for any other file types
    MAX_TOKENS = MAX_DEFAULT_TOKENS
    sentences = split_sentences(text)
    chunks = []
    current_chunk = []
    current_tokens = 0
    chunk_idx = 1
    for sent in sentences:
        t = count_tokens(sent)
        # If adding this sentence would exceed max tokens, start a new chunk
        if current_tokens + t > MAX_TOKENS and current_chunk:
            chunk_text = ' '.join(current_chunk)
            chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
            chunk_idx += 1
            current_chunk = [sent]
            current_tokens = t
        else:
            current_chunk.append(sent)
            current_tokens += t
    if current_chunk:
        chunk_text = ' '.join(current_chunk)
        chunks.append({"text": chunk_text, "title_chunk": f"{title}_chunk_{chunk_idx}"})
    return chunks
