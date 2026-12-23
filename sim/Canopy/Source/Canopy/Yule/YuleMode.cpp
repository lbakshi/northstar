#include "YuleMode.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/World.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "UnrealClient.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"
#include "Engine/GameViewportClient.h"
#include "Widgets/Layout/SBorder.h"

namespace {
using namespace Yule;
FString PilotName(int id){return id?FString::Printf(TEXT("WHOOSH %02d"),id):TEXT("ASTRA");}
FString PhaseName(Mission::Phase p){
    switch(p){
    case Mission::Carry:return TEXT("GRIPPED");
    case Mission::Released:return TEXT("RELEASED");
    default:return TEXT("OPEN");
    }
}
struct Board {
    float s,x,y;
    Board(int w,int h):s(FMath::Min(w/1280.f,h/800.f)),x((w-1280*s)*.5f),y((h-800*s)*.5f){}
    FBox2D box(float u,float v,float width,float height)const{
        return FBox2D({x+u*s,y+v*s},{x+(u+width)*s,y+(v+height)*s});
    }
    FBox2D image(int i)const{
        if(i==0)return box(16,92,704,396);
        if(i==1)return box(736,92,528,396);
        return box(16+422*((i-2)%3),534,404,227.25);
    }
    FBox2D title(int i)const{
        auto r=image(i);
        return FBox2D(r.Min-FVector2D(0,31*s),{r.Max.X,r.Min.Y});
    }
    FBox2D button(int i)const{
        static constexpr int left[]={547,731,877,1000,1112};
        static constexpr int wide[]={174,136,113,102,152};
        return box(left[i],10,wide[i],40);
    }
};
}
AYuleMode::AYuleMode(){
    PrimaryActorTick.bCanEverTick=true;
    DefaultPawnClass=nullptr;
    HUDClass=AYuleHUD::StaticClass();
}
void AYuleMode::InitRig(){
    if(!FParse::Param(FCommandLine::Get(),TEXT("X6")))return;
    if(!Library)Library=FPlatformProcess::GetDllHandle(*(FPaths::ProjectSavedDir()/TEXT("libCanopyRig.dylib")));
    if(Library)M.solve=reinterpret_cast<Yule::RigStep>(FPlatformProcess::GetDllExport(Library,TEXT("canopyStep")));
    M.rig.position=M.fleet[0].p;
    FString path=FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()/TEXT("Physics/x6-v1.xml"));
    if(M.solve)M.plant=M.solve(nullptr,TCHAR_TO_UTF8(*path),&M.rig);
    if(!M.plant){
        UE_LOG(LogTemp,Error,TEXT("Could not load X6 plant. Run Christmas.command to build it."));
        FPlatformMisc::RequestExit(false);
    }
}
void AYuleMode::EndPlay(const EEndPlayReason::Type Reason){
    if(M.plant)M.solve(M.plant,nullptr,nullptr);
    if(Library)FPlatformProcess::FreeDllHandle(Library);
    Super::EndPlay(Reason);
}
void AYuleMode::BeginPlay(){
    Super::BeginPlay();
    SessionStart=FDateTime::UtcNow();
    SetActorHiddenInGame(false);
    GEngine->SetMaxFPS(60);
    InitRig();
    Scene();
    FString name;
    if(FParse::Value(FCommandLine::Get(),TEXT("Weather="),name))
        for(int i=0;i<int(std::size(Yule::climates));i++)
            if(name.Equals(UTF8_TO_TCHAR(Yule::climates[i].name),ESearchCase::IgnoreCase))Climate=i;
    SetWeather(Climate);
    FString token;
    if(FParse::Value(FCommandLine::Get(),TEXT("TrialId="),token)){
        FGuid guid;
        if(!FGuid::ParseExact(token,EGuidFormats::Digits,guid) || !M.plant){
            FPlatformMisc::RequestExit(false);
            return;
        }
        TrialDir=FPaths::ProjectSavedDir()/TEXT("trials")/token;
        int scouts=4;
        FParse::Value(FCommandLine::Get(),TEXT("Scouts="),scouts);
        FParse::Value(FCommandLine::Get(),TEXT("TrialSeconds="),Budget);
        for(int i=0;i<FMath::Clamp(scouts,0,12);++i)M.launch();
        M.select(0);
    }
    Camera=GetWorld()->SpawnActor<ACameraActor>();
    Camera->SetActorLocationAndRotation(FVector(0,0,2000),FRotator(90,0,0));
    auto* pc=GetWorld()->GetFirstPlayerController();
    pc->ConsoleCommand(TEXT("r.SetNearClipPlane 1"));
    pc->bAutoManageActiveCameraTarget=false;
    pc->SetViewTarget(Camera);
    pc->DefaultMouseCursor=EMouseCursor::Crosshairs;
    pc->bShowMouseCursor=true;
    pc->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false));
    // Read the actual press in widget space, before a remote pointer can move away.
    GetWorld()->GetGameViewport()->AddViewportWidgetContent(
        SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("NoBrush"))
        .OnMouseButtonDown_Lambda([weak=TWeakObjectPtr<AYuleMode>(this)](const FGeometry& geo,const FPointerEvent& e){
            if(!weak.IsValid() || e.GetEffectingButton()!=EKeys::LeftMouseButton)return FReply::Unhandled();
            int w,h;
            weak->GetWorld()->GetFirstPlayerController()->GetViewportSize(w,h);
            FVector2D uv=FVector2D(geo.AbsoluteToLocal(e.GetScreenSpacePosition()))/FVector2D(geo.GetLocalSize());
            weak->Click(uv*FVector2D(w,h));
            return FReply::Handled();
        }));
    Render();
    Log(TEXT("start"),0);
}
void AYuleMode::Log(const TCHAR* event,int id){
    auto& d=M.fleet[id];
    UE_LOG(LogTemp,Display,TEXT("Christmas v2 %.3fs id=%d %s %s position_m=(%.3f,%.3f,%.3f)"),
        M.time,id,event,*PhaseName(M.state),d.p.x,d.p.y,d.p.z);
}
void AYuleMode::Reset(){
    SessionStart=FDateTime::UtcNow();
    PollAt=0;
    Pending.Reset();
    if(M.plant)M.solve(M.plant,nullptr,nullptr);
    M=Yule::Mission{};
    InitRig();
    Pine=Yule::Fir{};
    SetWeather(Climate);
    Remaining=NoticeUntil=0;
    Page=0;
    for(int i=0;i<14;i++){Displayed[i]={};Exported[i]={};NextFrame[i]=Stamp[i]=0;Frame[i]=0;}
    Log(TEXT("reset"),0);
}
void AYuleMode::Focus(int id){
    if(!M.select(id))return;
    if(id>0)Page=(id-1)/3;
    NoticeUntil=0;
    Log(TEXT("focus"),id);
}
void AYuleMode::Action(int button){
    NoticeUntil=0;
    if(!TrialDir.IsEmpty() && (button==0 || button==3))return;
    switch(button){
    case 0:
        if(M.launch())Focus(M.active);
        else{Notice=TEXT("12 scout limit");NoticeUntil=M.time+2;}
        break;
    case 1:
        if(M.held || M.lights.heldIndex>=0)M.drop(M.active);
        else if(!M.grip(M.active)){
            Notice=M.active?TEXT("Scout has no tool"):TEXT("Grip out of range");
            NoticeUntil=M.time+2;
        }
        break;
    case 2:M.brake(M.active);break;
    case 3:Reset();break;
    case 4:Focus((M.active+1)%int(M.fleet.size()));break;
    }
    Log(TEXT("action"),M.active);
}
void AYuleMode::Click(FVector2D pixel){
    int w,h;GetWorld()->GetFirstPlayerController()->GetViewportSize(w,h);
    Board board(w,h);
    for(int i=0;i<5;i++)if(board.button(i).IsInside(pixel)){Action(i);return;}
    for(int i=0;i<int(M.fleet.size())+1;i++){
        if(i>=2 && (i-2)/3!=Page)continue;
        int id=FMath::Max(0,i-1);
        if(board.title(i).IsInside(pixel)){Focus(id);return;}
        auto r=board.image(i);
        if(!r.IsInside(pixel) || Frame[i]==0)continue;
        Focus(id);
        auto uv=(pixel-r.Min)/r.GetSize();
        if(PickImage(i,uv.X,uv.Y,false)){
            Log(*FString::Printf(TEXT("point feed=%d sample_s=%.3f uv=(%.4f,%.4f)"),i,Stamp[i],uv.X,uv.Y),id);
        }
        return;
    }
}
void AYuleMode::Tick(float delta){
    Super::Tick(delta);
    if(!Camera)return;
    using namespace Yule;
    auto* pc=GetWorld()->GetFirstPlayerController();
    auto key=[&](FKey k){return pc->IsInputKeyDown(k)?1.:0.;};
    auto press=[&](FKey k){return pc->WasInputKeyJustPressed(k);};
    if(M.plant && !M.active){
        FKey joints[]={EKeys::One,EKeys::Two,EKeys::Three,EKeys::Four,EKeys::Five,EKeys::Six};
        for(int i=0;i<6;i++)if(press(joints[i]))SelectedJoint=i;
    }
    if(TrialDir.IsEmpty() && press(EKeys::C))SetWeather(Climate+1);
    if(press(EKeys::N))Action(0);
    if(press(EKeys::F))Action(1);
    if(press(EKeys::B))Action(2);
    if(press(EKeys::R))Action(3);
    if(press(EKeys::Tab))Action(4);
    bool down=key(EKeys::LeftControl)||key(EKeys::RightControl)||key(EKeys::X);
#if PLATFORM_MAC
    down=down||key(EKeys::LeftCommand)||key(EKeys::RightCommand);
#endif
    Motion motion{{key(EKeys::W)-key(EKeys::S),key(EKeys::D)-key(EKeys::A),key(EKeys::SpaceBar)-int(down)},
        key(EKeys::E)-key(EKeys::Q),key(EKeys::T)-key(EKeys::G),key(EKeys::LeftShift)>0};
    // Optional local pilots. Consume one fresh normalized click per visible feed.
    static const bool crew=FParse::Param(FCommandLine::Get(),TEXT("YuleCrew"));
    if(crew && M.time>=PollAt){
        PollAt=M.time+.05;
        auto& files=IFileManager::Get();
        for(int i=0;i<=int(M.fleet.size());++i){
            if(!Frame[i])continue;
            FString path=FPaths::ProjectSavedDir()/FString::Printf(TEXT("Yule-%d.point"),i);
            auto size=files.FileSize(*path);
            if(size<0)continue;
            FString input;
            auto stamp=files.GetTimeStamp(*path);
            if(size>64 || !FFileHelper::LoadFileToString(input,*path))continue;
            if(!files.Delete(*path,true) || stamp<SessionStart || (FDateTime::UtcNow()-stamp).GetTotalSeconds()>2)continue;
            FString left,right;
            double u,v;
            if(!input.TrimStartAndEnd().Split(TEXT(" "),&left,&right) ||
                !LexTryParseString(u,*left) || !LexTryParseString(v,*right))continue;
            if(PickImage(i,u,v,true))
                Log(*FString::Printf(TEXT("crew feed=%d sample_s=%.3f uv=(%.4f,%.4f)"),i,Stamp[i],u,v),LastView[i].id);
        }
    }
    Remaining+=FMath::Min(.10f,delta);
    auto phase=M.state;
    while(Remaining>=dt){
        if(M.plant){
            if(!M.active && SelectedJoint<5){
                auto& q=M.rig.command[SelectedJoint];
                const double limit[]={1.9198,1.7453,1.69,1.658,2.74};
                q=std::clamp(q+(key(EKeys::L)-key(EKeys::J))*dt*.8,-limit[SelectedJoint],limit[SelectedJoint]);
            }

        }
        if(TrialStart>0)Risk.sample(M);
        M.flight(motion);
        M.ornament(Pine.step(M));
        Remaining-=dt;
    }
    if(M.state!=phase)Log(TEXT("phase"),0);
    Render();
    if(!TrialDir.IsEmpty() && !Finished)RecordTrial();
}

