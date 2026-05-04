#!/usr/bin/env python3
import argparse
import csv
import io
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps


ASCII_LETTER_RE = re.compile(r'[A-Za-z]')
TRIM_LEFT_RE = re.compile(r'^[^A-Za-z0-9]+')
TRIM_RIGHT_RE = re.compile(r'[^A-Za-z0-9]+$')
KEEP_TOKEN_RE = re.compile(r'^[A-Za-z0-9._/#:\-+()\[\]{}<>=,%$@!?]+$')
CODE_LIKE_RE = re.compile(r'(?:\bself\.|\b[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_]|/|--|\.py\b|\b[A-Za-z_][A-Za-z0-9_]*\()')
_PADDLE_OCR_INSTANCE_CACHE: Dict[Tuple[str, str], Any] = {}


@dataclass
class SegmentBox:
    text: str
    conf: float
    points: List[Tuple[int, int]]

    @property
    def left(self) -> int:
        return min(p[0] for p in self.points)

    @property
    def top(self) -> int:
        return min(p[1] for p in self.points)

    @property
    def right(self) -> int:
        return max(p[0] for p in self.points)

    @property
    def bottom(self) -> int:
        return max(p[1] for p in self.points)

    @property
    def width(self) -> int:
        return max(1, self.right - self.left)

    @property
    def height(self) -> int:
        return max(1, self.bottom - self.top)

    @property
    def area(self) -> int:
        return self.width * self.height


@dataclass
class WordItem:
    key: Tuple[int, int, int]
    text: str
    left: int
    top: int
    right: int
    bottom: int
    conf: float


def normalize_token(token: str) -> str:
    token = (token or '').strip()
    if not token:
        return ''

    token = token.replace('“', '"').replace('”', '"').replace('’', "'")
    token = TRIM_LEFT_RE.sub('', token)
    token = TRIM_RIGHT_RE.sub('', token)
    token = token.strip()
    if not token:
        return ''

    if token.count('.') > 4 and len(token) < 16:
        return ''

    if not ASCII_LETTER_RE.search(token):
        return ''

    if not KEEP_TOKEN_RE.match(token):
        alnum = sum(1 for c in token if c.isalnum())
        if alnum == 0:
            return ''
        if alnum / max(1, len(token)) < 0.45:
            return ''

    return token


