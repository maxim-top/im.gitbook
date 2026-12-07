import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from unpack_site import unpack_site


class UnpackSiteTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = self.root / 'book.tar.gz'
        self.destination = self.root / 'site-content'

    def test_copies_multilingual_pages_and_binary_assets(self):
        files = {'_book/index.html': b'homepage', '_book/zh-hans/guide.html': b'guide',
                 '_book/assets/logo.png': bytes(range(256))}
        with tarfile.open(self.archive, 'w:gz') as archive:
            root = tarfile.TarInfo('./_book/')
            root.type = tarfile.DIRTYPE
            archive.addfile(root)
            for name, content in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(content)
                archive.addfile(member, io.BytesIO(content))
        unpack_site(self.archive, self.destination)
        for name, content in files.items():
            self.assertEqual(content, (self.destination / name).read_bytes())
        with self.assertRaises(FileExistsError):
            unpack_site(self.archive, self.destination)

    def test_only_accepts_static_files_and_directories_under_book(self):
        for index, (name, kind) in enumerate([
            ('notes.txt', tarfile.REGTYPE), ('/_book/page', tarfile.REGTYPE),
            ('_book/../notes.txt', tarfile.REGTYPE), ('_book', tarfile.REGTYPE),
            ('_book/alias', tarfile.SYMTYPE), ('_book/alias', tarfile.LNKTYPE),
            ('_book/pipe', tarfile.FIFOTYPE),
        ]):
            with self.subTest(name=name, kind=kind):
                with tarfile.open(self.archive, 'w:gz') as archive:
                    member = tarfile.TarInfo(name)
                    member.type = kind
                    archive.addfile(member)
                with self.assertRaises(ValueError):
                    unpack_site(self.archive, self.root / str(index))
                self.assertFalse((self.root / 'notes.txt').exists())

    def test_rejects_corrupt_or_incomplete_archives_after_a_valid_homepage(self):
        import gzip
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode='w:') as archive:
            for name in ('index.html', 'guide.html'):
                member = tarfile.TarInfo('_book/' + name)
                member.size = 4
                archive.addfile(member, io.BytesIO(b'page'))
        tar = raw.getvalue()
        valid = gzip.compress(tar)
        cases = {
            'invalid-gzip-crc': valid[:-8] + bytes([valid[-8] ^ 1]) + valid[-7:],
            'truncated-gzip': valid[:-4],
            'bad-second-header': gzip.compress(tar[:1024] + b'?' + tar[1025:]),
            'missing-end-marker': gzip.compress(tar[:2048]),
            'single-zero-block': gzip.compress(tar[:2560]),
            'nonzero-after-end': gzip.compress(tar + b'unexpected'),
        }
        for label, contents in cases.items():
            with self.subTest(label=label):
                self.archive.write_bytes(contents)
                with self.assertRaises((ValueError, EOFError, OSError, tarfile.TarError)):
                    unpack_site(self.archive, self.root / label)
