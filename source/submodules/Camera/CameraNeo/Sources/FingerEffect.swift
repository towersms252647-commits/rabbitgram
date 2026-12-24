import AVFoundation
import CoreGraphics
import CoreVideo
import Camera
import Foundation
import ImageIO
import QuartzCore

private final class FingerEffectBundleMarker: NSObject {
}

struct FingerEffectFrame {
    static let side = 300
    static let bytesPerRow = side * 4

    let data: Data
    let image: CGImage

    /// Распаковывает все картинки заранее, чтобы не делать этого во время записи.
    static func loadAll() -> [FingerEffectFrame] {
        guard let bundleUrl = Bundle(for: FingerEffectBundleMarker.self).url(forResource: "CameraNeoBundle", withExtension: "bundle"),
              let bundle = Bundle(url: bundleUrl) else {
            return []
        }
        var result: [FingerEffectFrame] = []
        for index in 0 ..< FingerEffect.frameCount {
            guard let frame = Self.load(name: String(format: "rabbit_%03d", index), bundle: bundle) else {
                return []
            }
            result.append(frame)
        }
        return result
    }

    private static func load(name: String, bundle: Bundle) -> FingerEffectFrame? {
        guard let url = bundle.url(forResource: name, withExtension: "png") ?? bundle.url(forResource: name, withExtension: "png", subdirectory: "Rabbit"),
              let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            return nil
        }
        let colorSpace = CGColorSpaceCreateDeviceRGB()
        let bitmapInfo = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
        var data = Data(count: Self.bytesPerRow * Self.side)
        let rendered = data.withUnsafeMutableBytes { bytes -> Bool in
            guard let context = CGContext(
                data: bytes.baseAddress,
                width: Self.side,
                height: Self.side,
                bitsPerComponent: 8,
                bytesPerRow: Self.bytesPerRow,
                space: colorSpace,
                bitmapInfo: bitmapInfo
            ) else {
                return false
            }
            context.draw(image, in: CGRect(x: 0.0, y: 0.0, width: CGFloat(Self.side), height: CGFloat(Self.side)))
            return true
        }
        guard rendered,
              let provider = CGDataProvider(data: data as CFData),
              let decoded = CGImage(
                width: Self.side,
                height: Self.side,
                bitsPerComponent: 8,
                bitsPerPixel: 32,
                bytesPerRow: Self.bytesPerRow,
                space: colorSpace,
                bitmapInfo: CGBitmapInfo(rawValue: bitmapInfo),
                provider: provider,
                decode: nil,
                shouldInterpolate: true,
                intent: .defaultIntent
              ) else {
            return nil
        }
        return FingerEffectFrame(data: data, image: decoded)
    }
}

/// Кролик на поднятом указательном пальце. Одно и то же состояние рисуется в запись и на экран.
/// Всё, кроме поиска руки и загрузки картинок, выполняется в очереди камеры.
final class FingerEffect {
    struct Placement {
        let index: Int
        let frame: FingerEffectFrame
        /// В долях квадрата кружка, начало слева сверху.
        let rect: CGRect
    }

    private enum Phase {
        case hidden
        case shown(since: Double)
        case leaving(since: Double)
    }

    /// 0-17 появление, 18-77 цикл, 78-89 уход, 30 кадров в секунду.
    static let frameCount = 90
    private static let fps = 30.0
    private static let intro = 18
    private static let loop = 60
    private static let outro = 12
    /// Где на картинке стоят лапы.
    private static let feet = CGPoint(x: 0.5, y: 440.0 / 512.0)
    private static let holdToShow = 0.4
    private static let graceToHide = 0.35

    /// Переключатель в «Данные и память».
    static var isEnabled: Bool {
        return UserDefaults.standard.object(forKey: "rabbitgram.fingerEffects") as? Bool ?? true
    }

    private let mediaQueue: DispatchQueue
    private let detectionQueue = DispatchQueue(label: "Camera.FingerEffect", qos: .userInitiated)
    private let detector = FingerDetector()

    private var frames: [FingerEffectFrame] = []
    private var phase: Phase = .hidden
    private var seenSince: Double?
    private var lastSeen = -Double.infinity
    private var point = CGPoint()
    private var size: CGFloat = 0.0

