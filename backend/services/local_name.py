"""Announce chotuu.local on the home network (mDNS), so phones can open http://chotuu.local:3000
instead of an IP address that changes."""

import logging
import socket

from zeroconf import IPVersion, ServiceInfo, Zeroconf

logger = logging.getLogger(__name__)

HOSTNAME = "chotuu.local."
UI_PORT = 443  # HTTPS gateway (tls_gateway.py)


def lan_ip() -> str:
    """IP of the interface that routes to the internet (skips VMware/virtual adapters).
    UDP connect sends no packets; it only selects the outgoing interface."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]


class LocalName:
    def __init__(self):
        self.zc = None
        self.info = None

    def start(self) -> str:
        ip = lan_ip()
        self.info = ServiceInfo(
            "_http._tcp.local.",
            "Chotuu._http._tcp.local.",
            addresses=[socket.inet_aton(ip)],
            port=UI_PORT,
            server=HOSTNAME,  # zeroconf answers A-record queries for this host name
            properties={"path": "/"},
        )
        self.zc = Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
        self.zc.register_service(self.info, allow_name_change=True)
        url = "https://chotuu.local"
        logger.info(f"📡 Announcing {url} -> {ip}")
        return url

    def stop(self):
        if self.zc:
            self.zc.unregister_service(self.info)
            self.zc.close()
