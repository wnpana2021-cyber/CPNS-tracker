import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from urllib.error import URLError
import collector


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.storage = Path(self.temp.name)
        self.connection = sqlite3.connect(':memory:')
        self.connection.executescript(Path('schema.sql').read_text())
        collector.migrate(self.connection)
        self.source = dict(id='test', name='Test', url='https://example.go.id/', domains=['example.go.id'])

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def test_sscasn_rules(self):
        rules = 'User-agent: *\nDisallow: /\nAllow: /$\nAllow: /faq$'
        self.assertTrue(collector.robots_allowed(rules, 'https://example.go.id/'))
        self.assertFalse(collector.robots_allowed(rules, 'https://example.go.id/api/formasi'))
        self.assertTrue(collector.robots_allowed(rules, 'https://example.go.id/faq'))

    def test_private_and_foreign_domains(self):
        client = collector.Client(self.source)
        with self.assertRaises(collector.Blocked):
            client.validate('https://other.go.id/')
        with patch('socket.getaddrinfo', return_value=[(0,0,0,'',('127.0.0.1',443))]):
            with self.assertRaises(collector.Blocked):
                client.validate('https://example.go.id/')

    def test_versions_and_stale_retention(self):
        responses = {
            self.source['url']: (b'<a href="/cpns">Pengumuman CPNS</a>', 'text/html', self.source['url']),
            'https://example.go.id/cpns': (b'<h1>Seleksi CPNS</h1><a href="#top">Back To Top</a><meta property="article:published_time" content="2026-12-03"><a href="/cpns.pdf">Lampiran</a>', 'text/html', 'https://example.go.id/cpns'),
            'https://example.go.id/cpns.pdf': (b'%PDF-1 first', 'application/pdf', 'https://example.go.id/cpns.pdf'),
        }
        with patch.object(collector.Client, 'get', side_effect=lambda url: responses[url]):
            collector.collect(self.source, self.connection, self.storage)
            collector.collect(self.source, self.connection, self.storage)
            self.assertEqual(self.connection.execute('SELECT count(*) FROM announcements').fetchone()[0],1)
            self.assertEqual(self.connection.execute('SELECT title FROM announcements').fetchone()[0], 'Seleksi CPNS')
            self.assertEqual(self.connection.execute('SELECT count(*) FROM document_versions').fetchone()[0],1)
            responses['https://example.go.id/cpns.pdf'] = (b'%PDF-1 revised','application/pdf','https://example.go.id/cpns.pdf')
            collector.collect(self.source, self.connection, self.storage)
            self.assertEqual(self.connection.execute('SELECT version FROM documents').fetchone()[0],2)
        with patch.object(collector.Client, 'get', side_effect=URLError('offline')):
            collector.collect(self.source, self.connection, self.storage)
        status, last = self.connection.execute('SELECT status,last_success_at FROM sync_log').fetchone()
        self.assertEqual(status,'error')
        self.assertIsNotNone(last)
        self.assertEqual(self.connection.execute('SELECT count(*) FROM announcements').fetchone()[0],1)

    def test_lock(self):
        with collector.sync_lock(self.storage):
            with self.assertRaises(SystemExit):
                with collector.sync_lock(self.storage):
                    pass

    def test_retry(self):
        client = collector.Client(self.source)
        with patch.object(client,'validate'), patch.object(client,'check_robots'), patch.object(client,'pause'), patch('time.sleep'):
            with patch.object(client.opener,'open',side_effect=URLError('offline')) as fetch:
                with self.assertRaises(URLError):
                    client.get(self.source['url'])
                self.assertEqual(fetch.call_count,2)


    def test_size_limit_and_redirect(self):
        client = collector.Client(self.source)
        response = MagicMock()
        response.headers.get_content_type.return_value = 'text/html'
        response.read.return_value = b'x' * 2_000_001
        response.__enter__.return_value = response
        with patch.object(client, 'validate'), patch.object(client, 'check_robots'), patch.object(client, 'pause'):
            with patch.object(client.opener, 'open', return_value=response):
                with self.assertRaisesRegex(ValueError, 'file_too_large'):
                    client.get(self.source['url'])
        with self.assertRaises(collector.Blocked):
            collector.Redirects(client).redirect_request(None, None, 302, '', {}, 'https://evil.example/file.pdf')

if __name__ == '__main__':
    unittest.main()
