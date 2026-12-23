"""fetch-bundle.sh checks every checksum and every publisher signature.

The fixtures in conftest.py serve a fake download site signed with throwaway
keys. Each test changes one thing on that site and runs the real script.
"""
import hashlib

import pytest

GNUPG = ("gpg", "gpgv", "gpg2", "gpgv2")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def assert_passes(proc):
    assert proc.returncode == 0, proc.stdout + proc.stderr


def assert_fails(proc, *names):
    assert proc.returncode == 1, "exit %d\n%s%s" % (proc.returncode, proc.stdout, proc.stderr)
    for name in names:
        assert name in proc.stderr, proc.stderr


def dists(site, rel=""):
    return "apt/dists/%s/%s" % (site.suite, rel)


def tamper_amd64_packages(site):
    """Swap the axon-server deb and point the amd64 Packages index at it.
    Returns the changed indexes, keyed by their path in Release."""
    path = dists(site, "main/binary-amd64/Packages")
    packages = site.read(path).decode()
    deb = next(line.split(": ", 1)[1] for line in packages.splitlines()
               if line.startswith("Filename: ") and "/axon-server_" in line)
    evil = b"evil deb"
    packages = packages.replace(sha256(site.read("apt/" + deb)), sha256(evil))
    site.write("apt/" + deb, evil)
    site.write(path, packages)
    return {rel: site.read(dists(site, rel))
            for rel in ("main/binary-amd64/Packages", "main/binary-all/Packages")}


def test_good_apt_repo_passes(run, site):
    proc, bundle = run("--os", "debian")
    assert_passes(proc)
    assert (bundle / dists(site, "InRelease")).is_file()
    assert (bundle / dists(site, "main/binary-amd64/Packages")).is_file()
    assert len(list((bundle / "apt/pool" / site.suite).glob("*.deb"))) == 6
    assert (bundle / site.zulu["deb"]).is_file()


def test_good_yum_repo_passes(run, site, keys):
    proc, bundle = run("--os", "el")
    assert_passes(proc)
    assert (bundle / "repo/repodata/repomd.xml").is_file()
    assert len(list((bundle / "repo/Packages").glob("*.rpm"))) == 6
    assert (bundle / site.zulu["rpm"]).is_file()
    # Any key in KEYS may sign Cassandra, so the script logs which one did.
    assert keys.fpr["cassandra"] in proc.stdout


def test_tampered_inrelease_fails(run, site):
    path = dists(site, "InRelease")
    site.write(path, site.read(path).replace(b"Components: main", b"Components: evil"))
    proc, _ = run("--os", "debian")
    assert_fails(proc, "InRelease")


@pytest.mark.parametrize("case", ["unsigned-release-edit", "inrelease-disagrees"])
def test_packages_not_matching_release_fails(run, site, keys, case):
    indexes = tamper_amd64_packages(site)
    release = site.apt_release(indexes)
    site.write(dists(site, "Release"), release)
    if case == "unsigned-release-edit":
        # Release now matches the changed index, but Release.gpg and
        # InRelease still sign the original.
        name = "Release"
    else:
        # Release and Release.gpg are both signed, but InRelease, which apt
        # on the target reads first, still lists the original index.
        site.write(dists(site, "Release.gpg"), keys.sign("axonops", release))
        name = "InRelease"
    proc, _ = run("--os", "debian")
    assert_fails(proc, name)


def test_bad_repomd_signature_fails(run, site):
    path = "yum/repodata/repomd.xml"
    site.write(path, site.read(path) + b"<!-- changed -->\n")
    proc, _ = run("--os", "el")
    assert_fails(proc, "repomd.xml")


@pytest.mark.parametrize("target, name", [("el", "repomd.xml"), ("debian", "Release")])
def test_wrong_signer_fingerprint_fails(run, site, keys, target, name):
    # The server hands out a different key along with metadata it signed.
    site.publish_yum("rogue")
    site.publish_apt("rogue")
    proc, _ = run("--os", target)
    assert_fails(proc, name, keys.fpr["rogue"], keys.fpr["axonops"])


