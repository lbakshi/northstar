#pragma once
#include "Fir.h"
#include "OV5647.h"

namespace Yule {
// Camera calibration v1, angles in radians. Feed 0 and 1 share the carrier.
// Subsequent feeds are individually addressed Whoosh vehicles.
struct View {
    int feed,id;
    V eye,right,forward,vertical;
    double pitch,yaw,fov;
    static View at(const Mission& m,int feed){
        int id=std::max(0,feed-1);
        auto& d=m.fleet[id];
        bool down=feed==1;
        double pitch=down?-.865:d.pitch;
        V forward=d.forward()*std::cos(pitch)+up*std::sin(pitch);
        V eye=d.p;
        V right=d.right();
        if(down && m.plant){
            // Estimated bracket above the fixed jaw. The gripper site is in link 5.
            const auto& a=m.rig.link[5];
            eye=m.rig.joint[5]+a.rotate({.014,.083,.027});
            forward=(m.gripPoint()-eye-a.z*.034+a.x*.008).unit();
            right=cross(a.y,forward).unit();
        }else if(down){
            eye+=d.forward()*-.245+up*(-.045);
        }else if(!id && m.plant){
            eye+=m.rig.deck.rotate({.106,0,.187});
            forward=m.rig.deck.rotate({std::cos(pitch),0,std::sin(pitch)});
            right=m.rig.deck.y;
        }else if(id){
            eye+=d.forward()*.017+up*.045;
        }
        return {feed,id,eye,right,forward,cross(forward,right),pitch,d.yaw,down?SensorV1::hfov:1.55};
    }
    V ray(double u,double v,double aspect)const{
        double half=std::tan(fov*.5);
        return (forward+right*((2*u-1)*half)+vertical*((1-2*v)*half/aspect)).unit();
    }
};
struct Pick {
    double distance=30;
    bool hit=false;
    void test(double t){
        if(t>.025 && t<distance){distance=t;hit=true;}
    }
    void sphere(V delta,double radius,V direction){
        double along=delta.dot(direction);
        double r2=radius*radius-(delta-direction*along).dot(delta-direction*along);
        if(r2>=0)test(along-std::sqrt(r2));
    }
    // Closest visible sample on a narrow branch. Preserve the pilot's
    // lateral error instead of replacing the point with a target center.
    void segment(V a,V b,double r,V dir){
        V d=b-a;
        V lateral=d-dir*d.dot(dir);
        double k=std::clamp(-a.dot(lateral)/std::max(1e-12,lateral.dot(lateral)),0.,1.);
        V nearest=a+d*k;
        double t=dir.dot(nearest);
        if((nearest-dir*t).len()<=r)test(t);
    }
};
inline Pick range(const Mission& m,const Fir& pine,const View& camera,V dir){
    Pick pick;
    auto eye=camera.eye;
    // Simulated depth. Walls and floor also accept clicks.
    if(dir.z<-.001)pick.test(-eye.z/dir.z);
    if(dir.z>.001)pick.test((4.6-eye.z)/dir.z);
    if(std::abs(dir.x)>.001)pick.test(((dir.x>0?5.1:-3.1)-eye.x)/dir.x);
    if(std::abs(dir.y)>.001)pick.test(((dir.y>0?3.8:-3.8)-eye.y)/dir.y);
    if(!m.held || camera.id!=0){
        // Intersect the same twenty facets drawn by the renderer.
        for(int i=0;i<10;i++)for(int side:{-1,1}){
            V a=m.face*(side*.03972),b=m.rim(i)-a,c=m.rim(i+1)-a;
            V h=cross(dir,c),s=eye-m.star-a;
            double det=b.dot(h);
            if(std::abs(det)<1e-10)continue;
            double u=s.dot(h)/det,v=dir.dot(cross(s,b))/det;
            if(u>=0 && v>=0 && u+v<=1)pick.test(c.dot(cross(s,b))/det);
        }
    }
    if(m.lights.heldIndex<0){
        for(int i=0;i<StringLights::count;i++){
            pick.sphere(m.lights.p[i]-eye,StringLights::bead(i),dir);
            if(i)pick.segment(m.lights.p[i-1]-eye,m.lights.p[i]-eye,.004,dir);
        }
    }
    for(int k=0;k<48;k++){
        auto p=bucket+heading(k*pi/24)*.26-eye;
        pick.segment(p,p+up*.36,.019,dir);
    }
    for(const auto& d:m.fleet)if(d.id!=camera.id)pick.sphere(d.p-eye,d.spec.radius,dir);
    pick.segment(tree-eye,tree+up*1.90-eye,.033,dir);
    pick.segment(tree+up*1.89-eye,m.tip()-eye,.018,dir);
    for(auto& b:pine.limbs){
        V c=b.center-eye;
        if((c-dir*c.dot(dir)).len()>b.bound)continue;
        for(auto& branch:b.wood)
            pick.segment(branch.a+b.bend*branch.f0-eye,branch.b+b.bend*branch.f1-eye,branch.radius+.006,dir);
        for(auto& n:b.needles){
            V base=n.base+b.bend*n.fraction-eye;
            pick.segment(base,base+n.axis+n.offset,.0012,dir);
        }
    }
    return pick;
}
// A feed click supplies exactly one position setpoint, never a sequence.
// The carrier aims its open pickup point or the bottom of its payload.
// A scout stops at a viewing distance along its ray.
inline bool point(Mission& m,const Fir& pine,const View& view,double u,double v,double aspect){
    if(!(u>=0 && v>=0 && u<=1 && v<=1 && aspect>0))return false;
    auto dir=view.ray(u,v,aspect);
    auto hit=range(m,pine,view,dir);
    if(!hit.hit)return false;
    V destination=view.eye+dir*hit.distance;
    if(view.id==0)destination+=m.fleet[0].p-m.gripPoint();
    else destination=view.eye+dir*std::max(0.,hit.distance-.52);
    return m.command(view.id,destination);
}
}
