#!/usr/bin/env python3
"""Package the public Windows 0.4.3 release from verified 0.4.1 and Faithful archives."""
import argparse
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

BASE = "781e11f7aa3d159964c005dc6dd85fc574557a69f9970fcfc7e1595f0c0b2952"
PACK = "596035002e8c369ca673b5b922cd532a38a2aaabe80f317f5ac4d5c7680c7bf2"
PREFIX = "Horizon Enhanced/"
NAME = "Faithful-32x-26.3.zip"
VERSION = "0.4.3"
KEEP = (
    "HORIZON-LICENSE.txt", "Launch-Horizon.cmd", "THIRD_PARTY_NOTICES.md",
    "WATER-FIX.md", "horizon-client.exe", "horizon-ctl.exe", "renderer.patch",
)
FAITHFUL_CREDIT = """Faithful 32x for Minecraft Java Edition 26.3
Copyright (C) Faithful Resource Pack
Website: https://faithfulpack.net/
License: https://faithfulpack.net/license
Original release: https://modrinth.com/resourcepack/faithful-32x/version/lDYpMiqk

Horizon Enhanced includes an unmodified optional resource pack. Faithful is
not the author or sponsor of Horizon Enhanced. Minecraft game files are not included.
"""
BOOTSTRAP = r"""
    # Copy only to this profile. Do not overwrite any user-installed copy.
    $PackName = 'Faithful-32x-26.3.zip'
    $PackId = 'file/' + $PackName
    $PackSource = Join-Path $Resources $PackName
    $PackHash = '596035002e8c369ca673b5b922cd532a38a2aaabe80f317f5ac4d5c7680c7bf2'
    if ((Get-FileHash -LiteralPath $PackSource -Algorithm SHA256).Hash -ne $PackHash) {
        throw 'Bundled Faithful archive failed verification.'
    }
    $PackDir = Join-Path $GameHome 'resourcepacks'
    [void][System.IO.Directory]::CreateDirectory($PackDir)
    $PackDestination = Join-Path $PackDir $PackName
    $PackAdded = -not (Test-Path -LiteralPath $PackDestination)
    if ($PackAdded) {
        [System.IO.File]::Copy($PackSource, $PackDestination, $false)
        Write-LaunchLog ('Installed optional resource pack: ' + $PackName)
    }
    $Options = Join-Path $GameHome 'options.txt'
    if (-not (Test-Path -LiteralPath $Options)) {
        $Defaults = "renderDistance:6`nmaxFps:60`nenableVsync:true`n"
        if ((Get-FileHash -LiteralPath $PackDestination -Algorithm SHA256).Hash -eq $PackHash) {
            $Defaults += 'resourcePacks:["file/Faithful-32x-26.3.zip"]' + "`n"
        }
        Write-Utf8File $Options $Defaults
    } elseif ($PackAdded) {
        # Existing profiles choose the pack themselves; an upgrade never edits
        # their selections, render settings, or shader packs.
        Write-LaunchLog 'Enable Faithful if desired: Options > Resource Packs.'
    }
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def package(base_path, pack_path, output):
    base_bytes, pack = base_path.read_bytes(), pack_path.read_bytes()
    if sha(base_bytes) != BASE or sha(pack) != PACK:
        raise ValueError("Resource archive or base release SHA-256 does not match")
    with ZipFile(io.BytesIO(pack)) as pack_zip:
        if pack_zip.testzip() is not None or "pack.mcmeta" not in pack_zip.namelist():
            raise ValueError("Invalid resource pack")
    with ZipFile(io.BytesIO(base_bytes)) as base:
        manifest = json.loads(base.read(PREFIX + "BUILD.json"))
        for path, digest in manifest["files"].items():
            if sha(base.read(PREFIX + path)) != digest:
                raise ValueError(f"Base manifest mismatch: {path}")
        files = {path: base.read(PREFIX + path) for path in KEEP}
        launch = base.read(PREFIX + "Launch-Horizon.ps1").decode("utf-8-sig")
    start = launch.index("    $PackDirectory =")
    end = launch.index("    $env:HORIZON_HOME =", start)
    launch = launch[:start] + BOOTSTRAP + launch[end:]
    launch = launch.replace("0.4.1-windows.1", VERSION).replace("private Windows bootstrap", "Windows bootstrap")
    files["Launch-Horizon.ps1"] = launch.encode()
    files["resources/" + NAME] = pack
    files["FAITHFUL-NOTICE.txt"] = FAITHFUL_CREDIT.encode()
    files["THIRD_PARTY_NOTICES.md"] += (
        "\n## Faithful 32x\n\nOptional, unmodified Faithful 32x for Java Edition 26.3, "
        "by [Faithful Resource Pack](https://faithfulpack.net/). "
        "See the [Faithful License](https://faithfulpack.net/license).\n"
    ).encode()
    files["README-English.txt"] = (
        "Horizon Enhanced 0.4.3 for Windows x64\n\n"
        "Extract everything and run Launch-Horizon.cmd. Requires locally prepared "
        "Minecraft Java 26.3 resources from Horizon.\n"
        "Faithful 32x (26.3) is bundled unmodified. It is selected for newly created "
        "Enhanced profiles; existing profiles can enable it in Options > Resource Packs.\n"
        "Existing worlds, selected packs and graphics settings are not changed. "
        "BSL is not bundled. Existing shaders remain available; "
        "obtain BSL from https://www.capttatsu.com/bslshaders.\n"
        "See FAITHFUL-NOTICE.txt and THIRD_PARTY_NOTICES.md.\n"
    ).encode()
    files["START-HERE-RU.txt"] = (
        "Horizon Enhanced 0.4.3 для Windows x64\n\n"
        "Распакуйте архив целиком и запустите Launch-Horizon.cmd. "
        "Требуются ранее подготовленные в Horizon файлы Minecraft Java 26.3.\n"
        "Faithful 32x включается в новом профиле автоматически. "
        "В существующем профиле выберите Faithful в меню «Настройки → Наборы ресурсов».\n"
        "Миры, выбранные наборы ресурсов и настройки графики не изменяются. "
        "BSL не входит в архив, уже установленные шейдеры остаются доступны.\n"
        "Faithful Resource Pack: https://faithfulpack.net/\n"
        "Лицензия: https://faithfulpack.net/license\n"
    ).encode("utf-8-sig")
    files["BUILD.json"] = json_bytes({
        "version": VERSION, "target": "x86_64-pc-windows-msvc", "upgrader": False,
        "base_release": "v0.4.1", "base_archive_sha256": BASE,
        "files": {p: sha(b) for p, b in files.items()},
    })
    with ZipFile(output, "x", ZIP_DEFLATED, compresslevel=6) as z:
        for path, data in sorted(files.items()):
            zi = ZipInfo(PREFIX + path, (2026, 12, 18, 0, 0, 0))
            zi.compress_type = ZIP_DEFLATED
            z.writestr(zi, data)
    with ZipFile(output) as verified:
        assert verified.testzip() is None
        for path, data in files.items():
            assert sha(verified.read(PREFIX + path)) == sha(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "faithful", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    package(args.base, args.faithful, args.output)
