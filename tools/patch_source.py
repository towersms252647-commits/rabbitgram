"""Минимальные правки исходников Telegram перед сборкой. Запуск: patch_source.py <папка с исходниками>."""
import shutil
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

# Новые файлы: кролик на пальце и картинка-цитата.
shutil.copytree(Path(__file__).resolve().parent.parent / "source", root, dirs_exist_ok=True)

# Кролик в записи кружка: рисуется поверх камеры в том же проходе видеочипа.
shader = "submodules/Camera/CameraNeo/MetalResources/CameraNeo.metal"
replace(shader, """    texture2d<float, access::write> output [[texture(4)]],
    constant FrameUniforms &uniforms [[buffer(0)]],
    uint2 gid [[thread_position_in_grid]]
) {
    if (gid.x >= output.get_width() || gid.y >= output.get_height()) {
        return;
    }

    constexpr sampler textureSampler(coord::normalized, address::clamp_to_edge, filter::linear);
    float2 outputSize = float2(output.get_width(), output.get_height());
""", """    texture2d<float, access::write> output [[texture(4)]],
    texture2d<float, access::sample> fingerEffect [[texture(5)]],
    constant FrameUniforms &uniforms [[buffer(0)]],
    constant float4 &fingerEffectRect [[buffer(1)]],
    uint2 gid [[thread_position_in_grid]]
) {
    if (gid.x >= output.get_width() || gid.y >= output.get_height()) {
        return;
    }

    constexpr sampler textureSampler(coord::normalized, address::clamp_to_edge, filter::linear);
    float2 outputSize = float2(output.get_width(), output.get_height());
""")
replace(shader, """    float radius = min(outputSize.x, outputSize.y) * 0.5 + 2.0;
""", """    if (fingerEffectRect.z > 0.0) {
        float2 effectCoordinate = (outputCoordinate - fingerEffectRect.xy) / fingerEffectRect.zw;
        if (all(effectCoordinate >= 0.0) && all(effectCoordinate <= 1.0)) {
            result = sourceOver(fingerEffect.sample(textureSampler, effectCoordinate), result);
        }
    }

    float radius = min(outputSize.x, outputSize.y) * 0.5 + 2.0;
""")

processor = "submodules/Camera/CameraNeo/Sources/RoundVideoFrameProcessor.swift"
replace(processor, """    private let decoration: RoundVideoMetalDecoration?
    private var textureCache""", """    private let decoration: RoundVideoMetalDecoration?
    var fingerEffect: FingerEffect?
    private let fingerEffectTexture: MTLTexture
    private var fingerEffectFrameIndex: Int?
    private var textureCache""")
replace(processor, """        var textureCache: CVMetalTextureCache?
        guard""", """        let fingerEffectDescriptor = MTLTextureDescriptor.texture2DDescriptor(
            pixelFormat: .bgra8Unorm,
            width: FingerEffectFrame.side,
            height: FingerEffectFrame.side,
            mipmapped: false
        )
        fingerEffectDescriptor.storageMode = .shared
        fingerEffectDescriptor.usage = .shaderRead
        guard let fingerEffectTexture = device.makeTexture(descriptor: fingerEffectDescriptor) else {
            return nil
        }

        var textureCache: CVMetalTextureCache?
        guard""")