def should_keep_original(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if CODE_LIKE_RE.search(t):
        return True

    alnum = len(re.sub(r'[^A-Za-z0-9]', '', t))
    cjk = len(re.findall(r'[\u4e00-\u9fff]', t))
    if alnum > 0 and cjk > 0:
        return True

    words = re.split(r'\s+', t)
    if len(words) == 1 and len(t) <= 3:
        # Keep very short ALLCAPS/identifier-like tokens, but allow normal short words to translate.
        if re.fullmatch(r'[A-Z0-9_+\-]{1,3}', t):
            return True

    return False


def is_effective_translation(source: str, translated: str) -> bool:
    src = (source or '').strip()
    tr = (translated or '').strip()
    if not src or not tr:
        return False
    if should_keep_original(src):
        return False

    norm_src = re.sub(r'[\W_]+', '', src.lower())
    norm_tr = re.sub(r'[\W_]+', '', tr.lower())
    if norm_src and norm_src == norm_tr:
        return False

    cjk_count = len(re.findall(r'[\u4e00-\u9fff]', tr))
    ascii_count = len(re.findall(r'[A-Za-z]', tr))
    if cjk_count == 0 and ascii_count > 0:
        return False
    return True


def overlap_ratio(a: SegmentBox, b: SegmentBox) -> float:
    x0 = max(a.left, b.left)
    y0 = max(a.top, b.top)
    x1 = min(a.right, b.right)
    y1 = min(a.bottom, b.bottom)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    inter = (x1 - x0) * (y1 - y0)
    return inter / max(1, min(a.area, b.area))


def iou_ratio(a: SegmentBox, b: SegmentBox) -> float:
    x0 = max(a.left, b.left)
    y0 = max(a.top, b.top)
    x1 = min(a.right, b.right)
    y1 = min(a.bottom, b.bottom)
    if x1 <= x0 or y1 <= y0:
        return 0.0

    inter = (x1 - x0) * (y1 - y0)
    union = a.area + b.area - inter
    if union <= 0:
        return 0.0
    return inter / union


def dedupe_segments(segments: List[SegmentBox], overlap_thresh: float) -> List[SegmentBox]:
    ordered = sorted(segments, key=lambda s: (s.conf, s.area), reverse=True)
    kept: List[SegmentBox] = []
    for seg in ordered:
        if any(overlap_ratio(seg, k) >= overlap_thresh for k in kept):
            continue
        kept.append(seg)

    # Second pass: suppress IoU-overlapped duplicates to reduce render collisions.
    final: List[SegmentBox] = []
    for seg in kept:
        if any(iou_ratio(seg, k) >= 0.42 for k in final):
            continue
        final.append(seg)

    final.sort(key=lambda s: (s.top, s.left))
    return final


def _merge_segment_cluster(cluster: List[SegmentBox]) -> SegmentBox:
    text = ' '.join((s.text or '').strip() for s in cluster if (s.text or '').strip()).strip()
    left = min(s.left for s in cluster)
    top = min(s.top for s in cluster)
    right = max(s.right for s in cluster)
    bottom = max(s.bottom for s in cluster)
    conf = sum(s.conf for s in cluster) / max(1, len(cluster))
    points = [(left, top), (right, top), (right, bottom), (left, bottom)]
    return SegmentBox(text=text, conf=conf, points=points)


def _v_overlap(a: SegmentBox, b: SegmentBox) -> float:
    y0 = max(a.top, b.top)
    y1 = min(a.bottom, b.bottom)
    if y1 <= y0:
        return 0.0
    return (y1 - y0) / max(1, min(a.height, b.height))


def merge_segments_for_layout(segments: List[SegmentBox]) -> List[SegmentBox]:
    if len(segments) <= 1:
        return segments

    ordered = sorted(segments, key=lambda s: (s.top, s.left))
    lines: List[List[SegmentBox]] = []

    for seg in ordered:
        assigned = False
        for line in lines:
            ref = line[-1]
            center_dist = abs((seg.top + seg.bottom) / 2 - (ref.top + ref.bottom) / 2)
            if _v_overlap(seg, ref) >= 0.42 or center_dist <= max(6, min(seg.height, ref.height) * 0.55):
                line.append(seg)
                assigned = True
                break
        if not assigned:
            lines.append([seg])

    merged: List[SegmentBox] = []
    for line in lines:
        row = sorted(line, key=lambda s: s.left)
        cluster: List[SegmentBox] = [row[0]]

        for seg in row[1:]:
            prev = cluster[-1]
            gap = seg.left - prev.right
            avg_h = (prev.height + seg.height) / 2.0

            can_merge = (
                gap <= max(10, int(avg_h * 1.35))
                and not should_keep_original(prev.text)
                and not should_keep_original(seg.text)
            )

            if can_merge:
                cluster.append(seg)
            else:
                merged.append(_merge_segment_cluster(cluster))
                cluster = [seg]

        if cluster:
            merged.append(_merge_segment_cluster(cluster))

    return dedupe_segments(merged, 0.68)


def suppress_overlapping_replacements(boxes: List[SegmentBox], replace_mask: List[bool]) -> List[bool]:
    if not boxes or not replace_mask:
        return replace_mask

    out = list(replace_mask)
    indices = [i for i, ok in enumerate(out) if ok and i < len(boxes)]
    indices.sort(key=lambda i: (boxes[i].area, boxes[i].conf), reverse=True)

    kept: List[int] = []
    for idx in indices:
        if any(iou_ratio(boxes[idx], boxes[k]) >= 0.24 for k in kept):
            out[idx] = False
            continue
        kept.append(idx)

    return out


def preprocess_for_tesseract(input_path: str, scale: int) -> Tuple[str, int]:
    img = Image.open(input_path).convert('RGB')
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.Resampling.LANCZOS)

    gray = ImageOps.grayscale(img)
    gray = ImageOps.autocontrast(gray)
    gray = ImageEnhance.Contrast(gray).enhance(1.2)

    with tempfile.NamedTemporaryFile(prefix='qt-ocr-pre-', suffix='.png', delete=False) as f:
        out_path = f.name
    gray.save(out_path)
    return out_path, scale


def run_tesseract_tsv(image_path: str, lang: str, psm: str) -> str:
    proc = subprocess.run(
        ['tesseract', image_path, 'stdout', '-l', lang, '--psm', psm, 'tsv'],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or 'tesseract failed')
    return proc.stdout


