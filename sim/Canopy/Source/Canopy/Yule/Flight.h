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
    static constexpr double spacing=.041,wall=.255,core=.068;
    V p[count],old[count];
    static bool clipped(int i){return i<=56 && i%8==0;}
    static V clip(int i){return bucket+heading(i*pi/32)*.246+up*.355;}
    static double bead(int i){return i%4==0?.016:.0032;}
    bool floorLayout=false;
    int heldIndex=-1;
    void layOut(){
        floorLayout=true;
        heldIndex=-1;
        for(int i=0;i<count;i++)p[i]=old[i]={1.48,-2.60+i*spacing,.016};
    }
    bool fixed(int i)const{return floorLayout?i==heldIndex:clipped(i);}
    double mobility(int i)const{return fixed(i)?0:(i%4==0?.32:1.);}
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
    void step(V star,V grip={}){
        if(heldIndex>=0)p[heldIndex]=old[heldIndex]=grip;
        for(int i=0;i<count;i++){
            V v=(p[i]-old[i])*.986;
            old[i]=p[i];
            if(!fixed(i))p[i]+=v-up*(gravity*dt*dt);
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
                if(fixed(i))continue;
                auto& q=p[i];
                double r=bead(i);
                V d=q-star;
                if(d.len()<.13+r)q=star+d.unit()*(.13+r);
                V radial=(q-bucket).flat();
                if(floorLayout){
                    if(q.z<.36+r && radial.len()<wall+r)q=bucket+radial.unit()*(wall+r)+up*q.z;
                    auto trunk=(q-tree).flat();
                    if(q.z<1.9 && trunk.len()<.04+r)q=tree+trunk.unit()*(.04+r)+up*q.z;
                    if(q.z<r){q.z=r;old[i]+=(q-old[i])*.35;}
                    continue;
                }
                if(radial.len()>wall-r)q=bucket+radial.unit()*(wall-r)+up*q.z;
                if(q.z<.29+r && radial.len()<core+r)q=bucket+radial.unit()*(core+r)+up*q.z;
                if(q.z<.012+r){q.z=.012+r;old[i]+=(q-old[i])*.35;}
            }
        }
    }
};

struct Mission {
    enum Phase {Free,Carry,Released,Seated};
    Phase state=Free;
    std::vector<Flyer> fleet{{0,carrier,{-1.24,.08,1.08}}};
    int active=0;
    double time=0,stable=0;
    static constexpr double stem=2.05, socket=.205, depth=.092, opening=.046;
    static constexpr double hang=.295, mass=.074;
    V star=bucket+up*.495,velocity{},tilt{},swing{};
    V tipOffset{},tipSpeed{};
    bool held=false,threaded=false;
    StringLights lights;
    V tip()const{return tree+up*stem+tipOffset;}
    V mouth()const{return star+(tilt-up).unit()*socket;}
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
        if(id>=0 && id<int(fleet.size()))fleet[id].moving=false;
    }
    V gripPoint()const{return fleet[0].p-up*hang;}
    bool grip(int id){
        if(id!=0 || held || lights.heldIndex>=0)return false;
        if(threaded || (gripPoint()-star).len()>.058){
            if(!lights.floorLayout)return false;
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
    void flight(Motion input){
        time+=dt;
        for(auto& d:fleet){
            if(d.moving && ((d.destination-d.p).len()<.006 || time-d.issued>15))d.moving=false;
            V desired=d.brakingTarget();
            if(d.id==active){
                d.yaw+=input.yaw*dt*1.4;
                d.pitch=std::clamp(d.pitch+input.pitch*dt,-1.52,1.15);
                if(input.axes.len()>0){
                    brake(d.id);
                    desired=(d.forward()*input.axes.x+d.right()*input.axes.y+up*input.axes.z)
                        .limit(1)*(d.spec.speed*(input.fine?.18:1.));
                }
            }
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
            if(error.len()>.115)drop(0);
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
        lights.step(star,gripPoint());
    }

};
}
