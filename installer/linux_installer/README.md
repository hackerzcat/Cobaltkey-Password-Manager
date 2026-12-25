# Linux Debian Installer (`installer/linux_installer/`)

This directory contains the Debian `.deb` packaging script (`build_deb.py`), desktop entry (`cobaltkey.desktop`), and PyInstaller specification (`CobaltKey.spec`) used to build the **unsigned** Linux distribution of CobaltKey v1.0.0 (`amd64`).

## Build Process (Unsigned)

Run on a Linux host with `dpkg-dev` installed and the project's Python environment active:

```bash
python3 installer/linux_installer/build_deb.py
```

Output: `releases/linux/cobaltkey_1.0.0_amd64.deb`

The script:
1. Builds and verifies the production bundle using `build_scripts/build_production.py`.
2. Assembles the `.deb` tree (`/opt/cobaltkey/`, `/usr/bin/cobaltkey` symlink, `/usr/share/applications/cobaltkey.desktop`, icons in `hicolor` and `pixmaps`, plus `DEBIAN/control`, `postinst`, and `postrm`).
3. Packages the archive with `dpkg-deb --build` and validates `cobaltkey.desktop` if `desktop-file-validate` is installed.

## Notes

- **Unsigned Package**: The `.deb` package is distributed unsigned and without a GPG-signed APT repository.
- **Installation**: `sudo apt install ./releases/linux/cobaltkey_1.0.0_amd64.deb` resolves declared Qt/X11/GL dependencies automatically.
- **Data Preservation**: `postrm` preserves `~/.local/share/.ckdata` during package upgrades, `remove`, and `purge`.
