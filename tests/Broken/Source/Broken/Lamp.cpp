#include "Lamp.h"

void ALamp::OnRep_Watts() { bLit = GetActorLocatoin().X > 0; }
void ALamp::ServerSwitch_Implementation(bool bOn) { bLit = bOn; }
void ALamp::ClientFlash_Implementation() {}
void ALamp::Blink() {}
void ALamp::Blink(int32 Times) {}
