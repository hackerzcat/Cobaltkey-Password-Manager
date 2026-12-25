# Installation & Packaging Guide

## End-User Installation (No Developer Tools Needed)

### Windows (Verified Locally)
1. Download **`CobaltKey-Setup-1.0.0-win64.exe`** from GitHub Releases or `releases/windows/`.
2. Run the setup wizard—no Python or external runtime is required.
3. Launch **CobaltKey** from the Desktop shortcut or Start Menu.
4. To uninstall, use **Windows Settings → Apps → CobaltKey → Uninstall** or the Start Menu Uninstall shortcut.

*(A standalone portable archive, `CobaltKey-1.0.0-win64-portable.zip`, is also generated alongside the installer.)*

### macOS (CI Build Recipe)
1. Build on macOS or download `CobaltKey-1.0.0-macOS.dmg` from GitHub Releases.
2. Open the DMG and drag `CobaltKey.app` into `/Applications`.
3. Unsigned builds may require right-clicking `CobaltKey.app` and choosing **Open** on first launch.

### Linux (Debian / Ubuntu / Linux Mint)
1. Download **`cobaltkey_1.0.0_amd64.deb`**.
2. Double-click the downloaded `.deb` package.
3. Click **Install**.
4. Open **CobaltKey** from the Linux application menu.

To uninstall, remove **CobaltKey** through your Software/Package Manager. Your encrypted local vaults and backups in `~/.local/share/.ckdata` are preserved.

> **Platform Testing Note:** The Windows standalone installer and portable bundle are built and verified directly on Windows. macOS and Linux `.deb` packaging scripts are configured for their respective platforms and automated via GitHub Actions, and should be tested on native macOS/Linux hosts before distributing.

---

## Building from Source (Developers)

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
python -m src.main
```

### Clean Release Packaging & Production Obfuscation

All intermediate PyInstaller build files are written to temporary directories and deleted automatically when packaging finishes. Finished bundles/installers are placed in `releases/` or `dist/production/`:

- **Windows Production Build (obfuscated & verified)**:
  ```powershell
  .\.venv\Scripts\python.exe build_scripts\build_production.py --out releases\windows
  ```
- **macOS**:
  ```bash
  chmod +x installer/macos_installer/build_dmg.sh
  ./installer/macos_installer/build_dmg.sh
  ```
- **Linux (`.deb` package, developer/CI build)**:
  ```bash
  python3 installer/linux_installer/build_deb.py
  ```
  Works from any working directory (such as the project root or `~/Downloads`) when invoked via its path inside the repository, and outputs `releases/linux/cobaltkey_1.0.0_amd64.deb`.

#### Production Protection Details
- **AST Source Sanitization (`build_scripts/prepare_prod_src.py`):** Stages a clean copy of `src/` in a temporary directory, strips all docstrings, comments, `assert` statements, and `if __debug__:` blocks, and mangles module-private helper functions (`_ck_<hash>`) while preserving public APIs, Qt signals/slots, and `@dataclass` fields. Optional `--pyarmor` support is included if `pyarmor` is installed.
- **Bytecode-Only Optimization (`PYTHONOPTIMIZE=2`, `optimize=2`):** PyInstaller compiles all application modules into optimized `.pyc` bytecode inside the encrypted/compressed `PYZ` archive (`noarchive=False`) with zero `.py` source files in the output bundle.
- **Artifact & Symbol Exclusion:** `tests/`, `docs/`, `.git/`, `pytest`, `pytestqt`, `PyInstaller`, `unittest`, `pdb`, `doctest`, and `pydoc` are excluded from production builds; `strip=True` is enabled on macOS and Linux specs.
- **Verification:** `build_scripts/build_production.py` automatically runs `verify_production_bundle()` to confirm zero project `.py` files or dev/test directories exist in the output.
- **Limitations:** Obfuscation raises the effort required for casual reverse engineering and inspection; it is **not** encryption and is never relied upon to protect user passwords or keys (which are protected by Argon2id and SQLCipher 4).

---

## Distribution & Unsigned Builds

CobaltKey installers are distributed as unsigned builds for Windows, macOS, and Linux. Do not commit certificates, private keys, or signing passwords to the repository.
