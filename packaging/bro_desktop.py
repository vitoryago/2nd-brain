"""Entry point used by PyInstaller to build the Bro desktop executable."""

from bro.desktop import main

if __name__ == "__main__":
    raise SystemExit(main())
