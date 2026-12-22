#include "mac-editor.hpp"
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>

namespace pme {
bool Capture::save(){
    int expected=Frozen;
    if(!state.compare_exchange_strong(expected,Saving))return false;
    bool ok=false;
    @autoreleasepool {
        auto* manager=NSFileManager.defaultManager;
        NSURL* base=[manager URLForDirectory:NSApplicationSupportDirectory inDomain:NSUserDomainMask
                           appropriateForURL:nil create:YES error:nil];
        NSURL* captures=[base URLByAppendingPathComponent:@"PitchtoMidiEngine/Captures" isDirectory:YES];
        NSURL* folder=[captures URLByAppendingPathComponent:NSUUID.UUID.UUIDString isDirectory:YES];
        if(frames && folder && [manager createDirectoryAtURL:folder withIntermediateDirectories:YES
                                                  attributes:nil error:nil]){
            try { ok=writeFiles(folder.fileSystemRepresentation); } catch(...) { ok=false; }
        }
    }
    state=ok?Idle:Frozen;
    return ok;
}

constexpr int viewWidth=600,viewHeight=464;
struct Connection {
    IEditController& controller;
    Panel& panel;
    Capture& capture;
    Edit edit;
};
}

// This view only touches the processor via its control API. The owner keeps
// the processor alive and disconnects the editor before releasing it.
@interface PMEGuitarView : NSView {
    pme::Connection* link;
    NSTimer* timer;
    NSTextField* status;
    NSTextField* tiles[6];
    NSTextField* amounts[2];
    NSControl* params[pme::Count];
    NSProgressIndicator* meter;
    NSButton *probeButton,*recordButton,*discardButton;
    NSTextField* captureInfo;
}
- (instancetype)initWithLink:(pme::Connection*)connection;
- (void)disconnect;
@end

