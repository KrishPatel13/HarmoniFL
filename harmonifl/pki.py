"""Certificates for mutual TLS between hospital nodes and the coordinator (`harmonifl pki init`).

A local certificate authority (CA) signs a server certificate for every hospital node and one client
certificate for the coordinator. A node started with `--tls-*` accepts only client certificates this CA
signed for client authentication, and only the coordinator's is; the coordinator accepts only node
certificates this CA signed for the host it dialled. So nobody without the coordinator's key can call a
node, not even another hospital with its own certificate, and nobody without a node key can pose as a node.
Each node certificate names its hospital (common name `hospital-<id>`), and the coordinator accepts a node
only as that hospital (`coordinator.load_nodes`), so one node's key can't pose as another hospital.

The CA's private key exists only while `init` runs: every certificate is issued in one go and the key is
never written, so nobody can issue another certificate later. Adding a hospital means a new `init` and new
certificates for everyone. Private keys are written unencrypted, readable only by their owner. For this
one-machine demo the CA makes every key itself; in a real network each hospital would make its own key and
send a certificate signing request.
"""
from __future__ import annotations

import datetime
import ipaddress
import os
import pathlib

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

DAYS = 365
HOSTS = ("localhost", "127.0.0.1")


def _host(h: str) -> x509.GeneralName:
    try:
        return x509.IPAddress(ipaddress.ip_address(h))
    except ValueError:
        return x509.DNSName(h)


def _cert(cn: str, key, ca_key, ca: x509.Certificate | None = None, usage=None, hosts=()) -> x509.Certificate:
    """The CA's own certificate when `ca` is None, else a certificate signed by it for one `usage`."""
    now = datetime.datetime.now(datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "HarmoniFL network"),
                      x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    is_ca = ca is None
    b = (x509.CertificateBuilder().subject_name(name).issuer_name(name if is_ca else ca.subject)
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(minutes=5)).not_valid_after(now + datetime.timedelta(days=DAYS))
         .add_extension(x509.BasicConstraints(ca=is_ca, path_length=0 if is_ca else None), critical=True)
         .add_extension(x509.KeyUsage(digital_signature=not is_ca, content_commitment=False, key_encipherment=False,
                                      data_encipherment=False, key_agreement=False, key_cert_sign=is_ca,
                                      crl_sign=is_ca, encipher_only=False, decipher_only=False), critical=True)
         .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False))
    if not is_ca:
        b = (b.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
             .add_extension(x509.ExtendedKeyUsage([usage]), critical=False))
    if hosts:
        b = b.add_extension(x509.SubjectAlternativeName([_host(h) for h in hosts]), critical=False)
    return b.sign(ca_key, hashes.SHA256())


def hospital_named(peercert: dict) -> int | None:
    """The hospital a node certificate from `init` is for, from `ssl`'s decoded peer certificate; None for any other."""
    names = dict(attr for rdn in peercert.get("subject", ()) for attr in rdn)
    kind, _, h = names.get("commonName", "").partition("-")
    return int(h) if kind == "hospital" and h.isdigit() else None


def _save(out: pathlib.Path, stem: str, key, cert: x509.Certificate) -> None:
    fd = os.open(out / f"{stem}.key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # owner only, never overwritten
    with os.fdopen(fd, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    (out / f"{stem}.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def init(out: str | pathlib.Path, hospital_ids: list[int], hosts: tuple[str, ...] = HOSTS) -> None:
    """Write OUT/ca.pem, OUT/hospital-<id>.pem/.key for every hospital and OUT/coordinator.pem/.key."""
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "ca.pem").exists():
        raise SystemExit(f"{out} already holds a CA; use a new directory")
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = _cert("HarmoniFL network CA", ca_key, ca_key)
    for h in hospital_ids:
        key = ec.generate_private_key(ec.SECP256R1())
        _save(out, f"hospital-{h}", key, _cert(f"hospital-{h}", key, ca_key, ca, ExtendedKeyUsageOID.SERVER_AUTH, hosts))
    key = ec.generate_private_key(ec.SECP256R1())
    _save(out, "coordinator", key, _cert("coordinator", key, ca_key, ca, ExtendedKeyUsageOID.CLIENT_AUTH))
    (out / "ca.pem").write_bytes(ca.public_bytes(serialization.Encoding.PEM))
