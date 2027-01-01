"""fetch-bundle.sh checks every checksum and every publisher signature.

The fixtures in conftest.py serve a fake download site signed with throwaway
keys. Each test changes one thing on that site and runs the real script.
Tests marked with VERIFIERS run once with gpgv and once with only gpg.
"""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

VERIFIERS = pytest.mark.parametrize("verifier", ["gpgv", "gpg"])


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


@VERIFIERS
def test_tampered_inrelease_fails(run, site, verifier):
    path = dists(site, "InRelease")
    site.write(path, site.read(path).replace(b"Components: main", b"Components: evil"))
    proc, _ = run("--os", "debian", verifier=verifier)
    assert_fails(proc, "InRelease")


@VERIFIERS
@pytest.mark.parametrize("case", ["unsigned-release-edit", "inrelease-disagrees"])
def test_packages_not_matching_release_fails(run, site, keys, case, verifier):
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
    proc, _ = run("--os", "debian", verifier=verifier)
    assert_fails(proc, name)


@VERIFIERS
def test_bad_repomd_signature_fails(run, site, verifier):
    path = "yum/repodata/repomd.xml"
    site.write(path, site.read(path) + b"<!-- changed -->\n")
    proc, _ = run("--os", "el", verifier=verifier)
    assert_fails(proc, "repomd.xml")


@VERIFIERS
@pytest.mark.parametrize("target, name", [("el", "repo/repodata/repomd.xml.key"),
                                          ("debian", "apt/repo-signing-key.gpg")])
def test_wrong_signer_fingerprint_fails(run, site, keys, target, name, verifier):
    # The server hands out a different key along with metadata it signed.
    site.publish_yum("rogue")
    site.publish_apt("rogue")
    proc, bundle = run("--os", target, verifier=verifier)
    assert_fails(proc, name, keys.fpr["rogue"], keys.fpr["axonops"])
    assert not (bundle / "apt/repo-signing-key.gpg").exists()


@VERIFIERS
@pytest.mark.parametrize("target, name", [("el", "repo/repodata/repomd.xml"),
                                          ("debian", "apt/dists/axonops-apt/Release")])
def test_signed_by_key_missing_from_keyring_fails(run, site, keys, target, name, verifier):
    # The key file is right, but the metadata is signed by another key.
    site.publish_yum("rogue")
    site.publish_apt("rogue")
    site.write("yum/repodata/repomd.xml.key", keys.public("axonops"))
    site.write("apt/repo-signing-key.gpg", keys.public("axonops"))
    proc, _ = run("--os", target, verifier=verifier)
    assert_fails(proc, name, "not in the publisher's key file")


@VERIFIERS
@pytest.mark.parametrize("artifact", ["cassandra", "opensearch", "tlstool", "zulu"])
def test_bad_third_party_signature_fails(run, site, keys, artifact, verifier):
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
    proc, bundle = run("--os", "el", verifier=verifier)
    assert_fails(proc, name)
    assert not (bundle / name).exists()


@VERIFIERS
@pytest.mark.parametrize("signed_before_expiry", [True, False], ids=["signed-before-expiry", "signed-after-expiry"])
def test_expired_opensearch_key(run, site, keys, signed_before_expiry, verifier):
    opensearch = "opensearch/{0}/opensearch-{0}-linux-x64.tar.gz".format(site.versions["opensearch"])
    fpr, public, signature = keys.expired_opensearch(site.read(opensearch), signed_before_expiry)
    site.write(opensearch + ".sig", signature)
    site.write("publickeys/opensearch-release.pgp", public)
    proc, _ = run("--os", "el", verifier=verifier, env={"OPENSEARCH_KEY_FINGERPRINT": fpr})
    if signed_before_expiry:
        assert_passes(proc)
        assert "expired on" in proc.stdout
    else:
        assert_fails(proc, "opensearch-", "expired", "--skip-signatures")


@VERIFIERS
def test_expiry_is_that_of_the_signing_subkey(run, site, keys, verifier):
    # An older subkey expired before the file was signed; the subkey that
    # signed it was still valid then. GnuPG reports both expiry times.
    opensearch = "opensearch/{0}/opensearch-{0}-linux-x64.tar.gz".format(site.versions["opensearch"])
    fpr, public, signature = keys.two_signing_subkeys(site.read(opensearch))
    site.write(opensearch + ".sig", signature)
    site.write("publickeys/opensearch-release.pgp", public)
    proc, _ = run("--os", "el", verifier=verifier, env={"OPENSEARCH_KEY_FINGERPRINT": fpr})
    assert_passes(proc)


def test_gpg_without_gpgv_passes(run):
    proc, _ = run("--os", "all", verifier="gpg")
    assert_passes(proc)


def test_missing_gpgv_fails_without_skip(run):
    proc, bundle = run("--os", "el", verifier="none")
    assert_fails(proc, "gpgv", "--skip-signatures")
    assert not (bundle / "repo").exists()


