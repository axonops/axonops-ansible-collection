#!/usr/bin/env python3
"""Connects to a TLS server with several client settings and prints the results as JSON.

usage: tls_check.py <host> <port> <bundle> <client-ca-alone>

The host is also the name that the server certificate must match.
"""
import json
import socket
import ssl
import sys


def connect(context, host, port):
    try:
        with socket.create_connection((host, port), timeout=10) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls:
                return {"ok": True, "version": tls.version(), "cipher": tls.cipher()[0], "error": ""}
    except ssl.SSLCertVerificationError as e:
        return {"ok": False, "version": "", "cipher": "", "error": "verify: " + str(e)}
    except (ssl.SSLError, OSError) as e:
        return {"ok": False, "version": "", "cipher": "", "error": "other: " + str(e)}


def default_context(cafile, partial_chain=None):
    """ssl.create_default_context, as in criterion 4 and 5."""
    context = ssl.create_default_context(cafile=cafile)
    if partial_chain is False and hasattr(ssl, "VERIFY_X509_PARTIAL_CHAIN"):
        context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    return context


def cqlsh_context(cafile):
    """The TLS settings of criterion 6."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile)
    return context


def main():
    host, port, bundle, client_ca = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    flag = getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", None)
    result = {
        "python": sys.version.split()[0],
        "openssl": ssl.OPENSSL_VERSION,
        # Python 3.13 and later set this flag in create_default_context.
        "partial_chain_default": bool(flag) and bool(ssl.create_default_context().verify_flags & flag),
        "bundle_default": connect(default_context(bundle), host, port),
        "client_ca_default": connect(default_context(client_ca), host, port),
        "client_ca_no_partial_chain": connect(default_context(client_ca, partial_chain=False), host, port),
        "cqlsh_bundle": connect(cqlsh_context(bundle), host, port),
        "cqlsh_client_ca": connect(cqlsh_context(client_ca), host, port),
    }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
