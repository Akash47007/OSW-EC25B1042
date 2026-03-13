# Features Documentation

This document provides detailed documentation of all implemented features in `file-explorer`.

## 1. Application Modes

### 1.1 Command Mode

Run one command at a time:

```bash
file-explorer <command> [arguments]
```

Use this mode for scripting and quick tasks.

### 1.2 Interactive Shell Mode

Start with:

```bash
file-explorer --interactive
```

Capabilities:

- Persistent working directory state
- Command aliases (`alias`, `aliases`)
- History (`history`)
- Screen clear (`clear`)

### 1.3 Terminal GUI Mode

Start with:

```bash
file-explorer gui
```

Capabilities:

- Arrow-key and number-based menu selection
- Colored menu and output
- Status bar (`cwd`, item count, free space)
- Bulk actions with progress indicators

---

## 2. Required File Manager Features

### 2.1 Create folders

```bash
file-explorer folders <name1> <name2> ...
```

Creates one or more directories in the current app directory.

Example:

```bash
file-explorer folders docs src assets
```

### 2.2 Create nested folders

```bash
file-explorer folders <parent>,<child>
```

Creates child folder inside parent.

Example:

```bash
file-explorer folders docs,images
```

### 2.3 Create files

```bash
file-explorer files <name1> <name2> ...
```

Creates one or more files. Parent directories are auto-created when needed.

### 2.4 List contents

```bash
file-explorer list
```

Lists directories and files in current app directory.

### 2.5 Show current directory

```bash
file-explorer pwd
```

Shows current app working directory.

### 2.6 Change directory

```bash
file-explorer cd <folder>
```

Changes app working directory.

Also supported:

```bash
file-explorer cd -
```

Moves to previous directory.

### 2.7 Delete files/folders

```bash
file-explorer delete <name>
```

- Files are deleted directly.
- Folders require confirmation unless `--yes` is used.

Example:

```bash
file-explorer delete old_data --yes
```

### 2.8 Rename files/folders

```bash
file-explorer rename <old_name> <new_name>
```

Renames file or directory.

### 2.9 Copy files

```bash
file-explorer copy <source> <destination>
```

Copies files (file-only copy command by design).

### 2.10 Move files/folders

```bash
file-explorer move <source> <destination>
```

Moves files or folders.

### 2.11 Show file details

```bash
file-explorer info <file>
```

Displays:

- absolute path
- type (file/directory)
- size
- created timestamp
- modified timestamp

---

## 3. Navigation Features

### 3.1 Go back to previous directory

```bash
file-explorer back
```

Jumps to previous app directory quickly.

### 3.2 `cd -` shortcut

```bash
file-explorer cd -
```

Alternative shortcut for previous directory.

---

## 4. Search and View Features

### 4.1 Search by name

```bash
file-explorer search <pattern>
```

Performs recursive search with partial case-insensitive matching.

### 4.2 Tree view

```bash
file-explorer tree [target] [--depth N]
```

Displays directory tree structure.

Examples:

```bash
file-explorer tree
file-explorer tree . --depth 2
file-explorer tree docs
```

---

## 5. Trash and Recovery Features

### 5.1 Move to trash

```bash
file-explorer trash <name>
```

Moves file/folder into managed trash storage with token.

### 5.2 List trash items

```bash
file-explorer trash-list
```

Shows trash token and original path mapping.

### 5.3 Restore from trash

```bash
file-explorer restore <token> [destination]
```

Restores item to original path or custom destination.

### 5.4 Clear trash

```bash
file-explorer trash-clear
```

Clears indexed trash items and orphan trash artifacts.

---

## 6. Undo Features

### 6.1 Undo last destructive action

```bash
file-explorer undo
```

Undo support for last action among:

- `delete`
- `move`
- `rename`
- `trash`

### 6.2 Preview pending undo

```bash
file-explorer undo --show
```

Shows what would be undone without executing undo.

---

## 7. Path Utility Features

### 7.1 Print absolute path

```bash
file-explorer path <name>
```

Prints resolved absolute path.

### 7.2 Copy path to clipboard

```bash
file-explorer copypath <name>
```

Tries clipboard tools in order:

1. `wl-copy`
2. `xclip`
3. `xsel`

If unavailable, prints manual-copy path message.

---

## 8. Safety and Reliability Features

### 8.1 Fail-safe and safe-fail behavior

- User-facing errors are handled gracefully
- Unexpected exceptions are caught and reported
- App avoids abrupt crashes during normal failures

### 8.2 Critical path protection

Destructive operations are blocked for critical paths:

- `/`
- user home directory

### 8.3 Atomic metadata/state writes

State and metadata files are written with temp-file replace strategy to reduce corruption risk.

### 8.4 Defensive input handling

- Argument parsing failures return clean non-zero status
- Shell handles malformed quoted input safely
- GUI handles keyboard interruptions and input edge cases safely

---

## 9. GUI Feature Details

GUI includes:

- Arrow navigation (`↑`, `↓`) and Enter
- Number fallback selection
- Color-coded menu categories
- Inline status bar
- Bulk operations for delete/trash/copy/move
- Progress display for bulk commands
- Clear screen option

---

## 10. Exit Codes (Behavioral)

Typical behavior:

- `0` → success
- `1` → operation/runtime error
- `2` → invalid command/argument usage

---

## 11. Example End-to-End Session

```bash
file-explorer cd /tmp
mkdir -p osw_demo
file-explorer cd /tmp/osw_demo
file-explorer folders docs src
file-explorer files notes.txt
file-explorer copy notes.txt docs/notes_copy.txt
file-explorer move docs/notes_copy.txt src
file-explorer rename notes.txt notes_final.txt
file-explorer info notes_final.txt
file-explorer delete notes_final.txt
file-explorer undo --show
file-explorer undo
file-explorer tree . --depth 3
```

---

