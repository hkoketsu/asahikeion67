#!/usr/bin/env python3
"""Repair the archived mobile-space pages under public/archived/html so they work on GitHub Pages.

1. Re-encode Shift_JIS pages as UTF-8 (GitHub Pages sends `charset=utf-8`, which overrides <meta>).
2. Rewrite every internal href/src/background/url() to the file's real location under the site base.
   The original site was one flat directory; the archive split it into bbs/diary/profile/real/misc
   and moved assets, so relative and root-absolute links broke.
3. Point links to the dead origin host (08.mbsp.jp) at the archived local copy when one exists.
4. Drop the dead Universal Analytics snippet and AdStir ad loader.
5. Replace docomo private-use emoji (drawn by an IE-only script) with Unicode emoji.
6. Remove the mobile-space closure notice (only its own <TABLE>, not the surrounding markup).
7. Mark every page noindex, and disable form controls: nothing can be posted any more.
8. Add a viewport tag: these were phone pages, and without it phone browsers shrink them to desktop width.
   Also cap form fields and images at the screen width so they don't force sideways scrolling.

Idempotent: running it again changes nothing. Run from the repo root: python3 scripts/restore_archive.py
"""
import collections
import html
import os
import re
import sys
import urllib.parse

PUB = 'public'
BASE = '/asahikeion67/'
HTML_DIR = os.path.join(PUB, 'archived', 'html')
ORIGIN_HOST = re.compile(r'^https?://\d+\.mbsp\.jp/', re.I)
SECTION_RANK = {'diary': 0, 'profile': 0, 'real': 0, 'photo': 0, 'misc': 1, 'bbs': 2}

TAG_RE = re.compile(r'<\s*([a-zA-Z]+)[^<]*$')
ATTR_RE = re.compile(r'''(\b(?:href|src|background|action)\s*=\s*)("([^"]*)"|'([^']*)'|([^\s>"']+))''', re.I)
URL_RE = re.compile(r'''url\(\s*(["']?)([^)"']+)\1\s*\)''', re.I)
MALFORMED_RE = re.compile(r'''href="/archived/html/[a-z]+/href="([^"]+)"""''')
GA_RE = re.compile(
    r'<!-- Global site tag \(gtag\.js\) - Google Analytics -->\s*'
    r'<script async src="https://www\.googletagmanager\.com/gtag/js\?id=[^"]*"></script>\s*'
    r'<script>.*?</script>\s*', re.S)
NOTICE_RE = re.compile(r'<TABLE width="75%;" BGCOLOR=#FF1493[^>]*>.*?サービス終了のお知らせ.*?</TABLE>', re.S | re.I)
AD_RE = re.compile(
    r'<script type="text/javascript">\s*var adstir_vars.*?</script>\s*'
    r'<script type="text/javascript" src="https://js\.ad-stir\.com/js/adstir\.js"></script>', re.S)
# docomo i-mode emoji as decoded from cp932 (U+E63E..U+E757).
EMOJI = {'\ue718': '\U0001F527', '\ue719': '\u270F\uFE0F'}
VIEWPORT_RE = re.compile(r'<meta[^>]+name\s*=\s*["\']?viewport', re.I)
MOBILE_CSS = ('<style id="archive-mobile">img, textarea, input, select, table '
              '{ max-width: 100%; box-sizing: border-box; } img { height: auto; } '
              '@media (max-width: 600px) { font[size="1"] { font-size: 13px; } }</style>')
MOBILE_CSS_RE = re.compile(r'<style id="archive-mobile">.*?</style>', re.S)
ROBOTS_RE = re.compile(r'<meta[^>]+name\s*=\s*["\']?robots', re.I)
HEAD_RE = re.compile(r'<head[^>]*>', re.I)
CONTROL_RE = re.compile(r'<(input|textarea|select|button)\b(?![^>]*\bdisabled\b)([^>]*?)(/?)>', re.I)
CHARSET_RE = re.compile(r'''(charset\s*=\s*["']?)(shift_jis|x-sjis|sjis|macintosh)''', re.I)


def tag_of(text, pos):
    """Name of the tag an attribute at `pos` belongs to (lower-case)."""
    m = TAG_RE.search(text, max(0, pos - 2000), pos)
    return m.group(1).lower() if m else ''


def build_index():
    """basename -> paths, and 'dir/basename' -> paths, relative to PUB."""
    by_name, by_tail = collections.defaultdict(list), collections.defaultdict(list)
    for d, _, files in os.walk(PUB):
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), PUB).replace(os.sep, '/')
            by_name[f].append(rel)
            by_tail['/'.join(rel.split('/')[-2:])].append(rel)
    return by_name, by_tail


def utf8_pages():
    """Pages that were already UTF-8 before conversion (preferred when a page exists twice)."""
    ok = set()
    for d, _, files in os.walk(HTML_DIR):
        for f in files:
            p = os.path.join(d, f)
            try:
                open(p, 'rb').read().decode('utf-8')
                ok.add(os.path.relpath(p, PUB).replace(os.sep, '/'))
            except UnicodeDecodeError:
                pass
    return ok


def section(rel):
    parts = rel.split('/')
    return parts[2] if len(parts) > 3 and parts[0] == 'archived' and parts[1] == 'html' else ''


def pick(cands, referer, preferred):
    def key(c):
        return (c not in preferred, section(c) != section(referer), SECTION_RANK.get(section(c), 1), c)
    return sorted(cands, key=key)[0]


def to_url(rel):
    return BASE + urllib.parse.quote(rel, safe="/&=;,+-_.~:@!$'()*")


def exists(rel):
    p = os.path.join(PUB, rel)
    return os.path.isfile(p) or os.path.isfile(os.path.join(p, 'index.html'))


