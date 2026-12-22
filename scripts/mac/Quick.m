#include <sys/stat.h>
// Separate TCC identity: the already installed join helper is not rebuilt.
#define main unusedJoinEntry
#import "Meeting.m"
#undef main
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#import <Vision/Vision.h>

static BOOL isHome(NSArray *nodes) {
    id root=nodes.firstObject;
    if (![str(root,@"AXRole") isEqual:@"AXWindow"] ||
        ![values(root) containsObject:@"腾讯会议"]) return NO;
    for (id e in nodes) {
        NSString *k=str(e,@"AXIdentifier");
        if ([k containsString:@"page/home."] &&
            [k containsString:@"HomeMeetingListWidget"]) return YES;
    }
    return NO;
}

static BOOL prefs(NSArray *nodes) {
    for (id e in nodes)
        if ([str(e,@"AXIdentifier") containsString:@".SettingPanelDialog."]) return YES;
    return NO;
}

// Never change global preferences for the user. Check the actual general pane.
static BOOL mediaDisabled(NSArray *nodes) {
    int mic=0, cam=0;
    for (id e in nodes) {
        NSString *key=widget(e);
        if (![key containsString:@".SettingsCommonWidget."] ||
            ![str(e,@"AXRole") isEqual:@"AXCheckBox"]) continue;
        BOOL audio=[key hasSuffix:@".MeetingSettingCommonItemWidget.入会开启麦克风"];
        BOOL video=[key hasSuffix:@".MeetingSettingCommonItemWidget.入会开启摄像头"];
        if (!(audio || video)) continue;
        id value=attr(e,@"AXValue");
        if (![value isKindOfClass:NSNumber.class] || [value integerValue]!=0) return NO;
        mic+=audio;cam+=video;
    }
    return mic==1 && cam==1;
}

static NSString *beforeQuick(NSArray *sets) {
    int homes=0;
    for (NSArray *nodes in sets) {
        if (occupied(nodes) || activeCard(nodes,@"")!=CardAbsent) return @"create_busy";
        if ([failure(visibleText(nodes)) isEqual:@"logged_out"]) return @"create_login";
        if (isHome(nodes) && !minimized(nodes)) {
            homes++;
            // The observed client exposes a single flat list. A previous number
            // or an existing schedule is ambiguous and cannot be new evidence.
            for (id n in nodes) {
                if (![str(n,@"AXRole") isEqual:@"AXStaticText"]) continue;
                for (NSString *v in values(n))
                    if (numberOnly(v) || labelledNumber(v) || [v isEqual:@"进行中"])
                        return @"create_busy";
            }
        } else if (!prefs(nodes) && !minimized(nodes)) return @"create_home";
    }
    return homes==1 ? nil : @"create_home";
}

// Only the fresh structured home card or verified joined details may supply the result.
// No OCR, screen image, clipboard or URLs are used to retrieve a code.
static NSString *verifiedCode(NSArray *sets,pid_t pid) {
    int rooms=0, homes=0, details=0;
    NSString *confirmedDetail=nil;
    NSString *candidate=nil;
    for (NSArray *nodes in sets) {
        NSString *visible=visibleText(nodes);
        if (matches(visible,@"创建会议失败|无法发起会议|无法创建会议|暂无创建权限|没有创建权限|发起会议失败")) return @"create_failed";
        if (failure(visible) || meetingField(nodes)) return @"create_check";
        if (roomLayout(nodes) || inCall(nodes)) rooms++;
        // The explicit details pane is a second read-only source when the
        // home card is collapsed. Require the native disabled joined badge
        // and the dedicated number field in the same pane.
        if (joinedBadge(nodes)) {
            details++;
            for (id e in nodes) {
                if (![widget(e) hasSuffix:@".MeetingCodeWidget.MeetingCodeTitle"] ||
                    ![str(e,@"AXRole") isEqual:@"AXStaticText"]) continue;
                for (NSString *v in values(e)) {
                    NSString *n=numberOnly(v)? digits(v):labelledNumber(v);
                    if (!n || detailCode(nodes,n)!=CodeMatch) continue;
                    if (confirmedDetail && ![confirmedDetail isEqual:n]) return @"create_check";
                    confirmedDetail=n;
                }
            }
        }
        if (!isHome(nodes)) continue;
        homes++;
        for (id e in nodes) {
            if (![str(e,@"AXRole") isEqual:@"AXStaticText"]) continue;
            NSString *key=str(e,@"AXIdentifier");
            if (![key containsString:@"HomeMeetingListWidget"]) continue;
            for (NSString *v in values(e)) {
                if (!numberOnly(v)) continue;
                NSString *n=digits(v);
                if (activeCard(nodes,n)!=CardTarget) continue;
                if (candidate && ![candidate isEqual:n]) return @"create_check";
                candidate=n;
            }
        }
    }
    if (rooms!=1 || homes!=1 || details>1) return @"create_check";
    if (details && !confirmedDetail) return @"create_check";
    if (candidate && confirmedDetail && ![candidate isEqual:confirmedDetail]) return @"create_check";
    if (!candidate && confirmedDetail) {
        for (NSArray *nodes in sets) if (isHome(nodes)) {
            CardCheck check=activeCard(nodes,confirmedDetail);
            if (check!=CardAbsent && check!=CardTarget) return @"create_check";
        }
        candidate=confirmedDetail;
    }
    if (!candidate) return @"create_check";
    if (candidate.length==10) return @"create_personal";
    if (candidate.length!=9) return @"create_check";
    return [NSString stringWithFormat:@"created:%d:%@",pid,candidate];
}

