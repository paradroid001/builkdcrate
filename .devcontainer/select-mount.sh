#!/usr/bin/env bash
set -e

MOUNT_STAGING="${PWD}/.devcontainer/.external-mount"
mkdir -p "$(dirname "$MOUNT_STAGING")"
rm -rf "$MOUNT_STAGING"

# Prompt using Zenity/KDialog (Linux), AppleScript (macOS), or PowerShell (Windows/WSL)
if command -v zenity >/dev/null 2>&1; then
    TARGET_DIR=$(zenity --file-selection --directory --title="Select External Bind Mount Folder" 2>/dev/null || true)
elif command -v osascript >/dev/null 2>&1; then
    TARGET_DIR=$(osascript -e 'POSIX path of (choose folder with prompt "Select External Bind Mount Folder:")' 2>/dev/null || true)
else
    # Fallback if no GUI dialog is available
    TARGET_DIR="${EXTERNAL_MOUNT_DIR:-$HOME}"
fi

# Fallback to an empty directory if the user cancels the prompt so Docker doesn't fail
if [ -z "$TARGET_DIR" ] || [ ! -d "$TARGET_DIR" ]; then
    mkdir -p "$MOUNT_STAGING"
else
    ln -sfn "$TARGET_DIR" "$MOUNT_STAGING"
fi