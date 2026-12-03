"""Bounded, manual collection of public government announcements."""
import argparse
import fcntl
import hashlib
import ipaddress
import json
import re
import socket
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

UA = 'CPNSTracker/1.0'
KEYWORDS = re.compile(r'\b(cpns|casn|sscasn|calon pegawai negeri sipil|pengadaan pns)\b', re.I)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class Blocked(ValueError):
    pass


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = None
        self.parts = []
        self.published_at = None
        self.in_heading = False
        self.heading_parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'h1':
            self.in_heading = True
        if tag == 'a':
            self.href = attrs.get('href')
            self.parts = []
        if tag == 'meta' and attrs.get('property') == 'article:published_time':
            value = attrs.get('content', '')
            try:
                datetime.fromisoformat(value.replace('Z', '+00:00'))
                self.published_at = value
            except ValueError:
                pass

    def handle_data(self, value):
        if self.in_heading:
            self.heading_parts.append(value)
        if self.href:
            self.parts.append(value)

    def handle_endtag(self, tag):
        if tag == 'h1':
            self.in_heading = False
        if tag == 'a' and self.href:
            self.links.append((self.href, ' '.join(' '.join(self.parts).split())))
            self.href = None


def robots_allowed(text, url):
    """Apply longest matching rule, including RFC 9309 wildcards and end anchors."""
    groups = []
    agents, rules = [], []
    for line in text.splitlines() + ['User-agent: __end__']:
        key, separator, value = line.split('#', 1)[0].partition(':')
        if not separator:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == 'user-agent':
            if rules:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
        elif key in ('allow', 'disallow') and value:
            rules.append((key, value))
    specific = [rules for agents, rules in groups if any(a != '*' and a in UA.lower() for a in agents)]
    selected = specific or [rules for agents, rules in groups if '*' in agents]
    target = urlsplit(url).path or '/'
    if urlsplit(url).query:
        target += '?' + urlsplit(url).query
    matches = []
    for rules in selected:
        for action, pattern in rules:
            end = pattern.endswith('$')
            body = pattern[:-1] if end else pattern
            regex = '^' + '.*'.join(re.escape(part) for part in body.split('*'))
            if re.search(regex + ('$' if end else ''), target):
                matches.append((len(body.replace('*', '')), action == 'allow'))
    return max(matches, default=(0, True))[1]


class Redirects(HTTPRedirectHandler):
    def __init__(self, client):
        self.client = client

    def redirect_request(self, request, response, code, message, headers, newurl):
        self.client.validate(newurl)
        if urlsplit(newurl).path != '/robots.txt':
            self.client.check_robots(newurl)
        self.client.pause(newurl)
        return super().redirect_request(request, response, code, message, headers, newurl)


class Client:
    def __init__(self, source):
        self.domains = set(source['domains'])
        self.robots = {}
        self.last_request = {}
        self.opener = build_opener(ProxyHandler({}), Redirects(self))

    def validate(self, url):
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or parsed.hostname not in self.domains
                or parsed.username or parsed.password or parsed.port not in (None, 443)):
            raise Blocked('domain_or_scheme')
        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
            raise Blocked('private_address')

    def pause(self, url):
        domain = urlsplit(url).hostname
        time.sleep(max(0, 2 - (time.monotonic() - self.last_request.get(domain, 0))))
        self.last_request[domain] = time.monotonic()

    def check_robots(self, url):
        origin = 'https://' + urlsplit(url).netloc
        if origin not in self.robots:
            # Fail closed for unavailable robots, except an explicit 404.
            self.robots[origin] = 'User-agent: *\nDisallow: /'
            try:
                body, _, _ = self.get(origin + '/robots.txt', robots=False)
                self.robots[origin] = body.decode('utf-8', 'replace')
            except HTTPError as error:
                if error.code != 404:
                    raise
                self.robots[origin] = ''
        if not robots_allowed(self.robots[origin], url):
            raise Blocked('robots_disallow')

    def get(self, url, robots=True):
        self.validate(url)
        if robots:
            self.check_robots(url)
        for attempt in range(2):
            self.pause(url)
            try:
                with self.opener.open(Request(url, headers={'User-Agent': UA}), timeout=20) as response:
                    kind = response.headers.get_content_type()
                    limit = 20_000_000 if kind == 'application/pdf' else 2_000_000
                    body = response.read(limit + 1)
                    if len(body) > limit:
                        raise ValueError('file_too_large')
                    if robots and kind not in ('text/html', 'application/xhtml+xml', 'application/pdf'):
                        raise ValueError('unsupported_content')
                    return body, kind, response.geturl()
            except HTTPError as error:
                if attempt or (error.code != 429 and error.code < 500):
                    raise
                delay = error.headers.get('Retry-After', '2')
                try:
                    seconds = float(delay) if delay.isdigit() else parsedate_to_datetime(delay).timestamp() - time.time()
                except (ValueError, TypeError):
                    seconds = 2
                if seconds > 60:
                    raise
                time.sleep(max(2, seconds))
            except (URLError, TimeoutError):
                if attempt:
                    raise
                time.sleep(2)


