"""Compatibility launcher for the optional Mnemora management UI."""

from mnemora.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["ui"]))
