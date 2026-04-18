#!/usr/bin/env python3
import argparse
import importlib.util
import json
import os
import socket
import sys
import time
import traceback
from typing import Any, Dict


def _load_renderer(renderer_path: str):
    spec = importlib.util.spec_from_file_location("quicktranslate_ocr_renderer", renderer_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load renderer module: {renderer_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build_pipeline_kwargs(req: Dict[str, Any]) -> Dict[str, Any]:
    required = [
        "input_image",
        "output_image",
        "source_text_output",
        "translated_text_output",
        "runner",
    ]
    for key in required:
        if not req.get(key):
            raise RuntimeError(f"missing required field: {key}")

    return {
        "input_image": req["input_image"],
        "output_image": req["output_image"],
        "source_text_output": req["source_text_output"],
        "translated_text_output": req["translated_text_output"],
        "runner": req["runner"],
        "backend": req.get("backend", "auto"),
        "ocr_lang": req.get("ocr_lang", "eng"),
        "paddle_lang": req.get("paddle_lang", ""),
        "paddle_ocr_version": req.get("paddle_ocr_version", "PP-OCRv4"),
        "ocr_psm": str(req.get("ocr_psm", "6")),
        "ocr_scale": int(req.get("ocr_scale", 2)),
        "conf_threshold": float(req.get("conf_threshold", 35.0)),
        "min_chars": int(req.get("min_chars", 2)),
        "padding": int(req.get("padding", 2)),
        "min_box_width": int(req.get("min_box_width", 24)),
        "min_box_height": int(req.get("min_box_height", 12)),
        "min_segment_chars": int(req.get("min_segment_chars", 3)),
        "max_words_per_segment": int(req.get("max_words_per_segment", 8)),
        "dedupe_overlap": float(req.get("dedupe_overlap", 0.72)),
        "inpaint_radius": int(req.get("inpaint_radius", 3)),
    }


def _apply_runtime_env(req: Dict[str, Any]) -> None:
    env = req.get("env") or {}
    if not isinstance(env, dict):
        return

    allow = {
        "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK",
        "PADDLE_PDX_MODEL_SOURCE",
        "PADDLE_PDX_CACHE_HOME",
        "MODELSCOPE_CACHE",
        "HF_HOME",
        "XDG_CACHE_HOME",
    }
    for key, value in env.items():
        if key in allow and isinstance(value, str):
            os.environ[key] = value


def _handle_request(renderer, req: Dict[str, Any]) -> Dict[str, Any]:
    command = str(req.get("command", "")).strip().lower()
    if command == "ping":
        return {"ok": True, "message": "pong", "pid": os.getpid()}
    if command == "shutdown":
        return {"ok": True, "message": "shutdown"}

    _apply_runtime_env(req)
    kwargs = _build_pipeline_kwargs(req)
    result = renderer.run_pipeline(**kwargs)
    return {"ok": True, "result": result}


def _recv_all(conn: socket.socket, max_bytes: int) -> bytes:
    chunks = []
    total = 0
    while True:
        data = conn.recv(65536)
        if not data:
            break
        chunks.append(data)
        total += len(data)
        if total > max_bytes:
            raise RuntimeError(f"request too large (> {max_bytes} bytes)")
    return b"".join(chunks)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", required=True)
    parser.add_argument("--renderer", required=True)
    parser.add_argument("--idle-seconds", type=int, default=900)
    parser.add_argument("--max-request-bytes", type=int, default=512 * 1024)
    args = parser.parse_args()

    renderer = _load_renderer(args.renderer)
    sock_path = args.socket
    idle_seconds = max(0, int(args.idle_seconds))

    os.makedirs(os.path.dirname(sock_path) or ".", exist_ok=True)
    if os.path.exists(sock_path):
        try:
            os.unlink(sock_path)
        except OSError:
            pass

    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(sock_path)
        os.chmod(sock_path, 0o600)
        server.listen(16)
        server.settimeout(1.0)
        last_activity = time.time()
        print(f"[quicktranslate-ocr-daemon] listening on {sock_path}", flush=True)

        while True:
            if idle_seconds > 0 and time.time() - last_activity > idle_seconds:
                print("[quicktranslate-ocr-daemon] idle timeout reached, exiting", flush=True)
                return 0

            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue

            with conn:
                req: Dict[str, Any] = {}
                try:
                    raw = _recv_all(conn, args.max_request_bytes)
                    if not raw:
                        continue
                    req = json.loads(raw.decode("utf-8", errors="replace"))
                    if not isinstance(req, dict):
                        raise RuntimeError("request must be a JSON object")
                    resp = _handle_request(renderer, req)
                except Exception as e:
                    resp = {"ok": False, "error": str(e), "traceback": traceback.format_exc(limit=5)}

                last_activity = time.time()
                try:
                    conn.sendall((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
                except OSError:
                    pass

                if isinstance(req, dict) and req.get("command") == "shutdown" and resp.get("ok"):
                    print("[quicktranslate-ocr-daemon] shutdown requested", flush=True)
                    return 0
    finally:
        try:
            server.close()
        except Exception:
            pass
        try:
            if os.path.exists(sock_path):
                os.unlink(sock_path)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
