import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

import sys
import os
import string
import ctypes
from dataclasses import dataclass

from gi.repository import Adw, Gio, GLib, Gtk

UDISKS_BUS = "org.freedesktop.UDisks2"
OBJECT_MANAGER = "/org/freedesktop/UDisks2"
UDISKS_IFACE = "org.freedesktop.UDisks2"


@dataclass
class Partition:
    object_path: str
    name: str
    device: str
    size: int
    filesystem: str
    mount_points: list[str]
    is_partition: bool
    drive_path: str
    is_removable: bool = False


def unpack_property(proxy, interface, name, default=None):
    value = proxy.get_cached_property(name)
    if value is None:
        return default
    return value.unpack()


def variant_value(value):
    if hasattr(value, "unpack"):
        return value.unpack()
    return value


def bytes_label(value):
    if not value:
        return ""
    if isinstance(value, (bytes, bytearray)):
        raw = bytes(value)
    elif isinstance(value, (list, tuple)):
        raw = bytes(value)
    else:
        return str(value)
    return raw.rstrip(b"\0").decode("utf-8", "replace")


def human_size(size):
    size = int(size or 0)
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    index = 0
    while size >= 1024 and index < len(units) - 1:
        size /= 1024
        index += 1
    return f"{size:.1f} {units[index]}" if index else f"{size} {units[index]}"


def is_mountable(filesystem, mount_points):
    """Return whether a block device is a normal mountable filesystem."""
    if mount_points:
        return True
    return bool(filesystem and filesystem.lower() not in {"", "swap", "squashfs", "iso9660"})


