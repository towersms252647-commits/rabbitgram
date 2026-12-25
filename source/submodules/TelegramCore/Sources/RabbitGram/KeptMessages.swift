import Foundation
import Postbox
import SwiftSignalKit

/// Настройки, которые меняются на экране «Данные и память».
public enum RabbitGramSettings {
    public static let keepDeletedMessagesKey = "rabbitgram.keepDeletedMessages"
    public static let keepEditHistoryKey = "rabbitgram.keepEditHistory"

    public static var keepDeletedMessages: Bool {
        return UserDefaults.standard.object(forKey: self.keepDeletedMessagesKey) as? Bool ?? true
    }

    public static var keepEditHistory: Bool {
        return UserDefaults.standard.object(forKey: self.keepEditHistoryKey) as? Bool ?? true
    }
}

/// Пометка: сообщение удалено на сервере, но оставлено на этом устройстве.
public final class KeptDeletedMessageAttribute: MessageAttribute {
    public let date: Int32

    public init(date: Int32) {
        self.date = date
    }

    required public init(decoder: PostboxDecoder) {
        self.date = decoder.decodeInt32ForKey("d", orElse: 0)
    }

    public func encode(_ encoder: PostboxEncoder) {
        encoder.encodeInt32(self.date, forKey: "d")
    }
}

/// Прежние тексты сообщения, от старых к новым. У каждого своя дата отправки или правки.
public final class KeptEditHistoryMessageAttribute: MessageAttribute {
    public let dates: [Int32]
    public let texts: [String]

    public init(dates: [Int32], texts: [String]) {
        self.dates = dates
        self.texts = texts
    }

    required public init(decoder: PostboxDecoder) {
        self.dates = decoder.decodeInt32ArrayForKey("d")
        self.texts = decoder.decodeStringArrayForKey("t")
    }

    public func encode(_ encoder: PostboxEncoder) {
        encoder.encodeInt32Array(self.dates, forKey: "d")
        encoder.encodeStringArray(self.texts, forKey: "t")
    }
}

public extension Message {
    var isKeptAfterDeletion: Bool {
        return self.attributes.contains(where: { $0 is KeptDeletedMessageAttribute })
    }

    var keptEditHistory: KeptEditHistoryMessageAttribute? {
        return self.attributes.first(where: { $0 is KeptEditHistoryMessageAttribute }) as? KeptEditHistoryMessageAttribute
    }
}

/// Только обычные сообщения облачных чатов. Исчезающие сообщения и секретные чаты не трогаем:
/// они должны пропадать, как задумал отправитель (этого требуют и правила Telegram API).
private func canKeepLocally(_ message: Message) -> Bool {
    if message.id.namespace != Namespaces.Message.Cloud || message.id.peerId.namespace == Namespaces.Peer.SecretChat {
        return false
    }
    return !message.attributes.contains(where: { $0 is AutoremoveTimeoutMessageAttribute || $0 is AutoclearTimeoutMessageAttribute })
}

/// Помечает входящие сообщения, которые удалил сервер, и возвращает те, что надо оставить. Остальные удаляются как обычно.
func keepDeletedMessages(transaction: Transaction, ids: [MessageId]) -> Set<MessageId> {
    var kept = Set<MessageId>()
    let isEnabled = RabbitGramSettings.keepDeletedMessages
    let date = Int32(Date().timeIntervalSince1970)
    for id in ids {
        guard let message = transaction.getMessage(id) else {
            continue
        }
        if message.isKeptAfterDeletion {
            kept.insert(id)
            continue
        }
        guard isEnabled, message.flags.contains(.Incoming), canKeepLocally(message), !message.media.contains(where: { $0 is TelegramMediaAction }) else {
            continue
        }
        transaction.updateMessage(id, update: { currentMessage in
            var tags = currentMessage.tags
            tags.remove(.pinned)
            return .update(StoreMessage(updating: currentMessage, attributes: currentMessage.attributes + [KeptDeletedMessageAttribute(date: date)], tags: tags))
        })
        kept.insert(id)
    }
    return kept
}

/// Добавляет прежний текст в историю правок, если он изменился.
func appendKeptEditHistory(previous: Message, updatedText: String, attributes: inout [MessageAttribute]) {
    guard RabbitGramSettings.keepEditHistory, previous.text != updatedText, !previous.text.isEmpty, canKeepLocally(previous) else {
        return
    }
    var dates = previous.keptEditHistory?.dates ?? []
    var texts = previous.keptEditHistory?.texts ?? []
    let editDate = (previous.attributes.first(where: { $0 is EditedMessageAttribute }) as? EditedMessageAttribute)?.date ?? 0
    dates.append(editDate != 0 ? editDate : previous.timestamp)
    texts.append(previous.text)
    // Некоторые боты правят одно сообщение без остановки.
    let limit = 50
    attributes.removeAll(where: { $0 is KeptEditHistoryMessageAttribute })
    attributes.append(KeptEditHistoryMessageAttribute(dates: Array(dates.suffix(limit)), texts: Array(texts.suffix(limit))))
}

/// Серверная копия сообщения не знает о наших пометках, поэтому переносим их при каждом обновлении.
func mergeKeptAttributes(previous: [MessageAttribute], updated: inout [MessageAttribute]) {
    if let attribute = previous.first(where: { $0 is KeptDeletedMessageAttribute }), !updated.contains(where: { $0 is KeptDeletedMessageAttribute }) {
        updated.append(attribute)
    }
    if let attribute = previous.first(where: { $0 is KeptEditHistoryMessageAttribute }), !updated.contains(where: { $0 is KeptEditHistoryMessageAttribute }) {
        updated.append(attribute)
    }
}

public extension TelegramEngine.Messages {
    /// Убирает с устройства сообщения, которых на сервере уже нет.
    func removeKeptMessages(ids: [MessageId]) -> Signal<Never, NoError> {
        let mediaBox = self.account.postbox.mediaBox
        return self.account.postbox.transaction { transaction -> Void in
            _internal_deleteMessages(transaction: transaction, mediaBox: mediaBox, ids: ids)
        }
        |> ignoreValues
    }
}