replace(processor, """        self.decoration = decoration
        self.textureCache = textureCache
""", """        self.decoration = decoration
        self.fingerEffectTexture = fingerEffectTexture
        self.textureCache = textureCache
""")
replace(processor, """            encoder.setTexture(output, index: 4)
            encoder.setBytes(&uniforms, length: MemoryLayout<FrameUniforms>.stride, index: 0)
""", """            encoder.setTexture(output, index: 4)
            encoder.setTexture(self.fingerEffectTexture, index: 5)
            encoder.setBytes(&uniforms, length: MemoryLayout<FrameUniforms>.stride, index: 0)
            var fingerEffectRect = self.updateFingerEffect()
            encoder.setBytes(&fingerEffectRect, length: MemoryLayout<SIMD4<Float>>.stride, index: 1)
""")
replace(processor, """    private static func dispatch(
""", """    // isRendering не даёт начать новый кадр, пока видеочип читает текстуру, поэтому хватает одной.
    private func updateFingerEffect() -> SIMD4<Float> {
        guard let placement = self.fingerEffect?.placement(at: CACurrentMediaTime()) else {
            return SIMD4<Float>(0.0, 0.0, 0.0, 0.0)
        }
        if self.fingerEffectFrameIndex != placement.index {
            self.fingerEffectFrameIndex = placement.index
            placement.frame.data.withUnsafeBytes { bytes in
                if let baseAddress = bytes.baseAddress {
                    self.fingerEffectTexture.replace(
                        region: MTLRegionMake2D(0, 0, FingerEffectFrame.side, FingerEffectFrame.side),
                        mipmapLevel: 0,
                        withBytes: baseAddress,
                        bytesPerRow: FingerEffectFrame.bytesPerRow
                    )
                }
            }
        }
        let rect = placement.rect
        return SIMD4<Float>(Float(rect.minX), Float(rect.minY), Float(rect.width), Float(rect.height))
    }

    private static func dispatch(
""")

camera = "submodules/Camera/CameraNeo/Sources/CameraNeo.swift"
replace(camera, """    private var frameProcessor: RoundVideoFrameProcessor?
""", """    private var frameProcessor: RoundVideoFrameProcessor?
    private var fingerEffect: FingerEffect?
""")
replace(camera, """        super.init()

        self.session.usesApplicationAudioSession = true
""", """        super.init()

        if configuration.isRoundVideo && FingerEffect.isEnabled {
            self.fingerEffect = FingerEffect(mediaQueue: self.mediaQueue)
        }

        self.session.usesApplicationAudioSession = true
""")
replace(camera, """                    self.recordingOrientation = orientation
""", """                    self.recordingOrientation = orientation
                    processor.fingerEffect = self.fingerEffect
""")
replace(camera, """        self.recorder?.appendVideoSampleBuffer(
""", """        if let fingerEffect = self.fingerEffect, position == self.positionValue.with({ $0 }), let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) {
            fingerEffect.process(
                pixelBuffer,
                position: position,
                orientation: self.recordingOrientation,
                preview: self.useMultiCam && position == .front ? self.secondaryPreviewView : self.previewView
            )
        }

        self.recorder?.appendVideoSampleBuffer(
""")

# Микрофон Bluetooth-наушников даёт 16 кГц, и с 64 кбит/с запись не стартует (ошибка -11861).
# Для низких частот битрейт выбирает сам кодировщик.
replace("submodules/Camera/CameraNeo/Sources/VideoRecorder.swift", """                audioSettings[AVNumberOfChannelsKey] = format.channelCount
""", """                audioSettings[AVNumberOfChannelsKey] = format.channelCount
                if format.sampleRate < 32000.0 {
                    audioSettings[AVEncoderBitRateKey] = nil
                }
""")

# Кролик на экране съёмки: слой поверх картинки камеры.
preview = "submodules/Camera/CameraNeo/Sources/CameraPreviewView.swift"
replace(preview, """    private let placeholderView = UIImageView()
""", """    private let placeholderView = UIImageView()
    private let fingerEffectLayer = CALayer()
""")
replace(preview, """        self.addSubview(self.placeholderView)
    }
""", """        self.addSubview(self.placeholderView)

        self.fingerEffectLayer.zPosition = 1.0
        self.fingerEffectLayer.isHidden = true
        self.layer.addSublayer(self.fingerEffectLayer)
    }

    /// rect в долях квадрата кружка. Квадрат стоит по центру, его сторона равна короткой стороне картинки.
    func setFingerEffect(image: CGImage?, rect: CGRect) {
        let side = min(self.bounds.width, self.bounds.height)
        let origin = CGPoint(x: (self.bounds.width - side) / 2.0, y: (self.bounds.height - side) / 2.0)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        self.fingerEffectLayer.isHidden = image == nil
        self.fingerEffectLayer.contents = image
        if image != nil {
            self.fingerEffectLayer.frame = CGRect(
                x: origin.x + rect.minX * side,
                y: origin.y + rect.minY * side,
                width: rect.width * side,
                height: rect.height * side
            )
        }
        CATransaction.commit()
    }
""")

