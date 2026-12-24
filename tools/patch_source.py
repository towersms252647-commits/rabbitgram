"""Минимальные правки исходников Telegram перед сборкой. Запуск: patch_source.py <папка с исходниками>."""
import sys
from pathlib import Path

root = Path(sys.argv[1])


def replace(path, old, new):
    file = root / path
    text = file.read_text(encoding="utf-8")
    if text.count(old) != 1:
        sys.exit(f"{path}: ожидалось одно вхождение, найдено {text.count(old)}: {old!r}")
    file.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


# Ключи API читаются из Info.plist: их вписывают в готовый IPA на своём компьютере (ipa_tool.py keys),
# поэтому в сборке, логах и кэше GitHub ключей нет.
config = "submodules/BuildConfig/Sources/BuildConfig.m"
replace(config, "_apiId = APP_CONFIG_API_ID;",
        '_apiId = (int32_t)[[[NSBundle mainBundle] objectForInfoDictionaryKey:@"RGApiId"] intValue];')
replace(config, "_apiHash = @(APP_CONFIG_API_HASH);",
        '_apiHash = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"RGApiHash"] ?: @"";')

# Отладочные символы не нужны, а места занимают много.
make = "build-system/Make/Make.py"
replace(make, "                '--apple_generate_dsym',\n", "")
replace(make, "                '--output_groups=+dsyms',\n", "")

# Без виджетов, «Поделиться» и других расширений: их сложно подписать бесплатным Apple ID.
with (root / ".bazelrc").open("a", encoding="utf-8", newline="\n") as file:
    file.write("\nbuild --//Telegram:disableExtensions\n")
print("Исходники подготовлены")