@pytest.mark.parametrize("artifact", ["cassandra", "opensearch", "tlstool", "zulu"])
def test_bad_third_party_signature_fails(run, site, keys, artifact):
    cassandra = "apache-cassandra-%s-bin.tar.gz" % site.versions["cassandra"]
    opensearch = "opensearch-%s-linux-x64.tar.gz" % site.versions["opensearch"]
    signature, signer, armor, name = {
        "cassandra": ("cassandra/%s/%s.asc" % (site.versions["cassandra"], cassandra), "cassandra", True, cassandra),
        "opensearch": ("opensearch/%s/%s.sig" % (site.versions["opensearch"], opensearch), "opensearch", False, opensearch),
        "tlstool": ("maven/search-guard-tlstool-1.5.tar.gz.asc", "searchguard", True, "search-guard-tlstool-1.5.tar.gz"),
        "zulu": ("azul/sig/uuid-rpm", "azul", False, site.zulu["rpm"]),
    }[artifact]
    # A real signature from the right key, over different bytes.
    site.write(signature, keys.sign(signer, b"something else", armor=armor))
    proc, _ = run("--os", "el")
    assert_fails(proc, name)


@pytest.mark.parametrize("signed_before_expiry", [True, False], ids=["signed-before-expiry", "signed-after-expiry"])
def test_expired_opensearch_key(run, site, keys, signed_before_expiry):
    opensearch = "opensearch/{0}/opensearch-{0}-linux-x64.tar.gz".format(site.versions["opensearch"])
    fpr, public, signature = keys.expired_opensearch(site.read(opensearch), signed_before_expiry)
    site.write(opensearch + ".sig", signature)
    site.write("publickeys/opensearch-release.pgp", public)
    proc, _ = run("--os", "el", env={"OPENSEARCH_KEY_FINGERPRINT": fpr})
    if signed_before_expiry:
        assert_passes(proc)
    else:
        assert_fails(proc, "opensearch-", "expired", "--skip-signatures")


def test_gpg_without_gpgv_passes(run, hide):
    proc, _ = run("--os", "all", path=hide("gpgv", "gpgv2"))
    assert_passes(proc)


def test_missing_gpgv_fails_without_skip(run, hide):
    proc, bundle = run("--os", "el", path=hide(*GNUPG))
    assert_fails(proc, "gpgv", "--skip-signatures")
    assert not (bundle / "repo").exists()


def test_skip_signatures_warns(run, site, keys, hide):
    # The signature would fail, but --skip-signatures does not look at it.
    site.write("maven/search-guard-tlstool-1.5.tar.gz.asc", keys.sign("searchguard", b"something else"))
    proc, bundle = run("--os", "all", "--skip-signatures", path=hide(*GNUPG))
    assert_passes(proc)
    lines = proc.stderr.strip().splitlines()
    assert "--skip-signatures" in lines[0] and "WARNING" in lines[0], proc.stderr
    assert "--skip-signatures" in lines[-1] and "WARNING" in lines[-1], proc.stderr
    # The signatures are still in the bundle, to check later.
    assert (bundle / "signatures/search-guard-tlstool-1.5.tar.gz.asc").is_file()


def test_skip_signatures_still_checks_checksums(run, hide):
    proc, _ = run("--os", "el", "--skip-signatures", path=hide(*GNUPG), env={"TLSTOOL_SHA256": "0" * 64})
    assert_fails(proc, "checksum mismatch", "search-guard-tlstool-1.5.tar.gz")


def test_keyboxd_gnupghome_passes(run, gnupghome):
    (gnupghome / "common.conf").write_text("use-keyboxd\n")
    proc, _ = run("--os", "all")
    assert_passes(proc)


def test_sha256sums_covers_signatures(run, site):
    proc, bundle = run("--os", "all")
    assert_passes(proc)
    cassandra = "apache-cassandra-%s-bin.tar.gz" % site.versions["cassandra"]
    opensearch = "opensearch-%s-linux-x64.tar.gz" % site.versions["opensearch"]
    expected = {
        cassandra + ".asc", cassandra + ".sha256", "apache-cassandra-KEYS",
        opensearch + ".sig", opensearch + ".sha512", "opensearch-release.pgp",
        "search-guard-tlstool-1.5.tar.gz.asc", "search-guard-tlstool-key.asc",
        "azul-repo.key",
    }
    for name in site.zulu.values():
        expected |= {name + ".sig", name + ".json"}
    assert {p.name for p in (bundle / "signatures").iterdir()} == expected

    sums = {}
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        digest, path = line.split("  ", 1)
        sums[path] = digest
    for name in expected:
        assert "signatures/" + name in sums
    for path in (dists(site, "InRelease"), dists(site, "Release.gpg"),
                 "repo/repodata/repomd.xml.asc", "repo/repodata/repomd.xml.key"):
        assert path in sums
    # Every file is listed, and every entry matches.
    files = {str(p.relative_to(bundle)) for p in bundle.rglob("*") if p.is_file()} - {"SHA256SUMS"}
    assert set(sums) == files
    for path, digest in sums.items():
        assert sha256((bundle / path).read_bytes()) == digest, path
