"""Fake SMTP server for invite acceptance tests (REQ-033, REQ-034; SPEC-005).

Accepts mail on the staging backend host and saves each message as a `.eml` file, so tests can
read the invite code. Standard library only:

    python3 server.py --port 2525 --mailbox /var/lib/anjtv-fake-smtp/mail --cert c.pem --key k.pem

- Offers STARTTLS with the given certificate and adds `X-Fake-Smtp-Tls: yes|no` to each message.
- Accepts any AUTH PLAIN/LOGIN (only after TLS).
- Refuses recipients at @smtp-reject.example with 550, to test failed sends.
"""

from __future__ import annotations

import argparse
import socketserver
import ssl
import time
import uuid
from pathlib import Path

REJECTED_DOMAIN = "@smtp-reject.example"


class Session(socketserver.StreamRequestHandler):
    server: Server

    def reply(self, line: str) -> None:
        self.wfile.write((line + "\r\n").encode())
        self.wfile.flush()

    def setup(self) -> None:
        super().setup()
        self.tls = False
        self.recipients: list[str] = []

    def handle(self) -> None:
        self.reply("220 fake-smtp ready")
        while line := self.rfile.readline():
            command = line.decode(errors="replace").strip()
            verb = command.split(" ", 1)[0].upper()
            if verb in ("EHLO", "HELO"):
                extensions = ["250-fake-smtp", "250-AUTH PLAIN LOGIN"] if self.tls else ["250-fake-smtp", "250-STARTTLS"]
                for extension in extensions:
                    self.reply(extension)
                self.reply("250 8BITMIME")
            elif verb == "STARTTLS" and not self.tls:
                self.reply("220 go ahead")
                self.connection = self.server.context.wrap_socket(self.connection, server_side=True)
                self.rfile, self.wfile = self.connection.makefile("rb"), self.connection.makefile("wb")
                self.tls = True
            elif verb == "AUTH":
                self._auth(command)
            elif verb == "MAIL":
                self.recipients = []
                self.reply("250 ok")
            elif verb == "RCPT":
                address = command.split(":", 1)[-1].strip().strip("<>")
                if address.lower().endswith(REJECTED_DOMAIN):
                    self.reply("550 recipient refused (fake-smtp test domain)")
                else:
                    self.recipients.append(address)
                    self.reply("250 ok")
            elif verb == "DATA":
                self._data()
            elif verb == "RSET":
                self.recipients = []
                self.reply("250 ok")
            elif verb == "NOOP":
                self.reply("250 ok")
            elif verb == "QUIT":
                self.reply("221 bye")
                return
            else:
                self.reply("502 not implemented")

    def _auth(self, command: str) -> None:
        parts = command.split()
        if len(parts) >= 2 and parts[1].upper() == "LOGIN":
            for prompt in ("334 VXNlcm5hbWU6", "334 UGFzc3dvcmQ6"):
                self.reply(prompt)
                self.rfile.readline()
        elif len(parts) == 2:  # AUTH PLAIN with the credentials on the next line
            self.reply("334 ")
            self.rfile.readline()
        self.reply("235 accepted")

    def _data(self) -> None:
        if not self.recipients:
            self.reply("554 no valid recipients")
            return
        self.reply("354 end with .")
        lines = []
        while (line := self.rfile.readline()) not in (b".\r\n", b".\n", b""):
            lines.append(line[1:] if line.startswith(b"..") else line)
        header = f"X-Fake-Smtp-Tls: {'yes' if self.tls else 'no'}\r\n".encode()
        name = f"{time.time_ns()}-{uuid.uuid4().hex[:8]}.eml"
        path = self.server.mailbox / name
        path.write_bytes(header + b"".join(lines))
        path.chmod(0o644)
        self.reply("250 queued as " + name)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, port: int, mailbox: Path, context: ssl.SSLContext):
        self.mailbox, self.context = mailbox, context
        super().__init__(("127.0.0.1", port), Session)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=2525)
    parser.add_argument("--mailbox", type=Path, required=True)
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    args = parser.parse_args()
    args.mailbox.mkdir(parents=True, exist_ok=True)
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(args.cert, args.key)
    Server(args.port, args.mailbox, context).serve_forever()


if __name__ == "__main__":
    main()
