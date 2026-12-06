"""Network helpers shared by the hub link and the Cast player."""

from __future__ import annotations

import socket

_zeroconf = None


def lan_ip(toward: str = "192.0.2.1") -> str:
    """This machine's address on the network that reaches `toward` (default: the main network).

    Opens no connection and sends nothing: it only asks the system which address it would use.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((toward, 9))
        return s.getsockname()[0]
    finally:
        s.close()


def shared_zeroconf():
    """One multicast listener for the whole app, on the main network only.

    A machine running many containers has dozens of network interfaces; joining multicast
    on all of them runs into the kernel's membership limit and can leave the real one out.
    """
    global _zeroconf
    if _zeroconf is not None and getattr(_zeroconf, "done", False):
        _zeroconf = None                # something closed it: start a new one
    if _zeroconf is None:
        from zeroconf import IPVersion, Zeroconf

        try:
            _zeroconf = Zeroconf(interfaces=[lan_ip()], ip_version=IPVersion.V4Only)
        except OSError:
            _zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
    return _zeroconf