static BOOL readPoint(id window,CGRect *frame) {
    id pos=attr(window,@"AXPosition"), size=attr(window,@"AXSize");
    if (!pos || !size || CFGetTypeID((__bridge CFTypeRef)pos)!=AXValueGetTypeID() ||
        CFGetTypeID((__bridge CFTypeRef)size)!=AXValueGetTypeID()) return NO;
    return AXValueGetValue((__bridge AXValueRef)pos,kAXValueCGPointType,&frame->origin) &&
           AXValueGetValue((__bridge AXValueRef)size,kAXValueCGSizeType,&frame->size);
}

static void step(void) {
    [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.08]];
}

static BOOL openGeneral(id app) {
    id bar=attr(app,@"AXMenuBar");
    for (id menu in attr(bar,@"AXChildren")) {
        if (![nameOf(menu) isEqual:@"腾讯会议"]) continue;
        NSMutableArray *entries=[NSMutableArray array];
        collect(menu,entries,0);
        for (id e in entries) {
            if (![str(e,@"AXRole") isEqual:@"AXMenuItem"]) continue;
            if (matches(nameOf(e),@"^偏好设置(…|\\.\\.\\.)?$")) return press(e);
        }
    }
    return NO;
}

static BOOL ensureMedia(id app) {
    BOOL opened=NO;
    for (int i=0;i<22;i++) {
        NSArray *sets=windows(app);
        if (beforeQuick(sets)) return NO;
        for (NSArray *nodes in sets) if (prefs(nodes)) {
            if (minimized(nodes)) return NO;
            if (mediaDisabled(nodes)) {
                return press(attr(nodes.firstObject,@"AXCloseButton"));
            }
            for (id e in nodes) {
                if ([str(e,@"AXRole") isEqual:@"AXCheckBox"] &&
                    [nameOf(e) isEqual:@"常规设置"] && ![attr(e,@"AXValue") boolValue])
                    press(e);
            }
            opened=YES;
        }
        if (!opened) {
            if (!openGeneral(app)) return NO;
            opened=YES;
        }
        step();
    }
    return NO;
}

// Each image exists only inside one request. Never use an application-wide or
// display-wide capture. Geometry is relative to the current Tencent home window.
static BOOL sameFrame(CGRect a,CGRect b) {
    return fabs(a.origin.x-b.origin.x)<2 && fabs(a.origin.y-b.origin.y)<2 &&
           fabs(a.size.width-b.size.width)<2 && fabs(a.size.height-b.size.height)<2;
}
static SCWindow *homeWindow(pid_t pid, CGRect frame) {
    __block SCShareableContent *content=nil;
    __block BOOL done=NO;
    [SCShareableContent getShareableContentExcludingDesktopWindows:YES onScreenWindowsOnly:YES
      completionHandler:^(SCShareableContent *result,NSError *error) {
        dispatch_async(dispatch_get_main_queue(),^{content=error ? nil : result;done=YES;});
    }];
    for (int i=0;i<45 && !done;i++) step();
    SCWindow *chosen=nil;
    for (SCWindow *w in content.windows) {
        if (w.owningApplication.processID!=pid ||
            ![w.owningApplication.bundleIdentifier isEqual:bundleID] ||
            ![w.title isEqual:@"腾讯会议"] || !sameFrame(frame,w.frame) ||
            w.windowLayer!=0 || !w.onScreen) continue;
        if (chosen) return nil;
        chosen=w;
    }
    return chosen;
}

