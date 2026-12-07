"""Copy a complete GitBook archive into a fresh deployment directory."""
import gzip
import shutil
import sys
import tarfile
from pathlib import Path, PurePosixPath


def unpack_site(archive, destination):
    destination.mkdir()  # Refuse to merge with any existing files or links.
    with gzip.open(archive, 'rb') as stream, tarfile.open(fileobj=stream, mode='r:') as book:
        for member in book:
            parts = PurePosixPath(member.name).parts
            if not parts or parts[0] != '_book' or '..' in parts:
                raise ValueError('Site archive contains a path outside _book/')
            target = destination.joinpath(*parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and len(parts) > 1:
                target.parent.mkdir(parents=True, exist_ok=True)
                with book.extractfile(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output)
            else:
                raise ValueError('Site archive must contain only directories and regular files under _book/')

        # tarfile may stop at a bad header after valid files. Check the end marker
        # at the last good member boundary, then read to gzip EOF to verify its CRC.
        stream.seek(book.offset)
        if stream.read(1024) != bytes(1024):
            raise ValueError('Missing tar end marker')
        for padding in iter(lambda: stream.read(65536), b''):
            if padding.strip(b'\0'):
                raise ValueError('Unexpected data after tar end marker')

    if not (destination / '_book').is_dir():
        raise ValueError('Missing _book/ in site archive')


if __name__ == '__main__':
    unpack_site(Path(sys.argv[1]), Path(sys.argv[2]))