# Кролик есть только в новой камере, поэтому сервер не может переключить кружки на старую.
replace("submodules/TelegramUI/Components/VideoMessageCameraScreen/Sources/VideoMessageCameraScreen.swift",
        """experimentalSettings.useModernVideoMessagePipeline ?? (self.context.getAppConfigValue("ios_killswitch_disable_neo_round_camera_v2") == nil)""",
        """experimentalSettings.useModernVideoMessagePipeline ?? true""")

# Переключатель «Эффекты пальцев» внизу экрана «Данные и память».
settings = "submodules/SettingsUI/Sources/Data and Storage/DataAndStorageSettingsController.swift"
replace(settings, """    case connection
    case sensitiveContent
}
""", """    case connection
    case sensitiveContent
    case fingerEffects
    case messageHistory
}
""")
replace(settings, """    case connectionProxy(PresentationTheme, String, String)
""", """    case connectionProxy(PresentationTheme, String, String)
    case fingerEffects(Bool)
    case fingerEffectsInfo
    case keepDeletedMessages(Bool)
    case keepEditHistory(Bool)
    case messageHistoryInfo
""")
replace(settings, """                return DataAndStorageSection.connection.rawValue
""", """                return DataAndStorageSection.connection.rawValue
            case .fingerEffects, .fingerEffectsInfo:
                return DataAndStorageSection.fingerEffects.rawValue
            case .keepDeletedMessages, .keepEditHistory, .messageHistoryInfo:
                return DataAndStorageSection.messageHistory.rawValue
""")
replace(settings, """            case .connectionHeader:
                return 38
""", """            case .fingerEffects:
                return 100
            case .fingerEffectsInfo:
                return 101
            case .keepDeletedMessages:
                return 102
            case .keepEditHistory:
                return 103
            case .messageHistoryInfo:
                return 104
            case .connectionHeader:
                return 38
""")
replace(settings, """            case let .connectionHeader(lhsTheme, lhsText):
""", """            case let .fingerEffects(value):
                if case .fingerEffects(value) = rhs {
                    return true
                } else {
                    return false
                }
            case .fingerEffectsInfo:
                if case .fingerEffectsInfo = rhs {
                    return true
                } else {
                    return false
                }
            case let .keepDeletedMessages(value):
                if case .keepDeletedMessages(value) = rhs {
                    return true
                } else {
                    return false
                }
            case let .keepEditHistory(value):
                if case .keepEditHistory(value) = rhs {
                    return true
                } else {
                    return false
                }
            case .messageHistoryInfo:
                if case .messageHistoryInfo = rhs {
                    return true
                } else {
                    return false
                }
            case let .connectionHeader(lhsTheme, lhsText):
""")
replace(settings, """            case let .connectionHeader(_, text):
""", """            case let .fingerEffects(value):
                return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: "Эффекты пальцев", value: value, sectionId: self.section, style: .blocks, updated: { value in
                    UserDefaults.standard.set(value, forKey: "rabbitgram.fingerEffects")
                })
            case .fingerEffectsInfo:
                return ItemListTextItem(presentationData: presentationData, text: .plain("Подними указательный палец во время записи кружка, и на нём появится кролик."), sectionId: self.section)
            case let .keepDeletedMessages(value):
                return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: "Удалённые сообщения", value: value, sectionId: self.section, style: .blocks, updated: { value in
                    UserDefaults.standard.set(value, forKey: RabbitGramSettings.keepDeletedMessagesKey)
                })
            case let .keepEditHistory(value):
                return ItemListSwitchItem(presentationData: presentationData, systemStyle: .glass, title: "История правок", value: value, sectionId: self.section, style: .blocks, updated: { value in
                    UserDefaults.standard.set(value, forKey: RabbitGramSettings.keepEditHistoryKey)
                })
            case .messageHistoryInfo:
                return ItemListTextItem(presentationData: presentationData, text: .plain("Сообщения, которые удалил собеседник, останутся на этом устройстве с пометкой. Прежний текст изменённых сообщений открывается в меню сообщения. Исчезающие сообщения и секретные чаты не сохраняются."), sectionId: self.section)
            case let .connectionHeader(_, text):
""")
replace(settings, """strings.SocksProxySetup_Title, proxyValue))
""", """strings.SocksProxySetup_Title, proxyValue))
    entries.append(.fingerEffects(UserDefaults.standard.object(forKey: "rabbitgram.fingerEffects") as? Bool ?? true))
    entries.append(.fingerEffectsInfo)
    entries.append(.keepDeletedMessages(RabbitGramSettings.keepDeletedMessages))
    entries.append(.keepEditHistory(RabbitGramSettings.keepEditHistory))
    entries.append(.messageHistoryInfo)
""")

