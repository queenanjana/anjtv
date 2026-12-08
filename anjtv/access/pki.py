"""The anjtv device CA for the optional mutual TLS listener (REQ-024).

Everything lives in the folder that holds `ANJTV_CLIENT_CA_FILE` (e.g. /var/lib/anjtv/pki), owned
by the `anjtv` user: the CA, the listener's server certificate, OpenSSL's CA database and the
certificate revocation list (CRL) that the listener reloads on every change. Certificates are made
with the `openssl` command (Debian package), so no Python crypto library is needed.
"""

from __future__ import annotations

import ipaddress
import os
import re
import subprocess
from pathlib import Path

from anjtv.settings import SettingsError

CA_DAYS = 3650
CERT_DAYS = 825
CRL_DAYS = 3650
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

OPENSSL_CNF = """\
[ca]
default_ca = anjtv_ca

[anjtv_ca]
dir = {dir}
database = $dir/index.txt
serial = $dir/serial
crlnumber = $dir/crlnumber
new_certs_dir = $dir/newcerts
certificate = $dir/ca.crt
private_key = $dir/ca.key
default_md = sha256
default_days = {cert_days}
default_crl_days = {crl_days}
policy = anjtv_policy
unique_subject = no
copy_extensions = none

[anjtv_policy]
commonName = supplied

[client_ext]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = clientAuth

[server_ext]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = @server_names

[server_names]
{server_names}
"""