def resolve(value, referer, idx, preferred, unresolved, tag=''):
    """Return the replacement URL for `value` on page `referer`, or None to keep it."""
    raw = html.unescape(value).strip()
    if not raw or raw.startswith(('#', 'mailto:', 'tel:', 'javascript:', 'data:')):
        return None
    by_name, by_tail = idx
    if re.match(r'^[a-z]+:', raw, re.I):
        if not ORIGIN_HOST.match(raw):
            return None
        parts = urllib.parse.urlsplit(raw)
        stem = os.path.basename(parts.path) + ('-' + parts.query if parts.query else '')
        for ext in ('.html', '.gif', '.jpg', '.jpeg', '.png'):
            cands = [c for c in by_name.get(stem + ext, []) if c.startswith('archived/')]
            if cands:
                return to_url(pick(cands, referer, preferred))
        if not parts.query:
            tail = '/'.join(parts.path.split('/')[-2:])
            cands = by_tail.get(tail) or by_name.get(os.path.basename(parts.path)) or []
            if cands:
                return to_url(pick(cands, referer, preferred))
        if tag == 'img' and '/_artchk_/' in parts.path:
            # Access-counter digits use a per-request id and none of the referenced ones were saved.
            return BASE + 'archived/spacer.gif'
        # A page of the closed service that was never archived: show our 404 instead of the dead host.
        return None if tag != 'a' else BASE + '404.html'
    url = urllib.parse.urljoin(to_url(referer), raw)
    url, frag = urllib.parse.urldefrag(url)
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.unquote(parts.path)
    if parts.query:
        # The archiver saved `page.php?a=b` as `page.php-a=b.html`.
        path = f'{path}-{urllib.parse.unquote(parts.query)}.html'
    if path == BASE + '404.html':
        return None
    if path.startswith(BASE) and exists(path[len(BASE):]):
        return None if not parts.query else to_url(path[len(BASE):]) + ('#' + frag if frag else '')
    if path.endswith('/') and not parts.query:
        # `./` was the space's top page, which is now the Astro home page.
        new = BASE + ('#' + frag if frag else '')
        return None if new == raw else new
    tail = '/'.join(path.split('/')[-2:])
    cands = by_tail.get(tail) or by_name.get(os.path.basename(path)) or []
    if not cands:
        unresolved[(referer, raw)] += 1
        return None
    new = to_url(pick(cands, referer, preferred)) + ('#' + frag if frag else '')
    return None if new == raw else new


def main():
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    preferred = utf8_pages()
    idx = build_index()
    stats, unresolved = collections.Counter(), collections.Counter()
    for d, _, files in os.walk(HTML_DIR):
        for f in files:
            if not f.endswith('.html'):
                continue
            path = os.path.join(d, f)
            rel = os.path.relpath(path, PUB).replace(os.sep, '/')
            data = open(path, 'rb').read()
            try:
                text = data.decode('utf-8')
            except UnicodeDecodeError:
                text = data.decode('cp932', 'replace')
                stats['reencoded'] += 1
            orig = text
            text = CHARSET_RE.sub(r'\1UTF-8', text)
            text, n = GA_RE.subn('', text)
            stats['ga_removed'] += n
            text, n = AD_RE.subn('', text)
            stats['ads_removed'] += n
            text, n = NOTICE_RE.subn('', text)
            stats['notices_removed'] += n
            text = MALFORMED_RE.sub(r'href="\1"', text)
            for code, emoji in EMOJI.items():
                stats['emoji_replaced'] += text.count(code)
                text = text.replace(code, emoji)
            if not ROBOTS_RE.search(text):
                text, n = HEAD_RE.subn(lambda m: m.group(0) + '\n<meta name="robots" content="noindex, nofollow">', text, 1)
                stats['noindex_added'] += n
            if not VIEWPORT_RE.search(text):
                text, n = HEAD_RE.subn(
                    lambda m: m.group(0) + '\n<meta name="viewport" content="width=device-width, initial-scale=1">', text, 1)
                stats['viewport_added'] += n
            if 'id="archive-mobile"' not in text:
                text = VIEWPORT_RE.sub(lambda m: MOBILE_CSS + '\n' + m.group(0), text, 1)
                stats['mobile_css_added'] += 1
            elif MOBILE_CSS not in text:
                text = MOBILE_CSS_RE.sub(lambda m: MOBILE_CSS, text, 1)
                stats['mobile_css_updated'] += 1

            def disable(m):
                if re.search(r'type\s*=\s*["\']?hidden', m.group(2), re.I):
                    return m.group(0)
                stats['controls_disabled'] += 1
                return f'<{m.group(1)}{m.group(2)} disabled{m.group(3)}>'

            text = CONTROL_RE.sub(disable, text)

            def attr(m):
                value = m.group(3) if m.group(3) is not None else m.group(4) if m.group(4) is not None else m.group(5)
                new = resolve(value, rel, idx, preferred, unresolved, tag_of(text, m.start()))
                if new is None:
                    return m.group(0)
                stats['links_fixed'] += 1
                return f'{m.group(1)}"{new}"'

            def css(m):
                new = resolve(m.group(2), rel, idx, preferred, unresolved)
                if new is None:
                    return m.group(0)
                stats['links_fixed'] += 1
                return f'url("{new}")'

            text = ATTR_RE.sub(attr, text)
            text = URL_RE.sub(css, text)
            if text != orig or data != text.encode('utf-8'):
                open(path, 'wb').write(text.encode('utf-8'))
                stats['files_written'] += 1
    print(dict(stats))
    print(f'unresolved internal refs: {sum(unresolved.values())} ({len(unresolved)} distinct)')
    for (ref, raw), n in unresolved.most_common(20):
        print(f'  {n}x {raw}  <- {ref}', file=sys.stderr)


if __name__ == '__main__':
    main()