def test_skip_signatures_warns(run, site, keys):
    # The signature would fail, but --skip-signatures does not look at it.
    site.write("maven/search-guard-tlstool-1.5.tar.gz.asc", keys.sign("searchguard", b"something else"))
    proc, bundle = run("--os", "all", "--skip-signatures", verifier="none")
    assert_passes(proc)
    lines = proc.stderr.strip().splitlines()
    assert "--skip-signatures" in lines[0] and "WARNING" in lines[0], proc.stderr
    assert "--skip-signatures" in lines[-1] and "WARNING" in lines[-1], proc.stderr
    # The signatures are still in the bundle, to check later.
    assert (bundle / "signatures/search-guard-tlstool-1.5.tar.gz.asc").is_file()


def test_skip_signatures_still_checks_checksums(run):
    proc, _ = run("--os", "el", "--skip-signatures", verifier="none", env={"TLSTOOL_SHA256": "0" * 64})
    assert_fails(proc, "checksum mismatch", "search-guard-tlstool-1.5.tar.gz")


def test_keyboxd_gnupghome_passes(run, gnupghome):
    # The bug was in the gpg path, so hide gpgv.
    (gnupghome / "common.conf").write_text("use-keyboxd\n")
    proc, _ = run("--os", "all", verifier="gpg")
    assert_passes(proc)