// The Vision boxes are normalized to the selected region (bottom-left origin).
// Keep both the label and the icon in window coordinates until the final click.
static CGRect windowBox(CGRect local, CGRect region) {
    return CGRectMake(region.origin.x+local.origin.x*region.size.width,
                      region.origin.y+local.origin.y*region.size.height,
                      local.size.width*region.size.width,
                      local.size.height*region.size.height);
}

static NSString *actionLabel(NSString *value) {
    // Tencent draws the disclosure triangle beside the text. On this Mac
    // Vision returns U+4E36 or U+FF5E. Allow one such suffix, never a prefix,
    // a fuzzy match or arbitrary text containing a command.
    NSString *text=[clean(value) stringByReplacingOccurrencesOfString:@" " withString:@""];
    if (text.length==5 && [@"vV⌄﹀▼▽˅⌵▾∨⏷丶~" containsString:[text substringFromIndex:4]])
        text=[text substringToIndex:4];
    return [@[@"快速会议",@"加入会议",@"预定会议",@"预约会议",@"预订会议",@"共享屏幕"] containsObject:text] ? text : nil;
}

// A label or disclosure arrow may open a menu. Aim only at the single
// saturated square directly above the verified label. No stored coordinates.
static CGRect quickIcon(CGImageRef image, CGRect label) {
    if (!image || CGRectIsEmpty(label) ||
        !CGRectContainsRect(CGRectMake(0,0,1,1),label)) return CGRectZero;
    int w=(int)CGImageGetWidth(image),h=(int)CGImageGetHeight(image);
    if (w<300 || h<260 || w>8500 || h>6000) return CGRectZero;
    CGFloat scale=MIN(1.,1800./w);
    w=(int)round(w*scale); h=(int)round(h*scale);
    CGFloat unit=label.size.height*h,width=label.size.width*w,mid=CGRectGetMidX(label)*w;
    if (unit<5 || width<15 || width>w*.25) return CGRectZero;
    int top=(int)floor((1-CGRectGetMaxY(label))*h);
    int lower=MAX(0,(int)floor(top-unit*8));
    int left=MAX(0,(int)floor(mid-width*.82)),right=MIN(w,(int)ceil(mid+width*.82));
    if (top<=lower || top>=h || left>=right) return CGRectZero;
    CGColorSpaceRef space=CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx=CGBitmapContextCreate(NULL,w,h,8,w*4,space,
                      kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big);
    CGColorSpaceRelease(space);
    if (!ctx) return CGRectZero;
    CGContextDrawImage(ctx,CGRectMake(0,0,w,h),image);
    const unsigned char *pixels=CGBitmapContextGetData(ctx);
    CGRect target=CGRectZero;
    int first=-1,xmin=w,xmax=-1,candidates=0;
    for (int y=lower;y<=top;y++) {
        int count=0,rowMin=w,rowMax=-1;
        if (y<top) for (int x=left;x<right;x++) {
            const unsigned char *rgb=pixels+4*(y*w+x);
            int light=MAX(MAX(rgb[0],rgb[1]),rgb[2]);
            int dark=MIN(MIN(rgb[0],rgb[1]),rgb[2]);
            if (light-dark>50 && light>125) {
                count++;rowMin=MIN(rowMin,x);rowMax=MAX(rowMax,x);
            }
        }
        if (count>=width*.17) {
            if (first<0) first=y;
            xmin=MIN(xmin,rowMin);xmax=MAX(xmax,rowMax);
        } else if (first>=0) {
            CGFloat sw=xmax-xmin+1,sh=y-first;
            if (xmin>left && xmax<right-1 && first>lower &&
                sw>=.6*width && sw<=1.65*width && sh>=2.1*unit && sh<=7*unit &&
                fabs(sw-sh)<=.20*sw && top-y<=2.1*unit &&
                fabs((xmin+xmax+1)*.5-mid)<.26*width) {
                candidates++;
                target=CGRectMake((CGFloat)xmin/w,1.-(CGFloat)y/h,sw/w,sh/h);
            }
            first=-1;xmin=w;xmax=-1;
        }
    }
    CGContextRelease(ctx);
    return candidates==1 ? target : CGRectZero;
}

