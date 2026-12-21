#include "YuleMode.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/World.h"
#include "UnrealClient.h"

namespace {
using namespace Yule;
FVector ToUE(V v){return {100*v.x,100*v.y,100*v.z};}
FString PilotName(int id){return id==0?TEXT("ASTRA"):FString::Printf(TEXT("WHOOSH %02d"),id);}
const TCHAR* PhaseName(Mission::Phase p){
    const TCHAR* names[]={TEXT("SEARCH"),TEXT("APPROACH"),TEXT("GRAB"),TEXT("LIFT"),TEXT("CARRY"),
        TEXT("CLIMB"),TEXT("TRANSIT"),TEXT("LOWER"),TEXT("ALIGNED"),TEXT("RELEASED"),TEXT("SEATED")};
    return names[int(p)];
}
float Scale(int w,int h){return FMath::Min(w/1280.f,h/800.f);}
FBox2D Button(int i,int w,int h){
    float s=Scale(w,h);
    if(i<4){
        float x=w-(4-i)*148*s-13*s;
        return FBox2D({x,22*s},{x+138*s,68*s});
    }
    if(i==4)return FBox2D({w-226*s,h-102*s},{w-24*s,h-46*s});
    float x=24*s+((i-5)%7)*64*s,y=83*s+((i-5)/7)*40*s;
    return FBox2D({x,y},{x+58*s,y+34*s});
}
}
AYuleMode::AYuleMode(){
    PrimaryActorTick.bCanEverTick=true;
    DefaultPawnClass=nullptr;
    HUDClass=AYuleHUD::StaticClass();
}
void AYuleMode::BeginPlay(){
    Super::BeginPlay();
    SetActorHiddenInGame(false);
    GEngine->SetMaxFPS(60);
    Test=FParse::Param(FCommandLine::Get(),TEXT("YuleTest"));
    Scene();
    Camera=GetWorld()->SpawnActor<ACameraActor>();
    Camera->GetCameraComponent()->SetConstraintAspectRatio(false);
    Camera->GetCameraComponent()->SetFieldOfView(89);
    auto* PC=GetWorld()->GetFirstPlayerController();
    PC->ConsoleCommand(TEXT("r.SetNearClipPlane 1"));
    PC->bAutoManageActiveCameraTarget=false;
    PC->SetViewTarget(Camera);
    PC->DefaultMouseCursor=EMouseCursor::Crosshairs;
    PC->bShowMouseCursor=true;
    PC->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false));
    Render();
    Log(TEXT("start"));
}
void AYuleMode::Log(const TCHAR* event){
    auto& d=M.fleet[M.active];
    UE_LOG(LogTemp,Display,TEXT("Christmas v1 %.3fs id=%d %s %s position_m=(%.3f,%.3f,%.3f)"),
        M.time,d.id,event,PhaseName(M.state),d.p.x,d.p.y,d.p.z);
}
void AYuleMode::Reset(){
    M=Yule::Mission{};
    Pine=Yule::Fir{};
    // Reuse the instance buffers. The seed and branch ordering are fixed.
    int n=0,w=0;
    for(auto& b:Pine.limbs){
        b.firstNeedle=n;b.firstWood=w;n+=int(b.needles.size());w+=int(b.wood.size());
    }
    Remaining=NoticeUntil=0;
    Log(TEXT("reset"));
}
void AYuleMode::Action(int button){
    if(button==0)M.fleet[M.active].down=!M.fleet[M.active].down;
    else if(button==1)M.launch();
    else if(button==2)M.select(0);
    else if(button==3)Reset();
    else if(button==4)M.drop();
    else M.select(button-5);
    NoticeUntil=0;
    Log(TEXT("input"));
}
void AYuleMode::Click(FVector2D pixel){
    using namespace Yule;
    auto* pc=GetWorld()->GetFirstPlayerController();
    int w,h;pc->GetViewportSize(w,h);
    for(int i=0;i<5+int(M.fleet.size());i++){
        if(i==4 && (M.active || !M.held))continue;
        if(i>=5 && M.fleet.size()==1)continue;
        if(Button(i,w,h).IsInside(pixel)){Action(i);return;}
    }
    if(M.active || M.guiding() || M.threaded)return;
    FVector origin,ray;
    if(!pc->DeprojectScreenPositionToWorld(pixel.X,pixel.Y,origin,ray))return;
    V a{origin.X*.01,origin.Y*.01,origin.Z*.01},v{ray.X,ray.Y,ray.Z};
    // The assisted aiming layer uses simulated range, with lateral pointing
    // error preserved for the socket. No world coordinates go to the pilot.
    V aim=M.held?M.tip():M.star;
    double t=(aim-a).dot(v);
    V hit=a+v*t;
    if(t>0 && !M.held && (hit-aim).len()<.16 && M.grab(aim)){
        Log(TEXT("pickup"));NoticeUntil=0;
    }else if(t>0 && M.held && (hit-aim).len()<.23 && M.approach(hit)){
        Log(TEXT("target"));NoticeUntil=0;
    }else{
        Notice=M.held?TEXT("Aim at the tip of the central stem"):TEXT("Aim at the gold star");
        NoticeUntil=M.time+1.6;
    }
}
void AYuleMode::Tick(float delta){
    Super::Tick(delta);
    if(!Camera)return;
    using namespace Yule;
    auto* pc=GetWorld()->GetFirstPlayerController();
    auto key=[&](FKey k){return pc->IsInputKeyDown(k)?1.:0.;};
    auto press=[&](FKey k){return pc->WasInputKeyJustPressed(k);};
    if(press(EKeys::C))Action(0);
    if(press(EKeys::N))Action(1);
    if(press(EKeys::Tab))Action(5+(M.active+1)%int(M.fleet.size()));
    if(press(EKeys::R))Action(3);
    if(press(EKeys::F))Action(4);
    float x,y;
    if(press(EKeys::LeftMouseButton) && pc->GetMousePosition(x,y))Click({x,y});
    Motion motion{{key(EKeys::W)-key(EKeys::S),key(EKeys::D)-key(EKeys::A),
        key(EKeys::SpaceBar)-FMath::Max(key(EKeys::LeftControl),key(EKeys::RightControl))},
        key(EKeys::E)-key(EKeys::Q),key(EKeys::T)-key(EKeys::G),key(EKeys::LeftShift)>0};
    Remaining+=FMath::Min(.08f,delta);
    while(Remaining>=dt){
        M.flight(motion);
        M.ornament(Pine.step(M));
        Remaining-=dt;
    }
    if(M.state!=Previous){
        Previous=M.state;
        Log(TEXT("phase"));
        if(M.state==Mission::Aligned)M.fleet[0].down=true;
        if(M.state==Mission::Carry){M.fleet[0].down=false;M.fleet[0].pitch=0;}
    }
    Render();
    if(Test)Check();
}
void AYuleMode::Check(){
    using namespace Yule;
    auto* pc=GetWorld()->GetFirstPlayerController();
    int w,h;pc->GetViewportSize(w,h);
    auto shot=[&](const TCHAR* file){
        FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/file,true,false);
    };
    auto aim=[&](V point){
        FVector2D pixel;
        if(pc->ProjectWorldLocationToScreen(ToUE(point),pixel) && pixel.X>0 && pixel.X<w && pixel.Y>0 && pixel.Y<h)Click(pixel);
    };
    if(M.time>40){
        UE_LOG(LogTemp,Error,TEXT("YuleTest failed stage %d"),TestStage);
        FPlatformMisc::RequestExit(false);return;
    }
    if(M.time<Deadline)return;
    switch(TestStage){
    case 0:if(M.time<1.5)return;shot(TEXT("YuleStart.png"));break;
    case 1:case 2:case 3:Click(Button(1,w,h).GetCenter());if(M.active!=TestStage)return;break;
    case 4:shot(TEXT("YuleScout.png"));break;
    case 5:Click(Button(2,w,h).GetCenter());break;
    case 6:aim(M.star);break;
    case 7:if(M.state!=Mission::Carry)return;shot(TEXT("YuleTarget.png"));break;
    case 8:aim(M.tip());break;
    case 9:if(M.state!=Mission::Aligned)return;shot(TEXT("YuleAlign.png"));break;
    case 10:Click(Button(4,w,h).GetCenter());break;
    case 11:if(M.state!=Mission::Seated)return;Click(Button(6,w,h).GetCenter());break;
    case 12:shot(TEXT("YuleFinish.png"));break;
    case 13:
        if(M.state!=Mission::Seated || M.active!=1 || M.fleet.size()!=4)return;
        UE_LOG(LogTemp,Display,TEXT("YuleTest PASS star seated, three Whoosh scouts"));
        FPlatformMisc::RequestExit(false);break;
    }
    ++TestStage;Deadline=M.time+.45;
}

