// Only the Tencent Meeting process is inspected. Never dump the accessibility tree.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#include <unistd.h>

static NSString *const bundleID = @"com.tencent.meeting";
static id attr(id element, NSString *key) {
    CFTypeRef v = NULL;
    if (!element || AXUIElementCopyAttributeValue((__bridge AXUIElementRef)element,
          (__bridge CFStringRef)key, &v) != kAXErrorSuccess) return nil;
    return CFBridgingRelease(v);
}
static NSString *str(id element, NSString *key) {
    id x=attr(element,key);
    return [x isKindOfClass:NSString.class] ? x : @"";
}
static NSString *nameOf(id element) {
    for (NSString *key in @[@"AXTitle",@"AXDescription",@"AXHelp",@"AXPlaceholderValue"]) {
        NSString *t=[str(element,key) stringByTrimmingCharactersInSet:
                        NSCharacterSet.whitespaceAndNewlineCharacterSet];
        if(t.length) return t;
    }
    return @"";
}
static BOOL press(id e) {
    return e && [attr(e,@"AXEnabled") boolValue] &&
      AXUIElementPerformAction((__bridge AXUIElementRef)e,kAXPressAction)==kAXErrorSuccess;
}
static void collect(id element, NSMutableArray *nodes, int depth) {
    if (!element || depth > 32 || nodes.count >= 700) return;
    NSString *role=str(element,@"AXRole");
    if ([role isEqual:@"AXMenuBar"] || [role isEqual:@"AXTable"] ||
        [role isEqual:@"AXOutline"] || [str(element,@"AXSubrole") isEqual:@"AXSecureTextField"]) return;
    [nodes addObject:element];
    for (id child in attr(element,@"AXChildren")) {
        if (nodes.count>=700) break;
        collect(child,nodes,depth+1);
    }
}
static NSArray *windows(id app) {
    NSMutableArray *all=[NSMutableArray array];
    for(id w in attr(app,@"AXWindows")) {
        // Read minimized meetings too. Never operate their input controls.
        NSMutableArray *nodes=[NSMutableArray array];
        collect(w,nodes,0);
        if(nodes.count) [all addObject:nodes];
    }
    return all;
}
static BOOL minimized(NSArray *nodes) {
    return [attr(nodes.firstObject,@"AXMinimized") boolValue];
}
static BOOL matches(NSString *text,NSString *rx) {
    return [text rangeOfString:rx options:NSRegularExpressionSearch|NSCaseInsensitiveSearch].location!=NSNotFound;
}
static id button(NSArray *nodes,NSString *rx) {
    id item=nil;
    for(id e in nodes) if([str(e,@"AXRole") isEqual:@"AXButton"] && matches(nameOf(e),rx)) {
        if(item) return nil;
        item=e;
    }
    return item;
}
// Multiple toolbar controls can establish context. Only a press requires a unique target.
static BOOL hasButton(NSArray *nodes,NSString *rx) {
    for (id e in nodes) {
        if ([str(e,@"AXRole") isEqual:@"AXButton"] && matches(nameOf(e),rx)) return YES;
    }
    return NO;
}
static NSString *visibleText(NSArray *nodes) {
    NSMutableArray *text=[NSMutableArray array];
    for (id e in nodes) {
        NSString *role=str(e,@"AXRole");
        if ([role isEqual:@"AXStaticText"] || [role isEqual:@"AXHeading"] ||
            [role isEqual:@"AXWindow"] || [role isEqual:@"AXButton"]) {
            [text addObject:nameOf(e)];
            if([role isEqual:@"AXStaticText"]) [text addObject:str(e,@"AXValue")];
        }
    }
    return [text componentsJoinedByString:@"\n"];
}
static NSString *failure(NSString *text) {
    if(matches(text,@"请先登录|登录已失效|微信登录|手机号登录|扫码登录|Log in to join")) return @"logged_out";
    if(matches(text,@"会议(号|ID)?.{0,6}(无效|不存在|已结束|已过期|不正确)|无效的会议|invalid meeting|meeting does not exist")) return @"invalid";
    if(matches(text,@"会议.{0,6}(未开始|还没开始)|等待主持人.{0,3}(开启|开始)|has not started")) return @"not_started";
    if(matches(text,@"请输入.{0,6}(入会|会议)?密码|需要.{0,4}密码|入会密码|Enter meeting password")) return @"password";
    if(matches(text,@"进入等候室|您.{0,4}在等候室|已在等候室|正在等候|等待主持人.{0,6}(允许|准入|批准)|you are in the waiting room|waiting for the host to let you in")) return @"waiting";
    if(matches(text,@"无法加入|入会失败|网络连接失败|网络异常|无法连接|连接已断开|会议人数已达上限|加入会议失败")) return @"client_error";
    return nil;
}
static NSString *digits(NSString *s) {
    return [[s componentsSeparatedByCharactersInSet:NSCharacterSet.decimalDigitCharacterSet.invertedSet] componentsJoinedByString:@""];
}
static BOOL inCall(NSArray *nodes) {
    return hasButton(nodes,@"^(离开(会议)?|结束(会议)?|Leave( Meeting)?|End Meeting)$") &&
        hasButton(nodes,@"^(解除静音|静音|开启视频|停止视频|共享屏幕|邀请|Mute|Unmute|Share Screen|成员|管理成员).*$");
}
// In 3.49.4 the toolbar disappears while the audio grid remains mounted.
// This identifies an occupied client, never a successful match on its own.
static BOOL roomLayout(NSArray *nodes) {
    BOOL container=NO, media=NO;
    for (id e in nodes) {
        NSString *key=str(e,@"AXIdentifier");
        if (![key containsString:@"page/inmeeting_revision."] ||
            ![key containsString:@".InMeetingLayoutContainerQtView"]) continue;
        container=YES;
        if ([key containsString:@".MeetingMainContainerContribute."] &&
            ([key containsString:@".AudioGridWidget."] ||
             [key containsString:@".VideoGridWidget."])) media=YES;
        if (container && media) return YES;
    }
    return NO;
}
// Qt can move text between AXValue/Title/Description or flatten several labels.
static NSString *clean(NSString *s) {
    s=[s precomposedStringWithCompatibilityMapping];
    s=[s stringByReplacingOccurrencesOfString:@"\\p{Cf}" withString:@""
        options:NSRegularExpressionSearch range:NSMakeRange(0,s.length)];
    s=[s stringByReplacingOccurrencesOfString:@"[\\s\\p{Z}]+" withString:@" "
        options:NSRegularExpressionSearch range:NSMakeRange(0,s.length)];
    return [s stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
}
static NSArray *values(id e) {
    NSMutableOrderedSet *set=[NSMutableOrderedSet orderedSet];
    for (NSString *k in @[@"AXValue",@"AXTitle",@"AXDescription"]) {
        NSString *v=clean(str(e,k));
        if (v.length) [set addObject:v];
    }
    return set.array;
}
static NSString *widget(id e) {
    NSString *s=str(e,@"AXIdentifier");
    return [s stringByReplacingOccurrencesOfString:@":[0-9]+(?=\\.|$)" withString:@""
        options:NSRegularExpressionSearch range:NSMakeRange(0,s.length)];
}
static BOOL joinedBadge(NSArray *nodes) {
    for (id e in nodes) {
        if (![str(e,@"AXRole") isEqual:@"AXButton"] ||
            ![widget(e) hasSuffix:@".bottom_widget.QFWidget.QFPushButton"] ||
            ![values(e) containsObject:@"已入会"]) continue;
        id enabled=attr(e,@"AXEnabled");
        if ([enabled isKindOfClass:NSNumber.class] && ![enabled boolValue]) return YES;
    }
    return NO;
}
static BOOL numberOnly(NSString *s) {
    return matches(s,@"^[0-9]{3}[ \\p{Pd}]?[0-9]{3}[ \\p{Pd}]?[0-9]{3,4}$");
}
static NSString *labelledNumber(NSString *raw) {
    if (!matches(raw,@"^(会议号(码)?|会议 ?ID|Meeting ?(ID|Number)) *[:#]? *[0-9]{3}[ \\p{Pd}]?[0-9]{3}[ \\p{Pd}]?[0-9]{3,4}$")) return nil;
    return digits(raw);
}
typedef NS_ENUM(int, CodeCheck) { CodeMissing, CodeMatch, CodeConflict };
static CodeCheck detailCode(NSArray *nodes,NSString *target) {
    if (!matches(target,@"^[0-9]{9,10}$")) return CodeMissing;
    BOOL copy=NO, title=NO, brief=NO, found=NO, combined=NO;
    for (id e in nodes) {
        NSString *key=widget(e);
        NSString *role=str(e,@"AXRole");
        if ([key hasSuffix:@".MeetingCodeWidget.QWidget.CopyMeetingCodeButton"] &&
            [role isEqual:@"AXButton"]) copy=YES;
        BOOL dedicated=[key hasSuffix:@".MeetingCodeWidget.MeetingCodeTitle"];
        BOOL merged=[key hasSuffix:@".MeetingBriefInfoWidget.topic_widget.topic_label"];
        if (!dedicated && !merged) continue;
        if ([role isEqual:@"AXTextField"] || [role isEqual:@"AXTextArea"] ||
            (dedicated && title) || (merged && brief)) return CodeConflict;
        if (dedicated) title=YES;
        if (merged) brief=YES;
        for (NSString *value in values(e)) {
            NSString *code=nil;
            if (dedicated) {
                // An empty or label-only widget must not mask a full brief.
                code=numberOnly(value) ? digits(value) : labelledNumber(value);
                if (!code && matches(value,@"[0-9]")) return CodeConflict;
            } else {
                NSRange marker=[value rangeOfString:@"会议号"];
                if (marker.location==NSNotFound) continue;
                if ([value componentsSeparatedByString:@"会议号"].count!=2) return CodeConflict;
                if (![[value substringToIndex:marker.location] containsString:@"进行中"]) continue;
                code=labelledNumber([value substringFromIndex:marker.location]);
                if (!code) return CodeConflict;
            }
            if (!code) continue;
            if (![code isEqual:target]) return CodeConflict;
            if (dedicated) found=YES;
            else combined=YES;
        }
    }
    return found || (combined && copy) ? CodeMatch : CodeMissing;
}
static BOOL occupied(NSArray *nodes) {
    return inCall(nodes) || roomLayout(nodes) || joinedBadge(nodes);
}
static BOOL home(NSArray *nodes) {
    return button(nodes,@"^(加入会议|Join Meeting)$") &&
        hasButton(nodes,@"^(快速会议|预定会议|预订会议|预约会议|New Meeting|Schedule)$");
}
// A number in a chat message, participant name, input or another window is not proof.
static BOOL hasMeetingNumber(NSArray *nodes, NSString *target) {
    if (!matches(target,@"^[0-9]{9,10}$")) return NO;
    NSString *pattern=[NSString stringWithFormat:
        @"^(?:(?:腾讯会议|TencentMeeting|VooVMeeting)?[|·:：]?(?:会议号(?:码)?|会议ID|MeetingID|MeetingNumber)[：:#]?)?%@$", target];
    for (id e in nodes) {
        NSString *role=str(e,@"AXRole");
        BOOL title=[role isEqual:@"AXHeading"] || [role isEqual:@"AXWindow"];
        if (!title && ![role isEqual:@"AXStaticText"] && ![role isEqual:@"AXButton"]) continue;
        for (NSString *s in @[nameOf(e),str(e,@"AXValue")]) {
            NSString *flat=[s stringByReplacingOccurrencesOfString:@"[ \\t-]" withString:@""
                    options:NSRegularExpressionSearch range:NSMakeRange(0,s.length)];
            if (matches(flat,pattern) && (title || ![flat isEqual:target] ||
                    matches(nameOf(e),@"^(会议号(码)?|会议ID|Meeting ID)[:：]?$"))) return YES;
        }
    }
    return NO;
}
static NSString *observe(NSArray *sets,NSString *target) {
    for (NSArray *nodes in sets) {
        NSString *reason=failure(visibleText(nodes));
        if (reason) return reason;
    }
    BOOL inRoom=NO, matched=NO, toolbar=NO;
    for (NSArray *nodes in sets) {
        if (joinedBadge(nodes)) {
            if (detailCode(nodes,target)!=CodeMatch) return @"check";
            matched=YES;
        }
        if (inCall(nodes)) {
            if (hasMeetingNumber(nodes,target)) matched=YES;
            else toolbar=YES;
        }
        if (roomLayout(nodes)) inRoom=YES;
    }
    if (matched) return @"joined";
    if (inRoom) return @"room_check";
    if (toolbar) return @"check";
    return sets.count?@"pending":@"check";
}
static id meetingField(NSArray *nodes) {
    id found=nil;
    for (id e in nodes) {
        if (![str(e,@"AXRole") isEqual:@"AXTextField"]) continue;
        if (matches([nameOf(e) stringByAppendingString:str(e,@"AXPlaceholderValue")],
                    @"会议号|会议 ID|会议ID|meeting (number|id)")) {
            if(found) return nil;
            found=e;
        }
    }
    return found;
}
// A schedule can be in progress without us. Its code is only corroboration
// for a newly submitted join in the SAME process, never a terminal result.
typedef NS_ENUM(int, CardCheck) { CardAbsent, CardPartial, CardOther, CardTarget };
static CardCheck activeCard(NSArray *nodes,NSString *target) {
    id root=nodes.firstObject;
    if (![str(root,@"AXRole") isEqual:@"AXWindow"] ||
        ![values(root) containsObject:@"腾讯会议"]) return CardAbsent;
    int times=0,codes=0,active=0;
    BOOL ordered=NO, same=NO;
    for (id e in nodes) {
        NSString *role=str(e,@"AXRole");
        if (![role isEqual:@"AXStaticText"]) continue;
        BOOL time=NO, live=NO;
        NSString *number=nil;
        for (NSString *v in values(e)) {
            if ([v isEqual:@"进行中"]) live=YES;
            if (matches(v,@"^[0-2]?[0-9]:[0-5][0-9] *[\\p{Pd}~] *[0-2]?[0-9]:[0-5][0-9]$")) time=YES;
            if (matches(v,@"^[0-9]{3} [0-9]{3} [0-9]{3,4}$")) {
                if (number && ![number isEqual:digits(v)]) return CardOther;
                number=digits(v);
            }
        }
        if (time) times++;
        if (number) {
            if (time || live) return CardOther;
            codes++;
            same=[number isEqual:target];
            ordered=times==1 && !active;
        }
        if (live) {
            active++;
            if (codes!=1 || time) return CardPartial;
        }
    }
    if (!active) return CardAbsent;
    if (active!=1 || codes!=1 || times!=1 || !ordered) return CardPartial;
    return same ? CardTarget : CardOther;
}
static BOOL targetRoom(NSArray *sets,NSString *target) {
    int rooms=0, cards=0;
    for (NSArray *nodes in sets) {
        if (meetingField(nodes) || joinedBadge(nodes)) return NO;
        if (roomLayout(nodes)) {
            rooms++;
            if (detailCode(nodes,target)==CodeConflict) return NO;
            for (id e in nodes) {
                if (![str(e,@"AXRole") isEqual:@"AXStaticText"]) continue;
                for (NSString *v in values(e)) {
                    NSString *n=labelledNumber(v);
                    if (n && ![n isEqual:target]) return NO;
                }
            }
            continue;
        }
        CardCheck card=activeCard(nodes,target);
        if (card==CardPartial || card==CardOther || inCall(nodes)) return NO;
        if (card==CardTarget) cards++;
    }
    return rooms==1 && cards==1;
}
// Local interactive troubleshooting returns a closed vocabulary, never UI text,
// identifiers, title, clipboard data, account or the number being compared.
static NSString *inspectLayout(NSArray *sets) {
    NSMutableArray *items=[NSMutableArray array];
    for (NSArray *nodes in sets) {
        NSMutableArray *flags=[NSMutableArray array];
        if (minimized(nodes)) [flags addObject:@"mini"];
        if (roomLayout(nodes)) [flags addObject:@"grid"];
        if (inCall(nodes)) [flags addObject:@"toolbar"];
        if (joinedBadge(nodes)) [flags addObject:@"badge"];
        if (meetingField(nodes)) [flags addObject:@"form"];
        if (failure(visibleText(nodes))) [flags addObject:@"blocked"];
        CardCheck card=activeCard(nodes,@"");
        if (card==CardOther) [flags addObject:@"card"];
        if (card==CardPartial) [flags addObject:@"partial"];
        for (id e in nodes) {
            NSString *key=widget(e);
            if ([key hasSuffix:@".MeetingCodeWidget.MeetingCodeTitle"]) [flags addObject:@"label"];
            if ([key hasSuffix:@".MeetingBriefInfoWidget.topic_widget.topic_label"]) [flags addObject:@"brief"];
            if ([key hasSuffix:@".MeetingCodeWidget.QWidget.CopyMeetingCodeButton"]) [flags addObject:@"copy"];
            if (![str(e,@"AXRole") isEqual:@"AXStaticText"]) continue;
            for (NSString *v in values(e)) {
                if ([v isEqual:@"进行中"]) [flags addObject:@"ongoing"];
                if (numberOnly(v)) [flags addObject:@"grouped"];
                if (labelledNumber(v)) [flags addObject:@"number"];
                if (matches(v,@"^[0-9]+:[0-9]+.*[0-9]+:[0-9]+$")) [flags addObject:@"time"];
            }
        }
        [items addObject:flags.count ? [flags componentsJoinedByString:@","] : @"other"];
    }
    return items.count ? [items componentsJoinedByString:@"|"] : @"none";
}
// Do not submit if either device setting cannot be established as off.
static BOOL safeMedia(NSArray *nodes) {
    BOOL mic=NO,cam=NO;
    for(id e in nodes) {
        if(![str(e,@"AXRole") isEqual:@"AXCheckBox"]) continue;
        NSString *n=nameOf(e);
        BOOL isMic=matches(n,@"麦克风|microphone");
        BOOL isCam=matches(n,@"摄像头|开启视频|camera|turn on video");
        if(!isMic && !isCam) continue;
        if(matches(n,@"自动|记住|测试|检测|使用系统")) continue;
        NSNumber *v=attr(e,@"AXValue");
        if(![v isKindOfClass:NSNumber.class] || v.intValue<0 || v.intValue>1) return NO;
        BOOL off=matches(n,@"关闭|禁用|保持静音|静音麦克风|不开启|不打开|turn off|disable|mute microphone");
        if(!off && !matches(n,@"开启|打开|启用|turn on|enable|^麦克风$|^摄像头$")) return NO;
        if(v.boolValue!=off) {
            if(!press(e)) return NO;
            usleep(150000);
            NSNumber *updated=attr(e,@"AXValue");
            if(![updated isKindOfClass:NSNumber.class] || updated.intValue!=(int)off) return NO;
        }
        mic |= isMic; cam |= isCam;
    }
    return mic && cam;
}
static NSString *submit(id app,NSString *number) {
    BOOL opened=NO;
    for(int attempt=0;attempt<20;attempt++) {
        NSArray *sets=windows(app);
        for(NSArray *nodes in sets) {
            if(occupied(nodes)) return @"busy";
            NSString *problem=failure(visibleText(nodes));
            if(problem) return problem;
        }
        for(NSArray *nodes in sets) {
            if(minimized(nodes)) continue;
            id field=meetingField(nodes);
            if(!field) continue;
            NSString *old=digits(str(field,@"AXValue"));
            if(old.length && ![old isEqual:number]) return @"busy";
            if(AXUIElementSetAttributeValue((__bridge AXUIElementRef)field,kAXValueAttribute,
                   (__bridge CFTypeRef)number)!=kAXErrorSuccess) return @"controls";
            usleep(220000);
            if(![digits(str(field,@"AXValue")) isEqual:number]) return @"controls";
            if(!safeMedia(nodes)) return @"media";
            if(![digits(str(field,@"AXValue")) isEqual:number]) return @"controls";
            return press(button(nodes,@"^(加入会议|加入|Join Meeting|Join)$"))?@"pending":@"controls";
        }
        if(!opened) {
            for(NSArray *nodes in sets) {
                if(minimized(nodes)) continue;
                id b=button(nodes,@"^(加入会议|Join Meeting)$");
                // Only open the entry control from the home screen, never a prefilled dialog.
                if(b && home(nodes)) {
                    if(!press(b)) return @"controls";
                    opened=YES;
                    break;
                }
            }
        }
        usleep(260000);
    }
    return @"controls";
}
static NSRunningApplication *client(void) {
    return [NSRunningApplication runningApplicationsWithBundleIdentifier:bundleID].firstObject;
}
static NSString *perform(NSString *mode,NSString *target) {
    if([mode isEqual:@"request"]) {
        NSDictionary *opts=@{(__bridge NSString *)kAXTrustedCheckOptionPrompt:@YES};
        return AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)opts)?@"ready":@"permission";
    }
    if(!AXIsProcessTrusted()) return @"permission";
    if([mode isEqual:@"status"]) return client()?@"ready":@"closed";
    if([mode isEqual:@"probe"] || [mode isEqual:@"inspect"]) {
        NSRunningApplication *c=client();
        if(!c) return @"closed";
        id ax=CFBridgingRelease(AXUIElementCreateApplication(c.processIdentifier));
        AXUIElementSetMessagingTimeout((__bridge AXUIElementRef)ax,1.2);
        NSArray *sets=windows(ax);
        if([mode isEqual:@"inspect"]) return inspectLayout(sets);
        for(NSArray *w in sets) if(occupied(w)) return @"busy";
        for(NSArray *w in sets) {
            if([failure(visibleText(w)) isEqual:@"logged_out"]) return @"logged_out";
            if(minimized(w)) continue;
            if(meetingField(w)) return @"form";
            if(home(w)) return @"home";
        }
        return @"controls";
    }
    if(!matches(target,@"^[0-9]{9,10}$")) return @"invalid";
    NSRunningApplication *running=client();
    if(!running && [mode isEqual:@"join"]) {
        NSURL *url=[[NSWorkspace sharedWorkspace] URLForApplicationWithBundleIdentifier:bundleID];
        if(!url) return @"missing";
        [[NSWorkspace sharedWorkspace] openApplicationAtURL:url
              configuration:[NSWorkspaceOpenConfiguration configuration] completionHandler:nil];
        for(int i=0;i<20 && !running;i++) {
            [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.25]];
            running=client();
        }
    }
    if(!running) return @"client_error";
    id app=CFBridgingRelease(AXUIElementCreateApplication(running.processIdentifier));
    AXUIElementSetMessagingTimeout((__bridge AXUIElementRef)app,1.2);
    if([mode isEqual:@"observe"]) {
        NSArray *sets=windows(app);
        NSString *result=observe(sets,target);
        if ([result isEqual:@"room_check"] && targetRoom(sets,target))
            return [NSString stringWithFormat:@"room_target:%d",running.processIdentifier];
        if ([result isEqual:@"check"]) {
            for (NSArray *nodes in sets) if (joinedBadge(nodes))
                return detailCode(nodes,target)==CodeConflict ? @"detail_conflict" : @"detail_check";
        }
        return result;
    }
    if(![mode isEqual:@"join"]) return @"client_error";
    [running activateWithOptions:0];
    NSString *result=submit(app,target);
    if ([result isEqual:@"pending"])
        return [NSString stringWithFormat:@"submitted:%d",running.processIdentifier];
    return result;
}
int main(int argc,const char **argv) {
    @autoreleasepool {
        NSString *mode=argc>1 ? [NSString stringWithUTF8String:argv[1]] : @"status";
        char buf[64]={0};
        if([mode isEqual:@"join"] || [mode isEqual:@"observe"]) {
            if (!fgets(buf,sizeof(buf),stdin)) return 1;
        }
        NSString *number=[[NSString stringWithUTF8String:buf] stringByTrimmingCharactersInSet:
                          NSCharacterSet.whitespaceAndNewlineCharacterSet];
        @try { puts(perform(mode,number).UTF8String); }
        @catch(NSException *exception) {puts("client_error");}
        fflush(stdout);
    }
    return 0;
}
