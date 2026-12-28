#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Door.generated.h"

UCLASS()
class FINE_API ADoor : public AActor
{
    GENERATED_BODY()
public:
    ADoor();
    virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
    UFUNCTION(Server, Reliable)
    void ServerOpen(bool bWide);
    UFUNCTION(BlueprintCallable, Category = "Door")
    static void Slam(ADoor* Which, bool bOpen);     // a static function may repeat the name of a property
protected:
    UPROPERTY(ReplicatedUsing = OnRep_Open)
    bool bOpen = false;
    UFUNCTION()
    void OnRep_Open();
private:
    UPROPERTY(BlueprintReadOnly, Category = "Door", meta = (AllowPrivateAccess = "true"))
    int32 Knocks = 0;
};
