import os
import shutil
from datetime import datetime


def create_backup(file_path: str):
    """Create backup before modifying"""
    if not os.path.exists(file_path):
        raise Exception(f"File not found: {file_path}")

    backup_path = f"{file_path}.bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    shutil.copy(file_path, backup_path)

    return backup_path


def parse_diff(diff_text: str):
    """
    Extract old and new lines from diff
    """
    old_lines = []
    new_lines = []

    for line in diff_text.split("\n"):
        if line.startswith("-") and not line.startswith("---"):
            old_lines.append(line[1:].strip())
        elif line.startswith("+") and not line.startswith("+++"):
            new_lines.append(line[1:].strip())

    return old_lines, new_lines


def apply_code_fix(file_path: str, diff_text: str, line_number=None):
    """
    Apply diff to file
    """
    try:
        # ✅ Normalize path
        file_path = file_path.strip()

        if not os.path.exists(file_path):
            return {"status": "error", "message": f"File not found: {file_path}"}

        # ✅ Backup first
        backup = create_backup(file_path)

        # ✅ Read file
        with open(file_path, "r") as f:
            content = f.readlines()

        old_lines, new_lines = parse_diff(diff_text)

        if not old_lines or not new_lines:
            return {"status": "error", "message": "Invalid diff format"}

        content_str = "".join(content)

        # ✅ Try exact replace
        replaced = False
        for old, new in zip(old_lines, new_lines):
            if old in content_str:
                content_str = content_str.replace(old, new)
                replaced = True

        # ✅ If exact match fails → fallback using line number
        if not replaced and line_number:
            try:
                idx = int(line_number) - 1
                if 0 <= idx < len(content):
                    content[idx] = new_lines[0] + "\n"
                    replaced = True
            except:
                pass

        if not replaced:
            return {
                "status": "error",
                "message": "Could not apply fix (pattern not found)",
                "backup": backup
            }

        # ✅ Write updated file
        with open(file_path, "w") as f:
            f.write(content_str)

        return {
            "status": "success",
            "message": "Fix applied successfully",
            "backup": backup
        }

    except Exception as e:
        return {"status": "error", "message": str(e)}