def migrate(connection):
    for table, additions in {
        'announcements': {'first_seen_at': 'TEXT', 'published_at': 'TEXT'},
        'sync_log': {'last_success_at': 'TEXT', 'reason': 'TEXT'},
    }.items():
        existing = {row[1] for row in connection.execute('PRAGMA table_info(' + table + ')')}
        for name, kind in additions.items():
            if name not in existing:
                connection.execute('ALTER TABLE ' + table + ' ADD COLUMN ' + name + ' ' + kind)
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, source TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
            checksum TEXT NOT NULL, version INTEGER NOT NULL, fetched_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS document_versions (
            document_id TEXT NOT NULL, version INTEGER NOT NULL, checksum TEXT NOT NULL,
            fetched_at TEXT NOT NULL, PRIMARY KEY(document_id, version));
        CREATE TABLE IF NOT EXISTS announcement_documents (
            announcement_id TEXT NOT NULL, document_id TEXT NOT NULL,
            PRIMARY KEY(announcement_id, document_id));
        CREATE TABLE IF NOT EXISTS sync_runs (
            id INTEGER PRIMARY KEY, source TEXT, started_at TEXT, finished_at TEXT,
            status TEXT, reason TEXT, announcements INTEGER, revisions INTEGER);
    """)
    connection.execute('UPDATE announcements SET first_seen_at=fetched_at WHERE first_seen_at IS NULL')
    connection.commit()


def save_document(connection, storage, source, url, body):
    if not body.startswith(b'%PDF-'):
        raise ValueError('invalid_pdf')
    ident = hashlib.sha256(url.encode()).hexdigest()
    checksum = hashlib.sha256(body).hexdigest()
    previous = connection.execute('SELECT checksum,version FROM documents WHERE id=?', (ident,)).fetchone()
    changed = previous is None or previous[0] != checksum
    version = (previous[1] + int(changed)) if previous else 1
    directory = storage / 'documents' / ident
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / (checksum + '.pdf')
    if not destination.exists():
        temporary = destination.with_suffix('.tmp')
        temporary.write_bytes(body)
        temporary.replace(destination)
    checked = timestamp()
    connection.execute('INSERT OR REPLACE INTO documents VALUES(?,?,?,?,?,?)',
                       (ident, source, url, checksum, version, checked))
    if changed:
        connection.execute('INSERT INTO document_versions VALUES(?,?,?,?)', (ident, version, checksum, checked))
    return ident, int(changed)


def collect(source, connection, storage):
    client = Client(source)
    started = timestamp()
    queue = [(url, 0, None) for url in [source['url'], *source.get('extra_urls', [])]]
    visited, errors = set(), []
    html_count = pdf_count = announcements = revisions = successes = 0
    while queue:
        url, depth, parent = queue.pop(0)
        url = urldefrag(url)[0]
        if url in visited:
            continue
        is_pdf = urlsplit(url).path.lower().endswith('.pdf')
        if (is_pdf and pdf_count >= source.get('max_pdfs', 10)) or (not is_pdf and html_count >= source.get('max_pages', 20)):
            continue
        visited.add(url)
        if is_pdf:
            pdf_count += 1
        else:
            html_count += 1
        try:
            body, kind, final_url = client.get(url)
            if kind == 'application/pdf':
                if not is_pdf:
                    if pdf_count >= source.get('max_pdfs', 10):
                        continue
                    pdf_count += 1
                with connection:
                    doc_id, changed = save_document(connection, storage, source['name'], final_url, body)
                    if parent:
                        connection.execute('INSERT OR IGNORE INTO announcement_documents VALUES(?,?)', (parent, doc_id))
                revisions += changed
            else:
                parser = Links()
                parser.feed(body.decode('utf-8', 'replace'))
                if parent and parser.heading_parts:
                    connection.execute('UPDATE announcements SET title=? WHERE id=?',
                                       (' '.join(' '.join(parser.heading_parts).split()), parent))
                if parent and parser.published_at:
                    connection.execute('UPDATE announcements SET published_at=? WHERE id=?',
                                       (parser.published_at, parent))
                for href, title in parser.links:
                    title = re.sub(r'^(?:next|previous) post:\s*', '', title, flags=re.I)
                    if href.startswith('#'):
                        continue
                    link = urldefrag(urljoin(final_url, href))[0]
                    parsed = urlsplit(link)
                    if link == final_url or link in visited:
                        continue
                    if parsed.scheme != 'https' or parsed.hostname not in source['domains']:
                        continue
                    pdf = parsed.path.lower().endswith('.pdf')
                    relevant = bool(KEYWORDS.search(title + ' ' + parsed.path.replace('-', ' ')))
                    if not relevant and not (pdf and parent):
                        continue
                    ident = parent
                    if relevant and not (pdf and parent):
                        ident = hashlib.sha256(link.encode()).hexdigest()
                        checked = timestamp()
                        cursor = connection.execute(
                            'INSERT OR IGNORE INTO announcements(id,title,url,source,fetched_at,first_seen_at) VALUES(?,?,?,?,?,?)',
                            (ident, title or 'Dokumen CPNS', link, source['name'], checked, checked))
                        announcements += cursor.rowcount
                        connection.execute('UPDATE announcements SET title=?,fetched_at=? WHERE id=?',
                                           (title or 'Dokumen CPNS', checked, ident))
                    if pdf or depth == 0:
                        queue.append((link, depth + 1, ident))
            connection.commit()
            successes += 1
        except (ValueError, OSError, HTTPError) as error:
            connection.rollback()
            errors.append('blocked' if isinstance(error, Blocked) else 'fetch_failed')
    status = 'ok'
    if errors:
        status = 'partial' if successes else 'error'
        if not successes and all(error == 'blocked' for error in errors):
            status = 'blocked'
    reason = 'Sebagian halaman gagal atau dibatasi' if errors else ('Tidak ada tautan relevan ditemukan; halaman dinamis dapat memerlukan pemeriksaan manual' if not announcements else 'Selesai')
    finished = timestamp()
    with connection:
        connection.execute(
            """INSERT INTO sync_log(source,status,checked_at,detail,last_success_at,reason)
               VALUES(?,?,?,?,?,?) ON CONFLICT(source) DO UPDATE SET
               status=excluded.status,checked_at=excluded.checked_at,reason=excluded.reason,
               last_success_at=COALESCE(excluded.last_success_at,sync_log.last_success_at)""",
            (source['name'], status, finished, '', finished if status == 'ok' else None, reason))
        connection.execute('INSERT INTO sync_runs(source,started_at,finished_at,status,reason,announcements,revisions) VALUES(?,?,?,?,?,?,?)',
                           (source['name'], started, finished, status, reason, announcements, revisions))
    print(f"{source['id']}: {status}, baru={announcements}, versi dokumen={revisions}", flush=True)


@contextmanager
def sync_lock(storage):
    storage.mkdir(parents=True, exist_ok=True)
    with (storage / 'sync.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Sinkronisasi lain sedang berjalan')
        yield


def run(sources, connect, storage, export, args):
    parser = argparse.ArgumentParser(description='Sinkronisasi manual pengumuman resmi')
    parser.add_argument('--source', choices=[s['id'] for s in sources])
    parser.add_argument('--export', action='store_true')
    options = parser.parse_args(args)
    with sync_lock(storage):
        for source in sources:
            if source['enabled'] and (not options.source or source['id'] == options.source):
                with connect() as connection:
                    collect(source, connection, storage)
        if options.export:
            export()
