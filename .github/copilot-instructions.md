# Workspace instructions

- This is a GTK4/libadwaita desktop application for Arch Linux.
- Use Python, PyGObject, and UDisks2 over the system D-Bus.
- Keep destructive operations (such as format or partition) out of the initial UI.
- Do not run disk operations as the root user; rely on UDisks2 authorization and PolicyKit.
- Prefer small, testable functions and preserve clear UDisks2 D-Bus error reporting.