def parse_tesseract_segments(
    tsv_text: str,
    conf_threshold: float,
    min_chars: int,
    min_box_w: int,
    min_box_h: int,
    min_segment_chars: int,
    max_words_per_segment: int,
    dedupe_overlap: float,
    scale_back: int,
) -> List[SegmentBox]:
    rows = csv.DictReader(io.StringIO(tsv_text), delimiter='\t')
    words: List[WordItem] = []

    for row in rows:
        token = normalize_token(row.get('text', ''))
        if not token:
            continue

        try:
            conf = float(row.get('conf', '-1'))
            left = int(row.get('left', '0'))
            top = int(row.get('top', '0'))
            width = int(row.get('width', '0'))
            height = int(row.get('height', '0'))
            block_num = int(row.get('block_num', '0'))
            par_num = int(row.get('par_num', '0'))
            line_num = int(row.get('line_num', '0'))
        except ValueError:
            continue

        if conf < conf_threshold or len(token) < min_chars:
            continue
        if width < 4 or height < 8:
            continue

        left = int(left / max(1, scale_back))
        top = int(top / max(1, scale_back))
        width = int(width / max(1, scale_back))
        height = int(height / max(1, scale_back))

        words.append(
            WordItem(
                key=(block_num, par_num, line_num),
                text=token,
                left=left,
                top=top,
                right=left + max(1, width),
                bottom=top + max(1, height),
                conf=conf,
            )
        )

    by_line: Dict[Tuple[int, int, int], List[WordItem]] = {}
    for w in words:
        by_line.setdefault(w.key, []).append(w)

    segments: List[SegmentBox] = []
    for _, items in by_line.items():
        items.sort(key=lambda x: x.left)

        cluster: List[WordItem] = []
        for item in items:
            if not cluster:
                cluster = [item]
                continue

            prev = cluster[-1]
            avg_h = max(1, sum(max(1, i.bottom - i.top) for i in cluster) // len(cluster))
            gap = item.left - prev.right
            gap_limit = max(7, int(avg_h * 0.95))

            if gap > gap_limit or len(cluster) >= max_words_per_segment:
                seg = _cluster_to_segment(cluster)
                if _segment_ok(seg, conf_threshold, min_box_w, min_box_h, min_segment_chars):
                    segments.append(seg)
                cluster = [item]
            else:
                cluster.append(item)

        if cluster:
            seg = _cluster_to_segment(cluster)
            if _segment_ok(seg, conf_threshold, min_box_w, min_box_h, min_segment_chars):
                segments.append(seg)

    return dedupe_segments(segments, dedupe_overlap)


def _cluster_to_segment(cluster: List[WordItem]) -> SegmentBox:
    text = ' '.join(w.text for w in cluster).strip()
    left = min(w.left for w in cluster)
    top = min(w.top for w in cluster)
    right = max(w.right for w in cluster)
    bottom = max(w.bottom for w in cluster)
    conf = sum(w.conf for w in cluster) / max(1, len(cluster))
    points = [(left, top), (right, top), (right, bottom), (left, bottom)]
    return SegmentBox(text=text, conf=conf, points=points)


def _segment_ok(seg: SegmentBox, conf_threshold: float, min_box_w: int, min_box_h: int, min_segment_chars: int) -> bool:
    alnum_len = len(re.sub(r'[^A-Za-z0-9]', '', seg.text))
    if seg.width < min_box_w or seg.height < min_box_h:
        return False
    if alnum_len < min_segment_chars:
        return False
    if seg.conf < conf_threshold + 2:
        return False
    return True


def _map_paddle_lang(ocr_lang: str, paddle_lang: str) -> str:
    if paddle_lang:
        return paddle_lang
    lower = (ocr_lang or '').lower()
    if 'chi' in lower or 'ch' in lower:
        return 'ch'
    return 'en'


def detect_segments_paddle(
    image_path: str,
    ocr_lang: str,
    paddle_lang: str,
    paddle_ocr_version: str,
    conf_threshold: float,
    min_chars: int,
    min_box_w: int,
    min_box_h: int,
    min_segment_chars: int,
    dedupe_overlap: float,
) -> List[SegmentBox]:
    try:
        from paddleocr import PaddleOCR
    except Exception as e:
        raise RuntimeError(f'paddleocr import failed: {e}')

    lang = _map_paddle_lang(ocr_lang, paddle_lang)

    cache_key = (lang, paddle_ocr_version or '')
    cached = _PADDLE_OCR_INSTANCE_CACHE.get(cache_key)
    if cached is not None:
        ocr = cached
    else:
        # PaddleOCR constructor arguments vary across major versions.
        base_kwargs: Dict[str, object] = {
            'lang': lang,
            # Disable document-level preprocessors to avoid pulling heavy UVDoc/doc-orientation chain.
            'use_doc_orientation_classify': False,
            'use_doc_unwarping': False,
            'use_textline_orientation': False,
        }
        if paddle_ocr_version:
            base_kwargs['ocr_version'] = paddle_ocr_version

        ocr = None
        ctor_variants = [
            dict(base_kwargs),
            {'lang': lang, 'ocr_version': paddle_ocr_version} if paddle_ocr_version else {'lang': lang},
            {'lang': lang, 'use_angle_cls': False},
            {'lang': lang},
        ]
        last_err = None
        for kwargs in ctor_variants:
            try:
                ocr = PaddleOCR(**kwargs)
                break
            except Exception as e:
                last_err = e
                # Only fallback to older ctor variants for compatibility problems.
                msg = str(e).lower()
                if any(
                    token in msg
                    for token in (
                        'unexpected keyword',
                        'got an unexpected keyword argument',
                        'unknown argument',
                        'unknown parameter',
                        'invalid argument',
                        'takes',
                        'positional arguments',
                    )
                ):
                    continue
                break

        if ocr is None:
            raise RuntimeError(f'failed to initialize PaddleOCR: {last_err}')
        _PADDLE_OCR_INSTANCE_CACHE[cache_key] = ocr

    try:
        result = ocr.predict(image_path)
    except AttributeError:
        try:
            result = ocr.ocr(image_path, cls=False)
        except TypeError:
            result = ocr.ocr(image_path)

    segments: List[SegmentBox] = []

    if not result:
        return []

    if isinstance(result, list) and result and isinstance(result[0], dict):
        # PaddleOCR >= 3.x predict() shape
        lines = []
        rec_texts = result[0].get('rec_texts') or []
        rec_scores = result[0].get('rec_scores') or []
        rec_polys = result[0].get('rec_polys') or []
        for i in range(min(len(rec_texts), len(rec_scores), len(rec_polys))):
            lines.append([rec_polys[i], [rec_texts[i], rec_scores[i]]])
    else:
        lines = result[0] if isinstance(result, list) else result
    for line in lines:
        if not line or len(line) < 2:
            continue
        points_raw = line[0]
        rec = line[1]
        if not rec or len(rec) < 2:
            continue

        text_raw = str(rec[0] or '')
        score = float(rec[1] or 0.0)

        text = normalize_token(text_raw)
        if not text:
            continue
        if len(text) < min_chars:
            continue

        # Paddle scores are usually in [0,1], map threshold from tesseract-like scale.
        paddle_thresh = min(0.95, max(0.05, conf_threshold / 100.0))
        if score < paddle_thresh:
            continue

        points: List[Tuple[int, int]] = []
        try:
            for p in points_raw:
                x = int(round(float(p[0])))
                y = int(round(float(p[1])))
                points.append((x, y))
        except Exception:
            continue

        if len(points) < 4:
            continue

        seg = SegmentBox(text=text, conf=score * 100.0, points=points)
        if not _segment_ok(seg, 0.0, min_box_w, min_box_h, min_segment_chars):
            continue
        segments.append(seg)

    return dedupe_segments(segments, dedupe_overlap)


def run_translate(runner: str, text: str) -> str:
    proc = subprocess.run(
        [runner, '--translate-only', '--skip-stale-check', '--text', text],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return ''
    return (proc.stdout or '').strip()


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> Tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return max(1, box[2] - box[0]), max(1, box[3] - box[1])


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int, max_lines: int) -> List[str]:
    lines: List[str] = []
    cur = ''
    for ch in text:
        cand = cur + ch
        w, _ = text_size(draw, cand, font)
        if w <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = ch
            if len(lines) >= max_lines - 1:
                break

    if cur and len(lines) < max_lines:
        lines.append(cur)
    if not lines:
        lines = [text]

    if ''.join(lines) != text:
        lines[-1] = lines[-1].rstrip(' .,:;') + '…'
    return lines


def fit_font(draw: ImageDraw.ImageDraw, text: str, box_w: int, box_h: int) -> Tuple[ImageFont.ImageFont, List[str], int]:
    start = max(8, min(72, int(box_h * 0.96)))
    max_lines = 1 if box_h < 24 else 2

    for size in range(start, 7, -1):
        font = load_font(size)
        w, h = text_size(draw, text, font)
        if w <= box_w and h <= box_h:
            return font, [text], h

        lines = wrap_text(draw, text, font, box_w, max_lines=max_lines)
        _, line_h = text_size(draw, '测Ag', font)
        total_h = line_h * len(lines) + max(0, len(lines) - 1)
        if total_h <= box_h:
            return font, lines, line_h

    font = load_font(8)
    lines = wrap_text(draw, text, font, box_w, max_lines=2)
    _, lh = text_size(draw, '测Ag', font)
    return font, lines, lh


def _luminance(rgb: Tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.299 * r + 0.587 * g + 0.114 * b


def _contrast_fallback_color(bg_rgb: Tuple[int, int, int]) -> Tuple[int, int, int]:
    return (245, 245, 245) if _luminance(bg_rgb) < 120 else (25, 25, 25)


def _median_rgb(region: np.ndarray) -> Tuple[int, int, int]:
    if region.size == 0:
        return (30, 30, 30)
    med = np.median(region.reshape(-1, 3), axis=0)
    return (int(med[0]), int(med[1]), int(med[2]))


def estimate_text_color_from_original(
    orig_rgb: np.ndarray,
    box: SegmentBox,
    width: int,
    height: int,
) -> Tuple[int, int, int]:
    x0 = max(0, box.left)
    y0 = max(0, box.top)
    x1 = min(width, box.right)
    y1 = min(height, box.bottom)
    if x1 <= x0 or y1 <= y0:
        return (25, 25, 25)

    crop = orig_rgb[y0:y1, x0:x1]
    if crop.size == 0:
        return (25, 25, 25)

    pts = np.array(box.points, dtype=np.int32)
    if pts.shape[0] < 3:
        bg = _median_rgb(crop)
        return _contrast_fallback_color(bg)

    pts_local = pts.copy()
    pts_local[:, 0] -= x0
    pts_local[:, 1] -= y0

    mask = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    cv2.fillPoly(mask, [pts_local], 255)

    pixels = crop[mask > 0]
    if pixels.size == 0:
        bg = _median_rgb(crop)
        return _contrast_fallback_color(bg)

    # 使用量化调色板投票机制，在文本像素稀疏时仍保留彩色文本。
    px = pixels.astype(np.uint8)
    q = (px // 16).astype(np.int16)
    keys = (q[:, 0] << 8) | (q[:, 1] << 4) | q[:, 2]

    uniq, counts = np.unique(keys, return_counts=True)
    if len(uniq) == 0:
        bg = _median_rgb(crop)
        return _contrast_fallback_color(bg)

    order = np.argsort(counts)[::-1]
    uniq = uniq[order]
    counts = counts[order]

    bg_key = int(uniq[0])
    bg_sel = keys == bg_key
    if np.any(bg_sel):
        bg_med = np.median(px[bg_sel], axis=0)
    else:
        bg_med = np.median(px, axis=0)
    bg_rgb = (int(bg_med[0]), int(bg_med[1]), int(bg_med[2]))

    best_color: Optional[Tuple[int, int, int]] = None
    best_score = -1.0
    best_chroma_color: Optional[Tuple[int, int, int]] = None
    best_chroma_score = -1.0
    best_chroma_count = 0
    best_neutral_color: Optional[Tuple[int, int, int]] = None
    best_neutral_score = -1.0
    best_neutral_count = 0

    top_k = min(len(uniq), 24)
    for i in range(top_k):
        key = int(uniq[i])
        cnt = int(counts[i])
        if cnt <= 1:
            continue

        sel = keys == key
        if not np.any(sel):
            continue

        color_med = np.median(px[sel], axis=0)
        c = (float(color_med[0]), float(color_med[1]), float(color_med[2]))
        bg = (float(bg_med[0]), float(bg_med[1]), float(bg_med[2]))
        dist = float(np.linalg.norm(np.array(c) - np.array(bg)))
        if dist < 8.0:
            continue

        sat = max(c) - min(c)
        val = max(c)
        weight = np.sqrt(float(cnt))
        score = dist * (1.0 + 0.12 * weight) + 0.28 * sat
        # Slightly penalize near-white/near-gray candidates so colored text survives.
        if sat < 18 and val > 150:
            score *= 0.78

        if score > best_score:
            best_score = score
            best_color = (int(c[0]), int(c[1]), int(c[2]))
        if sat >= 28 and score > best_chroma_score:
            best_chroma_score = score
            best_chroma_count = cnt
            best_chroma_color = (int(c[0]), int(c[1]), int(c[2]))
        # Track neutral bright candidates to preserve original white text.
        if sat <= 24 and val >= 170:
            if cnt > best_neutral_count or (cnt == best_neutral_count and score > best_neutral_score):
                best_neutral_count = cnt
                best_neutral_score = score
                best_neutral_color = (int(c[0]), int(c[1]), int(c[2]))

    if best_color is None:
        return _contrast_fallback_color(bg_rgb)

    # White-text guard: if neutral bright foreground exists with meaningful share,
    # keep it instead of forcing chromatic accents.
    neutral_share = best_neutral_count / max(1, len(px))
    if best_neutral_color is not None and neutral_share >= 0.06:
        picked = best_neutral_color
        if abs(_luminance(picked) - _luminance(bg_rgb)) < 14:
            return (245, 245, 245)
        return picked

    chroma_share = best_chroma_count / max(1, len(px))
    use_chroma = False
    if best_chroma_color is not None:
        # Only use colored foreground when support is strong enough.
        if chroma_share >= 0.11 and best_chroma_count >= 10:
            use_chroma = True
        elif best_neutral_color is None and chroma_share >= 0.07 and best_chroma_count >= 7:
            use_chroma = True
        elif best_neutral_score > 0 and best_chroma_score > best_neutral_score * 1.30 and best_chroma_count >= 8:
            use_chroma = True

    picked = best_chroma_color if use_chroma and best_chroma_color is not None else best_color

    if abs(_luminance(picked) - _luminance(bg_rgb)) < 18:
        return _contrast_fallback_color(bg_rgb)

    return picked


def render_overlay_with_inpaint(
    input_image_path: str,
    boxes: List[SegmentBox],
    translations: List[str],
    replace_mask: Optional[List[bool]],
    output_image_path: str,
    padding: int,
    inpaint_radius: int,
) -> None:
    bgr = cv2.imread(input_image_path)
    if bgr is None:
        raise RuntimeError('failed to read input image for inpaint')

    h, w = bgr.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)

    if replace_mask is None:
        replace_mask = [True] * len(boxes)

    # Build mask only for boxes that should be replaced.
    for idx, box in enumerate(boxes):
        if idx >= len(replace_mask) or not replace_mask[idx]:
            continue
        pts = np.array(box.points, dtype=np.int32)
        if pts.shape[0] < 3:
            continue
        cv2.fillPoly(mask, [pts], 255)

    radius = max(1, int(inpaint_radius))
    inpainted = cv2.inpaint(bgr, mask, radius, cv2.INPAINT_TELEA)

    orig_rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(cv2.cvtColor(inpainted, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img)

    bg_rgb_arr = np.array(pil_img)

    for idx, (box, translated) in enumerate(zip(boxes, translations)):
        if idx >= len(replace_mask) or not replace_mask[idx]:
            continue
        text = translated.strip()
        if not text:
            continue

        x0 = max(0, box.left - padding)
        y0 = max(0, box.top - padding)
        x1 = min(w, box.right + padding)
        y1 = min(h, box.bottom + padding)
        if x1 <= x0 or y1 <= y0:
            continue

        box_w = max(8, x1 - x0 - 2)
        box_h = max(8, y1 - y0 - 2)
        font, lines, line_h = fit_font(draw, text, box_w, box_h)

        region = bg_rgb_arr[max(0, y0):max(0, y1), max(0, x0):max(0, x1)]
        bg_rgb = _median_rgb(region)
        text_color = estimate_text_color_from_original(
            orig_rgb=orig_rgb,
            box=box,
            width=w,
            height=h,
        )

        total_h = line_h * len(lines) + max(0, len(lines) - 1)
        y = y0 + max(1, (box_h - total_h) // 2)
        lum_gap = abs(_luminance(text_color) - _luminance(bg_rgb))
        stroke_width = 1 if lum_gap < 70 else 0
        stroke_color = (15, 15, 15) if _luminance(text_color) > _luminance(bg_rgb) else (245, 245, 245)
        for line in lines:
            draw.text(
                (x0 + 1, y),
                line,
                font=font,
                fill=text_color,
                stroke_width=stroke_width,
                stroke_fill=stroke_color,
            )
            y += line_h + 1

    pil_img.save(output_image_path)


def detect_segments_with_backend(
    backend: str,
    input_image: str,
    ocr_lang: str,
    paddle_lang: str,
    paddle_ocr_version: str,
    ocr_psm: str,
    ocr_scale: int,
    conf_threshold: float,
    min_chars: int,
    min_box_w: int,
    min_box_h: int,
    min_segment_chars: int,
    max_words_per_segment: int,
    dedupe_overlap: float,
) -> Tuple[List[SegmentBox], str]:
    errors: List[str] = []

    def try_paddle() -> Optional[List[SegmentBox]]:
        try:
            return detect_segments_paddle(
                image_path=input_image,
                ocr_lang=ocr_lang,
                paddle_lang=paddle_lang,
                paddle_ocr_version=paddle_ocr_version,
                conf_threshold=conf_threshold,
                min_chars=min_chars,
                min_box_w=min_box_w,
                min_box_h=min_box_h,
                min_segment_chars=min_segment_chars,
                dedupe_overlap=dedupe_overlap,
            )
        except Exception as e:
            errors.append(f'paddle failed: {e}')
            return None

    def try_tesseract() -> Optional[List[SegmentBox]]:
        pre_path = None
        try:
            pre_path, scale = preprocess_for_tesseract(input_image, max(1, ocr_scale))
            tsv = run_tesseract_tsv(pre_path, ocr_lang, ocr_psm)
            return parse_tesseract_segments(
                tsv_text=tsv,
                conf_threshold=conf_threshold,
                min_chars=min_chars,
                min_box_w=min_box_w,
                min_box_h=min_box_h,
                min_segment_chars=min_segment_chars,
                max_words_per_segment=max_words_per_segment,
                dedupe_overlap=dedupe_overlap,
                scale_back=max(1, ocr_scale),
            )
        except Exception as e:
            errors.append(f'tesseract failed: {e}')
            return None
        finally:
            if pre_path and os.path.exists(pre_path):
                try:
                    os.remove(pre_path)
                except OSError:
                    pass

    backend = (backend or 'auto').lower()

    if backend == 'paddle':
        res = try_paddle()
        if res is not None:
            return res, 'paddle'
        # Safety fallback: keep output quality no worse than current tesseract path.
        res_t = try_tesseract()
        if res_t is not None:
            return res_t, 'tesseract-fallback'
        raise RuntimeError('; '.join(errors))

    if backend == 'tesseract':
        res = try_tesseract()
        if res is None:
            raise RuntimeError('; '.join(errors))
        return res, 'tesseract'

    # auto: prefer paddle, fallback to tesseract
    res_p = try_paddle()
    if res_p is not None and len(res_p) >= 3:
        return res_p, 'paddle'

    res_t = try_tesseract()
    if res_t is not None:
        if res_p is not None and len(res_p) > len(res_t):
            return res_p, 'paddle'
        return res_t, 'tesseract'

    if res_p is not None:
        return res_p, 'paddle'

    raise RuntimeError('; '.join(errors) if errors else 'all OCR backends failed')


def run_pipeline(
    input_image: str,
    output_image: str,
    source_text_output: str,
    translated_text_output: str,
    runner: str,
    *,
    backend: str = 'auto',
    ocr_lang: str = 'eng',
    paddle_lang: str = '',
    paddle_ocr_version: str = 'PP-OCRv4',
    ocr_psm: str = '6',
    ocr_scale: int = 2,
    conf_threshold: float = 35.0,
    min_chars: int = 2,
    padding: int = 2,
    min_box_width: int = 24,
    min_box_height: int = 12,
    min_segment_chars: int = 3,
    max_words_per_segment: int = 8,
    dedupe_overlap: float = 0.72,
    inpaint_radius: int = 3,
) -> Dict[str, Any]:
    if not os.path.exists(input_image):
        raise RuntimeError('input image not found')

    boxes, backend_used = detect_segments_with_backend(
        backend=backend,
        input_image=input_image,
        ocr_lang=ocr_lang,
        paddle_lang=paddle_lang,
        paddle_ocr_version=paddle_ocr_version,
        ocr_psm=ocr_psm,
        ocr_scale=ocr_scale,
        conf_threshold=conf_threshold,
        min_chars=min_chars,
        min_box_w=min_box_width,
        min_box_h=min_box_height,
        min_segment_chars=min_segment_chars,
        max_words_per_segment=max_words_per_segment,
        dedupe_overlap=dedupe_overlap,
    )
    boxes = merge_segments_for_layout(boxes)

    if not boxes:
        with open(source_text_output, 'w', encoding='utf-8') as f:
            f.write('')
        with open(translated_text_output, 'w', encoding='utf-8') as f:
            f.write('')
        Image.open(input_image).save(output_image)
        return {'backend': backend_used, 'segments': 0}

    cache: Dict[str, str] = {}
    translated: List[str] = []
    replace_mask: List[bool] = []

    for box in boxes:
        src = box.text
        if should_keep_original(src):
            translated.append(src)
            replace_mask.append(False)
            continue

        if src in cache:
            tr = cache[src]
        else:
            tr = run_translate(runner, src)
            cache[src] = tr

        out_text = tr if tr else src
        if is_effective_translation(src, out_text):
            translated.append(out_text)
            replace_mask.append(True)
        else:
            translated.append(src)
            replace_mask.append(False)

    replace_mask = suppress_overlapping_replacements(boxes, replace_mask)

    with open(source_text_output, 'w', encoding='utf-8') as f:
        f.write('\n'.join(b.text for b in boxes))
    with open(translated_text_output, 'w', encoding='utf-8') as f:
        f.write('\n'.join(translated))

    render_overlay_with_inpaint(
        input_image_path=input_image,
        boxes=boxes,
        translations=translated,
        replace_mask=replace_mask,
        output_image_path=output_image,
        padding=padding,
        inpaint_radius=inpaint_radius,
    )

    return {'backend': backend_used, 'segments': len(boxes)}


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument('--input-image', required=True)
    parser.add_argument('--output-image', required=True)
    parser.add_argument('--source-text-output', required=True)
    parser.add_argument('--translated-text-output', required=True)
    parser.add_argument('--runner', required=True)

    parser.add_argument('--backend', default='auto', choices=['auto', 'paddle', 'tesseract'])
    parser.add_argument('--ocr-lang', default='eng')
    parser.add_argument('--paddle-lang', default='')
    parser.add_argument('--paddle-ocr-version', default='PP-OCRv4')
    parser.add_argument('--ocr-psm', default='6')
    parser.add_argument('--ocr-scale', type=int, default=2)
    parser.add_argument('--conf-threshold', type=float, default=35.0)
    parser.add_argument('--min-chars', type=int, default=2)
    parser.add_argument('--padding', type=int, default=2)
    parser.add_argument('--min-box-width', type=int, default=24)
    parser.add_argument('--min-box-height', type=int, default=12)
    parser.add_argument('--min-segment-chars', type=int, default=3)
    parser.add_argument('--max-words-per-segment', type=int, default=8)
    parser.add_argument('--dedupe-overlap', type=float, default=0.72)
    parser.add_argument('--inpaint-radius', type=int, default=3)
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()

    try:
        result = run_pipeline(
            input_image=args.input_image,
            output_image=args.output_image,
            source_text_output=args.source_text_output,
            translated_text_output=args.translated_text_output,
            runner=args.runner,
            backend=args.backend,
            ocr_lang=args.ocr_lang,
            paddle_lang=args.paddle_lang,
            paddle_ocr_version=args.paddle_ocr_version,
            ocr_psm=args.ocr_psm,
            ocr_scale=args.ocr_scale,
            conf_threshold=args.conf_threshold,
            min_chars=args.min_chars,
            min_box_width=args.min_box_width,
            min_box_height=args.min_box_height,
            min_segment_chars=args.min_segment_chars,
            max_words_per_segment=args.max_words_per_segment,
            dedupe_overlap=args.dedupe_overlap,
            padding=args.padding,
            inpaint_radius=args.inpaint_radius,
        )
    except Exception as e:
        print(f'ocr failed: {e}', file=sys.stderr)
        return 1

    # Keep backend info around for debugging with stderr only.
    print(f"ocr-backend: {result.get('backend', 'unknown')}", file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
