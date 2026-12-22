#include "YuleMode.h"
#include "Misc/FileHelper.h"
#include "Engine/World.h"
#include "Engine/StaticMesh.h"
#include "Engine/DirectionalLight.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "MeshDescriptionBuilder.h"
#include "StaticMeshAttributes.h"

namespace {
using Yule::V;
FVector UEPos(V a){return FVector(a.x,a.y,a.z)*100;}
FTransform StickPose(V a,V b,double radius){
    FVector d=UEPos(b-a);
    return FTransform(FQuat::FindBetweenNormals(FVector::UpVector,d.GetSafeNormal()),
        UEPos((a+b)*.5),FVector(2*radius,2*radius,d.Size()*.01));
}

// Unit-height faceted blade, tapered twigs, or a pressed metal five-point star.
UStaticMesh* Facets(int type,UMaterialInterface* material){
    FMeshDescription mesh;
    FStaticMeshAttributes attributes(mesh);
    attributes.Register();
    FMeshDescriptionBuilder builder;
    builder.SetMeshDescription(&mesh);
    builder.SetNumUVLayers(1);
    auto group=builder.AppendPolygonGroup(TEXT("Face"));
    auto triangle=[&](FVector a,FVector b,FVector c){
        FVector normal=FVector::CrossProduct(c-a,b-a).GetSafeNormal();
        if(normal.Dot((a+b+c)/3.)<0){normal*=-1;Swap(b,c);}
        FVector vertices[]={a,b,c},tan,bitan;
        normal.FindBestAxisVectors(tan,bitan);
        FVertexInstanceID tri[3];
        for(int i=0;i<3;i++){
            tri[i]=builder.AppendInstance(builder.AppendVertex(vertices[i]));
            builder.SetInstanceNormal(tri[i],normal);
            builder.SetInstanceTangentSpace(tri[i],normal,tan,1.f);
            builder.SetInstanceUV(tri[i],FVector2D(i==1?1:0,i==2?1:0),0);
        }
        builder.AppendTriangle(tri[0],tri[1],tri[2],group);
    };
    if(type==2){
        auto rim=[](int i){
            double a=Yule::pi*i/5.,r=i%2?21.:50.;
            return FVector(0,r*sin(a),r*cos(a));
        };
        for(int i=0;i<10;i++)for(int side:{-1,1})triangle({side*12.,0,0},rim(i),rim(i+1));
    }else{
        int count=type?6:3;
        for(int i=0;i<count;i++){
            auto pt=[&](int j,double z){
                double a=2*Yule::pi*j/count;
                double r=z<0?50.:32.;
                return FVector(r*cos(a),r*sin(a),z);
            };
            FVector a=pt(i,-50),b=pt(i+1,-50);
            if(type){
                triangle(a,b,pt(i,50));triangle(pt(i,50),b,pt(i+1,50));
            }else triangle(a,b,{0,0,50});
        }
    }
    auto* result=NewObject<UStaticMesh>();
    result->GetStaticMaterials().Add(FStaticMaterial(material,TEXT("Face")));
    UStaticMesh::FBuildMeshDescriptionsParams params;
    params.bFastBuild=true;
    params.bCommitMeshDescription=false;
    params.bBuildSimpleCollision=false;
    result->BuildFromMeshDescriptions({&mesh},params);
    return result;
}
}

UMaterialInstanceDynamic* AYuleMode::Tint(const TCHAR* hex){
    auto*& m=Paint.FindOrAdd(hex);
    if(!m){
        auto* base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
        m=UMaterialInstanceDynamic::Create(base,this);
        m->SetVectorParameterValue(TEXT("Color"),FLinearColor::FromSRGBColor(FColor::FromHex(hex)));
    }
    return m;
}
UStaticMeshComponent* AYuleMode::Part(int shape,const TCHAR* hex,Yule::V p,Yule::V size){
    auto* part=NewObject<UStaticMeshComponent>(this);
    part->SetStaticMesh(Shapes[shape]);
    part->SetMaterial(0,Tint(hex));
    part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    part->SetCanEverAffectNavigation(false);
    part->SetWorldTransform(FTransform(FQuat::Identity,UEPos(p),UEPos(size)*.01));
    part->RegisterComponent();
    return part;
}

