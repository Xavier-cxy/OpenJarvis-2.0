// Copyright (c) 2026 [OWNER NAME]. All rights reserved.
#import <Cocoa/Cocoa.h>

int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSURL *home = NSFileManager.defaultManager.homeDirectoryForCurrentUser;
        NSTask *task = [NSTask new];
        task.executableURL = [home URLByAppendingPathComponent:@"OpenJarvis/.venv/bin/python"];
        task.arguments = @[[NSBundle.mainBundle pathForResource:@"start_centre" ofType:@"py"]];
        NSPipe *messages = [NSPipe pipe];
        task.standardOutput = messages;
        task.standardError = messages;
        NSError *error = nil;
        NSString *detail = nil;
        if ([task launchAndReturnError:&error]) {
            NSData *data = [messages.fileHandleForReading readDataToEndOfFile];
            [task waitUntilExit];
            if (task.terminationStatus == 0 &&
                [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@"http://127.0.0.1:8766/centre"]]) return 0;
            detail = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        } else {
            detail = error.localizedDescription;
        }
        NSAlert *alert = [NSAlert new];
        alert.messageText = @"Jarvis could not open";
        alert.informativeText = detail.length ? detail : @"Check your OpenJarvis installation and default browser.";
        [NSApp activateIgnoringOtherApps:YES];
        [alert runModal];
        return 1;
    }
}
