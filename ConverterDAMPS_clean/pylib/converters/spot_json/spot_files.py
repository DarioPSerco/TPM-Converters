"""SPOT delivery archive: the native product files inside a delivery ZIP,
read by the product class and by the packager.

Delivery layouts:

- the delivery ZIP holds the native product files directly (DIMAP folders,
  SPOTView tiles, DIMAP v2 PROD_/VOL_ tree, ...);
- the delivery ZIP holds one single file that is itself an archive: a ZIP
  (any name, e.g. without extension or ending in ``.zip_<timestamp>``) or a
  gzip-compressed TAR (``.tgz`` / ``.tar.gz``). That inner archive is a
  wrapper: its content is the native product. Archives found anywhere else
  (e.g. the DIMAP v2 ``PREVIEW_*.KMZ``) are product files and are left as
  they are.

Spec section 3: the native product is stored in measurements/ "uncompressed
when required", preserving its content, format and file names. Member names
are therefore the paths inside the delivery ZIP, or inside the wrapper for a
wrapped delivery: ``/`` separated, without a leading ``./``.
"""
import shutil
import tarfile
import zipfile
from pathlib import Path

ZIP_MAGIC = b"PK\x03\x04"
GZIP_MAGIC = b"\x1f\x8b"

COPY_BUFFER = 1024 * 1024

# a wrapped TAR is read sequentially: files up to this size (metadata,
# quicklooks) are kept in memory while it is listed, so reading them needs
# no second pass over the archive
TAR_CACHE_LIMIT = 16 * 1024 * 1024


def _normalise(name):
    name = name.replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    return name.lstrip("/")


class Delivery:
    """Read access to the native product files of one SPOT delivery ZIP.

    ``names`` lists the product files (no folders); ``sizes`` gives their
    sizes in bytes. A wrapped TAR is read sequentially: its small files are
    kept from the listing pass, any other access is one more pass over it."""

    def __init__(self, path):
        self.path = Path(path)
        self.wrapper = None   # name of the inner archive member, or None
        self.kind = "zip"     # 'zip', 'inner-zip' or 'inner-tar'
        self._zip = zipfile.ZipFile(self.path)
        self._inner_fd = None
        self._inner_zip = None
        self._tar_cache = {}
        files = [i for i in self._zip.infolist() if not i.is_dir()]
        if len(files) == 1:
            with self._zip.open(files[0]) as fd:
                magic = fd.read(4)
            if magic == ZIP_MAGIC:
                self.wrapper, self.kind = files[0].filename, "inner-zip"
                # ZipExtFile is seekable: the inner ZIP is read in place
                self._inner_fd = self._zip.open(files[0])
                self._inner_zip = zipfile.ZipFile(self._inner_fd)
            elif magic[:2] == GZIP_MAGIC:
                self.wrapper, self.kind = files[0].filename, "inner-tar"
        self.sizes = self._list()
        self.names = sorted(self.sizes)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self._inner_zip is not None:
            self._inner_zip.close()
            self._inner_fd.close()
        self._zip.close()

    def _tar(self):
        """Streaming read of the wrapped TAR (members in archive order)."""
        return tarfile.open(fileobj=self._zip.open(self.wrapper), mode="r|*")

    def _list(self):
        if self.kind == "inner-tar":
            sizes = {}
            with self._tar() as tf:
                for member in tf:
                    if not member.isfile():
                        continue
                    name = _normalise(member.name)
                    sizes[name] = member.size
                    if member.size <= TAR_CACHE_LIMIT:
                        self._tar_cache[name] = tf.extractfile(member).read()
            return sizes
        zf = self._inner_zip if self.kind == "inner-zip" else self._zip
        return {_normalise(i.filename): i.file_size for i in zf.infolist() if not i.is_dir()}

    def _zip_info(self, name):
        zf = self._inner_zip if self.kind == "inner-zip" else self._zip
        for info in zf.infolist():
            if not info.is_dir() and _normalise(info.filename) == name:
                return zf, info
        raise KeyError("%s is not in the delivery %s" % (name, self.path.name))

    def read(self, names):
        """{name: bytes} of the requested product files (one pass for a
        wrapped TAR). A name not in the delivery raises KeyError."""
        wanted = set(names)
        missing = wanted - set(self.sizes)
        if missing:
            raise KeyError("%s not in the delivery %s" % (", ".join(sorted(missing)), self.path.name))
        if self.kind != "inner-tar":
            out = {}
            for name in wanted:
                zf, info = self._zip_info(name)
                out[name] = zf.read(info)
            return out
        out = {name: self._tar_cache[name] for name in wanted if name in self._tar_cache}
        if len(out) < len(wanted):
            with self._tar() as tf:
                for member in tf:
                    name = _normalise(member.name)
                    if member.isfile() and name in wanted and name not in out:
                        out[name] = tf.extractfile(member).read()
                        if len(out) == len(wanted):
                            break
        return out

    def iter_files(self):
        """(name, readable file object) for every product file, in archive
        order; each file object is valid until the next iteration."""
        if self.kind == "inner-tar":
            with self._tar() as tf:
                for member in tf:
                    if member.isfile():
                        yield _normalise(member.name), tf.extractfile(member)
            return
        zf = self._inner_zip if self.kind == "inner-zip" else self._zip
        for info in zf.infolist():
            if not info.is_dir():
                with zf.open(info) as fd:
                    yield _normalise(info.filename), fd

    def extract(self, name, dest_dir):
        """Copy one product file into dest_dir (streamed); returns its path."""
        if name not in self.sizes:
            raise KeyError("%s is not in the delivery %s" % (name, self.path.name))
        dest = Path(dest_dir) / Path(name).name
        if self.kind != "inner-tar":
            zf, info = self._zip_info(name)
            with zf.open(info) as fd, open(dest, "wb") as out:
                shutil.copyfileobj(fd, out, COPY_BUFFER)
            return dest
        for member, fd in self.iter_files():
            if member == name:
                with open(dest, "wb") as out:
                    shutil.copyfileobj(fd, out, COPY_BUFFER)
                return dest
        raise KeyError(name)
