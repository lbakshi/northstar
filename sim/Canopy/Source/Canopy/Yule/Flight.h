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
struct BodyV1 {double radius,speed,acceleration; bool tool;};
constexpr BodyV1 carrier{.115,1.10,2.4,true},whoosh{.067,1.45,3.1,false};
struct Flyer {
    int id;
    BodyV1 spec;
    V p,velocity{};
    double yaw=0,pitch=-.105;
    bool down=false;
    V forward()const{return heading(yaw);}
    V right()const{return heading(yaw+pi/2);}
    void drive(V desired){
        velocity+=(desired.limit(spec.speed)-velocity).limit(spec.acceleration*dt);
        p+=velocity*dt;
        p.x=std::clamp(p.x,-2.6,4.95);
        p.y=std::clamp(p.y,-3.55,3.55);
        p.z=std::clamp(p.z,spec.tool?.47:.12,3.55);
    }
};
struct Motion {V axes{}; double yaw=0,pitch=0; bool fine=false;};

// Insulated stranded cable. Position-based distance constraints, damped
// Verlet, a compliant bend constraint and contacts with bucket and topper.
struct StringLights {
    static constexpr int count=128;
    static constexpr double spacing=.041,wall=.255,core=.068;
    V p[count],old[count];
    static bool clipped(int i){return i<=56 && i%8==0;}
    static V clip(int i){return bucket+heading(i*pi/32)*.246+up*.355;}
    static double bead(int i){return i%4==0?.016:.0032;}
    static double mobility(int i){return clipped(i)?0:(i%4==0?.32:1.);}
    StringLights(){
        for(int i=0;i<count;i++){
            double a=i*pi/32.;
            V q=clip(i)-up*(.095*std::abs(std::sin(i*pi/8.)));
            if(i>56){
                a=56*pi/32.+(i-56)*.212;
                q=bucket+heading(a)*(.184+.018*std::sin(a*3))+up*std::max(.04,.35-(i-56)*.012);
            }
            p[i]=old[i]=clipped(i)?clip(i):q;
        }
    }
    void pair(int i,int j,double length,double strength){
        V d=p[i]-p[j];
        double a=mobility(i),b=mobility(j);
        if(a+b==0)return;
        V c=d.unit()*((d.len()-length)*strength/(a+b));
        p[i]+=c*(-a);
        p[j]+=c*b;
    }
    void step(V star){
        for(int i=0;i<count;i++){
            V v=(p[i]-old[i])*.986;
            old[i]=p[i];
            if(!clipped(i))p[i]+=v-up*(gravity*dt*dt);
        }
        for(int k=0;k<9;k++){
            for(int i=1;i<count;i++){
                pair(i,i-1,spacing,1);
                if(i>=2 && (p[i]-p[i-2]).len()<spacing*1.7)pair(i,i-2,spacing*1.7,.12);
            }
            // Separate strands and bulb housings across turns.
            if(k==2 || k==7)for(int i=2;i<count;i++)for(int j=0;j<i-1;j++){
                V d=p[i]-p[j];
                double r=bead(i)+bead(j);
                if(d.dot(d)<r*r)pair(i,j,r,1);
            }
            for(int i=0;i<count;i++){
                if(clipped(i))continue;
                auto& q=p[i];
                double r=bead(i);
                V d=q-star;
                if(d.len()<.13+r)q=star+d.unit()*(.13+r);
                V radial=(q-bucket).flat();
                if(radial.len()>wall-r)q=bucket+radial.unit()*(wall-r)+up*q.z;
                if(q.z<.29+r && radial.len()<core+r)q=bucket+radial.unit()*(core+r)+up*q.z;
                if(q.z<.012+r){q.z=.012+r;old[i]+=(q-old[i])*.35;}
            }
        }
    }
};