class DriveManager:
    def __init__(self):
        self.is_windows = sys.platform == "win32"
        self.connection = None
        if not self.is_windows:
            try:
                self.connection = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            except GLib.Error:
                self.connection = None

    def managed_objects(self):
        if self.connection is None:
            raise RuntimeError("The system D-Bus connection is unavailable")
        result = self.connection.call_sync(
            UDISKS_BUS,
            OBJECT_MANAGER,
            "org.freedesktop.DBus.ObjectManager",
            "GetManagedObjects",
            None,
            GLib.VariantType.new("(a{oa{sa{sv}}})"),
            Gio.DBusCallFlags.NONE,
            -1,
            None,
        )
        return result.unpack()[0]

    def partitions(self):
        if self.is_windows:
            return self.windows_partitions()

        objects = self.managed_objects()
        items = []
        for path, interfaces in objects.items():
            block = interfaces.get(f"{UDISKS_IFACE}.Block")
            if not block:
                continue

            fs = interfaces.get(f"{UDISKS_IFACE}.Filesystem")
            partition = interfaces.get(f"{UDISKS_IFACE}.Partition")

            mount_points = []
            if fs:
                raw_mounts = fs.get("MountPoints")
                if raw_mounts:
                    mount_points = [
                        bytes_label(value)
                        for value in variant_value(raw_mounts)
                    ]

            label = bytes_label(variant_value(block["IdLabel"])) if block.get("IdLabel") else ""
            filesystem = bytes_label(variant_value(block["IdType"])) if block.get("IdType") else ""
            device_variant = block.get("Device")
            device = bytes_label(variant_value(device_variant)) if device_variant else path
            size_variant = block.get("Size")
            size = variant_value(size_variant) if size_variant else 0
            drive_variant = block.get("Drive")
            drive_path = variant_value(drive_variant) if drive_variant else "/"

            is_removable = False
            drive = objects.get(drive_path, {}).get(f"{UDISKS_IFACE}.Drive")
            if drive:
                removable_variant = drive.get("Removable")
                media_removable_variant = drive.get("MediaRemovable")
                if removable_variant:
                    is_removable = bool(variant_value(removable_variant))
                if media_removable_variant:
                    is_removable = is_removable or bool(variant_value(media_removable_variant))

            name = label or device.rsplit("/", 1)[-1] or "Unnamed partition"
            items.append(
                Partition(
                    object_path=path,
                    name=name,
                    device=device,
                    size=size,
                    filesystem=filesystem,
                    mount_points=[point for point in mount_points if point],
                    is_partition=partition is not None,
                    drive_path=drive_path,
                    is_removable=is_removable,
                )
            )

        items.sort(key=lambda item: item.device)
        return items

    def mount(self, partition):
        if self.is_windows:
            if os.path.isdir(partition.mount_points[0]):
                return partition.mount_points[0]
            raise RuntimeError("The Windows drive is not available")

        proxy = Gio.DBusProxy.new_sync(
            self.connection,
            Gio.DBusProxyFlags.NONE,
            None,
            UDISKS_BUS,
            partition.object_path,
            f"{UDISKS_IFACE}.Filesystem",
            None,
        )
        result = proxy.call_sync(
            "Mount",
            GLib.Variant("(a{sv})", ({},)),
            Gio.DBusCallFlags.NONE,
            -1,
            None,
        )
        return result.unpack()[0]

    def unmount(self, partition):
        if self.is_windows:
            raise RuntimeError("Windows drives are managed by Explorer")

        proxy = Gio.DBusProxy.new_sync(
            self.connection,
            Gio.DBusProxyFlags.NONE,
            None,
            UDISKS_BUS,
            partition.object_path,
            f"{UDISKS_IFACE}.Filesystem",
            None,
        )
        proxy.call_sync(
            "Unmount",
            GLib.Variant("(a{sv})", ({},)),
            Gio.DBusCallFlags.NONE,
            -1,
            None,
        )

    def eject(self, partition):
        if self.is_windows:
            raise RuntimeError("Safely eject removable drives with Windows Safely Remove Hardware")

        proxy = Gio.DBusProxy.new_sync(
            self.connection,
            Gio.DBusProxyFlags.NONE,
            None,
            UDISKS_BUS,
            partition.drive_path,
            f"{UDISKS_IFACE}.Drive",
            None,
        )
        proxy.call_sync(
            "Eject",
            GLib.Variant("(a{sv})", ({},)),
            Gio.DBusCallFlags.NONE,
            -1,
            None,
        )

    def windows_partitions(self):
        if not hasattr(ctypes, "windll"):
            return []

        kernel32 = ctypes.windll.kernel32
        items = []
        for letter in string.ascii_uppercase:
            drive = f"{letter}:\\"
            drive_type = kernel32.GetDriveTypeW(drive)
            if drive_type == 1:
                continue

            label = ctypes.create_unicode_buffer(128)
            filesystem = ctypes.create_unicode_buffer(128)
            serial = ctypes.c_ulong()
            component_max = ctypes.c_ulong()
            flags = ctypes.c_ulong()

            got_info = kernel32.GetVolumeInformationW(
                drive,
                label,
                128,
                ctypes.byref(serial),
                ctypes.byref(component_max),
                ctypes.byref(flags),
                filesystem,
                128,
            )
            if not got_info:
                label.value = f"{letter} Drive"

            total_bytes = ctypes.c_ulonglong()
            free_bytes = ctypes.c_ulonglong()
            available_bytes = ctypes.c_ulonglong()
            size = 0
            if kernel32.GetDiskFreeSpaceExW(
                drive,
                ctypes.byref(available_bytes),
                ctypes.byref(total_bytes),
                ctypes.byref(free_bytes),
            ):
                size = int(total_bytes.value)

            items.append(Partition(
                object_path=drive,
                name=label.value or f"{letter} Drive",
                device=drive,
                size=size,
                filesystem=filesystem.value,
                mount_points=[drive],
                is_partition=True,
                drive_path=drive,
                is_removable=drive_type in (2, 4),
            ))
        return items


class DriveManagerWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.manager = DriveManager()
        self.set_title("Unidisk File Browser")
        self.set_default_size(1100, 700)

        css = Gtk.CssProvider()
        css.load_from_data("""
        window {
            background: @window_bg_color;
        }
        .navigation-sidebar {
            border: 1px solid alpha(@borders, 0.6);
            border-radius: 14px;
            background: alpha(@view_bg_color, 0.72);
            padding: 4px;
        }
        .navigation-sidebar row,
        .boxed-list row {
            margin: 2px;
            border-radius: 10px;
            transition: background 120ms ease;
        }
        .navigation-sidebar row:hover,
        .boxed-list row:hover {
            background: alpha(@accent_bg_color, 0.10);
        }
        .navigation-sidebar row:selected,
        .boxed-list row:selected {
            background: alpha(@accent_bg_color, 0.16);
        }
        .sidebar-heading {
            margin: 2px 6px 4px;
            color: alpha(@window_fg_color, 0.72);
        }
        .location-card {
            background: transparent;
            border: none;
        }
        .storage-card {
            background: alpha(@view_bg_color, 0.82);
            border: 1px solid alpha(@borders, 0.55);
            border-radius: 12px;
        }
        .content-card {
            background: alpha(@view_bg_color, 0.88);
            border: 1px solid alpha(@borders, 0.55);
            border-radius: 16px;
        }
        .file-row {
            border-bottom: 1px solid alpha(@borders, 0.32);
            border-radius: 0;
            margin: 0;
        }
        .file-row:last-child {
            border-bottom: none;
        }
        .file-row directory-symbolic {
            color: @accent_bg_color;
        }
        .folder-title {
            font-size: 20px;
            font-weight: 700;
        }
        button {
            transition: 120ms ease;
        }
        button:hover {
            transform: translateY(-1px);
        }
        button:active {
            transform: scale(0.96);
        }
        entry {
            border-radius: 999px;
        }
        .search-entry {
            min-width: 220px;
        }
        .empty-state {
            color: alpha(@window_fg_color, 0.65);
            padding: 56px 24px;
        }
        .status-label {
            color: alpha(@window_fg_color, 0.65);
        }
        """)
        display = self.get_display()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        self.history = []
        self.history_index = -1

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()

        nav_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.back_button = Gtk.Button(icon_name="go-previous-symbolic")
        self.back_button.set_tooltip_text("Back")
        self.back_button.connect("clicked", self.go_back)
        self.forward_button = Gtk.Button(icon_name="go-next-symbolic")
        self.forward_button.set_tooltip_text("Forward")
        self.forward_button.connect("clicked", self.go_forward)
        self.up_button = Gtk.Button(icon_name="go-up-symbolic")
        self.up_button.set_tooltip_text("Parent folder")
        self.up_button.connect("clicked", self.go_up)
        nav_box.append(self.back_button)
        nav_box.append(self.forward_button)
        nav_box.append(self.up_button)
        header.pack_start(nav_box)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.add_css_class("search-entry")
        self.search_entry.set_placeholder_text("Search this folder")
        self.search_entry.connect("search_changed", self.filter_files)
        header.set_title_widget(self.search_entry)

        self.refresh_button = Gtk.Button(icon_name="view-refresh-symbolic")
        self.refresh_button.set_tooltip_text("Refresh")
        self.refresh_button.connect("clicked", lambda *_: self.refresh())
        header.pack_end(self.refresh_button)
        toolbar.add_top_bar(header)

        self.toast = Adw.ToastOverlay()

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_shrink_start_child(False)
        paned.set_shrink_end_child(False)
        paned.set_position(260)

        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sidebar.set_size_request(220, -1)
        sidebar.set_margin_top(12)
        sidebar.set_margin_bottom(12)
        sidebar.set_margin_start(12)
        sidebar.set_margin_end(12)

        locations_label = Gtk.Label(label="LOCATIONS")
        locations_label.add_css_class("heading")
        locations_label.add_css_class("sidebar-heading")
        locations_label.set_xalign(0)
        sidebar.append(locations_label)

        self.locations = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.locations.add_css_class("navigation-sidebar")
        sidebar.append(self.locations)

        devices_label = Gtk.Label(label="STORAGE")
        devices_label.add_css_class("heading")
        devices_label.add_css_class("sidebar-heading")
        devices_label.set_xalign(0)
        devices_label.set_margin_top(8)
        sidebar.append(devices_label)

        devices_scrolled = Gtk.ScrolledWindow()
        devices_scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        devices_scrolled.set_vexpand(True)

        self.device_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.device_list.add_css_class("boxed-list")
        devices_scrolled.set_child(self.device_list)
        sidebar.append(devices_scrolled)

        paned.set_start_child(sidebar)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        main_box.set_margin_top(10)
        main_box.set_margin_bottom(12)
        main_box.set_margin_start(12)
        main_box.set_margin_end(12)

        path_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.path_entry = Gtk.Entry()
        self.path_entry.set_hexpand(True)
        self.path_entry.connect("activate", self.navigate_from_entry)
        path_box.append(self.path_entry)

        sort_button = Gtk.MenuButton(icon_name="view-sort-ascending-symbolic")
        sort_button.set_tooltip_text("Sort options")
        sort_button.set_sensitive(False)
        path_box.append(sort_button)
        main_box.append(path_box)

        title_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_box.set_margin_top(4)
        title_box.set_margin_bottom(2)
        self.folder_title = Gtk.Label(label="Home")
        self.folder_title.set_xalign(0)
        self.folder_title.set_hexpand(True)
        self.folder_title.add_css_class("folder-title")
        title_box.append(self.folder_title)

        self.file_status = Gtk.Label(label="")
        self.file_status.set_xalign(1)
        self.file_status.add_css_class("status-label")
        self.file_status.add_css_class("caption")
        title_box.append(self.file_status)
        main_box.append(title_box)

        file_scrolled = Gtk.ScrolledWindow()
        file_scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        file_scrolled.set_vexpand(True)
        file_scrolled.add_css_class("content-card")

        self.file_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.file_list.add_css_class("boxed-list")
        file_scrolled.set_child(self.file_list)
        main_box.append(file_scrolled)

        paned.set_end_child(main_box)
        toolbar.set_content(paned)

        self.toast.set_child(toolbar)
        self.set_content(self.toast)

        self.connection = self.manager.connection
        if self.connection is not None:
            self.connection.signal_subscribe(
                UDISKS_BUS,
                "org.freedesktop.DBus.ObjectManager",
                None,
                OBJECT_MANAGER,
                None,
                Gio.DBusSignalFlags.NONE,
                lambda *_args: GLib.idle_add(self.refresh),
            )

        self.build_locations()
        self.refresh()
        self.navigate(os.path.expanduser("~"), add_history=True)

    def show_error(self, error):
        message = getattr(error, "message", None) or str(error)
        if len(message) > 180:
            message = message[:177] + "…"
        self.toast.add_toast(Adw.Toast(title=message))

    def location_row(self, title, icon_name, path):
        row = Adw.ActionRow(title=title)
        row.add_css_class("location-card")
        image = Gtk.Image.new_from_icon_name(icon_name)
        row.add_prefix(image)
        row.set_activatable(True)
        row.connect("activated", lambda *_: self.navigate(path, add_history=True))
        return row

    def build_locations(self):
        while row := self.locations.get_first_child():
            self.locations.remove(row)

        home = os.path.expanduser("~")
        locations = (
            ("Home", "user-home-symbolic", home),
            ("Documents", "folder-documents-symbolic", os.path.join(home, "Documents")),
            ("Downloads", "folder-download-symbolic", os.path.join(home, "Downloads")),
            ("Desktop", "user-desktop-symbolic", os.path.join(home, "Desktop")),
            ("File System", "drive-harddisk-system-symbolic", "/"),
        )
        for index, (title, icon_name, path) in enumerate(locations):
            if path == '/' or os.path.isdir(path):
                row = self.location_row(title, icon_name, path)
                self.locations.append(row)
                self.animate_reveal(row, delay=min(index, 6))

    def navigate(self, path, add_history=True):
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(path):
            self.file_status.set_text("Folder is not available")
            return

        if add_history:
            if self.history_index >= 0:
                del self.history[self.history_index + 1:]
            if not self.history or self.history[-1] != path:
                self.history.append(path)
                self.history_index = len(self.history) - 1

        self.path_entry.set_text(path)
        self.folder_title.set_text(os.path.basename(path.rstrip("/")) or "File System")
        self.load_directory(path)
        self.back_button.set_sensitive(self.history_index > 0)
        self.forward_button.set_sensitive(self.history_index >= 0 and self.history_index < len(self.history) - 1)
        parent = os.path.dirname(path)
        self.up_button.set_sensitive(parent != path)

    def navigate_from_entry(self, entry):
        self.navigate(entry.get_text(), add_history=True)

    def go_back(self, *_args):
        if self.history_index > 0:
            self.history_index -= 1
            self.navigate(self.history[self.history_index], add_history=False)

    def go_forward(self, *_args):
        if self.history_index >= 0 and self.history_index < len(self.history) - 1:
            self.history_index += 1
            self.navigate(self.history[self.history_index], add_history=False)

    def go_up(self, *_args):
        path = os.path.dirname(self.path_entry.get_text())
        if path:
            self.navigate(path, add_history=True)

    def filter_files(self, *_args):
        query = self.search_entry.get_text().strip().lower()
        visible = 0
        row = self.file_list.get_first_child()
        while row is not None:
            next_row = row.get_next_sibling()
            name = getattr(row, "arch_file_name", "").lower()
            row.set_visible(not query or query in name)
            if not query or query in name:
                visible += 1
            row = next_row
        if query:
            self.file_status.set_text(f"{visible} result{'s' if visible != 1 else ''}")

    def load_directory(self, path):
        while row := self.file_list.get_first_child():
            self.file_list.remove(row)

        self.search_entry.set_text("")
        try:
            names = sorted(os.listdir(path), key=lambda name: name.lower())
        except (OSError, PermissionError) as error:
            self.file_status.set_text("Permission denied or folder unavailable")
            self.show_error(error)
            return

        directories = []
        files = []
        for name in names:
            if name.startswith("."):
                continue
            full_path = os.path.join(path, name)
            (directories if os.path.isdir(full_path) else files).append((name, full_path))

        entries = directories + files
        for index, (name, full_path) in enumerate(entries):
            is_dir = os.path.isdir(full_path)
            icon_name = "folder-symbolic" if is_dir else self.file_icon(full_path)
            row = Adw.ActionRow(title=name)
            row.arch_file_name = name
            row.add_css_class("file-row")
            if is_dir:
                row.add_css_class("directory-row")
            try:
                size = os.path.getsize(full_path)
            except OSError:
                size = 0
            subtitle = "Folder" if is_dir else human_size(size)
            try:
                modified = os.path.getmtime(full_path)
                subtitle += "  ·  " + GLib.DateTime.new_from_unix_local(int(modified)).format("%b %d, %H:%M")
            except (OSError, OverflowError):
                pass
            row.set_subtitle(subtitle)
            prefix = Gtk.Image.new_from_icon_name(icon_name)
            prefix.set_pixel_size(32)
            row.add_prefix(prefix)
            row.set_activatable(is_dir)
            if is_dir:
                row.connect("activated", lambda *_args, folder=full_path: self.navigate(folder, add_history=True))
                arrow = Gtk.Image.new_from_icon_name("go-next-symbolic")
                arrow.set_opacity(0.55)
                row.add_suffix(arrow)
            else:
                row.connect("activated", lambda *_args, file_path=full_path: self.open_file(file_path))
            self.file_list.append(row)
            self.animate_reveal(row, delay=min(index, 12))

        count = len(entries)
        self.file_status.set_text(f"{count} item{'s' if count != 1 else ''}")

        if not entries:
            empty = Gtk.Label(label="This folder is empty")
            empty.add_css_class("empty-state")
            empty.add_css_class("title-2")
            self.file_list.append(empty)

    def file_icon(self, path):
        lower = path.lower()
        if lower.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg")):
            return "image-x-generic-symbolic"
        if lower.endswith((".mp3", ".flac", ".ogg", ".wav", ".m4a")):
            return "audio-x-generic-symbolic"
        if lower.endswith((".mp4", ".mkv", ".avi", ".webm", ".mov")):
            return "video-x-generic-symbolic"
        if lower.endswith((".pdf",)):
            return "application-pdf-symbolic"
        if lower.endswith((".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar")):
            return "package-x-generic-symbolic"
        return "text-x-generic-symbolic"

    def open_file(self, path):
        try:
            Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), None)
        except GLib.Error as error:
            self.show_error(error)

    def refresh(self, *_args):
        self.start_refresh_animation()
        while row := self.device_list.get_first_child():
            self.device_list.remove(row)

        try:
            partitions = self.manager.partitions()
        except (GLib.Error, RuntimeError) as error:
            self.show_error(error)
            return

        if not partitions:
            row = Adw.ActionRow(title="No storage devices")
            row.set_subtitle("No drives were returned by the operating system")
            row.add_css_class("storage-card")
            row.add_prefix(Gtk.Image.new_from_icon_name("drive-harddisk-symbolic"))
            self.device_list.append(row)
            return

        for index, partition in enumerate(partitions):
            mounted = partition.mount_points
            title = partition.name or partition.device
            row = Adw.ActionRow(title=title)
            row.add_css_class("storage-card")
            row.add_prefix(Gtk.Image.new_from_icon_name(
                "drive-removable-media-symbolic" if partition.is_removable else "drive-harddisk-symbolic"
            ))

            subtitle = human_size(partition.size)
            if partition.filesystem:
                subtitle += f" · {partition.filesystem.upper()}"
            if mounted:
                subtitle += f" · Mounted"
            else:
                subtitle += " · Not mounted"
            row.set_subtitle(subtitle)

            if mounted:
                browse = Gtk.Button(icon_name="folder-open-symbolic")
                browse.set_tooltip_text("Browse mounted volume")
                browse.connect("clicked", lambda *_args, item=mounted[0]: self.navigate(item, add_history=True))
                row.add_suffix(browse)

                if not self.manager.is_windows:
                    unmount = Gtk.Button(icon_name="media-playback-stop-symbolic")
                    unmount.set_tooltip_text("Unmount")
                    unmount.connect("clicked", lambda *_args, item=partition: self.unmount(item))
                    row.add_suffix(unmount)
            elif not self.manager.is_windows and is_mountable(partition.filesystem, partition.mount_points):
                mount = Gtk.Button(icon_name="media-mount-symbolic")
                mount.set_tooltip_text("Mount")
                mount.add_css_class("suggested-action")
                mount.connect("clicked", lambda *_args, item=partition: self.mount(item))
                row.add_suffix(mount)

            if not self.manager.is_windows and partition.is_removable and partition.drive_path not in ("", "/"):
                eject = Gtk.Button(icon_name="media-eject-symbolic")
                eject.set_tooltip_text("Eject drive")
                eject.connect("clicked", lambda *_args, item=partition: self.eject(item))
                row.add_suffix(eject)

            self.device_list.append(row)
            self.animate_reveal(row, delay=min(index, 8))

        self.build_locations()

    def mount(self, partition):
        try:
            point = self.manager.mount(partition)
            self.toast.add_toast(Adw.Toast(title=f"Mounted at {point}"))
            self.navigate(point, add_history=True)
        except (GLib.Error, RuntimeError) as error:
            self.show_error(error)
        self.refresh()

    def unmount(self, partition):
        try:
            self.manager.unmount(partition)
            self.toast.add_toast(Adw.Toast(title=f"Unmounted {partition.name}"))
        except (GLib.Error, RuntimeError) as error:
            self.show_error(error)
        self.refresh()

    def eject(self, partition):
        try:
            self.manager.eject(partition)
            self.toast.add_toast(Adw.Toast(title=f"Ejected {partition.name}"))
        except (GLib.Error, RuntimeError) as error:
            self.show_error(error)
        self.refresh()

    def animate_reveal(self, widget, delay=0):
        widget.set_opacity(0.0)
        state = {"step": 0}

        def update():
            if state["step"] < delay:
                state["step"] += 1
                return True
            state["step"] = 0
            return self.fade_step(widget)

        if delay:
            GLib.timeout_add(16, update)
        else:
            GLib.timeout_add(16, lambda: self.fade_step(widget))

    def fade_step(self, widget):
        opacity = widget.get_opacity()
        opacity = min(1.0, opacity + 0.12)
        widget.set_opacity(opacity)
        return opacity < 1.0

    def start_refresh_animation(self):
        self.refresh_button.set_sensitive(False)
        self.refresh_button.set_opacity(0.45)
        state = {"step": 0}

        def pulse():
            state["step"] += 1
            if state["step"] >= 12:
                self.refresh_button.set_opacity(1.0)
                self.refresh_button.set_sensitive(True)
                return False
            self.refresh_button.set_opacity(0.45 if state["step"] % 2 else 1.0)
            return True

        GLib.timeout_add(80, pulse)


class DriveManagerApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.unidisk.browser")

    def do_activate(self):
        window = self.get_active_window()
        if window is None:
            window = DriveManagerWindow(self)
        window.present()


def main():
    app = DriveManagerApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
