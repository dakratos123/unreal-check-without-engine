#include "Door.h"
#include "Net/UnrealNetwork.h"

ADoor::ADoor() { bReplicates = true; }
void ADoor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
    Super::GetLifetimeReplicatedProps(OutLifetimeProps);
    DOREPLIFETIME(ADoor, bOpen);
}
void ADoor::ServerOpen_Implementation(bool bWide) { bOpen = bWide; ++Knocks; }
void ADoor::OnRep_Open() { UE_LOG(LogTemp, Display, TEXT("open %d after %d"), int32(bOpen), Knocks); }
void ADoor::Slam(ADoor* Which, bool bOpen) { if (Which) Which->bOpen = bOpen; }
