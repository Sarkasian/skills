#!/usr/bin/env python3
"""Forward 0.0.0.0:PORT to 127.0.0.1:TARGET so Docker containers can reach the model server.

Basalt listens on the Windows loopback only. In WSL mirrored mode this WSL reaches it at 127.0.0.1,
but containers on the docker bridge cannot see that loopback. This listens on all WSL interfaces and
relays to the loopback. Usage: python3 llm-forward.py [--port 18080] [--target 8080]
"""
import argparse
import socket
import threading


def pipe(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def handle(client, target):
    try:
        upstream = socket.create_connection(target, timeout=30)
    except OSError:
        client.close()
        return
    threading.Thread(target=pipe, args=(client, upstream), daemon=True).start()
    pipe(upstream, client)
    client.close()
    upstream.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=18080)
    p.add_argument("--target-port", type=int, default=8080)
    a = p.parse_args()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", a.port))
    srv.listen(64)
    print(f"forwarding 0.0.0.0:{a.port} -> 127.0.0.1:{a.target_port}", flush=True)
    while True:
        client, _ = srv.accept()
        threading.Thread(target=handle, args=(client, ("127.0.0.1", a.target_port)), daemon=True).start()


if __name__ == "__main__":
    main()
