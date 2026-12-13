#!/usr/bin/env python3
"""Put back the markup that convert_archived_files.sh deleted along with the service-closure notice.

That script removed the notice with a line-based sed range (`/<TABLE .../,/<\\/TABLE>/d`). On pages where
the notice shares its first line with the styled `<body bgcolor=... text=... link=...>` tag and its last line
with the start of the content (e.g. `<div align="center"><font size=3>`), those were deleted too, so the
page lost its colours and centring. This restores just those fragments from the original upload (commit
9043099), leaving the later cleanups intact. Run scripts/restore_archive.py afterwards to fix links.

Idempotent: pages that already have a styled <body> are skipped. Run from the repo root.
"""
import os
import re
import subprocess
import sys

ORIGINAL_COMMIT = '9043099'
HTML_DIR = os.path.join('public', 'archived', 'html')
NOTICE_START = '<TABLE width="75%;" BGCOLOR=#FF1493'
STYLED_BODY = re.compile(r'<body[^>]*?\b(bgcolor|background|text|link)\s*=', re.I)


def git(*args):
    return subprocess.run(['git', *args], capture_output=True, check=True).stdout


def decode(data):
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return data.decode('cp932', 'replace')


def lost_fragments(original):
    """(text before the notice on its first line, text after it on its last line, line before the notice)."""
    lines = original.split('\n')
    start = next((i for i, line in enumerate(lines) if NOTICE_START in line), None)
    if start is None:
        return None
    end = next((i for i in range(start, len(lines)) if '</TABLE>' in lines[i]), None)
    if end is None:
        return None
    before = lines[start][:lines[start].index(NOTICE_START)]
    after = lines[end][lines[end].index('</TABLE>') + len('</TABLE>'):]
    anchor = start - 1
    if not STYLED_BODY.search(before) and anchor >= 0 and STYLED_BODY.search(lines[anchor]):
        # The styled <body> sat on its own line just above the notice.
        before, anchor = lines[anchor].rstrip('\r') + before, anchor - 1
    return before, after, lines[anchor].strip() if anchor >= 0 else ''


def main():
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    originals = {os.path.basename(p): p for p in git('ls-tree', '-r', '--name-only', ORIGINAL_COMMIT).decode().split('\n')
                 if p.endswith('.html')}
    fixed = skipped = 0
    for d, _, files in os.walk(HTML_DIR):
        for f in files:
            path = os.path.join(d, f)
            if f not in originals:
                continue
            current = open(path, encoding='utf-8', errors='replace', newline='').read()
            if STYLED_BODY.search(current):
                continue
            original = decode(git('show', f'{ORIGINAL_COMMIT}:{originals[f]}'))
            frags = lost_fragments(original)
            if not frags or not STYLED_BODY.search(frags[0]):
                continue
            before, after, anchor = frags
            if not anchor.lower().endswith('</head>') or current.count('</head>') != 1:
                print(f'skip (unexpected layout): {path}', file=sys.stderr)
                skipped += 1
                continue
            current = current.replace('</head>', '</head>\n' + before + after, 1)
            open(path, 'w', encoding='utf-8', newline='').write(current)
            fixed += 1
    print(f'restored: {fixed}, skipped: {skipped}')


if __name__ == '__main__':
    main()
