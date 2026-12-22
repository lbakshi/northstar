#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

// Christmas v1. Metres, seconds and radians. +X forward, +Y right, +Z up.
// No engine types or device API. All vehicles use the same fixed clock.
namespace Yule {
constexpr double pi=3.141592653589793, dt=1./120, gravity=9.81;
struct V {
    double x=0,y=0,z=0;
    V operator+(V b)const{return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b)const{return {x-b.x,y-b.y,z-b.z};}
    V operator*(double s)const{return {x*s,y*s,z*s};}
    V& operator+=(V b){return *this=*this+b;}
    double dot(V b)const{return x*b.x+y*b.y+z*b.z;}
    double len()const{return std::sqrt(dot(*this));}
    V unit()const{return *this*(1/std::max(1e-9,len()));}
    V flat()const{return {x,y,0};}
    V limit(double cap)const{return len()>cap?unit()*cap:*this;}
};
constexpr V up{0,0,1},tree{2.50,.46,0},bucket{.70,-.25,0};
inline V heading(double angle){return {std::cos(angle),std::sin(angle),0};}
inline V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
#include "Rig.h"
struct Timber {
    V a,b;
    double radius;
    V separation(V p) const {
        V d=b-a;
        return p-a-d*std::clamp((p-a).dot(d)/d.dot(d),0.,1.);
    }
};
inline constexpr Timber grove[]={
#define TIMBER(x,y,z,u,v,w,r) {{x,y,z},{u,v,w},r},
#include "Grove.inc"
#undef TIMBER
};
struct BodyV1 {double radius,speed,acceleration; bool tool;};
constexpr BodyV1 carrier{.115,1.10,2.4,true},whoosh{.067,1.45,3.1,false};
struct Flyer {
    int id;
    BodyV1 spec;
    V p,velocity{};
    double yaw=0,pitch=-.105;
    // One command slot per vehicle. No waypoint list or mission scheduler.
    bool moving=false;
    V destination{};
    double issued=0;
    V brakingTarget()const{
        if(!moving)return {};
        V e=destination-p;
        return (e*4.1).limit(std::sqrt(1.55*spec.acceleration*e.len()));
    }
    V forward()const{return heading(yaw);}
    V right()const{return heading(yaw+pi/2);}
    void drive(V desired){
        velocity+=(desired.limit(spec.speed)-velocity).limit(spec.acceleration*dt);
        p+=velocity*dt;
        p.x=std::clamp(p.x,-2.6,4.95);
        p.y=std::clamp(p.y,-3.55,3.55);
        p.z=std::clamp(p.z,spec.tool?.295:.12,3.55);
    }
};
struct Motion {V axes{}; double yaw=0,pitch=0; bool fine=false;};

// Insulated stranded cable. Position-based distance constraints, damped
// Verlet, a compliant bend constraint and contacts with bucket and topper.
struct StringLights {
    static constexpr int count=128;
    static constexpr double spacing=.041,wall=.255;
    V p[count],old[count];
    static double bead(int i){return i%4==0?.016:.0032;}
    int heldIndex=-1;
    // Estimated SI parameters. EA is axial rigidity in N, not spring rate.
    double kgPerM=.012,bulbKg=.003,axialN=120,pinchN=1.1;
    static constexpr int substeps=4;
    static constexpr double h=dt/substeps;
    double tensionN[count-1]{};
    V toolLoadN{};
    double massKg(int i)const{
        return kgPerM*spacing*((i==0 || i==count-1)?.5:1.)+(i%4==0?bulbKg:0.);
    }
    double mobility(int i)const{return 1/massKg(i);}
    // Unilateral XPBD. Slack segments transmit no compression.
    void stretch(int i,double& lambda){
        V d=p[i+1]-p[i];
        double a=mobility(i),b=mobility(i+1);
        double alpha=spacing/(axialN*h*h);
        double dl=std::max(-lambda,(d.len()-spacing-alpha*lambda)/(a+b+alpha));
        lambda+=dl;
        V c=d.unit()*dl;
        p[i]+=c*a;
        p[i+1]+=c*(-b);
    }
    StringLights(){
        for(int i=0;i<count;i++)p[i]=old[i]={1.48,-2.60+i*spacing,.016};
    }
    void pair(int i,int j,double length,double strength){
        V d=p[i]-p[j];
        double a=mobility(i),b=mobility(j);
        if(a+b==0)return;
        V c=d.unit()*((d.len()-length)*strength/(a+b));
        p[i]+=c*(-a);
        p[j]+=c*b;
    }
    void step(V star,V grip,V toolVelocity,V air={}){
        std::fill_n(tensionN,count-1,0.);
        toolLoadN={};
        for(int sub=0;sub<substeps;sub++){
            double lambda[count-1]{};
            V pinch{};
            for(int i=0;i<count;i++){
                V v=(p[i]-old[i])*.998-up*(gravity*h*h);
                if(air.len()>0 && p[i].z>bead(i)+.001){
                    V relative=air-v*(1/h);
                    double area=.0064*spacing+(i%4==0?.0008:0);
                    v+=relative*(.6*area*relative.len()*h*h/massKg(i));
                }
                old[i]=p[i];
                if(i==heldIndex && (p[i]-grip).len()>.058)heldIndex=-1;
                p[i]+=v;
            }
            for(int k=0;k<24;k++){
                for(int j=0;j<count-1;j++){
                    int i=k%2?count-2-j:j;
                    stretch(i,lambda[i]);
                    if(i && (p[i+1]-p[i-1]).len()<spacing*1.55)
                        pair(i+1,i-1,spacing*1.55,.015);
                }
                // Separate strands and bulb housings across turns.
                if(k==12)for(int i=2;i<count;i++)for(int j=0;j<i-1;j++){
                    V d=p[i]-p[j];
                    double r=bead(i)+bead(j);
                    if(d.dot(d)<r*r)pair(i,j,r,1);
                }
                for(int i=0;i<count;i++){
                    auto& q=p[i];
                    double r=bead(i);
                    V d=q-star;
                    if(d.len()<.13+r)q=star+d.unit()*(.13+r);
                    V radial=(q-bucket).flat();
                    if(q.z<.36+r && std::abs(radial.len()-wall)<.012+r){
                        double side=radial.len()<wall?-1:1;
                        q+=radial.unit()*(wall+side*(.012+r)-radial.len());
                    }
                    auto trunk=(q-tree).flat();
                    if(q.z<1.9 && trunk.len()<.04+r)q+=trunk.unit()*(.04+r-trunk.len());
                    double floor=r+(radial.len()<wall?.012:0.);
                    if(q.z<floor){q.z=floor;old[i]+=(q-old[i])*.35;}
                    if(i==heldIndex){
                        V slip=q-old[i]-toolVelocity*h;
                        V next=(pinch-slip*massKg(i)).limit(pinchN*h*h);
                        q+=(next-pinch)*mobility(i);
                        pinch=next;
                    }
                }
            }
            for(int i=0;i<count-1;i++)tensionN[i]+=lambda[i]/(h*h*substeps);
            toolLoadN+=pinch*(-1/(h*h*substeps));
        }
    }
};

// Reproducible forest presets. Wind in m/s. Fog and wetness are relative.
struct Weather {
    const char* name;
    double wind,gust,wet,fog,sun,fill,elevation,azimuth,grain;
    V air(double t)const{
        return heading(1.16+.38*std::sin(t*.83))*(wind+gust*(.5+.5*std::sin(2.6*t))*std::sin(t*.91));
    }
};
inline constexpr Weather climates[]={
    {"Clear",0,0,0,.025,9,1.6,56,20,.15},
    {"Mixed",1.1,.85,.42,.095,9,.85,47,35,.36},
    {"Overcast",.6,.2,0,.06,1.2,3.1,61,40,.3},
    {"Gusts",3.5,3.,.1,.06,7,1.4,38,-25,.35},
    {"Wet",.45,.25,1,.11,3.3,2.2,40,65,.46},
    {"Fog",.2,.18,.8,.48,2.4,1.6,44,32,.55},
    {"Dusk",.8,.4,.2,.12,1.8,.32,9,153,.85},
    {"Backlit",1,.45,0,.07,14,.45,17,172,.4},
    {"Squall",4.2,3.8,1,.32,1.5,.7,30,123,.9}
};
struct Mission {
    Weather weather=climates[0];
    enum Phase {Free,Carry,Released};
    Phase state=Free;
    std::vector<Flyer> fleet{{0,carrier,{-1.24,.08,1.08}}};
    int active=0;
    double time=0;
    static constexpr double stem=2.05,hang=.295,mass=.074;
    V star=bucket+up*.065,velocity{},spin{};
    // Body axes of the loose pressed star, initially lying face up.
    V face=up,right{0,1,0};
    bool held=false;
    StringLights lights;
    V tip()const{return tree+up*stem;}
    V rim(int i)const{
        double a=i*pi/5;
        return (right*std::sin(a)+cross(face,right)*std::cos(a))*(i%2?.06951:.1655);
    }
    bool launch(){
        int id=int(fleet.size());
        if(id>12)return false;
        double a=pi*.795+(id-1)*2.39996;
        V p=tree+heading(a)*1.88+up*(id%3==1?2.28:id%3==2?1.25:2.96);
        fleet.push_back({id,whoosh,p,{},a+pi,id%3==0?-.58:-.20});
        active=id;
        return true;
    }
    bool select(int id){
        if(id<0 || id>=int(fleet.size()))return false;
        active=id;
        return true;
    }
    bool command(int id,V destination){
        if(id<0 || id>=int(fleet.size()) || !std::isfinite(destination.len()))return false;
        auto& d=fleet[id];
        d.destination={std::clamp(destination.x,-2.6,4.95),std::clamp(destination.y,-3.55,3.55),
            std::clamp(destination.z,d.spec.tool?.295:.12,3.55)};
        d.issued=time;
        d.moving=true;
        return true;
    }
    void brake(int id){
        if(id>=0 && id<int(fleet.size())){
            if(!id && plant && fleet[id].moving)rig.anchor=fleet[id].p;
            fleet[id].moving=false;
        }
    }
    RigFrame rig;
    RigStep solve=nullptr;
    void* plant=nullptr;
    V gripPoint()const{return plant?rig.tool:fleet[0].p-up*hang;}
    bool grip(int id){
        if(id!=0 || held || lights.heldIndex>=0)return false;
        if((gripPoint()-star).len()>.058){
            double nearest=.058;
            for(int i=0;i<StringLights::count;i++){
                double dist=(gripPoint()-lights.p[i]).len();
                if(dist<nearest){nearest=dist;lights.heldIndex=i;}
            }
            return lights.heldIndex>=0;
        }
        held=true;
        state=Carry;
        return true;
    }
    bool drop(int id){
        if(id==0 && lights.heldIndex>=0){lights.heldIndex=-1;return true;}
        if(id!=0 || !held)return false;
        held=false;
        state=Released;
        return true;
    }
    void SetReference(Flyer& d,V desired){
        if(d.moving){
            rig.anchor+=(d.destination-rig.anchor).limit(d.spec.speed*dt);
            rig.desired=(d.destination-rig.anchor).limit(d.spec.speed);
        }else{
            if(rig.desired.len()>0 && desired.len()==0)rig.anchor=d.p;
            rig.desired=desired;
            rig.anchor+=desired*dt;
        }
        rig.anchor.x=std::clamp(rig.anchor.x,-2.6,4.95);
        rig.anchor.y=std::clamp(rig.anchor.y,-3.55,3.55);
        rig.anchor.z=std::clamp(rig.anchor.z,std::max(.18,d.p.z-gripPoint().z+.008),3.55);
    }
    void flight(Motion input){
        time+=dt;
        V air=weather.air(time);
        for(auto& d:fleet){
            if(d.moving && ((d.destination-d.p).len()<.006 || time-d.issued>15))d.moving=false;
            V desired=d.brakingTarget();
            if(d.id==active){
                if(!d.id && plant)rig.headingTarget+=input.yaw*dt*1.4;
                else d.yaw+=input.yaw*dt*1.4;
                d.pitch=std::clamp(d.pitch+input.pitch*dt,-1.52,1.15);
                if(input.axes.len()>0){
                    brake(d.id);
                    desired=(d.forward()*input.axes.x+d.right()*input.axes.y+up*input.axes.z)
                        .limit(1)*(d.spec.speed*(input.fine?.18:1.));
                }
            }
            if(!d.id && plant){
                // The pilot commands a velocity or one setpoint. Only rotor forces move the deck.
                SetReference(d,desired);
                rig.jawGap=held?.028:lights.heldIndex>=0?2*StringLights::bead(lights.heldIndex):0.;
                rig.command[5]=rig.jawGap>0?-.05:.55;
                rig.external=(d.velocity-rig.velocity)*(5.13/dt)+air*(.091*air.len());
                solve(plant,nullptr,&rig);
                d.p=rig.position;
                d.velocity=rig.velocity;
                d.yaw=rig.yaw;
                continue;
            }
            d.drive(desired);
            d.velocity+=air*(dt*.006*air.len()/.26);
            for(auto& log:grove){
                auto offset=log.separation(d.p);
                double depth=log.radius+d.spec.radius-offset.len();
                if(depth>0){
                    V normal=offset.unit();
                    d.p+=normal*depth;
                    d.velocity+=normal*(-std::min(0.,normal.dot(d.velocity)));
                    d.moving=false;
                }
            }
            V radial=(d.p-tree).flat();
            if(d.p.z<stem && radial.len()<.037+d.spec.radius)
                d.p+=radial.unit()*(.037+d.spec.radius-radial.len());
        }
        for(auto& a:fleet)for(auto& b:fleet)if(a.id<b.id){
            V d=b.p-a.p;
            double overlap=a.spec.radius+b.spec.radius-d.len();
            if(overlap>0){
                V n=d.unit();
                a.p+=n*(-.5*overlap);b.p+=n*(.5*overlap);
                double impact=std::min(0.,(b.velocity-a.velocity).dot(n))*.55;
                a.velocity+=n*impact;b.velocity+=n*(-impact);
            }
        }
    }
    // Rigid body contact impulses at the two bosses and ten rim vertices.
    // Approximate scalar inertia, Coulomb friction, no preferred orientation.
    static constexpr double inertiaRatio=.005;
    void contact(V arm,V normal,double penetration){
        if(penetration<=0)return;
        V v=velocity+cross(spin,arm);
        V moment=cross(arm,normal);
        double j=(.18*penetration/dt-v.dot(normal))/(1+moment.dot(moment)/inertiaRatio);
        if(j<=0)return;
        V tangent=v-normal*v.dot(normal);
        V impulse=normal*j-(tangent*(1/(1+arm.dot(arm)/inertiaRatio))).limit(.46*j);
        velocity+=impulse;
        spin+=cross(arm,impulse)*(1/inertiaRatio);
    }
    void ornament(V foliageForce){
        auto& d=fleet[0];
        // Two pads sharing the jaw load. Friction is bounded by the pad material.
        double frictionN=plant?2*.45*std::max(0.,42000*(rig.jawGap-RigFrame::gap(rig.angle[5]))):10.;
        if(plant)lights.pinchN=std::min(1.1,frictionN);
        V toolSpeed=plant?rig.toolVelocity:d.velocity;
        rig.load={};
        V air=weather.air(time);
        velocity+=air*(dt*.012*air.len()/mass);
        velocity+=(foliageForce*(1/mass)-up*gravity)*dt;
        if(held){
            if((gripPoint()-star).len()>.058)drop(0);
            else{
                // Friction can arrest relative motion but never recenters a grasp.
                V impulse=(toolSpeed-velocity).limit(std::min(1.45,frictionN)*dt/mass);
                velocity+=impulse;
                rig.load=impulse*(-mass/dt);
                spin+= (spin*(-1)).limit(45*dt);
            }
        }
        for(int i=-2;i<10;i++){
            V arm=i<0?face*(i==-2?.03972:-.03972):rim(i);
            V q=star+arm;
            V radial=(q-bucket).flat();
            contact(arm,up,(radial.len()<.255?.012:0.)+.002-q.z);
            if(q.z<.36 && std::abs(radial.len()-.26)<.013){
                double side=radial.len()<.26?-1:1;
                contact(arm,radial.unit()*side,.013-std::abs(radial.len()-.26));
            }
        }
        // Ordinary post contact. An off-centre impact can roll the star off.
        for(int i=0;i<10;i++)for(int side:{-1,1}){
            V boss=face*(side*.03972);
            for(int j=0;j<=8;j++){
                V arm=boss+(rim(i)-boss)*(j/8.);
                V q=star+arm;
                V axis=tree+up*std::clamp(q.z,0.,stem);
                V delta=q-axis;
                double radius=axis.z>1.89?.008:.033;
                contact(arm,delta.unit(),radius+.006-delta.len());
            }
        }
        star+=velocity*dt;
        spin=spin.limit(35)*.999;
        face=(face+cross(spin,face)*dt).unit();
        right+=cross(spin,right)*dt;
        right=(right-face*face.dot(right)).unit();
        for(auto& log:grove){
            auto offset=log.separation(star);
            contact(offset.unit()*-.08,offset.unit(),.08+log.radius-offset.len());
        }
        lights.step(star,gripPoint(),toolSpeed,weather.air(time));
        for(int i=0;i<StringLights::count;i++)for(auto& log:grove){
            auto delta=log.separation(lights.p[i]);
            double depth=log.radius+StringLights::bead(i)-delta.len();
            if(depth>0)lights.p[i]+=delta.unit()*depth;
        }
        rig.load+=lights.toolLoadN;
        if(!plant)d.velocity+=lights.toolLoadN*(dt/1.6);
    }
};
}
