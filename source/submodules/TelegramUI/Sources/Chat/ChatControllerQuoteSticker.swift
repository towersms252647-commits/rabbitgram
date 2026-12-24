import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import AccountContext
import AvatarNode
import LocalizedPeerData
import PresentationDataUtils

/// «.q» в ответ на сообщение отправляет картинку-цитату.
func isQuoteStickerCommand(_ text: String) -> Bool {
    // Клавиатура может сама поставить пробел или заглавную букву.
    return text.lowercased().filter({ !$0.isWhitespace }) == ".q"
}

extension ChatControllerImpl {
    func sendQuoteSticker(message: EngineRawMessage?, quotedText: String?) {
        guard let message else {
            self.presentQuoteStickerAlert("Ответь на сообщение и напиши .q, чтобы сделать из него цитату.")
            return
        }
        guard !message.isCopyProtected() else {
            self.presentQuoteStickerAlert("В этом чате запрещено копировать сообщения.")
            return
        }
        var text = quotedText ?? ""
        if text.isEmpty {
            text = message.text
        }
        text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else {
            self.presentQuoteStickerAlert("Пока можно цитировать только сообщения с текстом.")
            return
        }

        let author: EnginePeer?
        let name: String
        if let forwardInfo = message.forwardInfo {
            author = forwardInfo.author.flatMap(EnginePeer.init)
            name = author.flatMap({ self.quoteStickerName($0) }) ?? forwardInfo.authorSignature ?? ""
        } else {
            author = message.effectiveAuthor.flatMap(EnginePeer.init)
            name = author.flatMap({ self.quoteStickerName($0) }) ?? ""
        }

        self.clearInputText()

        let avatar: Signal<UIImage?, NoError>
        if let author {
            avatar = peerAvatarCompleteImage(account: self.context.account, peer: author, size: CGSize(width: 40.0, height: 40.0), font: avatarPlaceholderFont(size: 17.0))
            |> filter { $0 != nil }
            |> take(1)
            |> timeout(2.0, queue: Queue.mainQueue(), alternate: .single(nil))
        } else {
            avatar = .single(nil)
        }
        let _ = (avatar
        |> deliverOnMainQueue).startStandalone(next: { [weak self] avatarImage in
            let colorIndex = author.flatMap({ Int(truncatingIfNeeded: abs($0.id.id._internalGetInt64Value() % 7)) }) ?? 0
            self?.enqueueStickerImage(generateQuoteStickerImage(name: name, text: text, avatar: avatarImage, colorIndex: colorIndex), isMemoji: false)
        })
    }

    private func quoteStickerName(_ peer: EnginePeer) -> String {
        let presentationData = self.context.sharedContext.currentPresentationData.with { $0 }
        return peer.displayTitle(strings: presentationData.strings, displayOrder: presentationData.nameDisplayOrder)
    }

    private func presentQuoteStickerAlert(_ text: String) {
        let presentationData = self.context.sharedContext.currentPresentationData.with { $0 }
        self.present(textAlertController(context: self.context, title: nil, text: text, actions: [
            TextAlertAction(type: .defaultAction, title: presentationData.strings.Common_OK, action: {})
        ]), in: .window(.root))
    }
}

/// Прозрачная картинка шириной 512 пикселей: аватар слева, рядом тёмный пузырь с именем и текстом.
private func generateQuoteStickerImage(name: String, text: String, avatar: UIImage?, colorIndex: Int) -> UIImage {
    let width: CGFloat = 256.0
    let avatarSize: CGFloat = 40.0
    let bubbleX: CGFloat = 50.0
    let insets = UIEdgeInsets(top: 8.0, left: 13.0, bottom: 10.0, right: 13.0)
    let maxTextWidth = width - bubbleX - insets.left - insets.right
    let maxTextHeight: CGFloat = 440.0
    let nameColors: [UInt32] = [0xff8e86, 0xffa357, 0xb18fff, 0x4dd6bf, 0x45e8d1, 0x7ac9ff, 0xff7fd5]

    let nameStyle = NSMutableParagraphStyle()
    nameStyle.lineBreakMode = .byTruncatingTail
    let nameString = NSAttributedString(string: name, attributes: [
        .font: UIFont.systemFont(ofSize: 15.0, weight: .semibold),
        .foregroundColor: UIColor(rgb: nameColors[colorIndex % nameColors.count]),
        .paragraphStyle: nameStyle
    ])
    let textStyle = NSMutableParagraphStyle()
    textStyle.lineBreakMode = .byWordWrapping
    let textString = NSAttributedString(string: text.count > 1000 ? String(text.prefix(1000)) + "…" : text, attributes: [
        .font: UIFont.systemFont(ofSize: 17.0),
        .foregroundColor: UIColor.white,
        .paragraphStyle: textStyle
    ])

    let options: NSStringDrawingOptions = [.usesLineFragmentOrigin, .usesFontLeading, .truncatesLastVisibleLine]
    let nameBounds = nameString.boundingRect(with: CGSize(width: maxTextWidth, height: 24.0), options: options, context: nil)
    let textBounds = textString.boundingRect(with: CGSize(width: maxTextWidth, height: maxTextHeight), options: options, context: nil)
    let nameHeight: CGFloat = name.isEmpty ? 0.0 : ceil(nameBounds.height) + 2.0
    let textHeight = min(maxTextHeight, ceil(textBounds.height))
    let contentWidth = min(maxTextWidth, max(24.0, max(name.isEmpty ? 0.0 : ceil(nameBounds.width), ceil(textBounds.width))))

    let bubble = CGRect(
        x: bubbleX,
        y: 0.0,
        width: contentWidth + insets.left + insets.right,
        height: max(avatarSize, nameHeight + textHeight + insets.top + insets.bottom)
    )

    let format = UIGraphicsImageRendererFormat()
    format.scale = 2.0
    format.opaque = false
    let renderer = UIGraphicsImageRenderer(size: CGSize(width: width, height: ceil(bubble.height)), format: format)
    return renderer.image { _ in
        UIColor(rgb: 0x1f1b2e).setFill()
        UIBezierPath(roundedRect: bubble, cornerRadius: 18.0).fill()
        // Хвостик к аватару в нижнем левом углу.
        let tail = UIBezierPath()
        tail.move(to: CGPoint(x: bubble.minX, y: bubble.maxY - 20.0))
        tail.addQuadCurve(to: CGPoint(x: bubble.minX - 7.0, y: bubble.maxY), controlPoint: CGPoint(x: bubble.minX, y: bubble.maxY - 4.0))
        tail.addQuadCurve(to: CGPoint(x: bubble.minX + 18.0, y: bubble.maxY), controlPoint: CGPoint(x: bubble.minX + 6.0, y: bubble.maxY + 0.5))
        tail.close()
        tail.fill()

        avatar?.draw(in: CGRect(x: 0.0, y: bubble.maxY - avatarSize, width: avatarSize, height: avatarSize))

        let textX = bubble.minX + insets.left
        if !name.isEmpty {
            nameString.draw(with: CGRect(x: textX, y: insets.top, width: contentWidth, height: 24.0), options: options, context: nil)
        }
        textString.draw(with: CGRect(x: textX, y: insets.top + nameHeight, width: contentWidth, height: textHeight), options: options, context: nil)
    }
}
