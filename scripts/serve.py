"""Local HTTPS server. No cloud service, CA installation or network discovery."""

import argparse
import asyncio
import ipaddress
import os
import socket
import subprocess
import sys
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path

import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import DATA, load
from app.main import create_app
from app.monitor import create_monitor


class LocalServer(uvicorn.Server):
    # Only the primary HTTPS server handles OS signals.
    def capture_signals(self):
        return nullcontext()


async def run_services(server, sockets, monitor, local_socket, open_page=False):
    if not monitor:
        return await server.serve(sockets=sockets)
    local = asyncio.create_task(monitor.serve(sockets=[local_socket]))

    async def show():
        while not (server.started and monitor.started):
            if server.should_exit or local.done():
                return
            await asyncio.sleep(0.05)
        url = f"http://127.0.0.1:{local_socket.getsockname()[1]}/"
        await asyncio.to_thread(subprocess.run, ["/usr/bin/open", url], timeout=8)

    browser = asyncio.create_task(show()) if open_page else None
    try:
        await server.serve(sockets=sockets)
    finally:
        monitor.should_exit = True
        await local
        if browser:
            browser.cancel()
            await asyncio.gather(browser, return_exceptions=True)


def certificates(folder, address):
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    cert, key, ca = (folder / name for name in ("server.pem", "server.key", "龙虾脑本机连接.cer"))
    time = datetime.now(UTC)
    if cert.exists() and key.exists() and ca.exists():
        old = x509.load_pem_x509_certificate(cert.read_bytes())
        if old.not_valid_after_utc > time + timedelta(
            days=1
        ) and address in old.extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        ).value.get_values_for_type(x509.IPAddress):
            return cert, key, ca

    def issue(subject, owner, public, signer, is_ca):
        builder = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(owner)
            .public_key(public)
            .serial_number(x509.random_serial_number())
            .not_valid_before(time - timedelta(minutes=5))
            .not_valid_after(time + timedelta(days=30 if is_ca else 29))
            .add_extension(
                x509.BasicConstraints(ca=is_ca, path_length=0 if is_ca else None), critical=True
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public), critical=False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
                critical=False,
            )
            .add_extension(
                x509.KeyUsage(True, False, False, False, False, is_ca, is_ca, False, False),
                critical=True,
            )
        )
        if not is_ca:
            builder = builder.add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
            )
            builder = builder.add_extension(
                x509.SubjectAlternativeName(
                    [x509.DNSName("localhost")]
                    + [
                        x509.IPAddress(ip)
                        for ip in set([address, ipaddress.ip_address("127.0.0.1")])
                    ]
                ),
                critical=False,
            )
        return builder.sign(signer, hashes.SHA256())

    # The signing key is never written out. Only one server certificate is issued.
    ca_key = ec.generate_private_key(ec.SECP256R1())
    leaf = ec.generate_private_key(ec.SECP256R1())
    root = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "LongXiaNao Local Demo")])
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(address))])
    pub = issue(root, root, ca_key.public_key(), ca_key, True)
    site = issue(subject, root, leaf.public_key(), ca_key, False)
    key.write_bytes(
        leaf.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key.chmod(0o600)
    cert.write_bytes(site.public_bytes(serialization.Encoding.PEM))
    ca.write_bytes(pub.public_bytes(serialization.Encoding.DER))
    (folder / "ca.pem").write_bytes(pub.public_bytes(serialization.Encoding.PEM))
    return cert, key, ca


def lan_ip():
    networks = [ipaddress.ip_network(x) for x in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")]
    for iface in ("en0", "en1", "en2", "en3", "en4", "en5", "en6", "en7"):
        res = subprocess.run(
            ["/usr/sbin/ipconfig", "getifaddr", iface], capture_output=True, text=True
        )
        if res.returncode == 0:
            ip = ipaddress.ip_address(res.stdout.strip())
            if any(ip in net for net in networks):
                return ip
    raise SystemExit("未找到可用的本机局域网地址，请连接可信 Wi-Fi 后重新启动。")


def info(s):
    # Supply the code only on a private pipe, never in a command line or terminal output.
    dialog = """
    ObjC.import("Foundation");
    const raw = $.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
    const value = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(raw, $.NSUTF8StringEncoding));
    const app = Application.currentApplication();
    app.includeStandardAdditions = true;
    app.displayDialog("仅在可信设备的龙虾脑网页输入，切勿转发。\\n\\n" + value,
        {withTitle:"龙虾脑 · 本机邀请码",buttons:["关闭"],defaultButton:1,givingUpAfter:45});
    """
    result = subprocess.run(
        ["/usr/bin/osascript", "-l", "JavaScript", "-e", dialog],
        input=s.invite.encode(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode:
        raise SystemExit("未能在本机显示邀请码，请解锁 Mac 后重试。")


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("--lan", action="store_true")
    p.add_argument("--open", action="store_true")
    p.add_argument("--invite", action="store_true")
    p.add_argument("--port", type=int, default=8443)
    args = p.parse_args()
    if args.invite:
        return info(load())
    if not (ROOT / "frontend/.next/site/index.html").is_file():
        raise SystemExit("请先运行安装脚本。")
    ip = lan_ip() if args.lan else ipaddress.ip_address("127.0.0.1")
    host = str(ip)
    port = args.port
    addresses = [host] if ip.is_loopback else [host, "127.0.0.1"]
    sockets = []
    for addr in addresses:
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((addr, port))
        except OSError:
            raise SystemExit(f"无法绑定端口 {port}，请检查是否已经启动。")
        sockets.append(sock)
    s = load(hosts=tuple(f"{h}:{port}" for h in [*addresses, "localhost"]))
    cert, key, ca = certificates(DATA / ("lan-tls" if args.lan else "local-tls"), ip)
    url = f"https://{ip}:{port}"
    phone = create_app(s)
    server = uvicorn.Server(
        uvicorn.Config(
            phone,
            ssl_keyfile=str(key),
            ssl_certfile=str(cert),
            access_log=False,
            proxy_headers=False,
            log_level="warning",
            server_header=False,
        )
    )
    local_socket = monitor = None
    if args.lan:
        local_socket = socket.socket()
        local_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            local_socket.bind(("127.0.0.1", port + 1))
        except OSError:
            raise SystemExit("连接看板端口已被占用。")
        root = x509.load_der_x509_certificate(ca.read_bytes())
        fingerprint = root.fingerprint(hashes.SHA256()).hex(":").upper()
        monitor = LocalServer(
            uvicorn.Config(
                create_monitor(phone.state, url, port + 1, fingerprint),
                access_log=False,
                proxy_headers=False,
                log_level="warning",
                server_header=False,
            )
        )
        print(f"龙虾脑连接看板 http://127.0.0.1:{port + 1}/", flush=True)
    else:
        print("龙虾脑", url, flush=True)
    try:
        asyncio.run(run_services(server, sockets, monitor, local_socket, args.open))
    except KeyboardInterrupt:
        # Uvicorn replays a terminal SIGINT after graceful shutdown.
        print("\n龙虾脑服务已停止。")
    finally:
        if local_socket:
            local_socket.close()
        for sock in sockets:
            sock.close()


if __name__ == "__main__":
    main()
