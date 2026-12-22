#import <AppKit/AppKit.h>
#include "test-host.hpp"

// Exercise the real controls through AppKit, without starting a DAW.
void macEditorTest(IEditController& ctl,Panel& panel,Host& host){
    @autoreleasepool {
        [NSApplication sharedApplication];
        auto* view=ctl.createView(ViewType::kEditor);
        ViewRect rect;
        CHECK(view && view->getSize(&rect)==kResultOk);
        NSView* parent=[[NSView alloc] initWithFrame:NSMakeRect(0,0,rect.getWidth(),rect.getHeight())];
        for(int pass=0;pass<2;pass++){
            CHECK(view->attached((__bridge void*)parent,kPlatformTypeNSView)==kResultOk);
            CHECK(parent.subviews.count==1);
            auto trigger=[&](int tag,int value=0){
                NSControl* control=(NSControl*)[parent viewWithTag:tag];
                CHECK(control && control.enabled);
                if([control isKindOfClass:NSSegmentedControl.class])
                    ((NSSegmentedControl*)control).selectedSegment=value;
                else if([control isKindOfClass:NSSlider.class])control.integerValue=value;
                CHECK([control sendAction:control.action to:control.target]);
            };
            for(unsigned i=0;i<pme::Bypass;i++){
                trigger(10+i,1);CHECK(ctl.getParamNormalized(i)==pme::normal(i,1));
                trigger(10+i,pme::spec[i].initial);
                CHECK(ctl.getParamNormalized(i)==pme::normal(i,pme::spec[i].initial));
            }
            trigger(22);host.process(128);CHECK(panel.current(11)==1);
            trigger(22);host.process(128);CHECK(panel.current(11)==2);
            [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.15]];
            trigger(23);CHECK(panel.current(11)==0);
            trigger(20);host.process(128);CHECK(panel.current(9));
            for(int i=0;i<155;i++)host.process(256);
            CHECK(panel.current(0)==60 && panel.current(1)==64);
            trigger(21);host.process(128);CHECK(!panel.current(9)&&!panel.current(0));
            CHECK(view->removed()==kResultOk && parent.subviews.count==0);
        }
        view->release();
        std::puts("AppKit editor controls and repeat attach/detach passed.");
    }
}
