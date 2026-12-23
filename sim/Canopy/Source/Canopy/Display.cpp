#include "ForestMode.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/Font.h"
#include "Engine/TextureRenderTarget2D.h"

void ACanopyHUD::DrawHUD(){
    Super::DrawHUD();
    auto* G=GetWorld()->GetAuthGameMode<AForestMode>();
    if(!G || !Canvas || !G->Camera)return;
    float W=Canvas->SizeX,H=Canvas->SizeY;
    float S=FMath::Min(W/1280.f,H/800.f);
    auto White=FLinearColor(.97,.98,.93),Amber=FLinearColor(1,.52,.08),Mint=FLinearColor(.32,1,.74);
    auto Dark=FLinearColor(.006,.017,.018,.8);
    auto text=[&](FString T,float X,float Y,float K,FLinearColor C,bool Center=false){
        float A,B;
        auto* Font=GEngine->GetMediumFont();
        GetTextSize(T,A,B,Font,S*K);
        if(Center)X-=A*.5f;
        DrawText(T,FLinearColor::Black,X+1,Y+1,Font,S*K);
        DrawText(T,C,X,Y,Font,S*K);
    };
    if(G->Bench){
        const TCHAR* States[]={TEXT("READY"),TEXT("REACHING"),TEXT("LOWERING"),TEXT("CLOSING"),TEXT("LIFTING"),TEXT("DRAWING IN"),TEXT("HOLDING")};
        if(!G->Overhead && G->SideView){
            float Top=G->Arducam?H-348*S:24*S;
            DrawRect(Dark,24*S,Top,364*S,254*S);
            DrawTexture(G->SideView,26*S,Top+2*S,360*S,250*S,0,0,1,1,FLinearColor::White,BLEND_Opaque);
            DrawRect(Dark,26*S,Top+2*S,99*S,29*S);
            text(TEXT("SIDE CAM"),36*S,Top+8*S,.94,Mint);
        }
        float Left=G->SideView?404*S:24*S;
        DrawRect(Dark,Left,24*S,355*S,52*S);
        text(G->Overhead?TEXT("ASTRA   /   WIDE"):TEXT("ASTRA   /   WRIST"),Left+18*S,39*S,1.15,White);
        const TCHAR* Motion[]={TEXT("READY"),TEXT("REACHING"),TEXT("LOWERING"),TEXT("SQUEEZING"),TEXT("LIFTING"),TEXT("FOLDING"),TEXT("HOLDING"),TEXT("RELEASING"),TEXT("MISSED")};
        text(G->Hanging?Motion[G->Contact.state]:States[G->Policy.State],Left+191*S,39*S,1.15,Mint);
        DrawRect(Dark,W-393*S,24*S,217*S,52*S);
        const TCHAR* ViewLabel=G->WristLocked?TEXT("WRIST ONLY"):G->External?TEXT("V   /   WRIST ONLY"):TEXT("V   /   ADD SIDE CAM");
        text(ViewLabel,W-284*S,39*S,1.06,G->External?Mint:White,true);
        DrawRect(Dark,W-164*S,24*S,140*S,52*S);
        text(TEXT("RESET"),W-94*S,39*S,1.15,White,true);
        if(G->Hanging){
            using Model=ContactBench::World;
            const auto& M=G->Contact;
            FString Info=TEXT("Click a ball to grasp   /   Click the table to reach");
            int I=M.selected;
            if(M.state==Model::Ready || M.state==Model::Miss){
                float X,Y;
                FVector Point;
                I=INDEX_NONE;
                if(PlayerOwner->GetMousePosition(X,Y))I=G->HangingRay({X,Y},Point);
                if(M.state==Model::Miss)Info=M.peak>.005?TEXT("Lost grip   /   Aim again"):TEXT("Empty grasp   /   Aim again");
                if(I>=0){
                    FVector2D XY;
                    if(PlayerOwner->ProjectWorldLocationToScreen(Point,XY)){
                        for(int A:{-1,1})for(int B:{-1,1}){
                            float U=XY.X+A*55*S,V=XY.Y+B*55*S;
                            DrawLine(U,V,U-A*13*S,V,Mint,3*S);
                            DrawLine(U,V,U,V-B*13*S,Mint,3*S);
                        }
                    }
                    Info=FString::Printf(TEXT("%s   /   Click to grasp"),UTF8_TO_TCHAR(M.balls[I].mat.name));
                }
            }else if(M.state==Model::Hold)Info=TEXT("Holding   /   Click to release");
            else if(I>=0)Info=FString::Printf(TEXT("%s   /   %.0f mm aperture"),UTF8_TO_TCHAR(M.balls[I].mat.name),M.tool.gap*1000);
            else Info=TEXT("Reaching table point");
            DrawRect(Dark,W/2-272*S,H-76*S,544*S,52*S);
            text(G->Flash>0?G->Hint:Info,W/2,H-61*S,1.12,G->Flash>0?Amber:White,true);
            DrawRect(Dark,W-256*S,H-105*S,232*S,81*S);
            text(FString::Printf(TEXT("Grip      %.2f N"),M.force),W-238*S,H-92*S,1.12,Mint);
            double Compression=0;
            for(const auto& Ball:M.balls)Compression=FMath::Max(Compression,Ball.squeeze);
            text(FString::Printf(TEXT("Compression   %.0f%%"),100*Compression),W-238*S,H-59*S,1.05,White);
            if(G->External)text(TEXT("C   /   Switch view"),28*S,H-60*S,1,White);
            return;
        }
        FString Prompt=G->Policy.State==FBenchPolicy::Ready?TEXT("Click an orange ball to pick it up"):
            G->Policy.State==FBenchPolicy::Hold?TEXT("Holding close   /   Reset to try again"):TEXT("Pickup in progress");
        float MX,MY;
        if(G->Policy.State==FBenchPolicy::Ready && PlayerOwner->GetMousePosition(MX,MY)){
            int I=G->BenchTarget({MX,MY});
            FVector2D Center;
            if(I!=INDEX_NONE && PlayerOwner->ProjectWorldLocationToScreen(G->Pins[I],Center)){
                Prompt=TEXT("Target acquired   /   Click to grab");
                for(int X:{-1,1})for(int Y:{-1,1}){
                    float U=Center.X+X*47*S,V=Center.Y+Y*47*S;
                    DrawLine(U,V,U-X*14*S,V,Mint,3*S);
                    DrawLine(U,V,U,V-Y*14*S,Mint,3*S);
                }
            }
        }
        if(G->External)text(TEXT("C   /   Switch view"),28*S,H-60*S,1,White);
        DrawRect(Dark,W/2-220*S,H-76*S,440*S,52*S);
        text(G->Flash>0?G->Hint:Prompt,W/2,H-61*S,1.15,G->Flash>0?Amber:White,true);
        return;
    }
    DrawRect(Dark,23*S,23*S,258*S,77*S);
    DrawRect(Amber,23*S,23*S,4*S,77*S);
    text(TEXT("CANOPY     /     X6"),42*S,32*S,1.16,White);
    text(TEXT("COLLECT AMBER PODS"),42*S,60*S,.84,Amber);
    for(int j=0;j<G->Pods.Num();j++)DrawRect(j<G->Score?Mint:FLinearColor(.85,.88,.8,.35),42*S+31*S*j,83*S,26*S,5*S);
    DrawRect(Dark,W-228*S,23*S,205*S,77*S);
    text(FString::Printf(TEXT("%02d:%02d    %d / %d"),int(G->Time)/60,int(G->Time)%60,G->Score,G->Pods.Num()),W-211*S,31*S,1.25,White);
    text(FString::Printf(TEXT("%d  IMPACTS     %d  TRIES"),G->Hits,G->Attempts),W-211*S,68*S,.86,White);
    const auto& B=G->Balance;
    DrawRect(Dark,W/2-183*S,23*S,366*S,48*S);
    const auto Angles=G->Attitude.Rotator();
    text(FString::Printf(TEXT("PITCH %+.1f°     ROLL %+.1f°     CG %+.1f mm"),Angles.Pitch,Angles.Roll,B.Com.X*1000.),W/2,32*S,.95,White,true);
    for(int m=0;m<6;m++){
        const float X=W/2+(m-3)*55*S;
        DrawRect(FLinearColor(.1,.19,.18),X,56*S,48*S,5*S);
        DrawRect(Mint,X,56*S,48*S*B.Thrust[m]/18.,5*S);
    }
    int Next=-1;
    for(int j=0;j<G->Pods.Num();j++)if(G->Pods[j]->IsVisible()){Next=j;break;}
    if(Next>=0){
        FVector P=G->Pins[Next];
        FVector2D XY;
        bool Ahead=PlayerOwner->ProjectWorldLocationToScreen(P,XY);
        if(Ahead && XY.X>22*S && XY.X<W-22*S && XY.Y>90*S && XY.Y<H-65*S){
            float X=XY.X,Y=XY.Y-36*S;
            DrawLine(X-6*S,Y-6*S,X,Y,Amber,3*S);
            DrawLine(X,Y,X+6*S,Y-6*S,Amber,3*S);
        }else{
            double Side=(P-G->Pos).Dot(G->Side);
            text(Side>0?TEXT("POD  >"):TEXT("<  POD"),Side>0?W-60*S:60*S,H*.46,1.2,Amber,true);
        }
    }
    if(G->Warning>0)DrawRect(FLinearColor(.7,.05,.005,.23*G->Warning),0,0,W,H);
    if(G->Flash>0)text(G->Hint,W/2,H*.76,1.25,Mint,true);
    DrawRect(Dark,(W-1040*S)*.5,H-61*S,1040*S,39*S);
    text(TEXT("WASD  fly     SPACE / CTRL  up / down     Q / E  yaw     SHIFT  slow     C  view     CLICK  reach     P  pause     R  restart"),W/2,H-51*S,.97,White,true);
    if(G->Won || G->Paused){
        DrawRect(Dark,W/2-216*S,H/2-68*S,432*S,136*S);
        text(G->Won?TEXT("RUN COMPLETE"):TEXT("PAUSED"),W/2,H/2-40*S,1.75,Mint,true);
        text(G->Won?TEXT("R   /   Fly again"):TEXT("P   /   Resume"),W/2,H/2+13*S,1.1,White,true);
    }
}
