import CoreGraphics
import Foundation

let args = CommandLine.arguments
guard args.count >= 3, let x = Double(args[2]), let y = Double(args[3]) else {
    FileHandle.standardError.write("usage: mouse-helper move|click X Y\n".data(using: .utf8)!)
    exit(2)
}
let point = CGPoint(x: x, y: y)
CGWarpMouseCursorPosition(point)
if args[1] == "click" {
    usleep(60000)
    guard let down = CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown,
                             mouseCursorPosition: point, mouseButton: .left),
          let up = CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp,
                           mouseCursorPosition: point, mouseButton: .left) else {
        exit(3)
    }
    down.post(tap: .cghidEventTap)
    usleep(60000)
    up.post(tap: .cghidEventTap)
}