class Pki:
    """Paths and openssl calls for one CA folder."""

    def __init__(self, ca_file: str | Path):
        self.ca_crt = Path(ca_file)
        self.dir = self.ca_crt.parent
        self.ca_key = self.dir / "ca.key"
        self.crl = self.dir / "crl.pem"
        self.server_crt = self.dir / "server.crt"
        self.server_key = self.dir / "server.key"
        self.index = self.dir / "index.txt"

    def _openssl(self, *args: str) -> str:
        result = subprocess.run(
            ["openssl", *args], capture_output=True, text=True, check=False, timeout=60
        )
        if result.returncode != 0:
            raise SettingsError(f"openssl {args[0]} failed: {result.stderr.strip()}")
        return result.stdout

    def _write_cnf(self, server_ip: str = "127.0.0.1") -> Path:
        names = ["DNS.1 = localhost", "IP.1 = 127.0.0.1"]
        if server_ip != "127.0.0.1":
            names.append(f"IP.2 = {server_ip}")
        cnf = self.dir / "openssl.cnf"
        cnf.write_text(
            OPENSSL_CNF.format(
                dir=self.dir,
                cert_days=CERT_DAYS,
                crl_days=CRL_DAYS,
                server_names="\n".join(names),
            ),
            encoding="utf-8",
        )
        return cnf

    def ensure_ca(self) -> None:
        """Create the CA, its database and an empty CRL if they don't exist yet."""
        self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        (self.dir / "newcerts").mkdir(mode=0o700, exist_ok=True)
        cnf = self._write_cnf()
        if not self.ca_crt.exists():
            old = os.umask(0o077)
            try:
                self._openssl(
                    "req",
                    "-x509",
                    "-newkey",
                    "ec",
                    "-pkeyopt",
                    "ec_paramgen_curve:P-256",
                    "-nodes",
                    "-keyout",
                    str(self.ca_key),
                    "-out",
                    str(self.ca_crt),
                    "-days",
                    str(CA_DAYS),
                    "-subj",
                    "/CN=anjtv device CA",
                    "-addext",
                    "basicConstraints=critical,CA:TRUE",
                    "-addext",
                    "keyUsage=critical,keyCertSign,cRLSign",
                )
            finally:
                os.umask(old)
        if not self.index.exists():
            self.index.touch(mode=0o600)
            (self.dir / "serial").write_text(os.urandom(8).hex().upper() + "\n")
            (self.dir / "crlnumber").write_text("01\n")
        if not self.crl.exists():
            self.update_crl(cnf)

    def update_crl(self, cnf: Path | None = None) -> None:
        """Rewrite the CRL atomically, so the listener never reads half a file."""
        cnf = cnf or self._write_cnf()
        tmp = self.crl.with_suffix(".tmp")
        self._openssl("ca", "-batch", "-config", str(cnf), "-gencrl", "-out", str(tmp))
        tmp.replace(self.crl)

    def sign(
        self, csr: Path, out: Path, extensions: str, server_ip: str = "127.0.0.1"
    ) -> None:
        cnf = self._write_cnf(server_ip)
        self._openssl(
            "ca",
            "-batch",
            "-notext",
            "-config",
            str(cnf),
            "-extensions",
            extensions,
            "-in",
            str(csr),
            "-out",
            str(out),
        )

    def new_key_and_csr(self, key: Path, csr: Path, common_name: str) -> None:
        old = os.umask(0o077)
        try:
            self._openssl(
                "req",
                "-new",
                "-newkey",
                "ec",
                "-pkeyopt",
                "ec_paramgen_curve:P-256",
                "-nodes",
                "-keyout",
                str(key),
                "-out",
                str(csr),
                "-subj",
                f"/CN={common_name}",
            )
        finally:
            os.umask(old)

    def ensure_server_cert(self, server_ip: str) -> None:
        """Issue the listener's certificate (CA-signed, valid for `server_ip`) if it's missing or
        doesn't name that address."""
        self.ensure_ca()
        ipaddress.ip_address(server_ip)
        if self.server_crt.exists() and self.server_key.exists():
            text = self._openssl(
                "x509", "-in", str(self.server_crt), "-noout", "-ext", "subjectAltName"
            )
            if f"IP Address:{server_ip}" in text or (
                server_ip == "127.0.0.1" and "127.0.0.1" in text
            ):
                return
        csr = self.dir / "server.csr"
        self.new_key_and_csr(self.server_key, csr, "anjtv mTLS listener")
        self.sign(csr, self.server_crt, "server_ext", server_ip)
        csr.unlink()

    def valid_serials(self, common_name: str) -> list[str]:
        """Serials of unrevoked, unexpired certificates issued to `common_name`."""
        if not self.index.exists():
            return []
        serials = []
        for line in self.index.read_text(encoding="utf-8").splitlines():
            fields = line.split("\t")
            if (
                len(fields) == 6
                and fields[0] == "V"
                and fields[5] == f"/CN={common_name}"
            ):
                serials.append(fields[3])
        return serials

    def issue(self, name: str, out_dir: Path) -> tuple[Path, Path]:
        """Create a client key and CA-signed certificate for device `name` in `out_dir`.

        OpenSSL keeps a copy in `newcerts/` and its index, so it can be revoked by name later.
        """
        check_name(name)
        self.ensure_ca()
        out_dir.mkdir(parents=True, exist_ok=True)
        key, crt, csr = (
            out_dir / f"{name}.key",
            out_dir / f"{name}.crt",
            out_dir / f"{name}.csr",
        )
        self.new_key_and_csr(key, csr, name)
        try:
            self.sign(csr, crt, "client_ext")
        finally:
            csr.unlink(missing_ok=True)
        (out_dir / "ca.crt").write_bytes(self.ca_crt.read_bytes())
        return crt, key

    def revoke(self, name: str) -> int:
        """Revoke every valid certificate issued to `name` and publish the CRL; returns the count."""
        check_name(name)
        serials = self.valid_serials(name)
        cnf = self._write_cnf()
        for serial in serials:
            self._openssl(
                "ca",
                "-batch",
                "-config",
                str(cnf),
                "-revoke",
                str(self.dir / "newcerts" / f"{serial}.pem"),
            )
        if serials:
            self.update_crl(cnf)
        return len(serials)


def check_name(name: str) -> None:
    if not NAME_PATTERN.match(name):
        raise SettingsError(
            f"device name {name!r}: use 1-64 letters, digits, '.', '_' or '-'"
        )
