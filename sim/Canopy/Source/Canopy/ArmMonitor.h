#pragma once
#include "ForestMode.h"
#include "ArmMonitor.generated.h"

UCLASS()
class AArmMonitor : public AForestMode
{
    GENERATED_BODY()
public:
    AArmMonitor();
    void BeginPlay() override;
    void Tick(float Delta) override;
    void EndPlay(const EEndPlayReason::Type Reason) override;
private:
    friend class AMonitorHUD;
    void SwitchSource(bool Enable);
    FProcHandle CameraProcess;
    void* Reader=nullptr;
    void* Writer=nullptr;
    TArray<uint8> Pending;
    UPROPERTY(Transient)
    TObjectPtr<class UTexture2D> Frame;
    bool Live=false;
    double Last=0,Start=0,Rate=0;
    int Count=0;
};

UCLASS()
class AMonitorHUD : public ACanopyHUD
{
    GENERATED_BODY()
public:
    void DrawHUD() override;
};
