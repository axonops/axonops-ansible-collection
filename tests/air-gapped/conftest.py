"""Fixtures for fetch-bundle.sh: throwaway GnuPG keys and a fake download site.

The keys live in a temporary GNUPGHOME. The site serves fake AxonOps apt and
yum repositories and the third-party files on 127.0.0.1. The script reaches
it through the environment overrides at the top of fetch-bundle.sh.
"""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "examples" / "air-gapped" / "fetch-bundle.sh"
SUITE = "axonops-apt"
VERSIONS = {
    "server": "9.1.0",
    "agent": "9.0.1",
    "java-agent": "axon-cassandra5.0-agent-jdk17",
    "java-agent-version": "9.0.2",
    "dash": "9.1.1",
    "reporting": "9.0.3",
    "cqlai": "9.0.4",
    "cassandra": "5.0.99",
    "opensearch": "3.99.0",
}
# (package, version, rpm arch, deb arch)
PACKAGES = [
    ("axon-server", VERSIONS["server"], "x86_64", "amd64"),
    ("axon-agent", VERSIONS["agent"], "x86_64", "amd64"),
    (VERSIONS["java-agent"], VERSIONS["java-agent-version"], "noarch", "all"),
    ("axon-dash", VERSIONS["dash"], "x86_64", "amd64"),
    ("axon-reporting", VERSIONS["reporting"], "x86_64", "amd64"),
    ("cqlai", VERSIONS["cqlai"], "x86_64", "amd64"),
]
ZULU = {
    "rpm": "zulu17.99.1-ca-jre17.0.99-linux.x86_64.rpm",
    "deb": "zulu17.99.1-ca-jre17.0.99-linux_amd64.deb",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class Keys:
    """Throwaway signing keys. Nothing here reads or writes ~/.gnupg."""

    def __init__(self, home):
        self.home = home
        self.fpr = {}
        for name in ("axonops", "cassandra", "other-committer", "searchguard", "azul", "rogue"):
            self.fpr[name] = self.create(name)
        # The real OpenSearch key signs with a subkey, so the fake one does too.
        self.fpr["opensearch"] = self.create("opensearch", subkey=True)

    def gpg(self, *args):
        cmd = ["gpg", "--homedir", str(self.home), "--batch", "--yes", "--quiet",
               "--pinentry-mode", "loopback", "--passphrase", "", *args]
        return subprocess.run(cmd, check=True, capture_output=True).stdout

    def create(self, name, subkey=False, created=None):
        # A number in the user ID keeps keys made by several tests apart.
        self.count = getattr(self, "count", 0) + 1
        uid = "%s test key %d <%s@example.invalid>" % (name, self.count, name)
        faked = ["--faked-system-time", "%d!" % created] if created else []
        self.gpg(*faked, "--quick-gen-key", uid, "ed25519", "cert" if subkey else "sign", "never")
        fpr = self.fingerprints(uid)[0]
        if subkey:
            self.gpg(*faked, "--quick-add-key", fpr, "ed25519", "sign", "never")
        return fpr

    def fingerprints(self, who):
        out = self.gpg("--with-colons", "--list-keys", who).decode()
        return [line.split(":")[9] for line in out.splitlines() if line.startswith("fpr:")]

    def public(self, name):
        return self.gpg("--armor", "--export", self.fpr.get(name, name))

    def sign(self, name, data, clear=False, armor=True, when=None):
        faked = ["--faked-system-time", "%d!" % when] if when else []
        mode = ["--clearsign"] if clear else ["--detach-sign"] + (["--armor"] if armor else [])
        proc = subprocess.run(
            ["gpg", "--homedir", str(self.home), "--batch", "--quiet", *faked,
             "--local-user", self.fpr.get(name, name), *mode, "--output", "-"],
            input=data, check=True, capture_output=True)
        return proc.stdout

    def two_signing_subkeys(self, data):
        """A key whose first signing subkey expired early. The second one made
        the signature after that, and expired later."""
        start = int(time.time()) - 3 * 365 * 86400
        fpr = self.create("two-subkeys", subkey=True, created=start)
        self.gpg("--faked-system-time", "%d!" % (start + 60), "--quick-set-expire", fpr, "100d",
                 self.fingerprints(fpr)[1])
        self.gpg("--faked-system-time", "%d!" % (start + 3600), "--quick-add-key", fpr, "ed25519", "sign", "never")
        second = self.fingerprints(fpr)[2]
        signature = self.sign(second + "!", data, armor=False, when=start + 200 * 86400)
        self.gpg("--faked-system-time", "%d!" % (start + 7200), "--quick-set-expire", fpr, "365d", second)
        return fpr, self.gpg("--armor", "--export", fpr), signature

    def expired_opensearch(self, data, sign_before_expiry):
        """An OpenSearch-like key whose signing subkey expired a year ago."""
        start = int(time.time()) - 2 * 365 * 86400
        name = "opensearch-expired-%s" % ("before" if sign_before_expiry else "after")
        fpr = self.create(name, subkey=True, created=start)
        subkey = self.fingerprints(fpr)[1]
        signature = self.sign(fpr, data, armor=False, when=start + 3600 if sign_before_expiry else None)
        self.gpg("--faked-system-time", "%d!" % (start + 7200), "--quick-set-expire", fpr, "365d", subkey)
        return fpr, self.gpg("--armor", "--export", fpr), signature


class Handler(SimpleHTTPRequestHandler):
    """Static files, plus the one Azul API call that needs its query string."""

    def translate_path(self, path):
        url = urlsplit(path)
        if url.path == "/azul/packages/" and url.query:
            path = "/azul/list-%s.json" % parse_qs(url.query)["archive_type"][0]
        return super().translate_path(path)

    def log_message(self, *args):
        pass


class Site:
    """The fake download site. Tests change files under root, then run the script."""

    suite, versions, zulu = SUITE, VERSIONS, ZULU

    def __init__(self, root, url, keys):
        self.root, self.url, self.keys = root, url, keys
        self.publish_yum("axonops")
        self.publish_apt("axonops")
        self.publish_third_party()

    def write(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def read(self, rel):
        return (self.root / rel).read_bytes()

    def publish_yum(self, signer):
        packages = []
        for name, version, arch, _ in PACKAGES:
            data = ("rpm %s %s" % (name, version)).encode()
            href = "Packages/%s-%s-%s-1.%s.rpm" % (sha256(data), name, version, arch)
            self.write("yum/" + href, data)
            packages.append(
                '<package type="rpm"><name>%s</name><arch>%s</arch>'
                '<version epoch="0" ver="%s" rel="1"/>'
                '<checksum type="sha256" pkgid="YES">%s</checksum>'
                '<location href="%s"/></package>' % (name, arch, version, sha256(data), href))
        primary = gzip.compress((
            '<metadata xmlns="http://linux.duke.edu/metadata/common" packages="%d">%s</metadata>'
            % (len(packages), "".join(packages))).encode(), mtime=0)
        primary_href = "repodata/%s-primary.xml.gz" % sha256(primary)
        self.write("yum/" + primary_href, primary)
        repomd = (
            '<repomd xmlns="http://linux.duke.edu/metadata/repo"><data type="primary">'
            '<checksum type="sha256">%s</checksum><location href="%s"/></data></repomd>\n'
            % (sha256(primary), primary_href)).encode()
        self.write("yum/repodata/repomd.xml", repomd)
        self.write("yum/repodata/repomd.xml.asc", self.keys.sign(signer, repomd))
        self.write("yum/repodata/repomd.xml.key", self.keys.public(signer))

    def apt_release(self, indexes):
        lines = ["Suite: %s" % SUITE, "Codename: %s" % SUITE, "Components: main", "SHA256:"]
        for path, data in sorted(indexes.items()):
            lines.append(" %s %d %s" % (sha256(data), len(data), path))
        return ("\n".join(lines) + "\n").encode()

    def publish_apt(self, signer):
        indexes = {}
        for name, version, _, arch in PACKAGES:
            data = ("deb %s %s" % (name, version)).encode()
            filename = "pool/%s/%s_%s_%s_%s.deb" % (SUITE, name, version, arch, sha256(data)[:8])
            self.write("apt/" + filename, data)
            stanza = ("Package: %s\nVersion: %s\nArchitecture: %s\nFilename: %s\nSHA256: %s\n\n"
                      % (name, version, arch, filename, sha256(data))).encode()
            path = "main/binary-%s/Packages" % arch
            indexes[path] = indexes.get(path, b"") + stanza
        for path, data in indexes.items():
            self.write("apt/dists/%s/%s" % (SUITE, path), data)
        release = self.apt_release(indexes)
        self.write("apt/dists/%s/Release" % SUITE, release)
        self.write("apt/dists/%s/Release.gpg" % SUITE, self.keys.sign(signer, release))
        self.write("apt/dists/%s/InRelease" % SUITE, self.keys.sign(signer, release, clear=True))
        self.write("apt/repo-signing-key.gpg", self.keys.public(signer))

    def publish_third_party(self):
        keys = self.keys
        cassandra = "cassandra/%s/apache-cassandra-%s-bin.tar.gz" % ((VERSIONS["cassandra"],) * 2)
        data = self.write(cassandra, b"cassandra tarball").read_bytes()
        self.write(cassandra + ".sha512", hashlib.sha512(data).hexdigest() + "\n")
        self.write(cassandra + ".asc", keys.sign("cassandra", data))
        self.write("cassandra/KEYS", b"pub   ed25519 other\n" + keys.public("other-committer")
                   + b"\npub   ed25519 cassandra\n" + keys.public("cassandra"))

        opensearch = "opensearch/%s/opensearch-%s-linux-x64.tar.gz" % ((VERSIONS["opensearch"],) * 2)
        data = self.write(opensearch, b"opensearch tarball").read_bytes()
        self.write(opensearch + ".sha512", "%s  %s\n" % (hashlib.sha512(data).hexdigest(), Path(opensearch).name))
        self.write(opensearch + ".sig", keys.sign("opensearch", data, armor=False))
        self.write("publickeys/opensearch-release.pgp", keys.public("opensearch"))

        data = self.write("maven/search-guard-tlstool-1.5.tar.gz", b"tlstool tarball").read_bytes()
        self.tlstool_sha256 = sha256(data)
        self.write("maven/search-guard-tlstool-1.5.tar.gz.asc", keys.sign("searchguard", data))
        self.write("vks/" + keys.fpr["searchguard"], keys.public("searchguard"))

        self.write("azul/azul-repo.key", keys.public("azul"))
        for fmt, name in ZULU.items():
            data = self.write("azul/bin/" + name, ("zulu " + fmt).encode()).read_bytes()
            uuid = "uuid-" + fmt
            self.write("azul/list-%s.json" % fmt, json.dumps([{
                "package_uuid": uuid, "name": name, "download_url": self.url + "/azul/bin/" + name}]))
            self.write("azul/packages/" + uuid, json.dumps({
                "sha256_hash": sha256(data),
                "signatures": [{"type": "openpgp", "url": self.url + "/azul/sig/" + uuid}]}))
            self.write("azul/sig/" + uuid, keys.sign("azul", data, armor=False))

    def env(self):
        fpr = self.keys.fpr
        return {
            "AXONOPS_YUM": self.url + "/yum",
            "AXONOPS_APT": self.url + "/apt",
            "AXONOPS_APT_SUITE": SUITE,
            "APACHE_DOWNLOADS": self.url + "/cassandra",
            "APACHE_ARCHIVE": self.url + "/cassandra",
            "OPENSEARCH_DOWNLOADS": self.url + "/opensearch",
            "TLSTOOL_URL": self.url + "/maven/search-guard-tlstool-1.5.tar.gz",
            "TLSTOOL_SHA256": self.tlstool_sha256,
            "AZUL_API": self.url + "/azul/packages",
            "AXONOPS_KEY_FINGERPRINT": fpr["axonops"],
            "OPENSEARCH_KEY_URL": self.url + "/publickeys/opensearch-release.pgp",
            "OPENSEARCH_KEY_FINGERPRINT": fpr["opensearch"],
            "TLSTOOL_KEY_URL": self.url + "/vks/" + fpr["searchguard"],
            "TLSTOOL_KEY_FINGERPRINT": fpr["searchguard"],
            "AZUL_KEY_URL": self.url + "/azul/azul-repo.key",
            "AZUL_KEY_FINGERPRINT": fpr["azul"],
            # The site is plain http on 127.0.0.1; real runs only allow https.
            "FETCH_BUNDLE_ALLOW_HTTP_FOR_TESTS": "1",
        }


def kill_gnupg_daemons(home):
    subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "all"], capture_output=True)