static CGRect uniqueQuick(NSArray *labels,NSArray *boxes) {
    CGRect target=CGRectZero;
    int count=0;
    for (NSUInteger i=0;i<labels.count;i++) {
        if (![labels[i] isEqual:@"快速会议"]) continue;
        target=[boxes[i] rectValue];
        count++;
    }
    if (count!=1 || CGRectIsEmpty(target) || CGRectGetMidY(target)<.36) return CGRectZero;
    for (NSUInteger i=0;i<labels.count;i++) {
        NSString *t=labels[i];
        CGRect other=[boxes[i] rectValue];
        if (fabs(CGRectGetMidY(other)-CGRectGetMidY(target))>1.4*target.size.height) continue;
        if (([t isEqual:@"加入会议"] && CGRectGetMaxX(other)<CGRectGetMinX(target)) ||
            (([t isEqual:@"预定会议"] || [t isEqual:@"预约会议"] || [t isEqual:@"预订会议"] ||
              [t isEqual:@"共享屏幕"]) && CGRectGetMinX(other)>CGRectGetMaxX(target))) return target;
    }
    return CGRectZero;
}

static CGRect locate(SCWindow *home) {
    SCContentFilter *filter=[[SCContentFilter alloc] initWithDesktopIndependentWindow:home];
    SCStreamConfiguration *cfg=[SCStreamConfiguration new];
    cfg.showsCursor=NO;
    cfg.ignoreShadowsSingleWindow=YES;
    cfg.width=(size_t)round(home.frame.size.width*filter.pointPixelScale);
    cfg.height=(size_t)round(home.frame.size.height*filter.pointPixelScale);
    if (cfg.width<300 || cfg.height<260 || cfg.width>8500 || cfg.height>6000) return CGRectZero;
    __block BOOL done=NO;
    __block CGRect hit=CGRectZero;
    [SCScreenshotManager captureImageWithFilter:filter configuration:cfg
       completionHandler:^(CGImageRef image,NSError *err){
        @autoreleasepool {
            CGRect result=CGRectZero;
            if (image && !err) {
                VNRecognizeTextRequest *request=[VNRecognizeTextRequest new];
                request.recognitionLevel=VNRequestTextRecognitionLevelAccurate;
                request.recognitionLanguages=@[@"zh-Hans",@"en-US"];
                request.usesLanguageCorrection=NO;
                request.regionOfInterest=CGRectMake(0,0.36,1,0.64);
                VNImageRequestHandler *reader=[[VNImageRequestHandler alloc] initWithCGImage:image options:@{}];
                if ([reader performRequests:@[request] error:nil]) {
                    NSMutableArray *labels=[NSMutableArray array], *rects=[NSMutableArray array];
                    for (VNRecognizedTextObservation *obs in request.results) {
                        VNRecognizedText *text=[obs topCandidates:1].firstObject;
                        if (!text || text.confidence<.45) continue;
                        NSString *name=actionLabel(text.string);
                        if (!name) continue;
                        [labels addObject:name];
                        [rects addObject:[NSValue valueWithRect:windowBox(obs.boundingBox,request.regionOfInterest)]];
                    }
                    result=quickIcon(image,uniqueQuick(labels,rects));
                }
            }
            dispatch_async(dispatch_get_main_queue(),^{hit=result;done=YES;});
        }
    }];
    for (int i=0;i<120 && !done;i++) step();
    return hit;
}

