#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
struct Dot{float x,y,s;};
static void extract(bool pale,const unsigned char *img, int n, int h, int w, int top, float* out){
 int size=w*h;
 vector<float> score(size);vector<int> stack;
 for(int t=0;t<n;t++){
  auto base=img+3*size*t;
  for(int k=0;k<size;k++){
   auto p=base+3*k;
   int b=p[0],g=p[1],r=p[2];
   int yellow=min(g-b,r-b+22);
   score[k]=0;
   if(!pale && (r>g+20 || yellow<17))continue;
   if(g<89 || r<77 || r>g+45 || yellow< -14 || (yellow<17 && g<146))continue;
   auto diff=[&](int j){
    auto q=img+3*(j*size+k);
    return (g-q[1])+(r-q[2])/2-(b-q[0])/2;
   };
   int change=std::max(diff(t<3?t+5:t-3),diff(t>=n-3?t-5:t+3));
   if(change<19)continue;
   score[k]=yellow<17?min(215,change)*.32f:min(170,yellow)*.75f+min(215,change)*.35f;
  }
  vector<Dot> dots;
  for(int k=0;k<size;++k)if(score[k]>0){
   int l=w,u=0,v=0,a=h;
   float sx=0,sy=0,m=0,peak=0;
   stack.clear();stack.push_back(k);score[k]*=-1;
   for(size_t z=0;z<stack.size();z++){
    int pos=stack[z],x=pos%w,y=pos/w;
    float s=-score[pos];score[pos]=0;
    l=min(l,x);u=max(u,x);a=min(a,y);v=max(v,y);
    m+=s;sx+=s*x;sy+=s*y;peak=max(peak,s);
    for(int j=max(0,y-1);j<=min(y+1,h-1);j++)for(int i=max(0,x-1);i<=min(x+1,w-1);i++){
     int q=j*w+i;if(score[q]>0){stack.push_back(q);score[q]*=-1;}
    }
   }
   int area=stack.size();
   if(area<5 || area>510 || u-l>40 || v-a>26 || peak<27 || v==a || u==l)continue;
   float quality=peak*min(1.f,area/20.f)*min(1.f,2.f*area/((u-l+1)*(v-a+1)));
   dots.push_back({sx/m,sy/m,quality});
  }
  sort(dots.begin(),dots.end(),[](Dot a,Dot b){return a.s>b.s;});
  for(int i=0;i<min(top,int(dots.size()));i++){
   auto p=out+(t*top+i)*3;p[0]=dots[i].x;p[1]=dots[i].y;p[2]=dots[i].s;
  }
 }
}
// Two complementary candidate passes. Keep the strongest response per location.
struct Fit {float vx=0,vy=0,score=0; int count=0,nearest=99; int match[9]={};};
struct Obs {vector<Dot> q[23];};
static Fit arm(const Obs& obs,int t,Dot p,int side,int dir,bool toss){
 Fit best;
 for(int s=1;s<=8;s++){
  int z=t+side*s;if(z<0||z>=23)break;
  for(auto b:obs.q[z]){
   float dx=(b.x-p.x)/s,dy=(b.y-p.y)/s;
   if(toss ? (abs(dx)>4 || dy>-.65f || dy< -11) : (dx*dir<(side>0?3.f:1.6f) || abs(dx)>47 || abs(dy)>32))continue;
   for(int step=0;step<3;step++){
    Fit f;f.vx=dx;f.vy=dy;float xx=0,yy=0,den=0;
    for(int j=1;j<=8;j++){
     int i=t+side*j;if(i<0||i>=23)break;
     float tol=3.6f+.66f*j+.09f*abs(dx);
     float peak=0;int pick=-1;
     for(int k=0;k<int(obs.q[i].size());k++){
      auto q=obs.q[i][k];float u=q.x-p.x-dx*j,v=q.y-p.y-dy*j;
      float e=(u*u+v*v)/(tol*tol);
      if(e>1.55f)continue;
      float value=(.43f+.57f*min(1.f,q.s/120.f))/(1+e*1.7f);
      if(value>peak){peak=value;pick=k;}
     }
     if(pick<0)continue;
     auto q=obs.q[i][pick];f.match[j]=pick+1;
     f.count++;f.nearest=min(f.nearest,j);f.score+=peak*(1.28f-.075f*j);
     float wt=peak/j;
     den+=wt*j*j;xx+=wt*j*(q.x-p.x);yy+=wt*j*(q.y-p.y);
    }
    if(f.score>best.score)best=f;
    if(!den)break;
    dx=xx/den;dy=yy/den;
   }
  }
 }
 return best;
}
extern "C" __attribute__((visibility("default")))
int turn(const unsigned char *img,int dir,int serve,float *out){
 Obs obs;
 for(int pass=0;pass<2;pass++){
  float p[23][8][3]={};extract(pass!=0,img,23,184,252,8,&p[0][0][0]);
  for(int i=0;i<23;i++)for(auto v:p[i]){
   if(v[2]<32)continue;
   bool dup=false;
   for(auto& q:obs.q[i])if(abs(q.x-v[0])<3 && abs(q.y-v[1])<3){dup=true;break;}
   if(!dup)obs.q[i].push_back({v[0],v[1],v[2]});
  }
 }
 float best=0;int h=-1;Dot spot={};Fit left,right;
 for(int t=4;t<=18;t++)for(auto p:obs.q[t]){
  if(p.s<40 || (serve && (abs(p.x-126)>32 || abs(p.y-92)>32)))continue;
  Fit b=arm(obs,t,p,1,dir,false);
  if(b.nearest>2 || b.count<3 || b.score<1.85f)continue;
  Fit a=arm(obs,t,p,-1,dir,serve);
  if(!serve && (a.count<3||a.nearest>2||a.score<1.35f))continue;
  if(serve && a.count<2 && (abs(p.x-126)>12||abs(p.y-92)>12||b.score<2.5f))continue;
  float val=a.score+b.score+.85f*min(1.f,p.s/150.f)-.065f*abs(t-10);
  if(serve && a.count<2 && t!=10)continue;
  if(val>best){best=val;h=t;spot=p;left=a;right=b;}
 }
 if(h<0)return 0;
 out[0]=h-10;out[1]=spot.x;out[2]=spot.y;out[3]=best;out[4]=left.count;out[5]=right.count;
 for(int sign:{-1,1}){
  auto f=sign<0?left:right;
  for(int j=1;j<=8;j++)if(f.match[j]){
   int i=h+sign*j;
   auto p=obs.q[i][f.match[j]-1];out[6+2*i]=p.x;out[7+2*i]=p.y;
  }
 }
 return 1;
}
