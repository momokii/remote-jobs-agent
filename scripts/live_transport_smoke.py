"""Opt-in local TLS transport smoke for SMTP STARTTLS and HTTPS webhook HMAC.

Run: uv run python scripts/live_transport_smoke.py
Uses a local self-signed TLS certificate trusted via SSL_CERT_FILE and a local
resolver stub only to prove the default transports work end-to-end; never use
the resolver stub or RJA_ALLOW_PRIVATE_SMTP in production. No external network.
"""

import atexit
import datetime
import hashlib
import hmac
import http.server
import ipaddress
import json
import os
import shutil
import socket
import ssl
import tempfile
import threading
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from remote_jobs_agent.web.app import build_services
from remote_jobs_agent.web.config import Settings

tmp = Path(tempfile.mkdtemp(prefix="rja-transport-"))
atexit.register(lambda: shutil.rmtree(tmp, ignore_errors=True))
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
now = datetime.datetime.now(datetime.UTC)
cert = (
    x509.CertificateBuilder()
    .subject_name(subject)
    .issuer_name(issuer)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - datetime.timedelta(minutes=5))
    .not_valid_after(now + datetime.timedelta(days=1))
    .add_extension(
        x509.SubjectAlternativeName(
            [
                x509.DNSName("localhost"),
                x509.DNSName("hooks.localhost"),
                x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                x509.IPAddress(ipaddress.ip_address("::1")),
            ]
        ),
        critical=False,
    )
    .sign(key, hashes.SHA256())
)
cert_path = tmp / "cert.pem"
key_path = tmp / "key.pem"
cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
key_path.write_bytes(
    key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
)
ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ssl_ctx.load_cert_chain(cert_path, key_path)


class SMTPSink(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.messages = []

    def run(self):
        conn, _ = self.sock.accept()

        def send(line):
            conn.sendall((line + "\r\n").encode())

        send("220 localhost ESMTP")
        buf = b""
        while True:
            data = conn.recv(4096)
            if not data:
                break
            buf += data
            while b"\r\n" in buf:
                line, buf = buf.split(b"\r\n", 1)
                text = line.decode(errors="replace")
                upper = text.upper()
                if upper.startswith("EHLO"):
                    send("250-localhost")
                    send("250-STARTTLS")
                    send("250-AUTH PLAIN LOGIN")
                    send("250 OK")
                elif upper.startswith("HELO"):
                    send("250 localhost")
                elif upper.startswith("STARTTLS"):
                    send("220 Ready")
                    conn = ssl_ctx.wrap_socket(conn, server_side=True)
                elif upper.startswith("AUTH"):
                    send("235 Authentication successful")
                elif upper.startswith("MAIL FROM") or upper.startswith("RCPT TO"):
                    send("250 OK")
                elif upper.startswith("DATA"):
                    send("354 End with .")
                    body = b""
                    while b"\r\n.\r\n" not in body:
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        body += chunk
                    self.messages.append(body.split(b"\r\n.\r\n", 1)[0].decode(errors="replace"))
                    send("250 Queued")
                elif upper.startswith("QUIT"):
                    send("221 Bye")
                    conn.close()
                    return
                else:
                    send("250 OK")


smtp = SMTPSink()
smtp.start()

received = []


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("content-length", "0"))
        body = self.rfile.read(length)
        received.append((dict(self.headers), body))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


class V6HTTPServer(http.server.HTTPServer):
    address_family = socket.AF_INET6


web = V6HTTPServer(("::1", 0), Handler)
web.socket = ssl_ctx.wrap_socket(web.socket, server_side=True)
web_port = web.server_address[1]
threading.Thread(target=web.serve_forever, daemon=True).start()

os.environ["SSL_CERT_FILE"] = str(cert_path)
os.environ["RJA_ALLOW_PRIVATE_SMTP"] = "1"

services = build_services(Settings(data_dir=tmp / "data", scheduler_enabled=False))
owner = services.accounts.setup_owner(
    email="owner-transport@example.invalid",
    display_name="Transport",
    password="longpassword123",
    consent_accepted=True,
)
services.delivery._resolver = lambda host, port: [
    (2, 1, 6, "", ("127.0.0.1" if host == "localhost" else "93.184.216.34", port))
]
# Email: real smtplib STARTTLS against local TLS sink.
services.delivery.configure_channel(
    owner.id,
    "email",
    {
        "host": "localhost",
        "port": smtp.port,
        "username": "user",
        "password": "local-smtp-pass",
        "from_address": "sender@example.invalid",
        "to_address": "user@example.invalid",
        "security": "starttls",
    },
    enabled=True,
)
services.delivery.send_test(owner.id, "email")
assert len(smtp.messages) == 1 and "test digest" in smtp.messages[0], smtp.messages
print("EMAIL_SMTP_TLS_OK", len(smtp.messages), "message(s)")
# Webhook: real HTTPS POST with HMAC against local TLS sink.
secret = "webhook-secret-1234567890"
services.delivery.configure_channel(
    owner.id,
    "webhook",
    {
        "url": f"https://hooks.localhost:{web_port}/hook",
        "secret": secret,
    },
    enabled=True,
)
# After public config validation above, local smoke pins only the send connection
# to the local IPv6 TLS sink (production never overrides this resolution).
services.delivery._resolve_host_ips = lambda host, *, port, allow_private: ("::1",)
services.delivery.send_test(owner.id, "webhook")
assert len(received) == 1
headers, body = received[0]
signature = {k.lower(): v for k, v in headers.items()}.get("x-rja-signature")
expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
assert signature == expected, (signature, expected)
payload = json.loads(body)
assert payload.get("event") == "digest.test" and payload.get("test") is True
print("WEBHOOK_HTTPS_HMAC_OK", payload.get("event"), "signature=valid")
print("live_transport_smoke: PASS")