void AYuleMode::Scene(){
    using namespace Yule;
    Shapes={LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cube.Cube")),
        LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cylinder.Cylinder")),
        LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere")),
        Facets(0,Tint(TEXT("26734C"))),Facets(1,Tint(TEXT("543629"))),Facets(2,Tint(TEXT("FFBC21")))};
    auto sun=[&](FRotator rotation,float power,FLinearColor color,bool shadow){
        auto* actor=GetWorld()->SpawnActor<ADirectionalLight>();
        auto* light=CastChecked<UDirectionalLightComponent>(actor->GetLightComponent());
        light->SetMobility(EComponentMobility::Movable);
        light->ForwardShadingPriority=shadow?2:1;
        light->SetIntensity(power);
        light->SetLightColor(color);
        light->SetCastShadows(shadow);
        light->SetDynamicShadowDistanceMovableLight(1100);
        actor->SetActorRotation(rotation);
    };
    sun({-55,35,0},7,{1,.79,.53},true);
    sun({-25,-134,0},4,{.59,.77,1},false);
    sun({41,7,0},1.6,{.8,.71,.61},false);
    auto lamp=[&](V pos,FLinearColor color,float power,float radius){
        auto* l=NewObject<UPointLightComponent>(this);
        l->SetMobility(EComponentMobility::Movable);
        l->SetLightColor(color);l->SetIntensity(power);l->SetAttenuationRadius(radius);
        l->SetCastShadows(false);l->SetWorldLocation(UEPos(pos));l->RegisterComponent();
        return l;
    };
    // Planked floor and painted millwork. Leave the central flight volume clear.
    for(int i=-19;i<=19;i++){
        const TCHAR* oak[]={TEXT("835942"),TEXT("946748"),TEXT("8E6041"),TEXT("855C43")};
        Part(0,oak[(i+20)%4],{1,i*.205,-.03},{8.8,.203,.06});
    }
    for(int side:{-1,1}){
        Part(0,TEXT("183638"),{1+side*4.25,0,2.5},{.15,8,5});
        Part(0,TEXT("234449"),{1,side*3.91,2.5},{8.6,.15,5});
        Part(0,TEXT("C49B69"),{1+side*4.16,0,.14},{.055,8,.28});
        Part(0,TEXT("C49B69"),{1,side*3.81,.14},{8.6,.055,.28});
        for(int i=-5;i<=5;i++){
            Part(0,TEXT("305457"),{1+side*4.15,i*.705,2.3},{.08,.05,4.6});
            Part(0,TEXT("315459"),{1+i*.78,side*3.80,2.3},{.046,.08,4.6});
        }
    }
    Part(0,TEXT("6D4E39"),{1,0,4.7},{8.8,8,.15});
    for(int i=-3;i<4;i++)Part(0,TEXT("503525"),{1+i*1.2,0,4.52},{.18,8,.28});
    for(int i:{-1,1}){
        V center{5.08,i*2.47,2.15};
        Part(0,TEXT("AECCD6"),center,{.05,1.69,2.50});
        for(int k=-1;k<=1;k++){
            Part(0,TEXT("553B2A"),center+V{-.045,k*.84,0},{.08,.065,2.58});
            Part(0,TEXT("553B2A"),center+V{-.045,0,k*1.23},{.08,1.76,.075});
        }
        lamp(center+V{-.42,0,.28},{.54,.76,1},700,350);
    }
    Part(1,TEXT("932F37"),tree+up*.005,{2.11,2.11,.01});
    Part(1,TEXT("CD9D54"),tree+up*.011,{1.98,1.98,.005});
    Part(1,TEXT("7E2029"),tree+up*.016,{1.94,1.94,.006});
    Part(1,TEXT("322E28"),tree+up*.095,{.4,.4,.17});
    Part(4,TEXT("603E26"),tree+up*.98,{.072,.072,1.9});
    Leader=Part(4,TEXT("659447"),tree,{.014,.014,.17});
    // Open stave bucket with two brass hoops.
    for(int i=0;i<48;i++){
        double a=2*pi*i/48;
        for(int k=0;k<3;k++){
            auto* piece=Part(0,k?TEXT("BC934D"):(i%2?TEXT("872632"):TEXT("A63235")),
                bucket+heading(a)*(k?.269:.26)+up*(k==1?.34:k==2?.04:.18),
                {k?.014:.012,.036,k?.024:.36});
            piece->SetWorldRotation(FRotator(0,FMath::RadiansToDegrees(a),0));
        }
    }
    Part(1,TEXT("213633"),bucket+up*.006,{.506,.506,.012});
    Stars.Add(Part(5,TEXT("FFC129"),M.star,{.331,.331,.331}));
    for(int i=0;i<StringLights::count;i++){
        if(i)Wires.Add(Part(1,TEXT("152B20"),{},{}));
        if(i%4==0){
            const TCHAR* colors[]={TEXT("FFE27B"),TEXT("FF4A28"),TEXT("5CDEEC"),TEXT("FFF2DA")};
            Bulbs.Add(Part(2,colors[(i/4)%4],{},{.033,.033,.033}));
            Lamps.Add(lamp({},FLinearColor::FromSRGBColor(FColor::FromHex(colors[(i/4)%4])),1.4,12));
        }
    }
    lamp(bucket+V{-.34,-.24,.62},{1,.62,.29},37,120);
    Foliage(true);
}

