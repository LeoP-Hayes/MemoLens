import ImageIO
import PhotosUI
import SwiftUI
import UIKit
import UniformTypeIdentifiers

struct PreparedPhoto: Identifiable {
    let id: UUID
    let image: UIImage
    let upload: UploadFile
    var asset: AssetResponse?
    var progress: Double
    var error: APIError?
}

enum PhotoQuality: String, CaseIterable, Codable, Identifiable, Sendable {
    case economical
    case balanced
    case high

    static let defaultsKey = "photoQuality"

    var id: String { rawValue }

    var title: String {
        switch self {
        case .economical: "省流"
        case .balanced: "均衡"
        case .high: "高清"
        }
    }

    var detail: String {
        switch self {
        case .economical: "最长边 1280 px · JPEG 72%"
        case .balanced: "最长边 2048 px · JPEG 88%"
        case .high: "最长边 4096 px · JPEG 94%"
        }
    }

    fileprivate var maximumEdge: CGFloat {
        switch self {
        case .economical: 1280
        case .balanced: 2048
        case .high: 4096
        }
    }

    fileprivate var compressionQuality: Double {
        switch self {
        case .economical: 0.72
        case .balanced: 0.88
        case .high: 0.94
        }
    }

    static func current(userDefaults: UserDefaults = .standard) -> PhotoQuality {
        guard let rawValue = userDefaults.string(forKey: defaultsKey) else {
            return .balanced
        }
        return PhotoQuality(rawValue: rawValue) ?? .balanced
    }
}

enum PhotoPreparation {
    static func load(
        _ items: [PhotosPickerItem],
        maximumCount: Int,
        quality: PhotoQuality = PhotoQuality.current()
    ) async throws
        -> [PreparedPhoto]
    {
        var photos: [PreparedPhoto] = []
        for item in items.prefix(maximumCount) {
            try Task.checkCancellation()
            guard let source = try await item.loadTransferable(type: Data.self) else {
                throw APIError.invalidImage
            }
            photos.append(try prepare(source, quality: quality))
        }
        return photos
    }

    static func prepare(
        _ source: Data,
        quality: PhotoQuality = PhotoQuality.current()
    ) throws -> PreparedPhoto {
        guard let image = UIImage(data: source) else { throw APIError.invalidImage }
        let sourceSize = image.size
        guard sourceSize.width > 0, sourceSize.height > 0 else { throw APIError.invalidImage }
        let scale = min(1, quality.maximumEdge / max(sourceSize.width, sourceSize.height))
        let targetSize = CGSize(
            width: max(1, (sourceSize.width * scale).rounded()),
            height: max(1, (sourceSize.height * scale).rounded())
        )
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        format.opaque = true
        let normalized = UIGraphicsImageRenderer(size: targetSize, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: targetSize))
        }
        guard let cgImage = normalized.cgImage else {
            throw APIError.invalidImage
        }
        let jpeg = try encodeJPEG(
            cgImage,
            source: source,
            compressionQuality: quality.compressionQuality
        )
        return PreparedPhoto(
            id: UUID(),
            image: normalized,
            upload: UploadFile(
                data: jpeg,
                fileName: "photo-\(UUID().uuidString).jpg",
                mediaType: "image/jpeg"
            ),
            asset: nil,
            progress: 0,
            error: nil
        )
    }

    private static func encodeJPEG(
        _ image: CGImage,
        source: Data,
        compressionQuality: Double
    ) throws -> Data {
        let output = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(
            output,
            UTType.jpeg.identifier as CFString,
            1,
            nil
        ) else {
            throw APIError.invalidImage
        }
        var properties: [CFString: Any] = [
            kCGImageDestinationLossyCompressionQuality: compressionQuality,
            kCGImagePropertyOrientation: 1,
        ]
        if let sourceImage = CGImageSourceCreateWithData(source as CFData, nil),
            let sourceProperties = CGImageSourceCopyPropertiesAtIndex(sourceImage, 0, nil)
                as? [CFString: Any]
        {
            if let exif = sourceProperties[kCGImagePropertyExifDictionary]
                as? [CFString: Any]
            {
                var preservedExif: [CFString: Any] = [:]
                for key in [
                    kCGImagePropertyExifDateTimeOriginal,
                    kCGImagePropertyExifDateTimeDigitized,
                ] where exif[key] != nil {
                    preservedExif[key] = exif[key]
                }
                if !preservedExif.isEmpty {
                    properties[kCGImagePropertyExifDictionary] = preservedExif
                }
            }
            if let tiff = sourceProperties[kCGImagePropertyTIFFDictionary]
                as? [CFString: Any],
                let dateTime = tiff[kCGImagePropertyTIFFDateTime]
            {
                properties[kCGImagePropertyTIFFDictionary] = [
                    kCGImagePropertyTIFFDateTime: dateTime
                ]
            }
        }
        CGImageDestinationAddImage(destination, image, properties as CFDictionary)
        guard CGImageDestinationFinalize(destination) else {
            throw APIError.invalidImage
        }
        return output as Data
    }
}