# Команда «.q».
replace("submodules/TelegramUI/Sources/ChatControllerNode.swift", """            var messages: [EnqueueMessage] = []
            
            let effectiveInputText: NSAttributedString
""", """            if effectivePresentationInterfaceState.interfaceState.editMessage == nil, isQuoteStickerCommand(effectivePresentationInterfaceState.interfaceState.composeInputState.inputText.string), let controller = self.controller {
                let replySubject = self.chatPresentationInterfaceState.interfaceState.replyMessageSubject
                controller.sendQuoteSticker(message: replySubject == nil ? nil : self.chatPresentationInterfaceState.replyMessage, quotedText: replySubject?.quote?.text)
                return
            }
            
            var messages: [EnqueueMessage] = []
            
            let effectiveInputText: NSAttributedString
""")

# Удалённые сообщения и история правок. Сама логика в source/…/RabbitGram/KeptMessages.swift.
replace("submodules/TelegramCore/Sources/Account/AccountManager.swift", """    declareEncodable(EditedMessageAttribute.self, f: { EditedMessageAttribute(decoder: $0) })
""", """    declareEncodable(EditedMessageAttribute.self, f: { EditedMessageAttribute(decoder: $0) })
    declareEncodable(KeptDeletedMessageAttribute.self, f: { KeptDeletedMessageAttribute(decoder: $0) })
    declareEncodable(KeptEditHistoryMessageAttribute.self, f: { KeptEditHistoryMessageAttribute(decoder: $0) })
""")
replace("submodules/TelegramCore/Sources/SyncCore/SyncCore_StandaloneAccountTransaction.swift", """                updated.append(previousEphemeralReplacement)
            }
""", """                updated.append(previousEphemeralReplacement)
            }
            mergeKeptAttributes(previous: previous, updated: &updated)
""")
replace("submodules/TelegramCore/Sources/State/ServerMessageMerge.swift", """    var updatedMedia = message.media
""", """    appendKeptEditHistory(previous: previousMessage, updatedText: message.text, attributes: &updatedAttributes)

    var updatedMedia = message.media
""")
replay = "submodules/TelegramCore/Sources/State/Sync/StateReplay+Messages.swift"
replace(replay, """    func applyDeleteMessagesWithGlobalIds(_ ids: [Int32]) {
""", """    func applyDeleteMessagesWithGlobalIds(_ ids: [Int32]) {
        let keptIds = Set(keepDeletedMessages(transaction: transaction, ids: transaction.messageIdsForGlobalIds(ids)).map { $0.id })
        let ids = ids.filter { !keptIds.contains($0) }
""")
replace(replay, """    func applyDeleteMessages(_ ids: [MessageId]) {
""", """    func applyDeleteMessages(_ ids: [MessageId]) {
        let keptIds = keepDeletedMessages(transaction: transaction, ids: ids)
        let ids = ids.filter { !keptIds.contains($0) }
""")
replace("submodules/TelegramCore/Sources/State/StoredMessageConfirmation.swift", """    var regularIds: [MessageId] = []
    var channelIds: [MessageId] = []
""", """    let keptIds = keepDeletedMessages(transaction: transaction, ids: ids)
    let ids = ids.filter { !keptIds.contains($0) }
    var regularIds: [MessageId] = []
    var channelIds: [MessageId] = []
""")
# Сверка истории с сервером: оставленные сообщения больше не проверяются, а новые пропавшие тоже помечаются.
validation = "submodules/TelegramCore/Sources/State/HistoryViewStateValidation.swift"
replace(validation, """    func isMessageValid(_ message: Message) -> Bool {
""", """    func isMessageValid(_ message: Message) -> Bool {
        if message.isKeptAfterDeletion {
            return true
        }
""")
replace(validation, """                                } else {
                                    _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])
""", """                                } else if keepDeletedMessages(transaction: transaction, ids: [id]).isEmpty {
                                    _internal_deleteMessages(transaction: transaction, mediaBox: postbox.mediaBox, ids: [id])
""")
replace(validation, """                    for id in removedMessageIds {
                        if !validMessageIds.contains(id) {
                            _internal_deleteMessages(""", """                    for id in removedMessageIds {
                        if !validMessageIds.contains(id) && keepDeletedMessages(transaction: transaction, ids: [id]).isEmpty {
                            _internal_deleteMessages(""")
