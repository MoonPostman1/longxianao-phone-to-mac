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
#define main unusedHelperMain
#import "../../scripts/mac/Meeting.m"
#undef main

static NSDictionary *node(NSString *role,NSString *name) {
    return @{@"AXRole":role, @"AXTitle":name};
}
static NSDictionary *control(NSString *label) { return node(@"AXButton",label); }
static NSDictionary *label(NSString *text) { return node(@"AXStaticText",text); }

int main(void) {
    @autoreleasepool {
        NSDictionary *cases=@{@"该会议号无效":@"invalid", @"会议不存在":@"invalid",
          @"该会议尚未开始":@"not_started", @"请输入入会密码":@"password",
          @"请先登录":@"logged_out", @"您正在等候室中":@"waiting", @"网络连接失败":@"client_error"};
        for(NSString *text in cases) {
            if (![failure(text) isEqual:cases[text]]) return 1;
        }
        NSArray *homeControls=@[control(@"加入会议"),control(@"快速会议"),control(@"预定会议")];
        if (!home(homeControls) || home([homeControls arrayByAddingObject:control(@"加入会议")])) return 2;
        NSArray *toolbar=@[control(@"离开会议"),control(@"解除静音"),control(@"共享屏幕"),control(@"管理成员")];
        NSString *target=@"0123456789";
        NSDictionary *number=label(@"会议号：012 345 6789");
        NSArray *room=[toolbar arrayByAddingObject:number];
        if (![observe(@[room],target) isEqual:@"joined"]) return 3;
        if (![observe(@[room],@"012345678") isEqual:@"check"]) return 4;
        if (![observe(@[room,@[label(@"您已进入等候室")]],target) isEqual:@"waiting"]) return 5;
        if (![observe(@[toolbar,@[number]],target) isEqual:@"check"]) return 6;
        if (![observe(@[@[number,control(@"加入会议")]],target) isEqual:@"pending"]) return 7;
        if (![observe(@[[toolbar arrayByAddingObject:label(@"留言里的会议号 0123456789")]],target) isEqual:@"check"]) return 8;
        if (![observe(@[[toolbar arrayByAddingObject:label(target)]],target) isEqual:@"check"]) return 9;
        if (![observe(@[],target) isEqual:@"check"]) return 10;
        if (!safeMedia(@[@{@"AXRole":@"AXCheckBox",@"AXTitle":@"开启摄像头",@"AXValue":@0},
                        @{@"AXRole":@"AXCheckBox",@"AXTitle":@"开启麦克风",@"AXValue":@0}])) return 11;
        if (safeMedia(@[@{@"AXRole":@"AXCheckBox",@"AXTitle":@"开启麦克风",@"AXValue":@0}])) return 12;
        if (safeMedia(@[@{@"AXRole":@"AXCheckBox",@"AXTitle":@"开启麦克风",@"AXValue":@2}])) return 13;
        NSDictionary *grid=@{@"AXRole":@"AXStaticText",
          @"AXIdentifier":@"QApplication.wemeet://page/inmeeting_revision.DialogWidget.MainWidget.InMeetingLayoutContainerQtView:123.MeetingMainContainerContribute.AudioGridWidget.PureAudioWidget.SpeakingMembersStatic"};
        NSDictionary *status=@{@"AXRole":@"AXButton",@"AXTitle":@"已入会",@"AXEnabled":@NO,
            @"AXIdentifier":@"QApplication.main_widget.DialogWidget.MainWidget.bottom_widget.QFWidget.QFPushButton"};
        NSDictionary *code=@{@"AXRole":@"AXStaticText",@"AXValue":@"会议号 012 345 6789",
            @"AXIdentifier":@"QApplication.main_widget.DialogWidget.MainWidget.QFScrollArea.main_layout_widget.MeetingCodeWidget.MeetingCodeTitle"};
        NSArray *detail=@[status,code];
        if (!occupied(@[grid]) || ![observe(@[@[grid]],target) isEqual:@"room_check"]) return 14;
        if (![observe(@[@[grid],detail],target) isEqual:@"joined"]) return 15;
        if (![observe(@[detail],@"012345678") isEqual:@"check"]) return 16;
        if ([observe(@[@[status],@[code]],target) isEqual:@"joined"]) return 17;
        if ([observe(@[@[status,number]],target) isEqual:@"joined"]) return 18;
        if ([observe(@[@[code,control(@"已入会")]],target) isEqual:@"joined"]) return 19;
        if (![observe(@[detail,@[label(@"您已进入等候室")]],target) isEqual:@"waiting"]) return 20;
        if ([observe(@[@[grid,code]],target) isEqual:@"joined"]) return 21;
        if ([observe(@[@[status,code,code]],target) isEqual:@"joined"]) return 22;
        NSMutableDictionary *enabled=[status mutableCopy];
        enabled[@"AXEnabled"]=@YES;
        if ([observe(@[@[enabled,code]],target) isEqual:@"joined"]) return 23;
        if (![observe(@[detail,@[label(@"请输入入会密码")]],target) isEqual:@"password"]) return 24;
        NSDictionary *copyControl=@{@"AXRole":@"AXButton",
            @"AXIdentifier":@"QApplication.details.MeetingCodeWidget.QWidget.CopyMeetingCodeButton"};
        NSMutableDictionary *brief=[@{@"AXRole":@"AXStaticText",
            @"AXDescription":@"测试主题",
            @"AXIdentifier":@"QApplication.details.MeetingBriefInfoWidget.topic_widget.topic_label",
            @"AXValue":@"测试日程 12:34 进行中 预计时长 01:00 会议号 012 345 6789"} mutableCopy];
        NSArray *combined=@[brief,copyControl,status];
        if (![observe(@[@[grid],combined],target) isEqual:@"joined"]) return 25;
        if (![observe(@[combined],@"012345678") isEqual:@"check"]) return 26;
        if ([observe(@[@[status,brief]],target) isEqual:@"joined"]) return 27;
        if ([observe(@[@[brief,copyControl],@[status]],target) isEqual:@"joined"]) return 28;
        if (![observe(@[combined,@[label(@"等待主持人准入")]],target) isEqual:@"waiting"]) return 29;
        for(NSString *bad in @[@"会议号 012 345 6789", @"进行中 测试 012 345 6789",
            @"进行中 会议号 012 345 6789 发起人", @"进行中 会议号 012 345 6789 会议号 012 345 6789",
            @"已结束 会议号 012 345 6789", @"进行中 会议号 012 345 6780"]) {
            brief[@"AXValue"]=bad;
            if ([observe(@[combined],target) isEqual:@"joined"]) return 30;
        }
        brief[@"AXValue"]=@"日程 进行中 会议号 001 234 567";
        if (![observe(@[combined],@"001234567") isEqual:@"joined"]) return 31;
        if ([observe(@[combined],@"001234568") isEqual:@"joined"]) return 32;
        if ([observe(@[[combined arrayByAddingObject:code]],@"001234567") isEqual:@"joined"]) return 33;
        brief[@"AXIdentifier"]=@"QApplication.messages.topic_label";
        if ([observe(@[combined],@"001234567") isEqual:@"joined"]) return 34;
        brief[@"AXIdentifier"]=@"QApplication.details.MeetingBriefInfoWidget.topic_widget.topic_label:8";
        brief[@"AXValue"]=@"日程\n进行中\n会议号：\u200E001\u00A0234\u202F567\u200B";
        NSMutableDictionary *placeholder=[code mutableCopy];
        placeholder[@"AXValue"]=@"会议号";
        NSArray *realistic=@[brief,placeholder,copyControl,status];
        if (![observe(@[realistic],@"001234567") isEqual:@"joined"]) return 35;
        if ([observe(@[realistic],@"001234568") isEqual:@"joined"]) return 36;
        placeholder[@"AXValue"]=@"";
        if (![observe(@[realistic],@"001234567") isEqual:@"joined"]) return 37;
        placeholder[@"AXValue"]=@"001 234 568";
        if ([observe(@[realistic],@"001234567") isEqual:@"joined"]) return 38;
        placeholder[@"AXValue"]=@"001 234 567";
        if (![observe(@[@[status,placeholder]],@"001234567") isEqual:@"joined"]) return 39;
        placeholder[@"AXRole"]=@"AXTextField";
        if ([observe(@[realistic],@"001234567") isEqual:@"joined"]) return 40;
        NSDictionary *compact=@{@"AXRole":@"AXWindow",@"AXTitle":@"腾讯会议",@"AXMinimized":@YES};
        NSArray *card=@[compact,label(@"11:00-12:00"),label(@"001 234 567"),label(@"进行中")];
        NSArray *live=@[compact,grid];
        if (!minimized(live) || !occupied(live)) return 41;
        if (!targetRoom(@[live,card],@"001234567")) return 42;
        if (targetRoom(@[live,card],@"001234568")) return 43;
        if (targetRoom(@[card],@"001234567") || targetRoom(@[live],@"001234567")) return 44;
        if (targetRoom(@[live,card,card],@"001234567") || targetRoom(@[live,live,card],@"001234567")) return 45;
        if (targetRoom(@[live,[card arrayByAddingObject:label(@"进行中")]],@"001234567")) return 46;
        if (targetRoom(@[live,[card arrayByAddingObject:label(@"111 222 333")]],@"001234567")) return 47;
        if (targetRoom(@[live,@[compact,label(@"001 234 567"),label(@"进行中")]],@"001234567")) return 48;
        if (targetRoom(@[live,card,@[status,code]],@"001234567")) return 49;
        if (targetRoom(@[[live arrayByAddingObject:code],card],@"001234567")) return 50;
        if (![observe(@[live,card,@[label(@"请输入入会密码")]],@"001234567") isEqual:@"password"]) return 51;
        if ([observe(@[live,card],@"001234567") isEqual:@"joined"]) return 52;
        if (![[inspectLayout(@[live,card]) componentsSeparatedByString:@"|"].firstObject isEqual:@"mini,grid"]) return 53;
        if (matches(inspectLayout(@[live,card,detail]),@"[0-9]|会议")) return 54;
        if ([observe(@[@[status,brief,label(@"会议号 001 234 567")]],@"001234567") isEqual:@"joined"]) return 55;
        if (![[inspectLayout(@[card]) componentsSeparatedByString:@","] containsObject:@"card"]) return 56;
    }
    return 0;
}