def test_sha256sums_covers_signatures(run, site):
    proc, bundle = run("--os", "all")
    assert_passes(proc)
    cassandra = "apache-cassandra-%s-bin.tar.gz" % site.versions["cassandra"]
    opensearch = "opensearch-%s-linux-x64.tar.gz" % site.versions["opensearch"]
    expected = {
        cassandra + ".asc", "apache-cassandra-KEYS",
        opensearch + ".sig", "opensearch-release.pgp",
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
    # The roles read the .sha512 files from next to the tarballs.
    for name in (cassandra, opensearch):
        digest = hashlib.sha512((bundle / name).read_bytes()).hexdigest()
        assert (bundle / (name + ".sha512")).read_text().split()[0] == digest
        assert name + ".sha512" in sums
    # Every file is listed, and every entry matches.
    files = {str(p.relative_to(bundle)) for p in bundle.rglob("*") if p.is_file()} - {"SHA256SUMS"}
    assert set(sums) == files
    for path, digest in sums.items():
        assert sha256((bundle / path).read_bytes()) == digest, path


# --- Files only enter the bundle after their checks ----------------------------

def test_failed_checksum_never_enters_bundle(run, site):
    site.write("azul/bin/" + site.zulu["rpm"], b"evil zulu")
    proc, bundle = run("--os", "el")
    assert_fails(proc, "checksum mismatch", site.zulu["rpm"])
    assert not (bundle / site.zulu["rpm"]).exists()
    # A later run without Zulu must not list it either.
    proc, bundle = run("--os", "el", "--no-zulu")
    assert_passes(proc)
    assert site.zulu["rpm"] not in (bundle / "SHA256SUMS").read_text()


def test_sha256sums_lists_only_checked_files(run, tmp_path):
    # Files this run did not download or check stay out of SHA256SUMS.
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    old_zulu = "zulu17.1.1-ca-jre17.0.1-linux.x86_64.rpm"
    (bundle / old_zulu).write_bytes(b"not checked")
    (bundle / "notes.txt").write_bytes(b"not checked")
    proc, bundle = run("--os", "el", "--no-zulu")
    assert_passes(proc)
    sums = (bundle / "SHA256SUMS").read_text()
    assert old_zulu not in sums and "notes.txt" not in sums
    assert old_zulu in proc.stderr and "notes.txt" in proc.stderr


# --- Azul metadata is not signed, so it is checked before use -------------------

def test_zulu_name_must_match_pattern(run, site, tmp_path):
    listing = json.loads(site.read("azul/list-rpm.json"))
    listing[0]["name"] = "../escaped-zulu17-ca-jre17-linux.x86_64.rpm"
    site.write("azul/list-rpm.json", json.dumps(listing))
    proc, _ = run("--os", "el")
    assert_fails(proc, "Azul", "escaped-zulu17")
    assert not list(tmp_path.glob("escaped*"))


@pytest.mark.parametrize("field", ["download_url", "signature_url"])
def test_zulu_urls_must_be_https(run, site, tmp_path, field):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET\n")
    if field == "download_url":
        listing = json.loads(site.read("azul/list-rpm.json"))
        listing[0]["download_url"] = "file://" + str(secret)
        site.write("azul/list-rpm.json", json.dumps(listing))
    else:
        detail = json.loads(site.read("azul/packages/uuid-rpm"))
        detail["signatures"][0]["url"] = "file://" + str(secret)
        site.write("azul/packages/uuid-rpm", json.dumps(detail))
    proc, bundle = run("--os", "el")
    assert_fails(proc, "Azul", "https")
    assert not any("TOP SECRET" in p.read_text(errors="replace")
                   for p in bundle.rglob("*") if p.is_file())


def test_plain_http_refused_without_test_switch(run):
    proc, _ = run("--os", "el", env={"FETCH_BUNDLE_ALLOW_HTTP_FOR_TESTS": ""})
    assert_fails(proc, "download failed", "http://127.0.0.1")


# --- Keyrings hold only the pinned key ----------------------------------------------

@pytest.mark.parametrize("key, owner, target, label", [
    ("apt/repo-signing-key.gpg", "axonops", "debian", "apt/repo-signing-key.gpg"),
    ("yum/repodata/repomd.xml.key", "axonops", "el", "repo/repodata/repomd.xml.key"),
    ("publickeys/opensearch-release.pgp", "opensearch", "el", "signatures/opensearch-release.pgp"),
    ("vks/{searchguard}", "searchguard", "el", "signatures/search-guard-tlstool-key.asc"),
    ("azul/azul-repo.key", "azul", "el", "signatures/azul-repo.key"),
], ids=["apt", "yum", "opensearch", "tlstool", "azul"])
def test_extra_key_in_keyring_fails(run, site, keys, key, owner, target, label):
    key = key.format(searchguard=keys.fpr["searchguard"])
    site.write(key, keys.public(owner) + keys.public("rogue"))
    proc, bundle = run("--os", target)
    assert_fails(proc, label, keys.fpr["rogue"])
    assert not (bundle / label).exists()


def test_tlstool_key_from_file(run, site, keys, tmp_path):
    key = tmp_path / "search-guard.asc"
    key.write_bytes(keys.public("searchguard"))
    proc, bundle = run("--os", "el", env={"TLSTOOL_KEY_URL": "", "TLSTOOL_KEY_FILE": str(key)})
    assert_passes(proc)
    assert (bundle / "signatures/search-guard-tlstool-key.asc").read_bytes() == key.read_bytes()


def test_shipped_search_guard_key_matches_pin(tmp_path):
    pin = "31DD60A4C9762C29D2C85407750268B651EDB2FE"
    key = Path(__file__).resolve().parents[2] / "examples/air-gapped/keys" / ("search-guard-%s.asc" % pin)
    home = tmp_path / "g"
    home.mkdir(mode=0o700)
    out = subprocess.run(["gpg", "--homedir", str(home), "--with-colons", "--show-keys", str(key)],
                         check=True, capture_output=True, text=True).stdout
    primaries = [line.split(":")[9] for line, prev in zip(out.splitlines()[1:], out.splitlines())
                 if line.startswith("fpr:") and prev.startswith("pub:")]
    assert primaries == [pin]


# --- Pins ------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["any", "35BAA0B3", "35baa0b33e9eb396f59ca838c0ba5ce6dc6315a3"])
def test_pin_must_be_a_fingerprint(run, value):
    proc, _ = run("--os", "el", env={"AXONOPS_KEY_FINGERPRINT": value})
    assert_fails(proc, "AXONOPS_KEY_FINGERPRINT")


def test_pin_override_is_logged(run, keys):
    proc, _ = run("--os", "el")
    assert_passes(proc)
    assert "AXONOPS_KEY_FINGERPRINT is set from the environment to %s" % keys.fpr["axonops"] in proc.stdout


# --- Messages ----------------------------------------------------------------------------

@VERIFIERS
def test_bad_signature_shows_gpg_output(run, site, keys, verifier):
    site.write("maven/search-guard-tlstool-1.5.tar.gz.asc", keys.sign("searchguard", b"something else"))
    proc, _ = run("--os", "el", verifier=verifier)
    assert_fails(proc, "BAD signature", "search-guard-tlstool-1.5.tar.gz")
    # User IDs are not printed.
    assert "example.invalid" not in proc.stderr


def test_verifier_error_after_good_signature_fails(run, tmp_path):
    wrapper = tmp_path / "wrapper"
    wrapper.mkdir()
    (wrapper / "gpgv").write_text('#!/bin/sh\n"%s" "$@"\nexit 2\n' % shutil.which("gpgv"))
    (wrapper / "gpgv").chmod(0o755)
    proc, _ = run("--os", "el", path=str(wrapper) + os.pathsep + os.environ["PATH"])
    assert_fails(proc, "status 2")
    assert "not by the pinned key" not in proc.stderr


@pytest.mark.parametrize("target, error", [("el", "not in the AxonOps yum repository"),
                                           ("debian", "not in the AxonOps apt repository")])
def test_versions_are_data_not_code(run, target, error):
    proc, _ = run("--os", target, "--server-version", "9.1.0'\"")
    assert_fails(proc, error)
    assert "Traceback" not in proc.stderr


def test_release_without_binary_all_names_missing_packages(run, site, keys):
    indexes = {"main/binary-amd64/Packages": site.read(dists(site, "main/binary-amd64/Packages"))}
    release = site.apt_release(indexes)
    site.write(dists(site, "Release"), release)
    site.write(dists(site, "Release.gpg"), keys.sign("axonops", release))
    site.write(dists(site, "InRelease"), keys.sign("axonops", release, clear=True))
    proc, _ = run("--os", "debian")
    assert_fails(proc, "not in the AxonOps apt repository", site.versions["java-agent"])
    assert "Traceback" not in proc.stderr