void AYuleMode::RecordTrial(){
    double now=FPlatformTime::Seconds();
    if(!TrialStart)TrialStart=now;
    if(now<NextSample && now-TrialStart<Budget)return;
    NextSample=now+.1;
    auto& files=IFileManager::Get();
    bool timeout=now-TrialStart>=Budget;
    bool done=timeout || files.FileExists(*(TrialDir/TEXT("judge.json")));
    FString path=TrialDir/TEXT("clock.json");
    FString temp=path+TEXT(".tmp");
    FString row=FString::Printf(TEXT(R"({"wall_s":%.4f,"sim_s":%.4f,"near_s":%.4f,"contacts":%d,"peak_mps":%.5f,"gap_m":%.5f,"major_s":%.5f,"aircraft":%d,"other":%d,"done":%d,"timeout":%d})"),
        now-TrialStart,M.time,Risk.exposure,Risk.contacts,Risk.peak,Risk.closest,
        Risk.firstMajor,Risk.aircraft,Risk.other,int(done),int(timeout));
    if(FFileHelper::SaveStringToFile(row,*temp,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM)
        && files.Move(*path,*temp,true) && done){
        Finished=true;
        FPlatformMisc::RequestExit(false);
    }
}

void AYuleHUD::DrawHUD(){
    Super::DrawHUD();
    auto* g=GetWorld()->GetAuthGameMode<AYuleMode>();
    if(!Canvas || !g || !g->Camera)return;
    using namespace Yule;
    auto& m=g->M;
    int w=Canvas->SizeX,h=Canvas->SizeY;
    Board b(w,h);
    float s=b.s;
    FLinearColor black(.004,.009,.014),bar(.012,.026,.036),edge(.032,.057,.07);
    FLinearColor white(.9,.955,.95),soft(.46,.61,.65),mint(.22,.94,.69),amber(1,.61,.13);
    auto fill=[&](FBox2D box,FLinearColor color){
        DrawRect(color,box.Min.X,box.Min.Y,box.GetSize().X,box.GetSize().Y);
    };
    auto label=[&](FString str,float x,float y,float size,FLinearColor color,bool center=false){
        auto* font=GEngine->GetMediumFont();
        float width,height;
        GetTextSize(str,width,height,font,size*s);
        DrawText(str,color,x-(center?width/2:0),y-height/2,font,size*s);
    };
    DrawRect(black,0,0,w,h);
    label(TEXT("CANOPY"),b.x+16*s,b.y+29*s,1.34,white);
    label(FString(TEXT("C  "))+UTF8_TO_TCHAR(m.weather.name),b.x+132*s,b.y+29*s,1.1,amber);
    FString status=g->NoticeUntil>m.time?g->Notice:m.lights.heldIndex>=0?FString(TEXT("CABLE GRIP")):PhaseName(m.state);
    label(status,b.x+278*s,b.y+29*s,1.13,white);
    const TCHAR* buttons[]={TEXT("+  WHOOSH"),(m.held || m.lights.heldIndex>=0)?TEXT("F  RELEASE"):TEXT("F  GRIP"),TEXT("B  STOP"),TEXT("RESET"),TEXT("TAB  PILOT")};
    for(int i=0;i<5;i++){
        auto box=b.button(i);
        fill(box,i?edge:mint);
        label(buttons[i],box.GetCenter().X,box.GetCenter().Y,1.05,i?(i==1 && m.active?soft:white):black,true);
    }
    for(int grid=0;grid<5;grid++){
        int i=grid<2?grid:grid+g->Page*3;
        int id=FMath::Max(0,i-1);
        auto image=b.image(i),title=b.title(i);
        float y=title.GetCenter().Y;
        if(id>=int(m.fleet.size())){
            fill(image,bar);
            label(TEXT("WHOOSH   /   STANDBY"),image.GetCenter().X,image.GetCenter().Y,1,soft,true);
            continue;
        }
        bool focus=m.active==id;
        fill(title,focus?edge:bar);
        if(focus)DrawRect(mint,title.Min.X,title.Min.Y,4*s,31*s);
        auto& d=m.fleet[id];
        FString name=i==0?TEXT("ASTRA   /   FLIGHT"):i==1?TEXT("ASTRA   /   ARDUCAM"):PilotName(id)+TEXT("   /   FPV");
        label(name,title.Min.X+12*s,y,1,focus?mint:white);
        label(FString::Printf(TEXT("%.2f m   %s"),d.p.z,d.moving?TEXT("POINT"):d.velocity.len()>.03?TEXT("FLY"):TEXT("HOVER")),
            title.Max.X-148*s,y,.95,d.moving?amber:soft);
        if(g->Frame[i]){
            UTexture* source=i==1?static_cast<UTexture*>(g->Sensor.Get()):static_cast<UTexture*>(g->Images[i].Get());
            DrawTexture(source,image.Min.X,image.Min.Y,image.GetSize().X,image.GetSize().Y,0,0,1,1,FLinearColor::White,BLEND_Opaque);
        }
    }
    if(m.plant){
        auto& r=m.rig;
        int j=g->SelectedJoint;
        FString loads=FString::Printf(TEXT("X6  N   %.1f  %.1f  %.1f  %.1f  %.1f  %.1f      Joint %d   %.2f rad   %.2f Nm      Tool %.2f N      Peak line %.2f N     1-6 select   J/L move"),
            r.rotorN[0],r.rotorN[1],r.rotorN[2],r.rotorN[3],r.rotorN[4],r.rotorN[5],j+1,r.angle[j],r.torqueNm[j],
            r.load.len(),*std::max_element(m.lights.tensionN,m.lights.tensionN+StringLights::count-1));
        label(loads,w/2,b.y+781*s,1,mint,true);
    }else label(TEXT("Click header to pilot   /   Click image to fly      WASD   Move      SPACE / CTRL or X   Up / down      Q E   Yaw      T G   Pitch      SHIFT   Fine"),
        w/2,b.y+781*s,1,soft,true);
}
