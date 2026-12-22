#pragma once
#include "capture.hpp"

namespace pme {
using Edit = void(*)(IEditController&,unsigned,int);
IPlugView* makeEditor(IEditController&,Panel&,Capture&,Edit);
}
