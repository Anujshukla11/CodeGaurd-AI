"""Run the local CodeGuard AI web server strictly on localhost (127.0.0.1)."""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Start CodeGuard AI local web interface.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1 localhost only).")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000).")
    args = parser.parse_args()
    uvicorn.run("backend.app:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()

