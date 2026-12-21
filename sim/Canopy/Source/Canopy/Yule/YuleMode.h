#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "Fir.h"
#include "YuleMode.generated.h"

class UInstancedStaticMeshComponent;

UCLASS()
class AYuleHUD : public AHUD {
    GENERATED_BODY()
public:
    void DrawHUD() override;
};

UCLASS()
class AYuleMode : public AGameModeBase {
    GENERATED_BODY()
public:
    AYuleMode();
    void BeginPlay() override;
    void Tick(float Delta) override;
private:
    friend class AYuleHUD;
    Yule::Mission M;
    Yule::Fir Pine;
    class ACameraActor* Camera=nullptr;
    TMap<FString,class UMaterialInstanceDynamic*> Paint;
    TArray<UStaticMesh*> Shapes;
    TArray<UStaticMeshComponent*> Stars,Wires,Bulbs,Drones;
    TArray<class UPointLightComponent*> Lamps;
    UStaticMeshComponent* Leader=nullptr;
    UInstancedStaticMeshComponent *Needles=nullptr,*Wood=nullptr;
    UMaterialInstanceDynamic* Tint(const TCHAR* Hex);
    UStaticMeshComponent* Part(int Shape,const TCHAR* Hex,Yule::V P,Yule::V Size);
    void Scene();
    void Foliage(bool Init);
    void Render();
    void Click(FVector2D Pixel);
    void Action(int Button);
    void Reset();
    void Check();
    void Log(const TCHAR* Event);
    bool Test=false;
    double Remaining=0,Deadline=0;
    int TestStage=0,Previous=-1;
    FString Notice;
    double NoticeUntil=0;
};
