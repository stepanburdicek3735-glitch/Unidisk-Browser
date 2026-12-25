# Unidisk File Browser

A native GTK4/libadwaita file browser for **Arch Linux** and **Windows**.

## Website

GitHub Pages address:

**https://unidiskbrowser.github.io/unidisk-file-browser/**

The included Pages workflow deploys the `docs/` directory automatically on pushes to `main`.

## Features

- Browse folders and open files with default applications
- Navigate with Back, Forward, Parent Folder, search, and location controls
- Discover Linux storage through UDisks2
- Discover and browse Windows drives through the native Win32 API
- Mount and unmount UDisks2 volumes on Linux
- Requires PolicyKit authorization for Linux storage operations
- Formatting and partition editing are intentionally excluded

## Arch Linux

```bash
sudo pacman -S gtk4 libadwaita python-gobject udisks2
cd /home/realbadman/Projects
PYTHONPATH=src python -m arch_drive_manager.app
```

## Windows

Install Python 3.11 or newer and a GTK4/libadwaita runtime with PyGObject support, then run:

```powershell
cd C:\path\to\Projects
$env:PYTHONPATH="src"
python -m arch_drive_manager.app
```

On Windows, the app discovers mounted drives and browses them directly. Mount, unmount, and eject operations remain managed by Windows.

## Development

```bash
python -m py_compile src/arch_drive_manager/app.py
PYTHONPATH=src python -m arch_drive_manager.app
```

The VS Code task is **Run Unidisk File Browser**.
