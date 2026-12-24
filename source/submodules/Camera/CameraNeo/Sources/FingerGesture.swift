import AVFoundation
import CoreGraphics
import CoreVideo
import Camera
import ImageIO
import Vision

/// Точки руки в пикселях повёрнутого кадра, ось Y направлена вверх. nil = точка не видна.
struct FingerHand {
    struct Finger {
        var mcp: CGPoint?
        var pip: CGPoint?
        var tip: CGPoint?
    }
    var wrist: CGPoint?
    var index = Finger()
    var middle = Finger()
    var ring = Finger()
    var little = Finger()
}

struct FingerPointing {
    var tip: CGPoint
    var length: CGFloat
}

/// Жест ☝️: указательный выпрямлен вверх, средний, безымянный и мизинец согнуты.
enum FingerPointingGesture {
    static func detect(_ hand: FingerHand) -> FingerPointing? {
        guard let wrist = hand.wrist, let mcp = hand.index.mcp, let pip = hand.index.pip, let tip = hand.index.tip else {
            return nil
        }
        let length = distance(mcp, tip)
        guard length > 20.0,
              angle(mcp, pip, tip) > 150.0,
              tip.y - mcp.y > length * 0.75,
              distance(wrist, tip) > distance(wrist, pip) * 1.1 else {
            return nil
        }
        let others = [hand.middle, hand.ring, hand.little]
        guard others.allSatisfy({ isFolded($0, wrist: wrist) }) else {
            return nil
        }
        return FingerPointing(tip: tip, length: length)
    }

    private static func isFolded(_ finger: FingerHand.Finger, wrist: CGPoint) -> Bool {
        guard let pip = finger.pip, let tip = finger.tip else {
            return true
        }
        return distance(wrist, tip) < distance(wrist, pip) * 1.08
    }

    private static func distance(_ a: CGPoint, _ b: CGPoint) -> CGFloat {
        return hypot(a.x - b.x, a.y - b.y)
    }

    private static func angle(_ a: CGPoint, _ b: CGPoint, _ c: CGPoint) -> CGFloat {
        let u = CGVector(dx: a.x - b.x, dy: a.y - b.y)
        let v = CGVector(dx: c.x - b.x, dy: c.y - b.y)
        let lengths = hypot(u.dx, u.dy) * hypot(v.dx, v.dy)
        guard lengths > 0.0 else {
            return 0.0
        }
        let cosine = max(-1.0, min(1.0, (u.dx * v.dx + u.dy * v.dy) / lengths))
        return acos(cosine) * 180.0 / CGFloat.pi
    }
}

/// Ищет жест на кадре камеры. Результат в долях квадрата кружка: (0, 0) слева сверху, (1, 1) справа снизу.
final class FingerDetector {
    private let request: VNDetectHumanHandPoseRequest

    init() {
        self.request = VNDetectHumanHandPoseRequest()
        self.request.maximumHandCount = 2
    }

    func find(in buffer: CVPixelBuffer, position: Camera.Position, orientation: AVCaptureVideoOrientation) -> FingerPointing? {
        let imageOrientation = fingerImageOrientation(position: position, orientation: orientation)
        let handler = VNImageRequestHandler(cvPixelBuffer: buffer, orientation: imageOrientation)
        guard (try? handler.perform([self.request])) != nil else {
            return nil
        }
        let width = CGFloat(CVPixelBufferGetWidth(buffer))
        let height = CGFloat(CVPixelBufferGetHeight(buffer))
        let size: CGSize
        switch imageOrientation {
        case .left, .leftMirrored, .right, .rightMirrored:
            size = CGSize(width: height, height: width)
        default:
            size = CGSize(width: width, height: height)
        }
        // Из кадра берётся центральный квадрат, как в sourceCoordinate() из CameraNeo.metal.
        let side = min(size.width, size.height)
        for observation in self.request.results ?? [] {
            if let hand = Self.hand(from: observation, size: size), let pointing = FingerPointingGesture.detect(hand) {
                return FingerPointing(
                    tip: CGPoint(
                        x: 0.5 + (pointing.tip.x - size.width / 2.0) / side,
                        y: 0.5 - (pointing.tip.y - size.height / 2.0) / side
                    ),
                    length: pointing.length / side
                )
            }
        }
        return nil
    }

    private static func hand(from observation: VNHumanHandPoseObservation, size: CGSize) -> FingerHand? {
        guard let points = try? observation.recognizedPoints(.all) else {
            return nil
        }
        func point(_ name: VNHumanHandPoseObservation.JointName) -> CGPoint? {
            guard let point = points[name], point.confidence > 0.3 else {
                return nil
            }
            return CGPoint(x: point.location.x * size.width, y: point.location.y * size.height)
        }
        return FingerHand(
            wrist: point(.wrist),
            index: FingerHand.Finger(mcp: point(.indexMCP), pip: point(.indexPIP), tip: point(.indexTip)),
            middle: FingerHand.Finger(mcp: point(.middleMCP), pip: point(.middlePIP), tip: point(.middleTip)),
            ring: FingerHand.Finger(mcp: point(.ringMCP), pip: point(.ringPIP), tip: point(.ringTip)),
            little: FingerHand.Finger(mcp: point(.littleMCP), pip: point(.littlePIP), tip: point(.littleTip))
        )
    }
}

/// Тот же поворот и зеркало, что у sourceDescription() и sourceCoordinate(), но в обозначениях EXIF.
private func fingerImageOrientation(position: Camera.Position, orientation: AVCaptureVideoOrientation) -> CGImagePropertyOrientation {
    let isFront = position == .front
    switch orientation {
    case .landscapeLeft:
        return isFront ? .upMirrored : .down
    case .landscapeRight:
        return isFront ? .downMirrored : .up
    case .portraitUpsideDown:
        return isFront ? .rightMirrored : .left
    default:
        return isFront ? .leftMirrored : .right
    }
}
