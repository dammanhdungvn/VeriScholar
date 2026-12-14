"""Persistent local project workspace manager for academic drafting.

Provides thread-safe, concurrency-isolated filesystem management for multi-file
LaTeX drafts, enforcing strict Zip-Slip, path traversal, and sensitive file guards
while supporting Overleaf-style multi-file project layouts.
"""

from __future__ import annotations

import asyncio
import io
import os
import re
import shutil
import weakref
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID, uuid4

import structlog
from api.core.config import settings
from api.db.models.draft import DraftModel

logger = structlog.get_logger(__name__)


class WritingWorkspaceManager:
    """Manages persistent disk workspaces for multi-file research drafts."""

    BUILD_ARTIFACT_EXTENSIONS: frozenset[str] = frozenset(
        {
            ".aux",
            ".fls",
            ".fdb_latexmk",
            ".synctex.gz",
            ".synctex",
            ".toc",
            ".out",
            ".log",
            ".bbl",
            ".blg",
            ".nav",
            ".snm",
            ".vrb",
            ".lof",
            ".lot",
        }
    )

    KNOWN_TEXT_EXTENSIONS: frozenset[str] = frozenset(
        {
            ".tex",
            ".bib",
            ".latexmkrc",
            ".md",
            ".txt",
            ".py",
            ".sty",
            ".cls",
            ".bst",
            ".json",
            ".yaml",
            ".yml",
            ".toml",
            ".ini",
            ".sh",
            ".cfg",
            ".log",
            ".aux",
            ".toc",
            ".out",
            ".bbl",
            ".blg",
        }
    )

    KNOWN_BINARY_EXTENSIONS: frozenset[str] = frozenset(
        {
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
            ".pdf",
            ".eps",
            ".gz",
            ".tar",
            ".zip",
            ".fdb_latexmk",
        }
    )

    ALLOWED_UPLOAD_EXTENSIONS: frozenset[str] = frozenset(
        {
            ".tex",
            ".bib",
            ".md",
            ".txt",
            ".cls",
            ".sty",
            ".bst",
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
            ".pdf",
            ".eps",
            ".svg",
            ".csv",
            ".json",
            ".yaml",
            ".yml",
            ".py",
            ".zip",
        }
    )

    MAX_UPLOAD_BYTES: int = 25 * 1024 * 1024  # 25 MB
    MAX_TOTAL_UNCOMPRESSED_BYTES: int = 50 * 1024 * 1024  # 50 MB
    MAX_COMPRESSION_RATIO: float = 50.0

    _loop_locks: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[UUID, asyncio.Lock]] = (
        weakref.WeakKeyDictionary()
    )

    def __init__(self, base_dir: Path | str | None = None) -> None:
        raw_dir = base_dir or getattr(
            settings, "WRITING_WORKSPACES_DIR", "./storage/writing_workspaces"
        )
        self.base_dir = Path(raw_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def get_lock(self, draft_id: UUID) -> asyncio.Lock:
        """Return shared per-draft asyncio.Lock scoped to the running event loop."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = asyncio.get_event_loop()

        if loop not in self._loop_locks:
            self._loop_locks[loop] = {}
        locks = self._loop_locks[loop]
        if draft_id not in locks:
            locks[draft_id] = asyncio.Lock()
        return locks[draft_id]

    def get_workspace_dir(self, draft_id: UUID) -> Path:
        """Return absolute path to draft's isolated workspace directory."""
        return (self.base_dir / str(draft_id)).resolve()

    def _resolve_safe_path(self, draft_id: UUID, rel_path: str) -> Path:
        """Strictly validate and resolve a relative workspace path.

        Blocks:
        - Directory traversal ('..', '/..')
        - Null bytes
        - Absolute paths and drive letters
        - Sensitive files: .git, .env, .env.*, system credentials (.ssh, .bashrc, etc.)
        - Symlink escapes
        """
        if not rel_path or not isinstance(rel_path, str):
            raise ValueError("Workspace path cannot be empty")

        clean_path = rel_path.strip()
        if not clean_path:
            raise ValueError("Workspace path cannot be empty")

        if "\x00" in clean_path:
            raise ValueError("Null bytes are forbidden in workspace path")

        if "\\" in clean_path or re.match(r"^[a-zA-Z]:", clean_path):
            raise ValueError("Invalid path separators or drive letters in workspace path")

        if clean_path.startswith("/"):
            raise ValueError(f"Absolute paths are forbidden: '{clean_path}'")

        posix = PurePosixPath(clean_path)
        if posix.is_absolute():
            raise ValueError(f"Absolute paths are forbidden: '{clean_path}'")

        if ".." in posix.parts:
            raise ValueError(f"Path traversal ('..') detected: '{clean_path}'")

        for part in posix.parts:
            if not part or part in (".", ".."):
                raise ValueError(f"Invalid path segment '{part}' in '{clean_path}'")
            if part == ".git" or part.startswith(".git/"):
                raise PermissionError(f"Access to .git is forbidden: '{clean_path}'")
            if part == ".env" or part.startswith(".env.") or part.startswith(".env"):
                raise PermissionError(f"Access to environment files is forbidden: '{clean_path}'")
            if part in (".ssh", ".aws", ".bashrc", ".profile", ".bash_profile", ".bash_history"):
                raise PermissionError(f"Access to credential files is forbidden: '{clean_path}'")

        workspace_dir = self.get_workspace_dir(draft_id)
        candidate = workspace_dir / clean_path

        # Symlink check on the candidate or its components
        if candidate.is_symlink():
            resolved = candidate.resolve()
            try:
                resolved.relative_to(workspace_dir)
            except ValueError as exc:
                raise PermissionError(f"Symlink escape detected: '{clean_path}'") from exc

        target_resolved = candidate.resolve()
        try:
            target_resolved.relative_to(workspace_dir)
        except ValueError as exc:
            raise ValueError(f"Path escapes workspace root: '{clean_path}'") from exc

        return target_resolved

    @staticmethod
    def _atomic_write(target_path: Path, content: str | bytes) -> None:
        """Write content atomically via a sibling temporary file and os.replace."""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_name = f".tmp_{target_path.name}_{uuid4().hex}"
        tmp_path = target_path.with_name(tmp_name)
        try:
            if isinstance(content, str):
                tmp_path.write_text(content, encoding="utf-8")
            else:
                tmp_path.write_bytes(content)
            os.replace(tmp_path, target_path)
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise

    def is_build_artifact(self, rel_path: str) -> bool:
        """Determine if a relative path corresponds to a LaTeX build/cache artifact."""
        posix = PurePosixPath(rel_path)
        name_lower = posix.name.lower()
        if name_lower == ".latexmkrc":
            return False
        for ext in self.BUILD_ARTIFACT_EXTENSIONS:
            if name_lower.endswith(ext):
                return True
        if any(part in ("cache", "output") for part in posix.parts[:-1]):
            return True
        return False

    def is_text_file(self, path: Path) -> bool:
        """Determine if a file is safe UTF-8 text."""
        name_lower = path.name.lower()
        if name_lower == ".latexmkrc" or name_lower.endswith(".latexmkrc"):
            return True
        ext = path.suffix.lower()
        if ext in self.KNOWN_TEXT_EXTENSIONS:
            return True
        if ext in self.KNOWN_BINARY_EXTENSIONS:
            return False
        try:
            with open(path, "rb") as f:
                chunk = f.read(1024)
                return b"\x00" not in chunk
        except Exception:
            return False

    async def ensure_workspace(
        self,
        draft: DraftModel,
        assets: list[dict[str, Any]] | None = None,
        *,
        sync_root_tex: bool = False,
        sync_root_bib: bool | None = None,
    ) -> Path:
        """Ensure workspace directory exists and hydrate root files and assets.

        - Writes main.tex from draft.content if missing or when sync_root_tex is True.
        - Writes references.bib from draft.bib_content according to sync_root_bib
          (defaults to sync_root_tex when None). When sync_root_bib is False,
          never overwrites or resurrects root references.bib if a nested references.bib
          exists or draft.bib_content is empty.
        - Materializes assets if not already present on disk (preserving nested edits).
        """
        async with self.get_lock(draft.id):
            workspace_dir = self.get_workspace_dir(draft.id)
            workspace_dir.mkdir(parents=True, exist_ok=True)

            main_path = workspace_dir / "main.tex"
            is_initial_hydration = not main_path.exists()
            if sync_root_tex or is_initial_hydration:
                self._atomic_write(main_path, draft.content or "")

            bib_path = workspace_dir / "references.bib"
            has_nested_bib = any(
                p != bib_path and p.name == "references.bib"
                for p in workspace_dir.rglob("references.bib")
            )
            effective_sync_bib = sync_root_tex if sync_root_bib is None else sync_root_bib
            if effective_sync_bib or (
                not bib_path.exists()
                and not has_nested_bib
                and sync_root_bib is not False
                and (is_initial_hydration or bool((draft.bib_content or "").strip()))
            ):
                self._atomic_write(bib_path, draft.bib_content or "")

            if assets:
                for item in assets:
                    raw_filename = item.get("filename") or item.get("file_name")
                    if not raw_filename or not isinstance(raw_filename, str):
                        continue
                    clean_fname = raw_filename.strip()
                    if clean_fname in ("main.tex", "references.bib"):
                        continue
                    try:
                        target = self._resolve_safe_path(draft.id, clean_fname)
                    except (ValueError, PermissionError) as exc:
                        logger.warning(
                            "skipping_unsafe_asset_during_workspace_hydration",
                            filename=clean_fname,
                            error=str(exc),
                        )
                        continue

                    if not target.exists():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        content = item.get("content")
                        storage_path = item.get("storage_path")
                        if content is not None:
                            if isinstance(content, str):
                                self._atomic_write(target, content)
                            elif isinstance(content, (bytes, bytearray)):
                                self._atomic_write(target, bytes(content))
                        elif storage_path and os.path.isfile(storage_path):
                            if os.path.realpath(storage_path) != str(target.resolve()):
                                shutil.copyfile(storage_path, target)

            return workspace_dir

    def list_files_tree(self, draft_id: UUID) -> list[dict[str, Any]]:
        """List all entries in the workspace tree with metadata."""
        workspace_dir = self.get_workspace_dir(draft_id)
        if not workspace_dir.is_dir():
            return []

        entries: list[dict[str, Any]] = []
        for item in sorted(workspace_dir.rglob("*")):
            try:
                rel_posix = item.relative_to(workspace_dir).as_posix()
            except ValueError:
                continue

            # Skip internal temporary files, compiler caches, or sensitive directories
            parts = PurePosixPath(rel_posix).parts
            if any(
                part.startswith(".tmp_")
                or part.startswith(".env")
                or part
                in {".git", ".cache", ".local", ".config", ".tectonic", "__pycache__", ".DS_Store"}
                for part in parts
            ):
                continue

            is_dir = item.is_dir()
            is_artifact = self.is_build_artifact(rel_posix)
            is_text = False if is_dir else self.is_text_file(item)
            size = 0 if is_dir else item.stat().st_size
            updated_at = datetime.fromtimestamp(item.stat().st_mtime, tz=timezone.utc).isoformat()

            entries.append(
                {
                    "path": rel_posix,
                    "name": item.name,
                    "type": "directory" if is_dir else "file",
                    "size": size,
                    "is_text": is_text,
                    "is_build_artifact": is_artifact,
                    "updated_at": updated_at,
                }
            )

        return entries

    def read_text_file(self, draft_id: UUID, rel_path: str) -> dict[str, Any]:
        """Read a text file from the workspace, validating UTF-8 and returning line stats."""
        target = self._resolve_safe_path(draft_id, rel_path)
        if not target.exists():
            raise FileNotFoundError(f"File '{rel_path}' not found")
        if target.is_dir():
            raise ValueError(f"Path '{rel_path}' is a directory, not a file")

        raw_bytes = target.read_bytes()
        if b"\x00" in raw_bytes[:1024]:
            raise ValueError(f"File '{rel_path}' is binary and cannot be read as text")

        try:
            content = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"File '{rel_path}' is not valid UTF-8 text") from exc

        return {
            "path": PurePosixPath(rel_path.strip()).as_posix(),
            "content": content,
            "total_lines": len(content.splitlines()),
            "size": len(raw_bytes),
        }

    def write_text_file(self, draft_id: UUID, rel_path: str, content: str) -> dict[str, Any]:
        """Atomically write UTF-8 content to a file in the workspace."""
        target = self._resolve_safe_path(draft_id, rel_path)
        if target.is_dir():
            raise ValueError(f"Path '{rel_path}' is an existing directory")

        self._atomic_write(target, content)
        clean_rel = PurePosixPath(rel_path.strip()).as_posix()
        encoded = content.encode("utf-8")
        return {
            "path": clean_rel,
            "content": content,
            "total_lines": len(content.splitlines()),
            "size": len(encoded),
        }

    def create_folder(self, draft_id: UUID, rel_path: str) -> dict[str, Any]:
        """Create a nested directory in the workspace."""
        target = self._resolve_safe_path(draft_id, rel_path)
        if target.is_file():
            raise ValueError(f"Path '{rel_path}' already exists as a file")
        target.mkdir(parents=True, exist_ok=True)
        clean_rel = PurePosixPath(rel_path.strip()).as_posix()
        return {
            "path": clean_rel,
            "name": target.name,
            "type": "directory",
            "size": 0,
            "is_text": False,
            "is_build_artifact": self.is_build_artifact(clean_rel),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    def rename_entry(self, draft_id: UUID, old_path: str, new_path: str) -> dict[str, Any]:
        """Rename or move a file or folder inside the workspace."""
        clean_old = PurePosixPath(old_path.strip()).as_posix()
        clean_new = PurePosixPath(new_path.strip()).as_posix()

        if clean_old == "main.tex" or clean_new == "main.tex":
            raise ValueError("Deleting, renaming, or replacing main.tex is forbidden")

        old_target = self._resolve_safe_path(draft_id, old_path)
        new_target = self._resolve_safe_path(draft_id, new_path)

        if not old_target.exists():
            raise FileNotFoundError(f"Source entry '{old_path}' not found")

        if old_target != new_target:
            if new_target.exists():
                raise FileExistsError(f"Destination '{clean_new}' already exists")
            new_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old_target), str(new_target))

        is_dir = new_target.is_dir()
        size = 0 if is_dir else new_target.stat().st_size
        return {
            "old_path": clean_old,
            "new_path": clean_new,
            "path": clean_new,
            "name": new_target.name,
            "type": "directory" if is_dir else "file",
            "size": size,
            "is_text": False if is_dir else self.is_text_file(new_target),
            "is_build_artifact": self.is_build_artifact(clean_new),
            "updated_at": datetime.fromtimestamp(
                new_target.stat().st_mtime, tz=timezone.utc
            ).isoformat(),
        }

    def delete_entry(self, draft_id: UUID, rel_path: str) -> dict[str, Any]:
        """Delete a non-root file or directory inside the workspace."""
        clean_rel = PurePosixPath(rel_path.strip()).as_posix()
        if clean_rel == "main.tex":
            raise ValueError("Deleting or renaming main.tex is forbidden")

        target = self._resolve_safe_path(draft_id, rel_path)
        if not target.exists():
            raise FileNotFoundError(f"Entry '{rel_path}' not found")

        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

        return {
            "path": clean_rel,
            "deleted": True,
        }

    def copy_entry(self, draft_id: UUID, source_path: str, target_path: str) -> dict[str, Any]:
        """Copy a file or directory within the workspace.

        - Resolves and validates both paths within the workspace.
        - Blocks copying a directory into itself or any subdirectory.
        - Auto-generates non-colliding target name ("<stem> copy<ext>", "<stem> copy 2<ext>")
          if target already exists.
        - Preserves metadata and returns the new node structure.
        """
        src = self._resolve_safe_path(draft_id, source_path)
        if not src.exists():
            raise FileNotFoundError(f"Source entry '{source_path}' not found")

        workspace_dir = self.get_workspace_dir(draft_id)
        target = self._resolve_safe_path(draft_id, target_path)

        if src.is_dir():
            if target == src or target.is_relative_to(src):
                raise ValueError("Cannot copy a directory into itself or a subdirectory")

        if target.exists():
            parent = target.parent
            if src.is_dir():
                base_name = target.name
                candidate_name = f"{base_name} copy"
                candidate = parent / candidate_name
                counter = 2
                while candidate.exists():
                    candidate_name = f"{base_name} copy {counter}"
                    candidate = parent / candidate_name
                    counter += 1
                target = candidate
            else:
                stem = target.stem
                ext = target.suffix
                candidate_name = f"{stem} copy{ext}"
                candidate = parent / candidate_name
                counter = 2
                while candidate.exists():
                    candidate_name = f"{stem} copy {counter}{ext}"
                    candidate = parent / candidate_name
                    counter += 1
                target = candidate

        target.parent.mkdir(parents=True, exist_ok=True)

        if src.is_dir():

            def _filter_symlinks(dir_path: str, names: list[str]) -> set[str]:
                ignored = set()
                d_p = Path(dir_path)
                for name in names:
                    item = d_p / name
                    if item.is_symlink():
                        try:
                            res = item.resolve()
                            res.relative_to(workspace_dir)
                        except (ValueError, PermissionError):
                            ignored.add(name)
                return ignored

            shutil.copytree(
                src,
                target,
                symlinks=False,
                ignore=_filter_symlinks,
                ignore_dangling_symlinks=True,
            )
        else:
            shutil.copy2(src, target, follow_symlinks=False)

        clean_target = target.relative_to(workspace_dir).as_posix()
        is_dir = target.is_dir()
        size = 0 if is_dir else target.stat().st_size
        return {
            "path": clean_target,
            "name": target.name,
            "type": "directory" if is_dir else "file",
            "size": size,
            "is_text": False if is_dir else self.is_text_file(target),
            "is_build_artifact": self.is_build_artifact(clean_target),
            "updated_at": datetime.fromtimestamp(
                target.stat().st_mtime, tz=timezone.utc
            ).isoformat(),
        }

    def write_uploaded_file(
        self,
        draft_id: UUID,
        target_dir: str,
        filename: str,
        content_bytes: bytes,
        max_bytes: int = 25 * 1024 * 1024,
        max_total_uncompressed_bytes: int = 50 * 1024 * 1024,
    ) -> list[dict[str, Any]]:
        """Write an uploaded file or safely extract a zip archive into target_dir."""
        if len(content_bytes) > max_bytes:
            raise ValueError(f"Uploaded file exceeds maximum limit of {max_bytes} bytes")

        if not filename or not isinstance(filename, str):
            raise ValueError("Filename cannot be empty")
        clean_filename = filename.strip()
        if not clean_filename:
            raise ValueError("Filename cannot be empty")
        if "\x00" in clean_filename:
            raise ValueError("Null bytes are forbidden in filename")
        if "/" in clean_filename or "\\" in clean_filename:
            raise ValueError(f"Path separators are forbidden in filename: '{clean_filename}'")
        if clean_filename.startswith("."):
            raise ValueError(f"Hidden dotfile '{clean_filename}' is not permitted")
        if clean_filename in (".env", ".git", ".ssh", ".bashrc"):
            raise ValueError(f"Sensitive file '{clean_filename}' is forbidden")

        posix_name = PurePosixPath(clean_filename)
        if ".." in posix_name.parts:
            raise ValueError(f"Path traversal ('..') detected in filename: '{clean_filename}'")

        ext = posix_name.suffix.lower()
        if ext not in self.ALLOWED_UPLOAD_EXTENSIONS:
            raise ValueError(
                f"File extension '{ext}' is not permitted. "
                f"Allowed: {', '.join(sorted(self.ALLOWED_UPLOAD_EXTENSIONS))}"
            )

        workspace_dir = self.get_workspace_dir(draft_id)
        workspace_dir.mkdir(parents=True, exist_ok=True)

        clean_target_dir = (target_dir or "").strip()
        if clean_target_dir in ("", ".", "/"):
            target_base = workspace_dir
            target_dir_rel = ""
        else:
            target_base = self._resolve_safe_path(draft_id, clean_target_dir)
            target_dir_rel = target_base.relative_to(workspace_dir).as_posix()

        if target_base.is_file():
            raise ValueError(f"Target directory '{clean_target_dir}' is an existing file")
        target_base.mkdir(parents=True, exist_ok=True)

        if ext == ".zip":
            try:
                zf = zipfile.ZipFile(io.BytesIO(content_bytes), mode="r")
            except (zipfile.BadZipFile, Exception) as exc:
                raise ValueError("Corrupted or invalid zip archive") from exc

            allowed_member_exts = self.ALLOWED_UPLOAD_EXTENSIONS - {".zip"}

            # Pre-scan for zip bombs, traversal, sensitive files, and size limits
            total_uncompressed = 0
            for info in zf.infolist():
                raw_mname = info.filename
                if not raw_mname:
                    continue
                if "\x00" in raw_mname:
                    raise ValueError(f"Null bytes detected in archive member: '{raw_mname}'")

                mode = info.external_attr >> 16
                if (mode & 0o120000) == 0o120000:
                    raise ValueError(f"Symlinks are forbidden in archive member: '{raw_mname}'")

                posix_m = PurePosixPath(raw_mname)
                if (
                    posix_m.is_absolute()
                    or raw_mname.startswith(("/", "\\"))
                    or re.match(r"^[a-zA-Z]:", raw_mname)
                ):
                    raise ValueError(f"Absolute paths forbidden in archive member: '{raw_mname}'")

                if ".." in posix_m.parts:
                    raise ValueError(
                        f"Path traversal ('..') detected in archive member: '{raw_mname}'"
                    )

                norm_m = os.path.normpath(raw_mname).replace("\\", "/")
                if norm_m.startswith("..") or os.path.isabs(norm_m):
                    raise ValueError(f"Path traversal detected in archive member: '{raw_mname}'")

                parts = [p for p in posix_m.parts if p and p != "."]
                if any(
                    p in ("__MACOSX", ".git", ".DS_Store", "Thumbs.db") or p.startswith("._")
                    for p in parts
                ):
                    continue

                for p in parts:
                    if p.startswith(".env") or p in (
                        ".git",
                        ".ssh",
                        ".bashrc",
                        ".profile",
                    ):
                        raise ValueError(
                            f"Archive member contains forbidden sensitive file: '{raw_mname}'"
                        )

                if info.is_dir() or raw_mname.endswith("/"):
                    continue

                m_ext = posix_m.suffix.lower()
                if m_ext not in allowed_member_exts:
                    raise ValueError(
                        f"Archive member '{raw_mname}' has disallowed extension '{m_ext}'"
                    )

                # Zip bomb mitigation
                if info.file_size > max_bytes:
                    raise ValueError(
                        f"Archive member '{raw_mname}' exceeds maximum permitted size "
                        f"({info.file_size} > {max_bytes} bytes)"
                    )

                if info.compress_size > 0 and info.file_size > 100_000:
                    ratio = info.file_size / info.compress_size
                    if ratio > self.MAX_COMPRESSION_RATIO:
                        raise ValueError(
                            f"Potential zip bomb detected in '{raw_mname}' "
                            f"(compression ratio {ratio:.1f}x > {self.MAX_COMPRESSION_RATIO}x)"
                        )

                total_uncompressed += info.file_size
                if total_uncompressed > max_total_uncompressed_bytes:
                    raise ValueError(
                        f"Total uncompressed archive size exceeds limit of "
                        f"{max_total_uncompressed_bytes} bytes ({total_uncompressed} bytes)"
                    )

            extracted_results: list[dict[str, Any]] = []
            extracted_uncompressed = 0
            for info in zf.infolist():
                raw_mname = info.filename
                if not raw_mname:
                    continue
                posix_m = PurePosixPath(raw_mname)
                parts = [p for p in posix_m.parts if p and p != "."]
                if any(
                    p in ("__MACOSX", ".git", ".DS_Store", "Thumbs.db") or p.startswith("._")
                    for p in parts
                ):
                    continue
                if info.is_dir() or raw_mname.endswith("/"):
                    continue

                sub_rel = posix_m.as_posix()
                combined_rel = f"{target_dir_rel}/{sub_rel}" if target_dir_rel else sub_rel
                target_file = self._resolve_safe_path(draft_id, combined_rel)

                member_data = zf.read(info)
                if len(member_data) > max_bytes:
                    raise ValueError(
                        f"Archive member '{raw_mname}' exceeds maximum permitted size "
                        f"({len(member_data)} > {max_bytes} bytes)"
                    )
                extracted_uncompressed += len(member_data)
                if extracted_uncompressed > max_total_uncompressed_bytes:
                    raise ValueError(
                        f"Total uncompressed archive size exceeds limit of "
                        f"{max_total_uncompressed_bytes} bytes"
                    )

                self._atomic_write(target_file, member_data)

                clean_file_rel = target_file.relative_to(workspace_dir).as_posix()
                extracted_results.append(
                    {
                        "path": clean_file_rel,
                        "name": target_file.name,
                        "type": "file",
                        "size": target_file.stat().st_size,
                        "is_text": self.is_text_file(target_file),
                        "is_build_artifact": self.is_build_artifact(clean_file_rel),
                        "updated_at": datetime.fromtimestamp(
                            target_file.stat().st_mtime, tz=timezone.utc
                        ).isoformat(),
                    }
                )

            extracted_results.sort(key=lambda x: x["path"])
            return extracted_results

        # Non-zip single file
        rel_path = f"{target_dir_rel}/{clean_filename}" if target_dir_rel else clean_filename
        target_file = self._resolve_safe_path(draft_id, rel_path)
        self._atomic_write(target_file, content_bytes)

        clean_file_rel = target_file.relative_to(workspace_dir).as_posix()
        return [
            {
                "path": clean_file_rel,
                "name": target_file.name,
                "type": "file",
                "size": target_file.stat().st_size,
                "is_text": self.is_text_file(target_file),
                "is_build_artifact": self.is_build_artifact(clean_file_rel),
                "updated_at": datetime.fromtimestamp(
                    target_file.stat().st_mtime, tz=timezone.utc
                ).isoformat(),
            }
        ]

    def collect_workspace_assets(self, draft_id: UUID) -> list[dict[str, Any]]:
        """Collect all non-root and auxiliary source files to pass to CLSILatexCompiler.

        Excludes main.tex, references.bib, build artifacts (.aux, .fls, etc.), and sensitive files.
        """
        workspace_dir = self.get_workspace_dir(draft_id)
        if not workspace_dir.is_dir():
            return []

        collected: list[dict[str, Any]] = []
        for item in sorted(workspace_dir.rglob("*")):
            if not item.is_file():
                continue

            try:
                rel_posix = item.relative_to(workspace_dir).as_posix()
            except ValueError:
                continue

            # Exclude root main.tex and references.bib
            if rel_posix in ("main.tex", "references.bib"):
                continue

            # Exclude build and cache artifacts
            if self.is_build_artifact(rel_posix):
                continue

            # Exclude temporary files, .git, and .env
            parts = PurePosixPath(rel_posix).parts
            if any(
                part.startswith(".tmp_") or part == ".git" or part.startswith(".env")
                for part in parts
            ):
                continue

            collected.append(
                {
                    "filename": rel_posix,
                    "storage_path": str(item.resolve()),
                    "file_size_bytes": item.stat().st_size,
                    "byte_size": item.stat().st_size,
                }
            )

        return collected
