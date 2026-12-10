"""Path computation, fast-failover detours, and OpenFlow table compilation.

The same functions drive the emulator and the real Ryu/os-ken controller.
"""
import networkx as nx

from .topology import HOST_PORT, HOSTS, port_to, switch_of
from .traffic import CLASSES


def shortest(G, src, dst, weight="delay"):
    if src not in G or dst not in G:
        return None
    if src == dst:
        return [src]
    try:
        return nx.shortest_path(G, src, dst, weight=weight)
    except nx.NetworkXNoPath:
        return None


def detours(G, path, weight="delay"):
    """Local protection paths, one per hop.

    For hop path[i] -> path[i+1], compute a path from path[i] to the destination
    that avoids that link and (unless it is the destination) the next switch,
    so it survives both a link cut and a whole-switch failure. These become the
    backup buckets of OpenFlow fast-failover groups.
    """
    out, dst = {}, path[-1]
    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        H = G.copy()
        if H.has_edge(u, v):
            H.remove_edge(u, v)
        if v != dst and v in H:
            H.remove_node(v)
        d = shortest(H, u, dst, weight)
        if d:
            out[i] = d
    return out


def _entry(spec, in_port, actions, priority, role):
    return {
        "priority": priority,
        "match": {"in_port": in_port, "eth_type": "0x0800",
                  "ipv4_src": HOSTS[spec.src]["ip"], "ipv4_dst": HOSTS[spec.dst]["ip"]},
        "actions": actions,
        "flow": spec.id,
        "role": role,
    }


def compile_tables(assignments, fast_failover=True, qos=True):
    """Turn per-flow paths into per-switch flow entries and group entries.

    assignments: iterable of (FlowSpec, switch_path, detours_dict).
    Returns {switch: {"flows": [...], "groups": [...]}}.
    Detour entries match on in_port so they never collide with primary entries.
    """
    tables, seen = {}, set()

    def table(s):
        return tables.setdefault(s, {"flows": [], "groups": []})

    def add(s, entry):
        key = (s, entry["match"]["in_port"], entry["match"]["ipv4_src"], entry["match"]["ipv4_dst"])
        if key in seen:
            return
        seen.add(key)
        table(s)["flows"].append(entry)

    for num, (spec, path, dets) in enumerate(assignments, start=1):
        if not path:
            continue
        q = ["set_queue:%d" % CLASSES[spec.cls]["queue"]] if qos else []
        last = len(path) - 1
        for i, s in enumerate(path):
            in_port = HOST_PORT if i == 0 else port_to(s, path[i - 1])
            if i == last:
                add(s, _entry(spec, in_port, q + ["output:%d" % HOST_PORT], 100, "primary"))
                continue
            out = port_to(s, path[i + 1])
            if fast_failover and dets and i in dets:
                d = dets[i]
                backup = port_to(s, d[1]) if len(d) > 1 else HOST_PORT
                gid = num
                table(s)["groups"].append({
                    "group_id": gid, "type": "fast-failover", "flow": spec.id,
                    "buckets": [{"watch_port": out, "actions": ["output:%d" % out]},
                                {"watch_port": backup, "actions": ["output:%d" % backup]}],
                })
                add(s, _entry(spec, in_port, q + ["group:%d" % gid], 100, "primary"))
                # entries that carry the detour onward
                for j in range(1, len(d)):
                    sj = d[j]
                    pin = port_to(sj, d[j - 1])
                    pout = HOST_PORT if j == len(d) - 1 else port_to(sj, d[j + 1])
                    add(sj, _entry(spec, pin, q + ["output:%d" % pout], 110, "detour"))
            else:
                add(s, _entry(spec, in_port, q + ["output:%d" % out], 100, "primary"))
    return tables


def host_path(spec, switch_path):
    return [spec.src] + list(switch_path) + [spec.dst] if switch_path else []


def endpoints(spec):
    return switch_of(spec.src), switch_of(spec.dst)