void AYuleMode::Foliage(bool init){
    auto instances=[this](int shape,const TCHAR* color){
        auto* group=NewObject<UInstancedStaticMeshComponent>(this);
        group->SetStaticMesh(Shapes[shape]);
        group->SetMaterial(0,Tint(color));
        group->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        group->SetCanEverAffectNavigation(false);
        group->RegisterComponent();
        return group;
    };
    TArray<FTransform> foliage,branches;
    int index=-1;
    for(auto& b:Pine.limbs){
        ++index;
        if(!init && !b.dirty)continue;
        b.dirty=false;
        foliage.Reset();branches.Reset();
        for(auto& n:b.needles){
            auto base=n.base+b.bend*n.fraction;
            foliage.Add(StickPose(base,base+n.axis+n.offset,.00134));
        }
        for(auto& branch:b.wood)
            branches.Add(StickPose(branch.a+b.bend*branch.f0,branch.b+b.bend*branch.f1,branch.radius));
        if(init){
            const TCHAR* shades[]={TEXT("24623D"),TEXT("306F41"),TEXT("347541"),TEXT("428151")};
            auto* leaves=instances(3,shades[(index/13+index%2)%4]);
            auto* twigs=instances(4,TEXT("614532"));
            leaves->AddInstances(foliage,false,false,false);
            twigs->AddInstances(branches,false,false,false);
            Needles.Add(leaves);Wood.Add(twigs);
        }else{
            Needles[index]->BatchUpdateInstancesTransforms(0,foliage,false,true,true);
            Wood[index]->BatchUpdateInstancesTransforms(0,branches,false,true,true);
        }
    }
}

void AYuleMode::Render(){
    using namespace Yule;
    Foliage(false);
    Leader->SetWorldTransform(StickPose(tree+up*1.89,M.tip(),.008));
    FQuat orient=FRotationMatrix::MakeFromXY(UEPos(M.face),UEPos(M.right)).ToQuat();
    Stars[0]->SetWorldLocationAndRotation(UEPos(M.star),orient);
    for(int i=0;i<Wires.Num();i++)Wires[i]->SetWorldTransform(StickPose(M.lights.p[i],M.lights.p[i+1],.0032));
    for(int i=0;i<Bulbs.Num();i++){
        auto loc=UEPos(M.lights.p[4*i]);
        Bulbs[i]->SetWorldLocation(loc);Lamps[i]->SetWorldLocation(loc);
    }
    RenderVehicles();
    RefreshFeeds();
}