@implementation PMEGuitarView
- (BOOL)isFlipped { return YES; }
- (NSTextField*)text:(NSString*)title at:(NSRect)rect size:(CGFloat)size {
    NSTextField* field=[NSTextField labelWithString:title];
    field.font=[NSFont systemFontOfSize:size weight:NSFontWeightMedium];
    field.frame=rect;
    [self addSubview:field];
    return field;
}
- (NSButton*)button:(NSString*)title tag:(NSInteger)tag at:(NSRect)rect {
    NSButton* button=[NSButton buttonWithTitle:title target:self action:@selector(command:)];
    button.frame=rect;
    button.tag=tag;
    [self addSubview:button];
    return button;
}
- (instancetype)initWithLink:(pme::Connection*)connection {
    self=[super initWithFrame:NSMakeRect(0,0,pme::viewWidth,pme::viewHeight)];
    if(!self)return nil;
    link=connection;
    self.appearance=[NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    self.wantsLayer=YES;
    self.layer.backgroundColor=[NSColor colorWithSRGBRed:0.075 green:0.093 blue:0.12 alpha:1].CGColor;
    [self text:@"PitchtoMidiEngine" at:NSMakeRect(24,17,260,32) size:23];
    status=[self text:@"" at:NSMakeRect(264,26,312,20) size:12];
    status.alignment=NSTextAlignmentRight;
    [self text:@"Guitar DI" at:NSMakeRect(24,59,80,18) size:12];
    meter=[[NSProgressIndicator alloc] initWithFrame:NSMakeRect(100,58,476,16)];
    meter.indeterminate=NO;
    meter.maxValue=10000;
    [self addSubview:meter];
    for(int i=0;i<6;i++){
        CGFloat x=24+94*i;
        auto* heading=[self text:[NSString stringWithFormat:@"CH %d",i+2]
                              at:NSMakeRect(x,91,82,16) size:11];
        heading.alignment=NSTextAlignmentCenter;
        heading.textColor=NSColor.secondaryLabelColor;
        tiles[i]=[self text:@"–" at:NSMakeRect(x,111,82,36) size:21];
        tiles[i].alignment=NSTextAlignmentCenter;
        tiles[i].drawsBackground=YES;
        tiles[i].backgroundColor=[NSColor colorWithWhite:0.19 alpha:1];
        tiles[i].font=[NSFont monospacedSystemFontOfSize:21 weight:NSFontWeightSemibold];
    }
    for(unsigned i=0;i<pme::Bypass;i++){
        const auto& spec=pme::spec[i];
        NSString* title=[NSString stringWithUTF8String:spec.title];
        CGFloat y=162+36*i;
        [self text:title at:NSMakeRect(24,y+5,136,22) size:14];
        if(spec.steps==1){
            NSArray* names=@[[NSString stringWithUTF8String:spec.low],[NSString stringWithUTF8String:spec.high]];
            auto* choice=[NSSegmentedControl segmentedControlWithLabels:names
                        trackingMode:NSSegmentSwitchTrackingSelectOne target:self action:@selector(change:)];
            choice.frame=NSMakeRect(162,y,416,29);
            choice.segmentDistribution=NSSegmentDistributionFillEqually;
            params[i]=choice;
        }else{
            auto* slider=[NSSlider sliderWithValue:spec.initial minValue:0 maxValue:spec.steps
                                              target:self action:@selector(change:)];
            slider.frame=NSMakeRect(162,y+2,325,24);
            slider.continuous=YES;
            params[i]=slider;
            amounts[i-pme::Sensitivity]=[self text:@"" at:NSMakeRect(488,y+5,88,22) size:14];
            amounts[i-pme::Sensitivity].alignment=NSTextAlignmentRight;
        }
        params[i].tag=10+i;
        [params[i] setAccessibilityLabel:title];
        [self addSubview:params[i]];
    }
    probeButton=[self button:@"Test MPE" tag:20 at:NSMakeRect(18,348,151,34)];
    [self button:@"Panic" tag:21 at:NSMakeRect(169,348,100,34)];
    recordButton=[self button:@"Arm capture" tag:22 at:NSMakeRect(298,348,164,34)];
    discardButton=[self button:@"Discard" tag:23 at:NSMakeRect(462,348,120,34)];
    captureInfo=[self text:@"" at:NSMakeRect(24,396,552,22) size:12];
    captureInfo.textColor=NSColor.secondaryLabelColor;
    auto* note=[self text:@"MPE   /   Members 2–7    ·    Set synth bend range to ±48 semitones"
                       at:NSMakeRect(24,426,552,18) size:12];
    note.textColor=NSColor.systemTealColor;
    [self refresh];
    __weak PMEGuitarView* weakSelf=self;
    timer=[NSTimer scheduledTimerWithTimeInterval:0.055 repeats:YES block:^(NSTimer*){[weakSelf refresh];}];
    return self;
}
- (void)change:(NSControl*)sender {
    if(!link)return;
    unsigned i=unsigned(sender.tag-10);
    if(i>=pme::Bypass)return;
    int v=pme::spec[i].steps==1?int(((NSSegmentedControl*)sender).selectedSegment):int(std::round(sender.doubleValue));
    link->edit(link->controller,i,v);
    [self refresh];
}
- (void)command:(NSButton*)sender {
    if(!link)return;
    switch(sender.tag){
        case 20:link->panel.action(pme::PlayProbe);break;
        case 21:link->panel.action(pme::Panic);break;
        case 22:
            switch(link->capture.state.load()){
                case pme::Capture::Idle:
                    captureInfo.stringValue=@"Armed   ·   Freeze to keep the last eight seconds of DI and events.";
                    link->panel.action(pme::StartCapture);break;
                case pme::Capture::Recording:link->panel.action(pme::FinishCapture);break;
                case pme::Capture::Frozen:
                    captureInfo.stringValue=link->capture.save()
                        ?@"Saved in ~/Library/Application Support/PitchtoMidiEngine/Captures"
                        :@"Save failed. The capture is still frozen.";
                    break;
            }
            break;
        case 23:link->panel.action(pme::ClearCapture);captureInfo.stringValue=@"Capture discarded.";break;
    }
    [self refresh];
}
- (void)refresh {
    if(!link)return;
    auto& panel=link->panel;
    status.stringValue=[NSString stringWithFormat:@"%d Hz   ·   %d sent   ·   %d rejected",
                        panel.current(10),panel.current(8),panel.current(7)];
    status.textColor=panel.current(7)?NSColor.systemOrangeColor:NSColor.secondaryLabelColor;
    meter.doubleValue=std::max(double(panel.current(6)),meter.doubleValue*0.8);
    NSArray* pitchNames=@[@"C",@"C♯",@"D",@"D♯",@"E",@"F",@"F♯",@"G",@"G♯",@"A",@"A♯",@"B"];
    for(int i=0;i<6;i++){
        int n=panel.current(i);
        tiles[i].stringValue=n?[NSString stringWithFormat:@"%@%d",pitchNames[n%12],n/12-1]:@"–";
        tiles[i].textColor=n?NSColor.systemTealColor:NSColor.secondaryLabelColor;
    }
    for(unsigned i=0;i<pme::Bypass;i++){
        int v=pme::plain(i,link->controller.getParamNormalized(i));
        if(pme::spec[i].steps==1)((NSSegmentedControl*)params[i]).selectedSegment=v;
        else{
            params[i].integerValue=v;
            char value[48];pme::label(value,i,v);
            amounts[i-pme::Sensitivity].stringValue=[NSString stringWithUTF8String:value];
        }
    }
    probeButton.title=panel.current(9)?@"Playing…":@"Test MPE";
    probeButton.enabled=!panel.current(9);
    const int state=link->capture.state.load();
    recordButton.title=state==pme::Capture::Recording?@"Freeze capture":
                       state==pme::Capture::Frozen?@"Save capture":@"Arm capture";
    discardButton.enabled=state==pme::Capture::Frozen;
    if(state==pme::Capture::Frozen && ![captureInfo.stringValue hasPrefix:@"Save failed"])
        captureInfo.stringValue=@"Frozen   ·   Save locally or discard before closing the editor.";
    if(!captureInfo.stringValue.length)
        captureInfo.stringValue=@"Capture stays off until armed. Save writes the last eight seconds locally.";
}
- (void)disconnect {
    [timer invalidate];timer=nil;
    link=nullptr;
    [self removeFromSuperview];
}
@end

namespace pme {
class MacEditor final : public IPlugView {
    std::atomic<unsigned> refs{1};
    Connection connection;
    PMEGuitarView* view=nil;
public:
    explicit MacEditor(Connection c):connection(c){connection.controller.addRef();}
    ~MacEditor(){removed();connection.controller.release();}
    tresult queryInterface(const TUID iid,void** obj) override {
        if(!obj)return kInvalidArgument;
        *obj=nullptr;
        if(!equal(iid,FUnknown_iid)&&!equal(iid,IPlugView_iid))return kNoInterface;
        *obj=static_cast<IPlugView*>(this);addRef();return kResultOk;
    }
    uint32 addRef() override{return ++refs;}
    uint32 release() override{auto n=--refs;if(!n)delete this;return n;}
    tresult isPlatformTypeSupported(FIDString t) override {
        return t&&!std::strcmp(t,kPlatformTypeNSView)?kResultTrue:kResultFalse;
    }
    tresult attached(void* parent,FIDString t) override {
        if(view||!parent||![NSThread isMainThread]||isPlatformTypeSupported(t)!=kResultTrue)return kResultFalse;
        NSView* container=(__bridge NSView*)parent;
        view=[[PMEGuitarView alloc] initWithLink:&connection];
        if(!view)return kResultFalse;
        [container addSubview:view];
        return kResultOk;
    }
    tresult removed() override{[view disconnect];view=nil;return kResultOk;}
    tresult getSize(ViewRect* r) override {
        if(!r)return kInvalidArgument;
        *r=ViewRect(0,0,viewWidth,viewHeight);return kResultOk;
    }
    tresult onSize(ViewRect* r) override {
        return r&&r->getWidth()==viewWidth&&r->getHeight()==viewHeight?kResultOk:kResultFalse;
    }
    tresult setFrame(IPlugFrame*) override{return kResultOk;}
    tresult onFocus(TBool) override{return kResultOk;}
    tresult canResize() override{return kResultFalse;}
    tresult checkSizeConstraint(ViewRect* r) override{return getSize(r);}
    tresult onWheel(float) override{return kResultFalse;}
    tresult onKeyDown(char16,int16,int16) override{return kResultFalse;}
    tresult onKeyUp(char16,int16,int16) override{return kResultFalse;}
};
IPlugView* makeEditor(IEditController& c,Panel& p,Capture& capture,Edit edit){
    return new(std::nothrow) MacEditor({c,p,capture,edit});
}
}
