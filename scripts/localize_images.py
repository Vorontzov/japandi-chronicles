#!/usr/bin/env python3
"""Archive displayed documentary photographs, preserving exact originals and provenance."""
import hashlib
import html
import io
import json
import os
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from PIL import Image, ImageOps

ROOT = pathlib.Path(".")
DEST = ROOT / "assets" / "documentary"
MANIFEST = DEST / "manifest.json"
BASE = "https://vorontzov.github.io/japandi-chronicles/"
USER_AGENT = "JapandiChroniclesImageArchive/2.0 (https://github.com/Vorontzov/japandi-chronicles)"
MAX_BYTES = 90 * 1024 * 1024
DEADLINE = time.monotonic() + 20 * 60
MIN_INTERVAL = 5
IMAGE_TAG = re.compile(r"<(?:img|source)\b[^>]*>", re.I)
ATTR = re.compile(r"(?<![\w-])(src|data-full|data-src|srcset)\s*=\s*([\"'])(.*?)\2", re.I | re.S)
META = re.compile(r"<meta\b[^>]*>", re.I)
CONTENT = re.compile(r"(?<![\w-])content\s*=\s*([\"'])(.*?)\1", re.I | re.S)
SOCIAL = re.compile(r"(?:property|name)\s*=\s*[\"'](?:og:image|twitter:image)(?::url|:secure_url)?[\"']", re.I)
THUMB = re.compile(r"^(/wikipedia/commons)/thumb/([0-9a-f]/[0-9a-f]{2}/[^/]+)/(\d+)px-[^/]+$", re.I)
EXT = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif", "TIFF": ".tif"}
last_request = 0.0
deferred_hosts = set()
errors = {}

def is_remote(s):
    return s.startswith(("https://", "http://")) and not s.startswith(BASE)

def original_and_width(url):
    p = urllib.parse.urlsplit(url)
    m = THUMB.fullmatch(p.path) if p.hostname == "upload.wikimedia.org" else None
    if not m:
        return url, None
    return urllib.parse.urlunsplit((p.scheme, p.netloc, m[1] + "/" + m[2], "", "")), int(m[3])

def urls_in_attr(name, value):
    if name.lower() == "srcset":
        return [x.strip().split()[0] for x in value.split(",") if x.strip()]
    return [value]

def referenced_urls(pages):
    urls = set()
    for page in pages.values():
        for tag in IMAGE_TAG.finditer(page):
            for m in ATTR.finditer(tag.group()):
                urls.update(u for u in urls_in_attr(m[1], html.unescape(m[3])) if is_remote(u))
        for tag in META.finditer(page):
            if SOCIAL.search(tag.group()):
                m = CONTENT.search(tag.group())
                if m:
                    u = html.unescape(m[2])
                    if is_remote(u):
                        urls.add(u)
    return urls

def validate_image(data):
    if len(data) > MAX_BYTES:
        raise ValueError("image exceeds repository file size budget")
    with Image.open(io.BytesIO(data)) as image:
        fmt, width, height = image.format, image.width, image.height
        if fmt not in EXT or min(width, height) < 16:
            raise ValueError("unsupported or invalid image")
        image.verify()
    return fmt, width, height

def save_bytes(data):
    fmt, width, height = validate_image(data)
    p = DEST / (hashlib.sha256(data).hexdigest() + EXT[fmt])
    if not p.exists():
        p.write_bytes(data)
    return p.as_posix(), width, height

def retry_delay(headers):
    value = headers.get("Retry-After", "")
    try:
        return max(1, float(value))
    except ValueError:
        try:
            return max(1, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError):
            return 90

def fetch(url):
    global last_request
    host = urllib.parse.urlsplit(url).hostname
    if host in deferred_hosts:
        raise RuntimeError("host deferred after rate limiting")
    for attempt in range(2):
        delay = max(0, MIN_INTERVAL - (time.monotonic() - last_request))
        if time.monotonic() + delay + 75 > DEADLINE:
            raise RuntimeError("run time budget reached")
        time.sleep(delay)
        last_request = time.monotonic()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read(MAX_BYTES + 1)
            path, width, height = save_bytes(data)
            print("Downloaded", url, width, height, len(data), flush=True)
            return path
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503):
                delay = max(60, retry_delay(exc.headers))
                if attempt == 0 and time.monotonic() + delay + 75 < DEADLINE:
                    print("Rate limited; honoring Retry-After:", delay, "seconds", flush=True)
                    time.sleep(delay)
                    continue
                deferred_hosts.add(host)
            raise
    raise RuntimeError("download did not complete")