replace(validation, """                // The server no longer has it, whatever the view's tag (I-1: untagging it kept a ghost, stamped).
""", """                // The server no longer has it, whatever the view's tag (I-1: untagging it kept a ghost, stamped).
                if !keepDeletedMessages(transaction: transaction, ids: [id]).isEmpty {
                    continue
                }
""")
replace("submodules/TelegramUI/Components/Chat/ChatMessageDateAndStatusNode/Sources/StringForMessageTimestampStatus.swift", """            dateText = "\\(authorTitle), \\(dateText)"
        }
    }
""", """            dateText = "\\(authorTitle), \\(dateText)"
        }
    }
    
    if message.attributes.contains(where: { $0 is KeptDeletedMessageAttribute }) {
        dateText = "удалено \\(dateText)"
    }
""")
menus = "submodules/TelegramUI/Sources/ChatInterfaceStateContextMenus.swift"
replace(menus, """        if !isReplyThreadHead, (!data.messageActions.options.intersection([.deleteLocally, .deleteGlobally]).isEmpty || clearCacheAsDelete) {
""", """        if message.keptEditHistory != nil {
            actions.append(.action(ContextMenuActionItem(text: "История правок", icon: { theme in
                return generateTintedImage(image: UIImage(bundleImageName: "Chat/Context Menu/Edit"), color: theme.actionSheet.primaryTextColor)
            }, action: { _, f in
                controllerInteraction.navigationController()?.pushViewController(editHistoryController(context: context, message: message))
                f(.default)
            })))
        }

        if message.isKeptAfterDeletion {
            // На сервере сообщения уже нет, поэтому убираем только свою копию.
            let keptIds = (selectAll ? messages : [message]).filter({ $0.isKeptAfterDeletion }).map({ $0.id })
            actions.append(.action(ContextMenuActionItem(text: "Удалить у себя", textColor: .destructive, icon: { theme in
                return generateTintedImage(image: UIImage(bundleImageName: "Chat/Context Menu/Delete"), color: theme.actionSheet.destructiveActionTextColor)
            }, action: { _, f in
                let _ = context.engine.messages.removeKeptMessages(ids: keptIds).startStandalone()
                f(.default)
            })))
        } else if !isReplyThreadHead, (!data.messageActions.options.intersection([.deleteLocally, .deleteGlobally]).isEmpty || clearCacheAsDelete) {
""")

# Отладочные символы не нужны, а места занимают много.
make = "build-system/Make/Make.py"
replace(make, "                '--apple_generate_dsym',\n", "")
replace(make, "                '--output_groups=+dsyms',\n", "")

# Без виджетов, «Поделиться» и других расширений: их сложно подписать бесплатным Apple ID.
with (root / ".bazelrc").open("a", encoding="utf-8", newline="\n") as file:
    file.write("\nbuild --//Telegram:disableExtensions\n")
print("Исходники подготовлены")