// WindowServer must route the gesture through the active window. Qt may
// ignore events posted directly to its PID without a real pointer transition.
static BOOL stillAt(CGPoint point) {
    CGEventRef e=CGEventCreate(NULL);
    if (!e) return NO;
    CGPoint p=CGEventGetLocation(e);
    CFRelease(e);
    return fabs(p.x-point.x)<3 && fabs(p.y-point.y)<3;
}
static BOOL idleMouse(void) {
    return !CGEventSourceButtonState(kCGEventSourceStateCombinedSessionState,kCGMouseButtonLeft) &&
           !CGEventSourceButtonState(kCGEventSourceStateCombinedSessionState,kCGMouseButtonRight);
}
static BOOL deliverAt(CGPoint point,BOOL (^targetIsSafe)(void)) {
    if (!idleMouse() || !targetIsSafe()) return NO;
    CGEventSourceRef src=CGEventSourceCreate(kCGEventSourceStateHIDSystemState);
    if (!src) return NO;
    CGEventRef move=CGEventCreateMouseEvent(src,kCGEventMouseMoved,point,kCGMouseButtonLeft);
    CGEventRef down=CGEventCreateMouseEvent(src,kCGEventLeftMouseDown,point,kCGMouseButtonLeft);
    CGEventRef up=CGEventCreateMouseEvent(src,kCGEventLeftMouseUp,point,kCGMouseButtonLeft);
    CFRelease(src);
    BOOL sent=NO;
    if (move && down && up) {
        CGEventSetFlags(move,0);
        CGEventSetFlags(down,0);
        CGEventSetFlags(up,0);
        CGEventSetIntegerValueField(down,kCGMouseEventClickState,1);
        CGEventSetIntegerValueField(up,kCGMouseEventClickState,1);
        CGEventPost(kCGHIDEventTap,move);
        step();
        if (stillAt(point) && targetIsSafe() && idleMouse() && stillAt(point)) {
            CGEventSetTimestamp(down,clock_gettime_nsec_np(CLOCK_UPTIME_RAW));
            CGEventPost(kCGHIDEventTap,down);
            usleep(68000);
            CGEventSetTimestamp(up,clock_gettime_nsec_np(CLOCK_UPTIME_RAW));
            CGEventPost(kCGHIDEventTap,up);
            sent=YES;
        }
    }
    if (move) CFRelease(move);
    if (down) CFRelease(down);
    if (up) CFRelease(up);
    return sent;
}

static BOOL topWindow(CGPoint point,CGWindowID wid) {
    NSScreen *main=NSScreen.screens.firstObject;
    if (!main || !wid) return NO;
    NSPoint cocoa=NSMakePoint(point.x,NSMaxY(main.frame)-point.y);
    return [NSWindow windowNumberAtPoint:cocoa belowWindowWithWindowNumber:0]==wid;
}

static BOOL clickIdentified(NSRunningApplication *running,id app,CGRect frame,CGRect hit,CGWindowID wid) {
    if (CGRectIsEmpty(hit)) return NO;
    CGPoint pt=CGPointMake(frame.origin.x+CGRectGetMidX(hit)*frame.size.width,
                           frame.origin.y+(1-CGRectGetMidY(hit))*frame.size.height);
    if (!CGRectContainsPoint(frame,pt)) return NO;
    id system=CFBridgingRelease(AXUIElementCreateSystemWide());
    return deliverAt(pt,^BOOL{
        if (!running.active || running.terminated || beforeQuick(windows(app))) return NO;
        id window=attr(app,@"AXFocusedWindow");
        CGRect now;
        if (!window || !readPoint(window,&now) || !sameFrame(frame,now) ||
            ![values(window) containsObject:@"腾讯会议"]) return NO;
        AXUIElementRef e=NULL;
        pid_t owner=0;
        if (AXUIElementCopyElementAtPosition((__bridge AXUIElementRef)system,pt.x,pt.y,&e)!=kAXErrorSuccess || !e) return NO;
        AXUIElementGetPid(e,&owner);
        CFRelease(e);
        return owner==running.processIdentifier && running.active && topWindow(pt,wid);
    });
}

// This test has no coordinates or application supplied by the caller. It may
// touch only the center of its own temporary, non-editable test window.
@interface ClickTarget : NSObject
@property(nonatomic) NSUInteger count;
-(void)observe:(id)sender;
@end
@implementation ClickTarget
-(void)observe:(id)sender { (void)sender;self.count++; }
@end