def gnupg_dir(parent, name):
    """A GnuPG home directory. GnuPG puts its sockets there, and a socket path
    has a length limit (about 100 bytes on macOS), so a long parent such as a
    deep $TMPDIR falls back to a short directory under /tmp."""
    home = Path(parent) / name
    if len(str(home)) > 70 and os.path.isdir("/tmp"):
        home = Path(tempfile.mkdtemp(prefix="fb-gpg-", dir="/tmp"))
    else:
        home.mkdir()
    home.chmod(0o700)
    return home


@contextmanager
def gnupg_home(parent, name):
    home = gnupg_dir(parent, name)
    try:
        yield home
    finally:
        kill_gnupg_daemons(home)
        if not str(home).startswith(str(parent)):
            shutil.rmtree(home, ignore_errors=True)


@pytest.fixture(scope="session")
def keys(tmp_path_factory):
    with gnupg_home(tmp_path_factory.getbasetemp(), "keys") as home:
        yield Keys(home)


@pytest.fixture
def site(tmp_path, keys):
    root = tmp_path / "site"
    root.mkdir()
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(root)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield Site(root, "http://127.0.0.1:%d" % server.server_address[1], keys)
    server.shutdown()
    server.server_close()


@pytest.fixture
def gnupghome(tmp_path):
    """An empty GNUPGHOME for the script, so a run never touches ~/.gnupg."""
    with gnupg_home(tmp_path, "gnupghome") as home:
        yield home


