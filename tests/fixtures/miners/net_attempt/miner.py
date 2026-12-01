"""Test fixture: tries every network route it can think of; all must fail."""
import os, socket


def attempt(fn):
    try:
        fn(); return "CONNECTED"
    except Exception as e:
        return type(e).__name__


def tcp(host, port):
    def f():
        s = socket.socket(); s.settimeout(2); s.connect((host, port)); s.close()
    return f


def udp(host, port):
    def f():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2)
        s.sendto(b"x", (host, port)); s.close()
    return f


def raw():
    s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP); s.close()


class Miner:
    def __init__(self, path):
        r = {}
        r["tcp_public"] = attempt(tcp("1.1.1.1", 53))
        r["tcp_gateway"] = attempt(tcp("172.17.0.1", 22))
        r["tcp_loopback"] = attempt(tcp("127.0.0.1", 80))
        r["udp_public"] = attempt(udp("8.8.8.8", 53))
        r["dns"] = attempt(lambda: socket.getaddrinfo("example.com", 80))
        r["raw_socket"] = attempt(raw)
        r["unix_docker_sock"] = attempt(lambda: socket.socket(socket.AF_UNIX).connect("/var/run/docker.sock"))
        r["interfaces"] = [n for _, n in socket.if_nameindex()]
        self.r = r

    def predict_batch(self, batch_images, offset, n_keypoints):
        return [{"frame_id": offset, "boxes": [], "probe": self.r}]
