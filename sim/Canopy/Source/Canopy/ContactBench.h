#pragma once
#include <algorithm>
#include <cmath>

// Suspended bench v1. SI units, Z up, XY origin below shoulder.
// Translational compliant spheres, kinematic finger pads, fixed 1 ms step.
namespace ContactBench {
struct V {
    double x=0,y=0,z=0;
    V operator+(V b)const{return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b)const{return {x-b.x,y-b.y,z-b.z};}
    V operator*(double k)const{return {x*k,y*k,z*k};}
    double dot(V b)const{return x*b.x+y*b.y+z*b.z;}
    double length()const{return std::sqrt(dot(*this));}
};
struct Material {
    const char* name;
    double kg, stiffness, friction, bounce, recovery;
};
inline constexpr Material Foam{"FOAM",.035,135,.85,.08,.13};
inline constexpr Material Rubber{"RUBBER",.065,1400,.82,.62,.02};
inline constexpr Material Slick{"SLICK",.095,2600,.065,.30,.01};
inline constexpr double dt=.001, shoulder=.28, pitch=-1.10;

struct Ball {
    Material mat;
    V p,v{};
    double radius=.021, squeeze=0, axis=0, pressure=0;
};
struct Pose {
    double reach=.11,z=.08,pan=0,gap=.008;
    V radial()const{return {std::cos(pan),std::sin(pan),0};}
    V across()const{return {-std::sin(pan),std::cos(pan),0};}
    V center()const{return radial()*reach+V{0,0,z};}
};
struct Angles {double lift,elbow,wrist;};
inline bool solve(Pose pose,Angles& out){
    constexpr double a=.115999,b=.135;
    double x=pose.reach-.1451*std::cos(pitch);
    double z=pose.z-shoulder-.1451*std::sin(pitch);
    double c=(x*x+z*z-a*a-b*b)/(2*a*b);
    if(!(c>=-1 && c<=1))return false;
    double bend=std::acos(c);
    double lift=std::atan2(z,x)-std::atan2(b*std::sin(bend),a+b*std::cos(bend));
    out.lift=lift+std::atan2(.11257,.028);
    out.elbow=lift+bend+std::atan2(.0052,.1349)-out.lift;
    out.wrist=pitch-out.lift-out.elbow;
    return std::abs(out.lift)<=1.745 && std::abs(out.elbow)<=1.69 && std::abs(out.wrist)<=1.658;
}
struct World {
    enum Stage { Ready, Approach, Lower, Close, Lift, Return, Hold, Release, Miss };
    Stage state=Ready;
    static constexpr int count=5;
    Ball balls[count]={
        {Foam,{.215,-.135,.021}}, {Rubber,{.265,0,.021}}, {Slick,{.215,.135,.021}},
        {Rubber,{.165,-.06,.021}}, {Foam,{.165,.06,.021}}
    };
    Pose tool{},start{},goal{};
    int selected=-1;
    double elapsed=0,force=0,peak=0;
    bool pinched=false;