static NSString *testDelivery(void) {
    if (!AXIsProcessTrusted()) return @"access";
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
    NSWindow *window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,340,122)
        styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    window.releasedWhenClosed=NO;
    window.title=@"龙虾脑 · 本机点击测试";
    window.sharingType=NSWindowSharingNone;
    ClickTarget *observer=[ClickTarget new];
    NSButton *button=[NSButton buttonWithTitle:@"验证点击（不会建会）" target:observer action:@selector(observe:)];
    button.frame=NSMakeRect(50,35,240,52);
    [window.contentView addSubview:button];
    [window center];
    [window makeKeyAndOrderFront:nil];
    [NSApp activate];
    __block BOOL sent=NO;
    __block BOOL attempted=NO;
    NSTimeInterval start=NSProcessInfo.processInfo.systemUptime;
    while (NSProcessInfo.processInfo.systemUptime-start<3 && !observer.count) {
        @autoreleasepool {
            NSEvent *event=[NSApp nextEventMatchingMask:NSEventMaskAny
                untilDate:[NSDate dateWithTimeIntervalSinceNow:.03] inMode:NSDefaultRunLoopMode dequeue:YES];
            if (event) [NSApp sendEvent:event];
            [NSApp updateWindows];
            if (!attempted && window.isKeyWindow && NSApp.active &&
                NSProcessInfo.processInfo.systemUptime-start>.45) {
                attempted=YES;
                NSPoint c=[window convertPointToScreen:NSMakePoint(170,61)];
                CGPoint point=CGPointMake(c.x,NSMaxY(NSScreen.screens.firstObject.frame)-c.y);
                sent=deliverAt(point,^BOOL{
                    return NSApp.active && window.isKeyWindow && window.visible &&
                           topWindow(point,(CGWindowID)window.windowNumber) &&
                           NSPointInRect([window convertPointFromScreen:c],button.frame);
                });
            }
        }
    }
    [window close];
    return sent && observer.count==1 ? @"test_ok" : (sent ? @"test_ignored" : @"test_focus");
}

static NSString *quickMode(NSString *mode) {
    if ([mode isEqual:@"selftest"]) return testDelivery();
    if ([mode isEqual:@"access"]) {
        NSDictionary *opts=@{(__bridge NSString *)kAXTrustedCheckOptionPrompt:@YES};
        return AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)opts) ? @"ok":@"access";
    }
    if ([mode isEqual:@"screen"]) return CGRequestScreenCaptureAccess() ? @"ok":@"screen";
    if (!AXIsProcessTrusted()) return [mode isEqual:@"status"] ? @"access" : @"create_permission";
    BOOL verify=[mode isEqual:@"verify"];
    if (!verify && !CGPreflightScreenCaptureAccess()) return [mode isEqual:@"status"] ? @"screen" : @"create_permission";
    NSRunningApplication *running=client();
    if (!running) return @"create_login";
    id app=CFBridgingRelease(AXUIElementCreateApplication(running.processIdentifier));
    AXUIElementSetMessagingTimeout((__bridge AXUIElementRef)app,1.0);
    NSArray *sets=windows(app);
    if (verify) return verifiedCode(sets,running.processIdentifier);
    NSString *reason=beforeQuick(sets);
    if (reason) return reason;
    if ([mode isEqual:@"status"]) {
        for (NSArray *nodes in sets) if (prefs(nodes)) return mediaDisabled(nodes)?@"ready":@"create_media";
        return @"home";
    }
    if (![mode isEqual:@"quick"]) return @"create_home";
    [running activateWithOptions:0];
    for (int i=0;i<20 && !running.active;i++) step();
    if (!running.active) return @"create_home";
    if (!ensureMedia(app)) return @"create_media";
    for (int i=0;i<18;i++) {
        step();
        sets=windows(app);
        if (sets.count==1 && isHome(sets.firstObject) && !beforeQuick(sets)) break;
    }
    if (sets.count!=1 || beforeQuick(sets) || !running.active) return @"create_home";
    CGRect frame;
    if (!readPoint([sets.firstObject firstObject],&frame)) return @"create_home";
    SCWindow *home=homeWindow(running.processIdentifier,frame);
    if (!home) return @"create_capture";
    if (beforeQuick(windows(app))) return @"create_home";
    CGRect hit=locate(home);
    if (CGRectIsEmpty(hit)) return @"create_ocr";
    if (!clickIdentified(running,app,frame,hit,home.windowID)) return @"create_focus";
    return [NSString stringWithFormat:@"submitted:%d",running.processIdentifier];
}

#ifndef QUICK_FIXTURE
int main(int argc,const char **argv) {
    @autoreleasepool {
        NSString *mode=argc==2 ? [NSString stringWithUTF8String:argv[1]] : @"status";
        if (![@[@"access",@"screen",@"status",@"quick",@"verify",@"selftest"] containsObject:mode]) return 2;
        // An actual number must only travel to the private pipe of the launcher.
        if ([mode isEqual:@"verify"] || [mode isEqual:@"quick"]) {
            struct stat destination;
            if (fstat(STDOUT_FILENO,&destination) || !S_ISFIFO(destination.st_mode)) return 3;
        }
        @try { puts(quickMode(mode).UTF8String); }
        @catch(NSException *exception) { puts("create_unknown"); }
        fflush(stdout);
    }
    return 0;
}
#endif
