"""Shared network specification.

One source of truth for the switches, hosts, links and OpenFlow port numbers.
The Mininet script, the Ryu/os-ken controller and the emulator all import it,
so the port numbers the controller programs are exactly the ones Mininet creates.

Topology: a "wheel" - eight edge switches on a ring (100 Mbps, 5 ms) plus a
central core switch s5 with a spoke to every ring switch (200 Mbps, 2 ms).
Normal traffic prefers the fast core; when a disaster takes the core out,
everything must survive on the ring.
"""

SWITCHES = {
    "s1": {"dpid": 1, "label": "North-West", "x": 230, "y": 140},
    "s2": {"dpid": 2, "label": "North", "x": 500, "y": 95},
    "s3": {"dpid": 3, "label": "North-East", "x": 770, "y": 140},
    "s4": {"dpid": 4, "label": "West", "x": 165, "y": 320},
    "s5": {"dpid": 5, "label": "Central core", "x": 500, "y": 320},
    "s6": {"dpid": 6, "label": "East", "x": 835, "y": 320},
    "s7": {"dpid": 7, "label": "South-West", "x": 230, "y": 500},
    "s8": {"dpid": 8, "label": "South", "x": 500, "y": 545},
    "s9": {"dpid": 9, "label": "South-East", "x": 770, "y": 500},
}

# Each host hangs off one switch on port 1.
HOSTS = {
    "ctrl":   {"label": "Control Room",  "ip": "10.0.0.1", "switch": "s1", "x": 95,  "y": 60},
    "hospA":  {"label": "Hospital A",    "ip": "10.0.0.2", "switch": "s3", "x": 905, "y": 60},
    "hospB":  {"label": "Hospital B",    "ip": "10.0.0.3", "switch": "s7", "x": 95,  "y": 590},
    "fire":   {"label": "Fire Station",  "ip": "10.0.0.4", "switch": "s4", "x": 60,  "y": 235},
    "relief": {"label": "Relief Camp",   "ip": "10.0.0.5", "switch": "s9", "x": 905, "y": 590},
    "dc":     {"label": "Data Center",   "ip": "10.0.0.6", "switch": "s6", "x": 940, "y": 235},
    "res":    {"label": "Residential",   "ip": "10.0.0.7", "switch": "s8", "x": 500, "y": 615},
}
for _i, (_h, _spec) in enumerate(HOSTS.items(), start=1):
    _spec["mac"] = "00:00:00:00:00:%02x" % _i

RING_BW, RING_DELAY = 100, 5      # Mbps, ms
SPOKE_BW, SPOKE_DELAY = 200, 2

_RING = ["s1", "s2", "s3", "s6", "s9", "s8", "s7", "s4"]

# (a, b, bandwidth Mbps, one-way delay ms, kind). Order fixes port numbers.
LINKS = []
for _i in range(len(_RING)):
    LINKS.append((_RING[_i], _RING[(_i + 1) % len(_RING)], RING_BW, RING_DELAY, "ring"))
for _s in _RING:
    LINKS.append((_s, "s5", SPOKE_BW, SPOKE_DELAY, "spoke"))

HOST_PORT = 1


def link_id(a, b):
    return "-".join(sorted((a, b), key=lambda s: int(s[1:])))


def _assign_ports():
    ports, nxt = {}, {s: 2 for s in SWITCHES}
    for a, b, *_ in LINKS:
        ports[(a, b)] = nxt[a]
        nxt[a] += 1
        ports[(b, a)] = nxt[b]
        nxt[b] += 1
    return ports


PORTS = _assign_ports()                      # (switch, neighbour) -> port on switch
_NEIGHBOUR_ON_PORT = {(s, p): n for (s, n), p in PORTS.items()}
DPID_TO_SWITCH = {v["dpid"]: k for k, v in SWITCHES.items()}
IP_TO_HOST = {v["ip"]: k for k, v in HOSTS.items()}


def port_to(switch, neighbour):
    return PORTS[(switch, neighbour)]


def neighbour_on_port(switch, port):
    return _NEIGHBOUR_ON_PORT.get((switch, port))


def switch_of(host):
    return HOSTS[host]["switch"]


def hosts_on(switch):
    return [h for h, v in HOSTS.items() if v["switch"] == switch]
