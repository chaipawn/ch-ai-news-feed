from ipaddress import IPv4Network, IPv6Network, ip_address

_GLOBAL_UNICAST_IPV6 = IPv6Network("2000::/3")
_6TO4_RELAY = IPv4Network("192.88.99.0/24")


def is_public(address: str) -> bool:
    ip = ip_address(address)
    if not ip.is_global or ip.is_multicast:
        return False
    if ip.version == 4:
        return ip not in _6TO4_RELAY
    return ip in _GLOBAL_UNICAST_IPV6
