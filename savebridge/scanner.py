#!/usr/bin/env python3
"""SaveBridge 0.2 - read-only Windows save-file discovery."""
from __future__ import annotations
import argparse, csv, hashlib, json, os, re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

VERSION = "0.2.0"
SKIP_DIRS = {"cache","caches","shadercache","shaders","logs","log","crashdumps","temp","tmp","node_modules","__pycache__","redist","redistributables","engine","content","movies","video","videos","localization","localisation"}
LIKELY_EXTENSIONS = {".sav",".save",".dat",".bin",".slot",".profile",".progress",".userdata",".data",".db",".sqlite",".sqlite3",".ini",".cfg",".json",".xml",".txt"}
SAVE_NAME_RE = re.compile(r"(save|savedata|profile|progress|slot|checkpoint|userdata|user_data)", re.I)
MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024
MAX_MATCHED_DIRS_PER_GAME = 80
MAX_FILES_PER_GAME = 5000
MAX_DEPTH = 5

def norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def safe_stat(path: Path):
    try:
        info = path.stat()
        if not path.is_file() or path.is_symlink() or info.st_size > MAX_FILE_BYTES:
            return None
        return info
    except (OSError, PermissionError):
        return None

def candidate_roots(home: Path) -> list[tuple[str, Path]]:
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    roots = [
        ("Documents/My Games", home / "Documents" / "My Games"),
        ("Saved Games", home / "Saved Games"),
        ("Documents", home / "Documents"),
        ("AppData/Roaming", appdata),
        ("AppData/Local", local),
        ("AppData/LocalLow", local.parent / "LocalLow"),
    ]
    steam_candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Steam" / "userdata",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Steam" / "userdata",
    ]
    for root in steam_candidates:
        if root.exists():
            try:
                for user_dir in root.iterdir():
                    if user_dir.is_dir() and not user_dir.is_symlink():
                        roots.append(("Steam userdata", user_dir))
            except OSError:
                pass
    return [(label, path) for label, path in roots if path.exists() and path.is_dir()]

def matching_directories(root: Path, game_name: str, appid: str) -> Iterable[Path]:
    game_key = norm(game_name)
    target_names = {game_key, norm(game_name.replace("™", "").replace("®", "")), appid}
    target_names.discard("")
    seen = 0
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack and seen < MAX_MATCHED_DIRS_PER_GAME:
        current, depth = stack.pop()
        if depth > MAX_DEPTH:
            continue
        try:
            children = list(current.iterdir())
        except (OSError, PermissionError):
            continue
        for child in children:
            if not child.is_dir() or child.is_symlink():
                continue
            name_key = norm(child.name)
            if child.name == appid or (name_key and any(key and (name_key == key or (len(key) >= 5 and key in name_key)) for key in target_names if key != appid)):
                seen += 1
                yield child
                if seen >= MAX_MATCHED_DIRS_PER_GAME:
                    break
            if depth < MAX_DEPTH and child.name.casefold() not in SKIP_DIRS:
                stack.append((child, depth + 1))

def steam_cloud_dirs(appid: str) -> list[Path]:
    found = []
    for root in (
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Steam" / "userdata",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Steam" / "userdata",
    ):
        if not root.exists():
            continue
        try:
            for account in root.iterdir():
                remote = account / appid / "remote"
                if remote.is_dir():
                    found.append(remote)
        except OSError:
            continue
    return found

def collect_files(folder: Path) -> Iterable[Path]:
    stack = [(folder, 0)]
    emitted = 0
    while stack and emitted < MAX_FILES_PER_GAME:
        current, depth = stack.pop()
        try:
            for item in current.iterdir():
                if item.is_symlink():
                    continue
                if item.is_dir():
                    if depth < 3 and item.name.casefold() not in SKIP_DIRS:
                        stack.append((item, depth + 1))
                    continue
                if item.is_file():
                    emitted += 1
                    yield item
                    if emitted >= MAX_FILES_PER_GAME:
                        return
        except (OSError, PermissionError):
            continue

