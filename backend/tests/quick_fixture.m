// Offline check of the compiled helper. Every accessibility element is a dictionary.
// No application lookup, keystroke, real UI access, network request or submission.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>

static AXError fixtureAttribute(AXUIElementRef element,CFStringRef key,CFTypeRef *out) {
    NSDictionary *node = (__bridge NSDictionary *)element;
    id value = node[(__bridge NSString *)key];
    if (!value) return kAXErrorAttributeUnsupported;
    *out = CFBridgingRetain(value);
    return kAXErrorSuccess;
}
#define AXUIElementCopyAttributeValue fixtureAttribute
#define QUICK_FIXTURE
#import "../../scripts/mac/Quick.m"

static NSDictionary *label(NSString *text) {
    return @{@"AXRole":@"AXStaticText", @"AXTitle":text,
        @"AXIdentifier":@"QApplication.wemeet://page/home.schedule_meeting::HomeMeetingListWidget.item"};
}
static NSDictionary *toggle(NSString *name,NSNumber *state) {
    NSString *k=[@"QApplication.SettingPanelDialog.SettingsCommonWidget.QWidget.MeetingSettingCommonItemWidget." stringByAppendingString:name];
    return @{@"AXIdentifier":k, @"AXRole":@"AXCheckBox", @"AXValue":state};
}
int main(void) {
    @autoreleasepool {
        NSDictionary *grid=@{@"AXRole":@"AXStaticText",
          @"AXIdentifier":@"QApplication.wemeet://page/inmeeting_revision.DialogWidget.MainWidget.InMeetingLayoutContainerQtView:123.MeetingMainContainerContribute.AudioGridWidget.PureAudioWidget.SpeakingMembersStatic"};

        NSDictionary *root=@{@"AXRole":@"AXWindow",@"AXTitle":@"腾讯会议"};
        NSDictionary *mic=toggle(@"入会开启麦克风",@0);
        NSDictionary *cam=toggle(@"入会开启摄像头",@0);
        NSArray *homeNodes=@[root,label(@"暂无会议")];
        NSArray *settings=@[mic,cam];
        if (beforeQuick(@[homeNodes]) || beforeQuick(@[settings,homeNodes])) return 1;
        if (![beforeQuick(@[homeNodes,homeNodes]) isEqual:@"create_home"]) return 2;
        if (!mediaDisabled(settings) || mediaDisabled(@[mic]) || mediaDisabled(@[cam]) ||
            mediaDisabled(@[mic,cam,cam])) return 3;
        if (mediaDisabled(@[toggle(@"入会开启麦克风",@1),cam]) ||
            mediaDisabled(@[mic,toggle(@"入会开启摄像头",@1)])) return 4;
        NSArray *room=@[grid];
        NSArray *card=@[root,label(@"11:00-12:00"),label(@"001 234 567"),label(@"进行中")];
        if (![beforeQuick(@[card]) isEqual:@"create_busy"]) return 5;
        if (![beforeQuick(@[homeNodes,room]) isEqual:@"create_busy"]) return 6;
        if (![verifiedCode(@[room,card],21) isEqual:@"created:21:001234567"]) return 7;
        for (NSArray *sets in @[@[room],@[card],@[room,card,card],@[room,room,card],
            @[room,homeNodes],@[room,[card arrayByAddingObject:label(@"101 234 567")]],
            @[room,@[root,label(@"001 234 567"),label(@"进行中")]]]) {
            if (![verifiedCode(sets,21) isEqual:@"create_check"]) return 8;
        }
        NSDictionary *badge=@{@"AXRole":@"AXButton",@"AXTitle":@"已入会",@"AXEnabled":@NO,
            @"AXIdentifier":@"QApplication.main_widget.DialogWidget.MainWidget.bottom_widget.QFWidget.QFPushButton"};
        NSDictionary *field=@{@"AXRole":@"AXStaticText",@"AXValue":@"会议号 111 222 333",
            @"AXIdentifier":@"QApplication.main_widget.DialogWidget.MainWidget.QFScrollArea.main_layout_widget.MeetingCodeWidget.MeetingCodeTitle"};
        NSArray *details=@[badge,field];
        if (![verifiedCode(@[room,homeNodes,details],21) isEqual:@"created:21:111222333"]) return 19;
        if (![verifiedCode(@[room,card,details],21) isEqual:@"create_check"]) return 20;
        if (![verifiedCode(@[room,homeNodes,@[field]],21) isEqual:@"create_check"]) return 21;
        if (![verifiedCode(@[homeNodes,details],21) isEqual:@"create_check"]) return 22;
        NSArray *privateCard=@[root,label(@"11:00-12:00"),label(@"001 234 5678"),label(@"进行中")];
        if (![verifiedCode(@[room,privateCard],21) isEqual:@"create_personal"]) return 9;
        NSValue *left=[NSValue valueWithRect:NSMakeRect(.1,.65,.14,.03)];
        NSValue *center=[NSValue valueWithRect:NSMakeRect(.4,.65,.14,.03)];
        NSValue *lower=[NSValue valueWithRect:NSMakeRect(.2,.15,.14,.03)];
        NSArray *labels=@[@"加入会议",@"快速会议"];
        if (!CGRectEqualToRect(uniqueQuick(labels,@[left,center]),[center rectValue])) return 10;
        if (!CGRectIsEmpty(uniqueQuick(labels,@[center,left])) ||
            !CGRectIsEmpty(uniqueQuick(labels,@[left,lower])) ||
            !CGRectIsEmpty(uniqueQuick(labels,@[lower,center])) ||
            !CGRectIsEmpty(uniqueQuick(@[@"快速会议"],@[center])) ||
            !CGRectIsEmpty(uniqueQuick([labels arrayByAddingObject:@"快速会议"],@[left,center,center]))) return 11;
        if (![actionLabel(@"快速会议 丶") isEqual:@"快速会议"] ||
            ![actionLabel(@"预定会议～") isEqual:@"预定会议"] ||
            ![actionLabel(@"快 速 会 议") isEqual:@"快速会议"]) return 13;
        for (NSString *bad in @[@"非快速会议",@"快速会议室",@"快速会议名称",@"快速会议取消",@"快速会仪",@"快速会议丶丶"]) {
            if (actionLabel(bad)) return 14;
        }
        CGRect mapped=windowBox(CGRectMake(.324,.372,.045,.027),CGRectMake(0,.36,1,.64));
        if (fabs(mapped.origin.y-.59808)>.0001 || fabs(mapped.size.height-.01728)>.0001) return 15;
        // Draw only a synthetic square. Verify the icon and a blank/misaligned control.
        CGColorSpaceRef rgb=CGColorSpaceCreateDeviceRGB();
        CGContextRef ctx=CGBitmapContextCreate(NULL,1200,800,8,4800,rgb,
            kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big);
        CGColorSpaceRelease(rgb);
        CGRect testLabel=CGRectMake(.45,.50,.05,.02);
        CGImageRef blank=CGBitmapContextCreateImage(ctx);
        if (!CGRectIsEmpty(quickIcon(blank,testLabel))) return 16;
        CGImageRelease(blank);
        CGContextSetRGBFillColor(ctx,.05,.31,.85,1.);
        CGContextFillRect(ctx,CGRectMake(540,426,60,60));
        CGImageRef coloured=CGBitmapContextCreateImage(ctx);
        CGRect icon=quickIcon(coloured,testLabel);
        if (CGRectIsEmpty(icon) || fabs(CGRectGetMidX(icon)-.475)>.001 ||
            fabs(CGRectGetMidY(icon)-.57)>.001) return 17;
        if (!CGRectIsEmpty(quickIcon(coloured,CGRectMake(.20,.5,.05,.02))) ||
            !CGRectIsEmpty(quickIcon(coloured,CGRectZero))) return 18;
        CGImageRelease(coloured);
        CGContextRelease(ctx);
        if (![beforeQuick(@[@[@{@"AXRole":@"AXWindow",@"AXTitle":@"腾讯会议",@"AXMinimized":@YES},
            label(@"暂无会议")]]) isEqual:@"create_home"]) return 12;
    }
    return 0;
}
