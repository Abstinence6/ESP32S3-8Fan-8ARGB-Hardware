"""Build the public LC25 4+4 preview without modifying the Altium review artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

from strip_routing import ROUTING, board_items
from web_viewer import stage_viewer

SOURCE_REPOSITORY = "Abstinence6/ESP32S3-8Fan-8ARGB-Hardware"
SOURCE_COMMIT = "c783366c415e84416c2cdd04623931a7d500f461"
BOARD_PATH = Path("hardware/lc-25khz/mixed-4x4/NotOnlyFans.kicad_pcb")
BOARD_SHA256 = "301405b7fc30e64a8bba3a6a75e8c25c48be3de151f8aeb17ce03b9881f59384"
BOARD_URL = f"https://raw.githubusercontent.com/{SOURCE_REPOSITORY}/{SOURCE_COMMIT}/{BOARD_PATH}"
SOURCE_URL = f"https://github.com/{SOURCE_REPOSITORY}/tree/{SOURCE_COMMIT}/{BOARD_PATH.parent}"
ARCHIVE_URL = "https://abstinence6.github.io/ESP32S3-8Fan-8ARGB/"
REVISION = "LC25 4+4 · БЕЗ ТРАСУВАННЯ · НЕ ДЛЯ ВИРОБНИЦТВА"
SVG = "{http://www.w3.org/2000/svg}"


def fetch_board(inputs):
    inputs.mkdir(parents=True)
    subprocess.run(["curl", "-fLsS", "--retry", "2", "--max-time", "60",
                    "-o", inputs / BOARD_PATH.name, BOARD_URL], check=True)


def build_pages(inputs, archive, out, kicad_cli="kicad-cli"):
    board = inputs / BOARD_PATH.name
    bundle = inputs / "kicanvas.js"
    license_path = inputs / "LICENSE.md"
    required = [board, bundle, license_path]
    if archive is not None:
        required.extend((archive / "index.html", archive / "status.json"))
    for path in required:
        if not path.is_file() or path.is_symlink() or not path.stat().st_size:
            raise ValueError(f"Missing Pages input: {path}")
    data = board.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != BOARD_SHA256:
        raise ValueError(f"LC25 PCB SHA-256 mismatch: {digest} (expected {BOARD_SHA256})")
    names = [name for name, _, _ in board_items(data)]
    footprints = names.count(b"footprint")
    if footprints != 242 or set(names) & (ROUTING | {b"zone"}):
        raise ValueError("Expected LC25 placement with 242 footprints and no routing or zones")

    version = subprocess.run([kicad_cli, "--version"], check=True, capture_output=True, text=True).stdout.strip()
    out.mkdir(parents=True)
    for side, layer, flags in (("front", "F", []), ("back", "B", ["--mirror"])):
        target = out / f"{side}.svg"
        subprocess.run([kicad_cli, "pcb", "export", "svg", "--mode-single", "--fit-page-to-board", *flags,
                        "--layers", f"{layer}.Cu,{layer}.Mask,{layer}.Silkscreen,Edge.Cuts",
                        "-o", target, board], check=True)
        if board.read_bytes() != data:
            raise ValueError("LC25 PCB changed during SVG export")
        root = ET.parse(target).getroot()
        geometry = {SVG + tag for tag in ("path", "circle", "polyline", "polygon", "line", "rect", "ellipse")}
        if root.tag != SVG + "svg" or not any(item.tag in geometry for item in root.iter()):
            raise ValueError(f"Empty or invalid {side} SVG")

    archive_url = ARCHIVE_URL
    if archive is not None:
        shutil.copytree(archive, out / "archive")
        archive_url = "archive/index.html"
    (out / "provenance.json").write_text(json.dumps({
        "source_repository": SOURCE_REPOSITORY,
        "source_commit": SOURCE_COMMIT,
        "source_path": BOARD_PATH.as_posix(),
        "source_url": BOARD_URL,
        "board_sha256": digest,
        "footprints": footprints,
        "routing_items": 0,
        "rules_pass": False,
        "kicad_cli_version": version,
        "kicanvas_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
    }, indent=2) + "\n", encoding="utf-8")
    (out / "index.html").write_text(f"""<!doctype html>
<html lang="uk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NotOnlyFans — LC25 4+4</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#111922;color:#e3eaf0;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1100px;margin:auto;padding:16px}}h1{{font-size:clamp(26px,5vw,42px);margin:0}}
h2{{font-size:21px}}a{{color:#86d5ef;overflow-wrap:anywhere}}.warn{{color:#ffc079;font-weight:700}}
section{{margin:16px 0;padding:12px;border:1px solid #344454;border-radius:8px;background:#1a2633}}
.plots{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:16px}}
figure{{margin:0}}figcaption{{margin-bottom:6px}}img{{display:block;width:100%;height:auto;background:#fff}}
</style></head><body><main>
<h1>NotOnlyFans · LC25 4+4</h1>
<p class="warn">{REVISION}</p>
<p>FAN1–4: DC/PWM з LC-фільтром; FAN5–8: лише 4-pin PWM зі спільним буфером U7.
242 посадкові місця, без доріжок. Це огляд розміщення, а не підтвердження ERC/DRC чи готовності до виробництва.</p>
<p><a href="#static">Статичні зображення</a> · <a href="{archive_url}">Архів: попередній огляд Altium</a></p>
<h2>Перевірки / експорт</h2>
<p><a href="{SOURCE_URL}">Вихідники зафіксованої ревізії</a> · <a href="provenance.json">Коміт і SHA-256 PCB</a></p>
<section id="static"><h2>Статичний перегляд PCB</h2>
<p>SVG експортовано KiCad з тієї самої плати. JavaScript не потрібен.</p>
<div class="plots">
<figure><figcaption>Лицьова сторона</figcaption><a href="front.svg"><img src="front.svg" alt="LC25 4+4: лицьова сторона PCB"></a></figure>
<figure><figcaption>Зворотна сторона</figcaption><a href="back.svg"><img src="back.svg" alt="LC25 4+4: зворотна сторона PCB"></a></figure>
</div></section>
</main></body></html>
""", encoding="utf-8")
    if not stage_viewer(out, inputs, bundle, license_path, revision=REVISION):
        raise ValueError("LC25 board missing from interactive preview")
    print(f"LC25 Pages verified: {footprints} footprints, no routing; SHA-256 {digest}; KiCad {version}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch")
    fetch.add_argument("--inputs", type=Path, required=True)
    build = commands.add_parser("build")
    for name in ("inputs", "out"):
        build.add_argument("--" + name, type=Path, required=True)
    build.add_argument("--archive", type=Path)
    build.add_argument("--kicad-cli", default="kicad-cli")
    args = parser.parse_args()
    if args.command == "fetch":
        fetch_board(args.inputs)
    else:
        build_pages(args.inputs, args.archive, args.out, args.kicad_cli)


if __name__ == "__main__":
    main()
