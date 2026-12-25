pkgname=unidisk-file-browser
pkgver=0.1.1
pkgrel=1
pkgdesc="GTK4/libadwaita file browser with UDisks2 storage support"
arch=('x86_64')
license=('custom')
depends=('gtk4' 'libadwaita' 'python-gobject' 'udisks2')

package() {
    install -Dm755 "$srcdir/data/unidisk-file-browser" "$pkgdir/usr/bin/unidisk-file-browser"
    install -Dm755 "$srcdir/install.sh" "$pkgdir/usr/share/unidisk-file-browser/install.sh"
    cp -a "$srcdir/src" "$pkgdir/usr/share/unidisk-file-browser/"

    install -Dm644 "$srcdir/data/io.github.archdrive.manager.desktop" "$pkgdir/usr/share/applications/io.github.unidisk.browser.desktop"
    install -Dm644 "$srcdir/data/io.github.archdrive.manager.svg" "$pkgdir/usr/share/icons/hicolor/scalable/apps/io.github.unidisk.browser.svg"
}
