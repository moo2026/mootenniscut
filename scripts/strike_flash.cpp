#include <cmath>
#include <algorithm>
using std::clamp;
namespace {
inline float sat(float t){return clamp(t,0.f,1.f);}
inline float sq(float t){return t*t;}
inline float gauss(float t){return t<9?std::exp(-t):0.f;}
}
extern "C" __attribute__((visibility("default")))
void strike(unsigned char *bgr,int w,int h,float x,float y,float dx,float dy,float speed,float swing,int age,float radius,float gain){
 if(!bgr || age<0 || age>=8 || !(x>0&&y>0&&x<w&&y<h))return;
 constexpr float strength[]={.94f,1.f,1.f,.94f,.71f,.46f,.22f,.08f};
 constexpr float face[]={1.f,.89f,.55f,.21f,.065f,0,0,0};
 constexpr float front[]={11,23,39,51,60,65,68,69};
 constexpr float back[]={0,0,1,5,12,22,34,45};
 const float power=clamp(radius,.65f,1.2f),amount=clamp(gain,.61f,1.63f);
 float reach=std::min(81.f,front[age]*power);
 const float start=back[age]*power,sz=.53f+.47f*power;
 float skew=clamp(.006f*swing,-.06f,.06f);
 float real=age==0?0:std::min(120.f,speed*(age-.3f));
 for(int j=std::max(int(y)-86,0);j<=std::min(h-1,int(y)+86);j++)
 for(int i=std::max(int(x)-86,0);i<=std::min(w-1,int(x)+86);i++){
  float X=i-x,Y=j-y,u=X*dx+Y*dy,v=Y*dx-X*dy;
  if(u< -8 || u>reach+6 || std::abs(v)>37)continue;
  float t=sat((u-start)/(reach-start));
  float z=v-skew*u*(1-t),f=1-t;
  float width=sz*(2.9f*f+.70f);
  float env=sat((u-start+3)/7)*sat((reach+1-u)/5)*strength[age];
  // A single tapered pressure streak, with two narrow highlights converging downrange.
  float blade=env*(.80f+.20f*f)*gauss(sq(z/width));
  float rail=env*gauss(sq((std::abs(z)-sz*(8.7f-5.9f*t))/(.62f+f*.78f)))*sat(3.9f-4*t+(z>0?.42f:-.36f))*.82f;
  float glint=face[age]*gauss(sq((u-.7f)/2.6f)+sq(v/(16.f*sz)));
  float feather=face[age]*gauss(sq((u-3.f)/9)+sq(v/(15.f*sz)))*sat((u+8)/8);
  float glow=env*gauss(sq(z/(sz*(10.f-5*t))))*(1-.45f*t);
  float keep=.11f+.89f*sat((sq(u-real)+sq(v)-19.f)/56.f);
  float white=sat((blade+rail+glint)*(.46f+.78f*amount))*keep;
  float gold=sat((.65f*feather+.61f*glow)*amount)*keep;
  if(white+gold<.002f)continue;
  auto p=bgr+3*(j*w+i);constexpr float warm[]={.28f,.72f,1.f};
  for(int k=0;k<3;k++){
   float mix=gold*warm[k];mix+=(1-mix)*white;
   p[k]=static_cast<unsigned char>(.5f+p[k]+(255-p[k])*mix);
  }
 }
}
