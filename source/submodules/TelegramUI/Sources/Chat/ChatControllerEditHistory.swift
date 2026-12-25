import Foundation
import UIKit
import Display
import SwiftSignalKit
import TelegramCore
import TelegramPresentationData
import TelegramStringFormatting
import TextFormat
import ItemListUI
import PresentationDataUtils
import AccountContext

private struct EditHistoryEntry: ItemListNodeEntry {
    let index: Int32
    let isHeader: Bool
    let text: String

    var section: ItemListSectionId {
        return self.index
    }

    var stableId: Int32 {
        return self.index * 2 + (self.isHeader ? 0 : 1)
    }

    var tag: ItemListItemTag? {
        return nil
    }

    static func <(lhs: EditHistoryEntry, rhs: EditHistoryEntry) -> Bool {
        return lhs.stableId < rhs.stableId
    }

    func item(presentationData: ItemListPresentationData, arguments: Any) -> ListViewItem {
        if self.isHeader {
            return ItemListSectionHeaderItem(presentationData: presentationData, text: self.text, sectionId: self.section)
        } else {
            let text = self.text
            return ItemListMultilineTextItem(presentationData: presentationData, text: text, enabledEntityTypes: [], sectionId: self.section, style: .blocks, longTapAction: {
                UIPasteboard.general.string = text
            })
        }
    }
}

/// Экран «История правок»: сверху текущий текст, ниже прежние, от новых к старым. Долгое нажатие копирует текст.
func editHistoryController(context: AccountContext, message: EngineRawMessage) -> ViewController {
    let history = message.keptEditHistory
    let versions = Array(zip(history?.dates ?? [], history?.texts ?? []))
    let currentText = message.text

    let state = context.sharedContext.presentationData
    |> deliverOnMainQueue
    |> map { presentationData -> (ItemListControllerState, (ItemListNodeState, Any)) in
        var entries: [EditHistoryEntry] = [
            EditHistoryEntry(index: 0, isHeader: true, text: "СЕЙЧАС"),
            EditHistoryEntry(index: 0, isHeader: false, text: currentText.isEmpty ? "(без текста)" : currentText)
        ]
        var index: Int32 = 1
        for (date, text) in versions.reversed() {
            let dateText = stringForMediumDate(timestamp: date, strings: presentationData.strings, dateTimeFormat: presentationData.dateTimeFormat)
            entries.append(EditHistoryEntry(index: index, isHeader: true, text: dateText))
            entries.append(EditHistoryEntry(index: index, isHeader: false, text: text))
            index += 1
        }
        let listData = ItemListPresentationData(presentationData)
        let controllerState = ItemListControllerState(presentationData: listData, title: .text("История правок"), leftNavigationButton: nil, rightNavigationButton: nil, backNavigationButton: ItemListBackButton(title: presentationData.strings.Common_Back), animateChanges: false)
        let listState = ItemListNodeState(presentationData: listData, entries: entries, style: .blocks, animateChanges: false)
        return (controllerState, (listState, 0 as Any))
    }
    return ItemListController(context: context, state: state)
}
