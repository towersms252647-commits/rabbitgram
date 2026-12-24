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

# Бесплатная подпись может не дать приложению App Group. Telegram в этом случае прерывает запуск
# и оставляет пустой экран, поэтому берём личную папку приложения (расширений, которым нужна общая, нет).
delegate = "submodules/TelegramUI/Sources/AppDelegate.swift"
replace(delegate, """        let maybeAppGroupUrl = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName)
""", """        let signedAppGroupUrl = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName)
        let maybeAppGroupUrl: URL? = signedAppGroupUrl ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?.appendingPathComponent("RabbitGramData", isDirectory: true)
        if let url = maybeAppGroupUrl {
            // Ключ базы пишется сюда сразу при запуске, поэтому папка должна уже существовать.
            let _ = try? FileManager.default.createDirectory(atPath: rootPathForBasePath(url.path), withIntermediateDirectories: true, attributes: nil)
        }
        self.showLaunchDiagnosticsIfStuck(hasAppGroup: signedAppGroupUrl != nil)
""")
replace(delegate, """        configuration.sharedContainerIdentifier = appGroupName
""", """        if FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupName) != nil {
            configuration.sharedContainerIdentifier = appGroupName
        }
""")
# Если за 20 секунд не появился ни вход, ни список чатов, вместо пустого экрана видно, что проверить.
replace(delegate, """    private var urlSessions: [URLSession] = []
""", """    private func showLaunchDiagnosticsIfStuck(hasAppGroup: Bool) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 20.0) { [weak self] in
            guard let self, self.contextValue == nil, self.authContextValue == nil, let window = self.window else {
                return
            }
            let info = Bundle.main.infoDictionary ?? [:]
            let hasKeys = ((info["RGApiId"] as? NSString)?.intValue ?? (info["RGApiId"] as? NSNumber)?.int32Value ?? 0) != 0
            let label = UILabel(frame: window.bounds.insetBy(dx: 24.0, dy: 80.0))
            label.numberOfLines = 0
            label.textAlignment = .center
            label.textColor = .systemRed
            label.font = UIFont.systemFont(ofSize: 16.0)
            label.text = "RabbitGram не смог запуститься\\n\\nBundle ID: \\(Bundle.main.bundleIdentifier ?? "?")\\nApp Group: \\(hasAppGroup ? "есть" : "нет")\\nКлючи API: \\(hasKeys ? "есть" : "нет")\\niOS: \\(UIDevice.current.systemVersion)\\n\\nПришлите снимок этого экрана. Нажмите, чтобы скрыть."
            label.isUserInteractionEnabled = true
            label.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(self.hideLaunchDiagnostics(_:))))
            window.addSubview(label)
        }
    }

    @objc private func hideLaunchDiagnostics(_ recognizer: UITapGestureRecognizer) {
        recognizer.view?.removeFromSuperview()
    }

    private var urlSessions: [URLSession] = []
""")

# Отладочные символы не нужны, а места занимают много.
make = "build-system/Make/Make.py"
replace(make, "                '--apple_generate_dsym',\n", "")
replace(make, "                '--output_groups=+dsyms',\n", "")

# Без виджетов, «Поделиться» и других расширений: их сложно подписать бесплатным Apple ID.
with (root / ".bazelrc").open("a", encoding="utf-8", newline="\n") as file:
    file.write("\nbuild --//Telegram:disableExtensions\n")
print("Исходники подготовлены")