def make_preview(path, width):
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image)
        if image.width <= width:
            return path
        icc = image.info.get("icc_profile")
        height = max(1, round(image.height * width / image.width))
        image = image.resize((width, height), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        params = {"icc_profile": icc} if icc else {}
        if "A" in image.getbands() or "transparency" in image.info:
            image.convert("RGBA").save(out, "PNG", **params)
        else:
            image.convert("RGB").save(out, "JPEG", quality=91, optimize=True, **params)
        return save_bytes(out.getvalue())[0]

def rewrite(page, mapping, previews=None):
    previews = previews or {}
    def change_attr(m):
        name, quote, raw = m.groups()
        value = html.unescape(raw)
        if name.lower() == "srcset":
            parts = []
            for part in value.split(","):
                fields = part.strip().split()
                if fields:
                    parts.append(" ".join([mapping.get(fields[0], fields[0])] + fields[1:]))
            new = ", ".join(parts)
        else:
            new = previews.get(value, mapping.get(value, value)) if name.lower() in ('src', 'data-src') else mapping.get(value, value)
        if new == value:
            return m.group()
        return name + "=" + quote + html.escape(new, quote=True) + quote
    def change_meta(tag):
        if not SOCIAL.search(tag):
            return tag
        def replace(m):
            quote, raw = m.groups()
            url = html.unescape(raw)
            if url not in mapping:
                return m.group()
            return "content=" + quote + html.escape(BASE + previews.get(url, mapping[url]), quote=True) + quote
        return CONTENT.sub(replace, tag)
    return META.sub(lambda m: change_meta(m.group()), IMAGE_TAG.sub(lambda m: ATTR.sub(change_attr, m.group()), page))

def run():
    DEST.mkdir(parents=True, exist_ok=True)
    prior = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    mapping = dict(prior.get("files", prior))
    # Refuse to reuse a missing or invalid path. Keep all successfully downloaded originals.
    for url, path in list(mapping.items()):
        try:
            p = pathlib.Path(path)
            if not p.is_relative_to(DEST) or not p.is_file():
                raise ValueError("missing local asset")
            validate_image(p.read_bytes())
        except Exception as exc:
            print("Invalid previous asset", url, exc, flush=True)
            del mapping[url]
    pages = {p: p.read_text(encoding="utf-8") for p in sorted(ROOT.glob("*.html"))}
    requested = referenced_urls(pages)
    groups = {}
    for url in sorted(requested):
        original, width = original_and_width(url)
        groups.setdefault(original, []).append((url, width))
    print(f"{len(requested)} remaining remote URL(s); {len(groups)} distinct source images on {len(pages)} pages.", flush=True)
    for original, variants in sorted(groups.items()):
        if original not in mapping:
            try:
                mapping[original] = fetch(original)
            except Exception as exc:
                errors[original] = str(exc)
                print("Pending original:", original, exc, flush=True)
        for url, width in variants:
            if url in mapping:
                continue
            try:
                if original in mapping:
                    mapping[url] = make_preview(mapping[original], width) if width else mapping[original]
                elif url != original:
                    mapping[url] = fetch(url)
            except Exception as exc:
                errors[url] = str(exc)
                print("Pending variant:", url, exc, flush=True)
    # Try the photographer's original Flickr upload if the Commons copy fails.
    # The Commons rights record identifies both URLs as the same photograph.
    fallback_sources = {
        "https://upload.wikimedia.org/wikipedia/commons/a/af/Bathtub_of_Men%27s_Bath_of_Kodakara-Yu.jpg": "https://live.staticflickr.com/3776/9327152729_f0b17e37af_o.jpg",
    }
    fallback_used = dict(prior.get("fallback_used", {}))
    for original, alternate in fallback_sources.items():
        if original in requested and original not in mapping:
            try:
                candidate = fetch(alternate)
                if hashlib.sha1(pathlib.Path(candidate).read_bytes()).hexdigest() != "c6ac0bc8c47dc25bbb321730064d60db69162f95":
                    raise ValueError("Flickr original does not match Commons SHA-1")
                mapping[original] = candidate
                mapping[alternate] = candidate
                fallback_used[original] = {"downloaded_from": alternate, "local_path": candidate, "note": "Photographer's original, SHA-1 confirmed against Commons."}
                errors.pop(original, None)
            except Exception as exc:
                errors[original] = str(exc)
                print("Photographer's original unavailable:", alternate, exc, flush=True)

    # The bathhouse image is contextual, and the chapter has three other local
    # photographs (the established series range is two to four). If both
    # licensed copies are inaccessible, explicitly omit only this optional
    # figure rather than leave a broken hotlink or report a false download.
    omitted = list(prior.get("omitted_optional_images", []))
    optional = "https://upload.wikimedia.org/wikipedia/commons/a/af/Bathtub_of_Men%27s_Bath_of_Kodakara-Yu.jpg"
    if optional in requested and optional not in mapping:
        pattern = re.compile(r'<figure\b[^>]*data-media-id="sento"[^>]*>[\s\S]*?</figure>', re.I)
        for p in (ROOT / "part-21.html", ROOT / "visual-library.html"):
            if p in pages:
                pages[p], count = pattern.subn("", pages[p])
                if count:
                    p.write_text(pages[p], encoding="utf-8")
        credits = ROOT / "sources.html"
        if credits in pages:
            pages[credits] = re.sub(r'<li>Bathing pool at Kodakara-yu,[\s\S]*?</li>', "", pages[credits], count=1)
            credits.write_text(pages[credits], encoding="utf-8")
        media_path = ROOT / "assets" / "verified-media.json"
        media = json.loads(media_path.read_text(encoding="utf-8"))
        media.get("images", {}).pop("sento", None)
        for key, placements in media.get("placements", {}).items():
            media["placements"][key] = [x for x in placements if x[-1] != "sento"]
        media_path.write_text(json.dumps(media, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        omitted.append({"url": optional, "source": "https://commons.wikimedia.org/wiki/File:Bathtub_of_Men%27s_Bath_of_Kodakara-Yu.jpg", "reason": errors.get(optional, "download unavailable"), "decision": "Optional contextual figure omitted; three local photographs retained in Part 21."})
        print("Optional bathhouse image omitted after both sources failed. No broken external image will remain.", flush=True)
    # Preserve full-resolution files for zoom; serve a smaller same-image preview.
    previews = dict(prior.get('display_previews', {}))
    for url in requested:
        if url in mapping:
            try:
                previews[url] = make_preview(mapping[url], 1440)
            except Exception as exc:
                print('Preview unavailable:', url, exc, flush=True)
    rewritten = {p: rewrite(s, mapping, previews) for p, s in pages.items()}
    # Keep Article structured-data image URLs on the same site as well.
    for p, page in rewritten.items():
        for url, local in mapping.items():
            page = page.replace('"image":' + json.dumps(url), '"image":' + json.dumps(BASE + previews.get(url, local)))
        rewritten[p] = page
    remaining = sorted(referenced_urls(rewritten))
    for p, s in rewritten.items():
        if s != pages[p]:
            p.write_text(s, encoding="utf-8")
    manifest = {
        "files": dict(sorted(mapping.items())),
        "remaining_remote_urls": remaining,
        "download_errors": {u: errors.get(u, "not recovered in this run") for u in remaining},
        "complete": not remaining,
        "display_previews": previews,
        "fallback_used": fallback_used,
        "omitted_optional_images": omitted,
        "retired_unavailable_sources": prior.get("retired_unavailable_sources", []),
        "note": "Original downloads are exact bytes except for explicitly recorded same-image fallback derivatives. Wikimedia previews may be resized locally. Source and license links are unchanged. This register covers displayed image URLs, not every historical reference."
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    summary = f"### Documentary image localization\n\n- Resolved this run: {len(requested) - len(remaining)} image URLs\n- Remaining remote image URLs: {len(remaining)}\n- Verified local asset paths: {len(set(mapping.values()))}\n\n"
    if omitted:
        summary += "\nOptional images omitted (not recovered): " + str(len(omitted)) + "\n\n"
    if remaining:
        summary += "Partial recovery. Successful downloads will be committed; rerun manually after the source rate limit has cleared. Pending URLs remain unchanged.\n\n"
        summary += "\n".join("- " + u for u in remaining) + "\n"
    else:
        summary += "All discovered image display and enlargement URLs are local. Original source links remain available for attribution.\n"
    print(summary, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(summary)

if __name__ == "__main__":
    run()