def scan(library_json: Path) -> dict:
    source = json.loads(library_json.read_text(encoding="utf-8-sig"))
    games = source.get("games", [])
    roots = candidate_roots(Path.home())
    results, errors = [], []
    for game in games:
        appid, name = str(game.get("appid", "")).strip(), str(game.get("name", "")).strip()
        if not appid or not name:
            continue
        locations: dict[str, tuple[Path, str]] = {}
        for label, root in roots:
            if label == "Steam userdata":
                for remote in steam_cloud_dirs(appid):
                    locations[str(remote).casefold()] = (remote, "Steam Cloud userdata/<account>/<appid>/remote")
                continue
            try:
                for folder in matching_directories(root, name, appid):
                    locations[str(folder).casefold()] = (folder, label)
            except Exception as exc:
                errors.append({"appid": appid, "path": str(root), "error": str(exc)})
        game_files = {}
        for folder, source_label in locations.values():
            for path in collect_files(folder):
                info = safe_stat(path)
                if info is None or info.st_size == 0:
                    continue
                suffix, name_match = path.suffix.casefold(), bool(SAVE_NAME_RE.search(path.name))
                if suffix not in LIKELY_EXTENSIONS and not name_match:
                    continue
                try:
                    record = {
                        "appid": appid, "game": name, "path": str(path),
                        "discovery_location": source_label, "filename": path.name,
                        "extension": suffix, "size_bytes": info.st_size,
                        "modified_utc": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
                        "sha256": sha256_file(path), "confidence": "possible_save_candidate",
                        "reason": "save-related filename" if name_match else "file in a game-named save location with a common data extension",
                    }
                    game_files[str(path).casefold()] = record
                except (OSError, PermissionError) as exc:
                    errors.append({"appid": appid, "path": str(path), "error": str(exc)})
        results.extend(game_files.values())
    return {
        "app": "SaveBridge", "version": VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_library_json": str(library_json.resolve()),
        "mode": "read_only_discovery", "games_in_library": len(games),
        "candidate_files": len(results),
        "files": sorted(results, key=lambda row: (row["game"].casefold(), row["path"].casefold())),
        "warnings": [
            "Os ficheiros encontrados são candidatos, não saves confirmados.",
            "A ausência de resultados não prova que o jogo não tenha saves.",
            "O scanner não altera, copia, move ou elimina ficheiros.",
            "A pesquisa limita-se a localizações comuns e a diretórios com nomes semelhantes aos jogos.",
        ],
        "errors": errors,
    }

def main() -> int:
    parser = argparse.ArgumentParser(description="SaveBridge 0.2 - scanner read-only de possíveis saves Steam.")
    parser.add_argument("library_json", nargs="?", default="savebridge-steam-library.json", help="JSON exportado pelo SaveBridge 0.1")
    parser.add_argument("--out", default="savebridge-scan-results.json", help="Relatório JSON de saída")
    args = parser.parse_args()
    source = Path(args.library_json)
    if not source.is_file():
        print(f"Erro: não encontrei o ficheiro de entrada: {source}")
        print("Coloca savebridge-steam-library.json nesta pasta ou indica o caminho completo.")
        return 2
    try:
        report = scan(source)
        output = Path(args.out)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        csv_path = output.with_suffix(".csv")
        columns = ["appid","game","filename","extension","size_bytes","modified_utc","sha256","discovery_location","path","confidence","reason"]
        with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(report["files"])
        print("SaveBridge 0.2 - análise concluída")
        print(f"Jogos na biblioteca: {report['games_in_library']}")
        print(f"Possíveis ficheiros de save encontrados: {report['candidate_files']}")
        print(f"Relatório JSON: {output.resolve()}")
        print(f"Relatório CSV:  {csv_path.resolve()}")
        print("Nenhum ficheiro de jogo foi alterado.")
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Erro durante a análise: {exc}")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
