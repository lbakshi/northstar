#pragma once

// Simulation waypoints relative to the fixed pan axis, in cm and radians.
struct FBenchPolicy {
    enum Stage { Ready, Approach, Lower, Close, Lift, Retract, Hold };
    struct Pose { double Radius, Height, Pan, Jaw; };
    Stage State=Ready;
    static constexpr Pose Folded{12,9.5,0,-.15};
    Pose Home=Folded;
    Pose Tool=Home;
    Pose Start=Tool;
    double Radius=0,Pan=0,Elapsed=0;

    bool Pick(double DistanceCm,double AngleRad){
        if(State!=Ready || !(DistanceCm>=25 && DistanceCm<=32 && AngleRad>=-.7 && AngleRad<=.7))return false;
        Radius=DistanceCm;
        Pan=AngleRad;
        State=Approach;
        return true;
    }
    void Advance(double Seconds){
        Pose Goal;
        double Duration;
        switch(State){
        case Approach: Goal={Radius,11,Pan,.68}; Duration=.85; break;
        case Lower: Goal={Radius,3.5,Pan,.68}; Duration=.55; break;
        case Close: Goal={Radius,3.5,Pan,.20}; Duration=.35; break;
        case Lift: Goal={Radius,14,Pan,.20}; Duration=.65; break;
        case Retract: Goal=Home; Goal.Jaw=.20; Duration=.95; break;
        default: return;
        }
        Elapsed+=Seconds;
        double T=Elapsed>=Duration?1:Elapsed/Duration;
        T=T*T*(3-2*T);
        auto Mix=[T](double A,double B){return A+(B-A)*T;};
        Tool={Mix(Start.Radius,Goal.Radius),Mix(Start.Height,Goal.Height),
              Mix(Start.Pan,Goal.Pan),Mix(Start.Jaw,Goal.Jaw)};
        if(Elapsed>=Duration){
            Start=Tool=Goal;
            Elapsed=0;
            State=static_cast<Stage>(State+1);
        }
    }
};