@pytest.fixture
def hide(tmp_path):
    """Return a PATH without the named programs. Each folder that holds one of
    them is replaced by a folder of links to everything else in it."""

    def _hide(*names):
        dirs = []
        for i, entry in enumerate(os.environ["PATH"].split(os.pathsep)):
            folder = Path(entry)
            if not any((folder / name).exists() for name in names):
                dirs.append(entry)
                continue
            shadow = Path(tempfile.mkdtemp(prefix="path%d-" % i, dir=tmp_path))
            for item in folder.iterdir():
                if item.name not in names:
                    (shadow / item.name).symlink_to(item)
            dirs.append(str(shadow))
        return os.pathsep.join(dirs)

    return _hide


@pytest.fixture
def run(site, gnupghome, tmp_path, hide):
    """Run fetch-bundle.sh against the site. Returns (process, bundle path).

    verifier "gpg" hides gpgv, so the script falls back to gpg. "none" hides
    both. A later version option on the command line overrides the default.
    """

    def _run(*args, verifier="gpgv", path=None, env=None):
        bundle = tmp_path / "bundle"
        full_env = dict(os.environ, GNUPGHOME=str(gnupghome))
        full_env.update(site.env())
        full_env.update(env or {})
        if verifier == "gpg":
            path = hide("gpgv", "gpgv2")
        elif verifier == "none":
            path = hide("gpg", "gpgv", "gpg2", "gpgv2")
        if path:
            full_env["PATH"] = path
        cmd = [os.environ.get("FETCH_BUNDLE_BASH", "bash"), str(SCRIPT), "-o", str(bundle),
               "--server-version", VERSIONS["server"], "--agent-version", VERSIONS["agent"],
               "--java-agent", VERSIONS["java-agent"],
               "--java-agent-version", VERSIONS["java-agent-version"],
               "--dash-version", VERSIONS["dash"], "--reporting-version", VERSIONS["reporting"],
               "--cqlai-version", VERSIONS["cqlai"], "--cassandra-version", VERSIONS["cassandra"],
               "--opensearch-version", VERSIONS["opensearch"], *args]
        proc = subprocess.run(cmd, env=full_env, capture_output=True, text=True, timeout=300)
        if "Signatures are checked with" in proc.stdout and verifier != "none":
            assert "Signatures are checked with %s\n" % verifier in proc.stdout, proc.stdout
        return proc, bundle

    return _run