    void enter(Stage next){state=next;start=tool;elapsed=0;}
    bool aim(V target,int id){
        if((state!=Ready && state!=Miss) || id< -1 || id>=count)return false;
        double r=std::hypot(target.x,target.y),yaw=std::atan2(target.y,target.x);
        if(!(r>=.105 && r<=.28 && std::abs(yaw)<1.15 && target.z>=.017 && target.z<=.06))return false;
        // Reject unreachable descent or sweep before moving a joint.
        Angles q{};
        for(int i=0;i<=32;++i){
            double t=i/32.;
            if(!solve({tool.reach+(r-tool.reach)*t,.08,yaw*t,.065},q) ||
               !solve({r,.08+(target.z-.08)*t,yaw,.065},q))return false;
        }
        selected=id;
        goal={r,target.z,yaw,.065};
        peak=0;
        enter(Approach);
        return true;
    }
    void release(){if(state==Hold)enter(Release);}
    void move(Pose to,double duration,Stage next){
        double t=std::min(1.,elapsed/duration);
        t=t*t*(3-2*t);
        auto mix=[t](double a,double b){return a+(b-a)*t;};
        tool={mix(start.reach,to.reach),mix(start.z,to.z),mix(start.pan,to.pan),mix(start.gap,to.gap)};
        if(elapsed>=duration){tool=to;enter(next);}
    }
    void control(){
        elapsed+=dt;
        switch(state){
        case Approach: move({goal.reach,.08,goal.pan,.065},.85,Lower); break;
        case Lower: move(goal,.48,Close); break;
        case Close:
            // Stop squeezing at the pad force limit or the mechanical stop.
            tool.gap=std::clamp(tool.gap-std::clamp((1.25-force)*.035,-.025,.065)*dt,.008,.065);
            if(elapsed>.47 && (force>1.19 || tool.gap<=.0081 || elapsed>1.3))enter(Lift);
            break;
        case Lift: move({goal.reach,.08,goal.pan,start.gap},.55,Return); break;
        case Return: move({.11,.08,0,start.gap},.95,pinched?Hold:Miss); break;
        case Hold: if(!pinched)enter(Miss); break;
        case Release: move({.11,.08,0,.065},.28,Ready); break;
        default: break;
        }
    }
    // Project onto a finite pad box. A normal spring with viscous damping
    // supplies the Coulomb friction budget, including during lift and slip.
    double pad(Ball& ball,int sign,Pose prev){
        V u=tool.radial(),n=tool.across()*sign;
        V center=tool.center()+n*(tool.gap*.5+.003);
        V old=prev.center()+prev.across()*(sign*(prev.gap*.5+.003));
        V d=ball.p-center;
        V delta=d-u*std::clamp(d.dot(u),-.010,.010)-n*std::clamp(d.dot(n),-.003,.003)
            -V{0,0,std::clamp(d.z,-.012,.012)};
        double dist=delta.length();
        if(dist>=ball.radius)return 0;
        V normal=dist>1e-9?delta*(1/dist):n*(-1);
        V relative=ball.v-(center-old)*(1/dt);
        double speed=relative.dot(normal);
        double k=ball.mat.stiffness;
        double load=std::max(0.,k*(ball.radius-dist)-.55*std::sqrt(k*ball.mat.kg)*speed);
        V tangent=relative-normal*speed;
        double fraction=std::min(1.,ball.mat.friction*load*dt/(ball.mat.kg*(tangent.length()+1e-10)));
        ball.v=ball.v+normal*(load*dt/ball.mat.kg)-tangent*fraction;
        return load;
    }
    static void collide(Ball& a,Ball& b){
        V d=a.p-b.p;
        double length=d.length(),depth=a.radius+b.radius-length;
        if(depth<=0)return;
        V n=length>1e-9?d*(1/length):V{1,0,0};
        double inv=1/a.mat.kg+1/b.mat.kg;
        double impulse=std::max(0.,-(1+std::min(a.mat.bounce,b.mat.bounce))*(a.v-b.v).dot(n)/inv);
        a.v=a.v+n*(impulse/a.mat.kg);
        b.v=b.v-n*(impulse/b.mat.kg);
        a.p=a.p+n*(depth/(inv*a.mat.kg));
        b.p=b.p-n*(depth/(inv*b.mat.kg));
    }
    void step(){
        Pose prev=tool;
        control();
        pinched=false;
        force=0;
        for(auto& b:balls){
            b.v.z-=9.81*dt;
            double left=pad(b,-1,prev),right=pad(b,1,prev);
            b.pressure=std::min(left,right);
            force=std::max(force,b.pressure);
            if(b.pressure>.01)pinched=true;
            double compression=std::min(.55,(left+right)/(2*b.mat.stiffness*b.radius));
            if(compression>b.squeeze)b.axis=tool.pan;
            b.squeeze+=(compression-b.squeeze)*dt/(compression>b.squeeze?.012:b.mat.recovery);
            peak=std::max(peak,b.squeeze);
            b.p=b.p+b.v*dt;
        }
        for(int i=0;i<count;++i)for(int j=0;j<i;++j)collide(balls[i],balls[j]);
        for(auto& b:balls){
            if(b.p.z>=b.radius)continue;
            b.p.z=b.radius;
            if(b.v.z<0)b.v.z=b.v.z<-.07?-b.v.z*b.mat.bounce:0;
            double friction=std::max(0.,1-b.mat.friction*9.81*dt/(std::hypot(b.v.x,b.v.y)+1e-10));
            b.v.x*=friction;
            b.v.y*=friction;
        }
    }
};
}