namespace {
// Canopy .geo positions are already in centimetres. Vehicle parts have no UVs.
UStaticMesh* VehicleMesh(const FString& path,UMaterialInterface* material){
    TArray<uint8> bytes;
    if(!FFileHelper::LoadFileToArray(bytes,*path) || bytes.Num()<8)
        UE_LOG(LogTemp,Fatal,TEXT("Missing vehicle geometry %s. Launch Christmas.command."),*path);
    const auto* header=reinterpret_cast<const int32*>(bytes.GetData());
    const int32 vertices=header[0],faces=header[1];
    check(vertices>0 && faces>0 && bytes.Num()==8+32LL*vertices+12LL*faces);
    const float* rows=reinterpret_cast<const float*>(header+2);
    const int32* index=reinterpret_cast<const int32*>(rows+vertices*8);
    FMeshDescription mesh;
    FStaticMeshAttributes(mesh).Register();
    FMeshDescriptionBuilder builder;
    builder.SetMeshDescription(&mesh);
    builder.SetNumUVLayers(1);
    builder.SuspendMeshDescriptionIndexing();
    auto group=builder.AppendPolygonGroup(TEXT("Body"));
    TArray<FVertexID> ids;
    for(int i=0;i<vertices;i++){
        auto v=rows+8*i;
        ids.Add(builder.AppendVertex({v[0],v[1],v[2]}));
    }
    for(int i=0;i<faces;i++){
        FVertexInstanceID tri[3];
        for(int j=0;j<3;j++){
            int k=*index++;
            auto n=rows+8*k+3;
            FVector normal=FVector(n[0],n[1],n[2]).GetSafeNormal(),t,b;
            normal.FindBestAxisVectors(t,b);
            tri[j]=builder.AppendInstance(ids[k]);
            builder.SetInstanceTangentSpace(tri[j],normal,t,1.f);
            builder.SetInstanceUV(tri[j],FVector2D::ZeroVector,0);
        }
        builder.AppendTriangle(tri[0],tri[1],tri[2],group);
    }
    builder.ResumeMeshDescriptionIndexing();
    auto* result=NewObject<UStaticMesh>();
    result->GetStaticMaterials().Add(FStaticMaterial(material,TEXT("Body")));
    UStaticMesh::FBuildMeshDescriptionsParams options;
    options.bFastBuild=true;
    options.bCommitMeshDescription=false;
    options.bBuildSimpleCollision=false;
    result->BuildFromMeshDescriptions({&mesh},options);
    return result;
}
}
void AYuleMode::RenderVehicles(){
    using namespace Yule;
    // Negative owners index arm links. Zero is the Tarot deck. Positive IDs are scouts.
    auto add=[&](int owner,int shape,const TCHAR* color,V pos,V size,double angle=0.,double spin=0.){
        auto* mesh=Part(shape,color,{},{1,1,1});
        FTransform local(FQuat(FVector::UpVector,angle),UEPos(pos),UEPos(size)*.01);
        VehicleParts.Add(MountedPart{mesh,owner,local,spin});
        return mesh;
    };
    if(VehicleParts.IsEmpty()){
        auto load=[&](int owner,FString path,const TCHAR* color){
            auto* mesh=add(owner,0,color,{},{1,1,1});
            mesh->SetStaticMesh(VehicleMesh(path+TEXT(".geo"),Tint(color)));
        };
        const TCHAR* names[]={TEXT("Carbon"),TEXT("Alloy"),TEXT("Black"),TEXT("Red"),TEXT("White")};
        const TCHAR* colors[]={TEXT("30373B"),TEXT("A2A6AB"),TEXT("181D22"),TEXT("D94320"),TEXT("DBDDD8")};
        for(int i=0;i<5;i++)load(0,FPaths::ProjectDir()/TEXT("Data")/names[i],colors[i]);
        for(int i=0;i<6;i++)
            add(0,0,TEXT("353B40"),heading(i*pi/3)*.48+up*.06,{.4572,.024,.004},i*pi/3,(i%2?-1:1)*310.);
        add(0,1,TEXT("313B42"),{.081,0,.093},{.015,.015,.146});
        add(0,0,TEXT("222932"),{.081,0,.187},{.037,.052,.035});
        if(M.plant){
            for(int i=0;i<7;i++){
                FString path=FPaths::ProjectSavedDir()/TEXT("SO101")/FString::Printf(TEXT("Link%d"),i);
                load(-1-i,path+TEXT("Shell"),TEXT("E6E5DA"));
                if(i<6)load(-1-i,path+TEXT("Motor"),TEXT("24292F"));
            }
            add(0,0,TEXT("5F6266"),{0,0,-.035},{.11,.09,.02});
            add(-6,0,TEXT("265F46"),{.014,.083,.038},{.025,.024,.003});
            add(-6,1,TEXT("22272B"),{.014,.083,.033},{.013,.013,.008});
            add(-6,0,TEXT("343E45"),{.014,.05,.042},{.016,.081,.006});
            add(-6,0,TEXT("343E45"),{.014,.015,.019},{.016,.006,.045});
        }
    }
    while(BuiltScouts+1<int(M.fleet.size())){
        int id=++BuiltScouts;
        add(id,0,TEXT("232E36"),{},{.056,.033,.026});
        add(id,2,TEXT("17B7BC"),{0,0,.012},{.05,.031,.021});
        add(id,0,TEXT("191E24"),{.005,0,.031},{.021,.02,.027});
        for(int i=0;i<4;i++){
            double a=(i+.5)*pi/2;
            V center=heading(a)*.049;
            add(id,0,TEXT("32434D"),center*.5,{.049,.009,.007},a);
            add(id,1,TEXT("2E3135"),center,{.014,.014,.022});
            add(id,0,TEXT("697780"),center+up*.012,{.052,.006,.002},a,(i%2?-1:1)*580.);
            for(int j=0;j<16;j++){
                double b=j*pi/8;
                add(id,0,j<4?TEXT("4BCAD2"):TEXT("24505A"),center+heading(b)*.029+up*.009,
                    {.002,.012,.010},b);
            }
        }
    }
    for(auto& part:VehicleParts){
        int id=part.owner;
        bool visible=id<int(M.fleet.size());
        part.mesh->SetVisibility(visible);
        if(!visible)continue;
        FTransform frame;
        if(id>0){
            auto& d=M.fleet[id];
            frame=FTransform(FQuat(FVector::UpVector,d.yaw),UEPos(d.p));
        }else{
            auto& a=id?M.rig.link[-id-1]:M.rig.deck;
            frame=FTransform(FRotationMatrix::MakeFromXY(UEPos(a.x),UEPos(a.y)).ToQuat(),
                UEPos(id?M.rig.joint[-id-1]:M.fleet[0].p));
        }
        auto local=part.local;
        if(part.spin)local.SetRotation(FQuat(FVector::UpVector,M.time*part.spin)*local.GetRotation());
        part.mesh->SetWorldTransform(local*frame);
    }
}
