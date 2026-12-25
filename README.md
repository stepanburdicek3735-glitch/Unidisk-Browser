# Unidisk File Browser

A native GTK4/libadwaita file browser for **Arch Linux** and **Windows**.

## Website

GitHub Pages: **https://stepanburdicek3735-glitch.github.io/Unidisk-Browser/**

Download: **https://github.com/stepanburdicek3735-glitch/Unidisk-Browser/releases/latest**

## Features

- Browse folders and open files with default applications
- Navigate with Back, Forward, Parent Folder, search, and location controls
- Discover Linux storage through UDisks2
- Discover and browse Windows drives through the native Win32 API
- Mount and unmount UDisks2 volumes on Linux
- Requires PolicyKit authorization for Linux storage operations
- Formatting and partition editing are intentionally excluded

## Install on Arch Linux

Download the ZIP, extract it, then run:

```bash
sudo pacman -S gtk4 libadwaita python-gobject udisks2
./install.sh
```

Unidisk will be added to the application menu. You can also launch it with:

```bash
unidisk-file-browser
```

## Windows

Install Python 3.11 or newer and a GTK4/libadwaita runtime with PyGObject support, then run:

```powershell
cd C:\path\to\Projects
$env:PYTHONPATH="src"
python -m arch_drive_manager.app
```

On Windows, the app discovers mounted drives and browses them directly. Mount, unmount, and eject operations remain managed by Windows.
