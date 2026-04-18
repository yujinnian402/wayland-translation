#!/usr/bin/env python3
import argparse
import json
import socket
import sys
from typing import Any, Dict


def _load_request(args) -> Dict[str, Any]:
    if args.request_file:
        with open(args.request_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    elif args.request:
        data = json.loads(args.request)
    else:
        data = {"command": "ping"}

    if not isinstance(data, dict):
        raise RuntimeError("request must be a JSON object")
    return data


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", required=True)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--request", default="")
    parser.add_argument("--request-file", default="")
    args = parser.parse_args()

    req = _load_request(args)
    payload = json.dumps(req, ensure_ascii=False).encode("utf-8")

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(max(0.1, float(args.timeout)))
        client.connect(args.socket)
        client.sendall(payload)
        client.shutdown(socket.SHUT_WR)

        chunks = []
        while True:
            part = client.recv(65536)
            if not part:
                break
            chunks.append(part)

    raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
    if not raw:
        raise RuntimeError("empty response from daemon")

    resp = json.loads(raw)
    print(json.dumps(resp, ensure_ascii=False))
    return 0 if bool(resp.get("ok")) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)
