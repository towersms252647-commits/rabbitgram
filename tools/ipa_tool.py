"""Правка готового IPA.

  ipa_tool.py brand <вход.ipa> <выход.ipa> <папка с иконками>   своё название и иконка (делает GitHub)
  ipa_tool.py keys  <вход.ipa> <выход.ipa> <keys.txt>           вписать ключи API (на своём компьютере)
"""
import plistlib
import re
import shutil
import sys
import zipfile
from pathlib import Path

NAME = "RabbitGram"
PHONE_ICONS = ["RabbitIcon60x60"]
PAD_ICONS = PHONE_ICONS + ["RabbitIcon76x76", "RabbitIcon83.5x83.5"]


def rewrite(source, target, edit_plist, extra=None):
    with zipfile.ZipFile(source) as src:
        plists = [n for n in src.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)]
        if len(plists) != 1:
            sys.exit(f"Не нашёл Info.plist приложения в {source}")
        app = plists[0][: -len("Info.plist")]
        info = plistlib.loads(src.read(plists[0]))
        edit_plist(info)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
            for item in src.infolist():
                if item.filename == plists[0]:
                    dst.writestr(item, plistlib.dumps(info, fmt=plistlib.FMT_BINARY), zipfile.ZIP_DEFLATED)
                elif item.filename == app + "embedded.mobileprovision":
                    continue
                elif item.is_dir():
                    dst.writestr(item, b"")
                else:
                    # ZipInfo переносится целиком, поэтому права на запуск и ссылки сохраняются.
                    with src.open(item) as reader, dst.open(item, "w", force_zip64=True) as writer:
                        shutil.copyfileobj(reader, writer, 1 << 20)
            for file in extra or []:
                entry = zipfile.ZipInfo(app + file.name, (2026, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                dst.writestr(entry, file.read_bytes(), zipfile.ZIP_DEFLATED)


def brand(source, target, icons):
    files = sorted(Path(icons).glob("RabbitIcon*.png"))
    if not files:
        sys.exit("Нет иконок")

    def edit(info):
        info["CFBundleDisplayName"] = info["CFBundleName"] = NAME
        info.pop("CFBundleIconName", None)
        info.pop("CFBundleIconFiles", None)
        info["CFBundleIcons"] = {"CFBundlePrimaryIcon": {"CFBundleIconFiles": PHONE_ICONS}}
        info["CFBundleIcons~ipad"] = {"CFBundlePrimaryIcon": {"CFBundleIconFiles": PAD_ICONS}}

    rewrite(source, target, edit, files)


def keys(source, target, keys_file):
    values = {}
    for line in Path(keys_file).read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.partition("=")
        if separator:
            values[name.strip().lower()] = value.strip().strip("\"'")
    # Значения намеренно не печатаются.
    if not re.fullmatch(r"[1-9]\d{0,9}", values.get("api_id", "")) or int(values["api_id"]) > 2**31 - 1:
        sys.exit("api_id в файле ключей должен быть числом")
    if not re.fullmatch(r"[0-9a-fA-F]{32}", values.get("api_hash", "")):
        sys.exit("api_hash в файле ключей должен состоять из 32 символов 0-9 и a-f")

    def edit(info):
        info["RGApiId"] = values["api_id"]
        info["RGApiHash"] = values["api_hash"].lower()

    rewrite(source, target, edit)


if __name__ == "__main__":
    commands = {"brand": brand, "keys": keys}
    if len(sys.argv) != 5 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](*sys.argv[2:])
    print("Готово:", sys.argv[3])
