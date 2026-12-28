#pragma once
#include "CoreMinimal.h"
#include "Lamp.generated.h"
#include "GameFramework/Actor.h"

UCLASS()
class BROKEN_API ALamp : public AActor
{
    GENERATED_BODY()
public:
    UPROPERTY(Replicated)
    bool bLit = false;
    UPROPERTY(ReplicatedUsing = OnRep_Watts)
    int32 Watts = 60;
    void OnRep_Watts();
    UPROPERTY()
    std::string Label;
    UPROPERTY()
    unsigned long Serial;
    UPROPERTY()
    int32 Tags = 0;
    UFUNCTION(Server)
    void ServerSwitch(bool bOn);
    UFUNCTION(Server, Reliable)
    void ServerDim(int32 Watts);
    UFUNCTION(Client, Reliable)
    bool ClientFlash();
    UFUNCTION(BlueprintCallable, Category = "Lamp")
    void Blink();
    UFUNCTION(BlueprintCallable, Category = "Lamp")
    void Blink(int32 Times);
private:
    UPROPERTY(BlueprintReadOnly, Category = "Lamp")
    float Heat = 0.f;
};

USTRUCT()
struct LampRow
{
    UPROPERTY()
    int32 Count = 0;
};