struct Mission {
    enum Phase {Free,AboveBucket,Descend,Extract,Carry,Climb,Traverse,Lower,Aligned,Released,Seated};
    Phase state=Free;
    std::vector<Flyer> fleet{{0,carrier,{-1.24,.08,1.08}}};
    int active=0;
    double time=0,stable=0;
    static constexpr double stem=2.05, socket=.205, depth=.092, opening=.046;
    static constexpr double hang=.295, mass=.074;
    V star=bucket+up*.495,velocity{},tilt{},swing{},target{},pickup{};
    V tipOffset{},tipSpeed{};
    bool held=false,threaded=false;
    StringLights lights;
    V tip()const{return tree+up*stem+tipOffset;}
    V mouth()const{return star+(tilt-up).unit()*socket;}
    bool guiding()const{return state==AboveBucket || state==Descend || state==Extract ||
        state==Climb || state==Traverse || state==Lower;}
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
    bool grab(V point){
        if(!fleet[active].spec.tool || held || threaded || guiding() || (point-star).len()>.16)return false;
        pickup=point;
        state=AboveBucket;
        return true;
    }
    bool approach(V point){
        if(!fleet[active].spec.tool || !held || guiding() || (point-tip()).len()>.42)return false;
        target=point;
        state=Climb;
        return true;
    }
    bool drop(){
        if(!fleet[active].spec.tool || !held)return false;
        state=Released;
        held=false;
        return true;
    }
    V guide(){
        auto& d=fleet[0];
        V goal=d.p;
        double speed=1.;
        switch(state){
        case AboveBucket: goal=pickup+up*.65;break;
        case Descend: goal=pickup+up*hang;speed=.32;break;
        case Extract: goal=pickup.flat()+up*1.62;speed=.65;break;
        case Climb: goal=d.p.flat()+up*2.96;break;
        case Traverse: goal=target.flat()+up*2.96;break;
        case Lower: goal=target+up*(hang+socket+.065);speed=.30;break;
        default:return {};
        }
        V e=goal-d.p;
        if(e.len()<.008 && d.velocity.len()<.03){
            switch(state){
            case AboveBucket:state=Descend;break;
            case Descend:
                held=(star-(d.p-up*hang)).len()<.058;
                state=held?Extract:Free;break;
            case Extract:state=Carry;break;
            case Climb:state=Traverse;break;
            case Traverse:state=Lower;break;
            case Lower:state=Aligned;break;
            default:break;
            }
        }
        return (e*4.5).limit(std::min(speed,std::sqrt(3.6*e.len())));
    }
    void flight(Motion input){
        time+=dt;
        if(active==0 && input.axes.len()>0 && (guiding() || state==Aligned))
            state=held?Carry:Free;
        for(auto& d:fleet){
            V desired{};
            if(d.id==active){
                d.yaw+=input.yaw*dt*1.4;
                d.pitch=std::clamp(d.pitch+input.pitch*dt,-1.52,1.15);
                desired=(d.forward()*input.axes.x+d.right()*input.axes.y+up*input.axes.z)
                    .limit(1)*(d.spec.speed*(input.fine?.18:1.));
            }
            if(d.spec.tool && guiding())desired=guide();
            d.drive(desired);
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
    void ornament(V foliageForce){
        auto& d=fleet[0];
        V accel=up*(-gravity)+foliageForce*(1/mass);
        if(held){
            V error=d.p-up*hang-star;
            V grip=(error*520+(d.velocity-velocity)*38+up*gravity).limit(29);
            accel+=grip;
            if(error.len()>.115)dropFromLoad();
        }
        // A hollow skirt must cross the leader tip from above. The socket
        // bottom then loads the stem axially and the walls restrain sway.
        V before=mouth();
        V load{};
        if(threaded){
            V deflection=tip()+up*(socket-depth)-star;
            V support=deflection*1250+(tipSpeed-velocity)*56;
            support.z=std::max(0.,support.z);
            accel+=support;
            load=support*(-mass);
        }
        tipSpeed+=(load*(1/.09)-tipOffset*340-tipSpeed*17)*dt;
        tipOffset+=tipSpeed*dt;
        swing+=((accel.flat()*-.98)-tilt*(threaded?155.:45.)-swing*(threaded?12.:6.))*dt;
        tilt=(tilt+swing*dt).limit(.55);
        velocity+=accel*dt;
        star+=velocity*dt;
        if(!threaded && before.z>=tip().z && mouth().z<=tip().z &&
           (mouth()-tip()).flat().len()<opening-.006 && tilt.len()<.32)threaded=true;
        if(threaded && (mouth().z>tip().z+.01 || (mouth()-tip()).flat().len()>opening*1.6))threaded=false;
        if(threaded && !held && velocity.len()<.035 && mouth().z<tip().z-.06)stable+=dt;
        else stable=0;
        if(stable>.8)state=Seated;
        if(!threaded && state==Seated)state=Released;
        // Cylindrical spool supports the socket, independently of the cord.
        V radial=(star-bucket).flat();
        double r=radial.len();
        double floor=r<StringLights::core+.034?.29+socket:socket;
        if(r<.25)floor=std::max(floor,socket+.012);
        if(r>.20 && r<.32 && mouth().z<.36){
            if(before.z>=.36)floor=.36+socket;
            else{
                V n=radial.unit();
                star+=n*((r<.26?.20:.32)-r);
                velocity+=n*(-velocity.dot(n));
            }
        }
        if(star.z<floor){
            star.z=floor;
            if(velocity.z<0)velocity.z*=-.18;
            velocity=velocity-up*velocity.z*.15-velocity.flat()*.19;
        }
        lights.step(star);
    }
    void dropFromLoad(){held=false;state=Released;}
};
}