    private var cameraPosition: Camera.Position?
    private var isDetecting = false
    private var frameNumber = 0
    private var isOnScreen = false

    init(mediaQueue: DispatchQueue) {
        self.mediaQueue = mediaQueue
        self.detectionQueue.async { [weak self] in
            let frames = FingerEffectFrame.loadAll()
            mediaQueue.async { [weak self] in
                self?.frames = frames
            }
        }
    }

    func process(_ buffer: CVPixelBuffer, position: Camera.Position, orientation: AVCaptureVideoOrientation, preview: CameraPreviewView?) {
        guard self.frames.count == Self.frameCount else {
            return
        }
        if self.cameraPosition != position {
            self.cameraPosition = position
            self.phase = .hidden
            self.seenSince = nil
            self.lastSeen = -Double.infinity
        }

        // Руку ищем на каждом втором кадре. Если телефон не успевает, пропускается поиск, а не кадр видео.
        self.frameNumber += 1
        if self.frameNumber % 2 == 0, !self.isDetecting {
            self.isDetecting = true
            self.detectionQueue.async { [weak self] in
                guard let self else {
                    return
                }
                let pointing = autoreleasepool {
                    return self.detector.find(in: buffer, position: position, orientation: orientation)
                }
                self.mediaQueue.async { [weak self] in
                    guard let self else {
                        return
                    }
                    self.isDetecting = false
                    if self.cameraPosition == position {
                        self.update(pointing, time: CACurrentMediaTime())
                    }
                }
            }
        }

        let placement = self.placement(at: CACurrentMediaTime())
        if placement != nil || self.isOnScreen {
            self.isOnScreen = placement != nil
            DispatchQueue.main.async { [weak preview] in
                preview?.setFingerEffect(image: placement?.frame.image, rect: placement?.rect ?? CGRect())
            }
        }
    }

    func placement(at time: Double) -> Placement? {
        guard let index = self.frameIndex(at: time), index < self.frames.count else {
            return nil
        }
        return Placement(
            index: index,
            frame: self.frames[index],
            rect: CGRect(
                x: self.point.x - self.size * Self.feet.x,
                y: self.point.y - self.size * Self.feet.y,
                width: self.size,
                height: self.size
            )
        )
    }

    private func update(_ pointing: FingerPointing?, time: Double) {
        if let pointing {
            let targetSize = min(max(pointing.length * 3.0, 0.34), 0.62)
            let target = CGPoint(x: pointing.tip.x, y: pointing.tip.y - pointing.length * 0.05)
            if case .hidden = self.phase, self.seenSince == nil {
                self.point = target
                self.size = targetSize
            } else {
                // Большие движения догоняем быстро, мелкую дрожь гасим.
                let move = hypot(target.x - self.point.x, target.y - self.point.y)
                let k = min(0.85, 0.3 + move / 0.12)
                self.point.x += (target.x - self.point.x) * k
                self.point.y += (target.y - self.point.y) * k
                self.size += (targetSize - self.size) * 0.15
            }
            if self.seenSince == nil {
                self.seenSince = time
            }
            self.lastSeen = time
        } else if time - self.lastSeen > Self.graceToHide {
            self.seenSince = nil
        }

        switch self.phase {
        case .hidden:
            if let seenSince = self.seenSince, pointing != nil, time - seenSince >= Self.holdToShow {
                self.phase = .shown(since: time)
            }
        case .shown:
            if self.seenSince == nil {
                self.phase = .leaving(since: time)
            }
        case let .leaving(since):
            if time - since >= Double(Self.outro) / Self.fps {
                self.phase = .hidden
                self.seenSince = nil
            }
        }
    }

    private func frameIndex(at time: Double) -> Int? {
        switch self.phase {
        case .hidden:
            return nil
        case let .shown(since):
            let number = max(0, Int((time - since) * Self.fps))
            return number < Self.intro ? number : Self.intro + (number - Self.intro) % Self.loop
        case let .leaving(since):
            let number = max(0, Int((time - since) * Self.fps))
            return number < Self.outro ? Self.intro + Self.loop + number : nil
        }
    }
}
