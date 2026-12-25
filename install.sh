#!/bin/sh
set -e

APP_NAME="Unidisk File Browser"
INSTALL_DIR="$HOME/.local/share/unidisk-file-browser"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$DESKTOP_DIR" "$ICON_DIR"
cp -a src "$INSTALL_DIR/"
install -m 0755 data/unidisk-file-browser "$BIN_DIR/unidisk-file-browser"
install -m 0644 data/io.github.archdrive.manager.svg "$ICON_DIR/io.github.unidisk.browser.svg"

cat > "$DESKTOP_DIR/io.github.unidisk.browser.desktop" <<EOF
[Desktop Entry]
Name=$APP_NAME
Comment=Browse files and manage storage devices
Exec=$BIN_DIR/unidisk-file-browser
Terminal=false
Type=Application
Categories=System;FileManager;
Icon=io.github.unidisk.browser
StartupNotify=true
EOF

chmod 0644 "$DESKTOP_DIR/io.github.unidisk.browser.desktop"
update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
gtk-update-icon-cache -f "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

printf 'Installed %s. Launch it from your application menu or run: unidisk-file-browser\n' "$APP_NAME"