void AYuleHUD::DrawHUD(){
    Super::DrawHUD();
    auto* g=GetWorld()->GetAuthGameMode<AYuleMode>();
    if(!Canvas || !g || !g->Camera)return;
    using namespace Yule;
    auto& m=g->M;
    auto& pilot=m.fleet[m.active];
    int w=Canvas->SizeX,h=Canvas->SizeY;
    float s=Scale(w,h);
    FLinearColor dark(.008,.025,.03,.91),white(.96,.95,.88),mint(.28,.98,.73),gold(1,.62,.14);
    auto label=[&](FString str,float x,float y,float size,FLinearColor color,bool center=false){
        auto* font=GEngine->GetMediumFont();
        float width,height;
        GetTextSize(str,width,height,font,size*s);
        DrawText(str,color,x-(center?width/2:0),y-height/2,font,size*s);
    };
    auto button=[&](int i,FString value,bool on=false){
        auto box=Button(i,w,h);
        auto c=box.GetCenter();
        DrawRect(on?mint:dark,box.Min.X,box.Min.Y,box.GetSize().X,box.GetSize().Y);
        label(value,c.X,c.Y,1.03,on?dark:white,true);
    };
    DrawRect(dark,24*s,22*s,405*s,46*s);
    label(PilotName(pilot.id),40*s,45*s,1.14,mint);
    label(pilot.down?TEXT("TOOL CAM"):TEXT("FLIGHT CAM"),192*s,45*s,1,white);
    label(FString::Printf(TEXT("%.2f m"),pilot.p.z),336*s,45*s,1,white);
    button(0,TEXT("C   CAMERA"));button(1,TEXT("+ WHOOSH"));button(2,TEXT("ASTRA"));button(3,TEXT("RESET"));
    if(m.fleet.size()>1)for(int i=0;i<int(m.fleet.size());i++)
        button(5+i,i?FString::Printf(TEXT("W%02d"),i):TEXT("A"),i==m.active);
    if(!m.active && m.held)button(4,TEXT("F    RELEASE"),true);
    FString hint=m.active?TEXT("Scout camera   /   Switch to Astra to handle the star"):
        m.guiding()?TEXT("Assisted flight   /   Move to take control"):
        m.state==Mission::Aligned?TEXT("Inspect alignment, then release"):
        m.held?TEXT("Click the tip of the tree to align the socket"):
        TEXT("Click the gold star in the bucket");
    if(m.threaded)hint=m.state==Mission::Seated?TEXT("Star seated   /   Tree complete"):TEXT("Checking stability");
    if(m.time<g->NoticeUntil)hint=g->Notice;
    DrawRect(dark,24*s,h-102*s,812*s,56*s);
    label(PhaseName(m.state),44*s,h-74*s,1.12,m.threaded?mint:gold);
    label(hint,209*s,h-74*s,1.19,white);
    DrawRect(dark,0,h-34*s,w,34*s);
    label(TEXT("WASD  Fly       SPACE / CTRL  Up / down       Q / E  Turn       T / G  Look       SHIFT  Fine       TAB  Next feed       N  Add Whoosh"),w/2,h-17*s,.98,white,true);
}
