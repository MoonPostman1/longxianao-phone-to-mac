#import <AppKit/AppKit.h>

// Keep the server attached to this menu item. No login agent and no Terminal.
@interface Dashboard : NSObject<NSApplicationDelegate>
@property(nonatomic, strong) NSStatusItem *item;
@property(nonatomic, strong) NSTask *service;
@property(nonatomic) BOOL stopping;
@end

@implementation Dashboard
- (NSURL *)project {
    return NSBundle.mainBundle.bundleURL.URLByDeletingLastPathComponent;
}
- (void)show:(id)sender {
    [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@"http://127.0.0.1:8444/"]];
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)visible {
    if (self.service.running) [self show:nil];
    return YES;
}
- (void)setup:(id)sender {
    [NSWorkspace.sharedWorkspace openURL:self.project];
}
- (NSTask *)task:(NSString *)mode {
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:@"/bin/bash"];
    task.currentDirectoryURL = self.project;
    task.arguments = @[@"scripts/dashboard.sh",mode];
    task.standardInput = NSFileHandle.fileHandleWithNullDevice;
    task.standardOutput = NSFileHandle.fileHandleWithNullDevice;
    task.standardError = NSFileHandle.fileHandleWithNullDevice;
    return task;
}
- (void)invite:(id)sender {
    [[self task:@"--invite"] launchAndReturnError:nil];
}
- (void)stop:(id)sender {
    [NSApp terminate:nil];
}
- (void)applicationWillTerminate:(NSNotification *)n {
    self.stopping = YES;
    if (self.service.running) [self.service interrupt];
}
- (void)failure {
    if (self.stopping) return;
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"龙虾脑服务已停止";
    alert.informativeText = @"请确认 Mac 已连接可信 Wi-Fi，没有重复启动服务，再打开「启动龙虾脑」。";
    [alert addButtonWithTitle:@"知道了"];
    [NSApp activateIgnoringOtherApps:YES];
    [alert runModal];
    [NSApp terminate:nil];
}
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    self.item = [NSStatusBar.systemStatusBar statusItemWithLength:NSVariableStatusItemLength];
    self.item.button.title = @"龙虾脑";
    NSMenu *menu = [NSMenu new];
    [menu addItemWithTitle:@"打开连接看板" action:@selector(show:) keyEquivalent:@""];
    [menu addItemWithTitle:@"查看邀请码" action:@selector(invite:) keyEquivalent:@""];
    [menu addItemWithTitle:@"打开项目文件夹" action:@selector(setup:) keyEquivalent:@""];
    [menu addItem:NSMenuItem.separatorItem];
    [menu addItemWithTitle:@"停止服务并退出" action:@selector(stop:) keyEquivalent:@""];
    for (NSMenuItem *i in menu.itemArray) if (!i.separatorItem) i.target=self;
    self.item.menu = menu;
    self.service = [self task:@"--lan"];
    __weak Dashboard *owner = self;
    self.service.terminationHandler = ^(NSTask *task){
        dispatch_async(dispatch_get_main_queue(), ^{ [owner failure]; });
    };
    if (![self.service launchAndReturnError:nil]) [self failure];
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *application = NSApplication.sharedApplication;
        __attribute__((objc_precise_lifetime)) Dashboard *delegate = [Dashboard new];
        application.delegate = delegate;
        [application run];
    }
    return 0;
}
