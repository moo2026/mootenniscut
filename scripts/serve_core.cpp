// Side-view horizontal serve estimate. Double precision, no fast-math.
// Inputs are calibrated world rays. Caller owns all buffers.
#include <math.h>
static bool finiteAll(const double *data,int n){
 for(int j=0;j<n;j++)if(!isfinite(data[j]))return false;
 return true;
}
static double qt(const double *p,int n,double q){
 double x=(n-1)*q; int i=int(x);
 return i+1<n?p[i]+(p[i+1]-p[i])*(x-i):p[i];
}
extern "C" __attribute__((visibility("default")))
int serve_rays(const double *c,const double *p,int n,const double *lim,int count,const double *ref,int nr,double *out){
 // c: camera xyz; fps, drag, strike X, X error, ball radius, height, tolerance;
 // p50 & p85 limits, min samples ratio, hit height min/max, max speed spread.
 if(!c||!p||!lim||!ref||!out||n<3||n>256||count<2||count>128||nr<1||nr>256)return -1;
 if(!finiteAll(c,16)||!finiteAll(p,4*n)||!finiteAll(lim,3*count)||!finiteAll(ref,6*nr))return -1;
 const double cx=c[0],cy=c[1],cz=c[2],fps=c[3],k=c[4],x=c[5],dx=c[6],r=c[7];
 if(cy<=r||r<=0||fps<=0||k<0||dx<=0||c[8]<=0||c[9]<=0||c[10]<=0||c[11]<c[10]||c[12]<=0||c[12]>1||c[13]<=0||c[14]<=c[13]||c[15]<=0)return -1;
 for(int i=0;i<n;i++)if(p[4*i]!=floor(p[4*i])||(i&&p[4*i]<=p[4*i-4])||hypot(p[4*i+1],p[4*i+3])==0)return -1;
 auto end=p+(n-1)*4;double dt=end[0]-p[0];
 if(fabs(p[1])<1e-9||(x-cx)/p[1]<=0||fabs(x-cx)<=dx||end[2]<=0||dt<=1)return -1;
 const double h=cy-p[2]*(x-cx)/p[1],z=cz+p[3]*(x-cx)/p[1];
 auto speed=[&](double dist,double f){return 3.6*(k?expm1(k*dist)/k:dist)/(f/fps);};
 double low=INFINITY,high=0,ex=0,ez=0;
 bool varied=false;double bx=0,bz=0;
 for(int j=0;j<=count;j++){
  auto v=j==count?end+1:lim+3*j;
  if(v[1]<=0||hypot(v[0],v[2])==0)return -1;
  ex=cx+(cy-r)*v[0]/v[1];ez=cz+(cy-r)*v[2]/v[1];
  if(!j){bx=ex;bz=ez;}else if(j<count && (bx!=ex||bz!=ez))varied=true;
  for(int s=-1;s<=1;s++){
   double d=hypot(x+s*dx-ex,z+s*dx*p[3]/p[1]-ez);
   if(d<=0)return -1;
   low=fmin(low,speed(d,dt+1));high=fmax(high,speed(d,dt-1));
  }
 }
 if(!varied)return -1;
 const double d=hypot(x-ex,z-ez),kd=k*d,ed=expm1(kd);int flags=0;
 for(int i=0;i<nr;i++){
  auto f=ref+6*i;auto a=f+3;
  if(f[1]<=0||hypot(f[0],f[2])==0||hypot(a[0],a[2])==0)return -1;
  double t=(f[0]*a[0]+f[2]*a[2])*cy/f[1]/(a[0]*a[0]+a[2]*a[2]);
  if(t<=0)return -1;
  if(fabs(cy-a[1]*t-c[8])>c[9])flags|=1;
 }
 double errors[256];
 for(int i=1;i<n-1;i++){
  auto v=p+4*i;
  double tau=(v[0]-p[0])/dt,t=k?log1p(ed*tau)/kd:tau;
  double ang=atan2(x+t*(ex-x)-cx,z+t*(ez-z)-cz)-atan2(v[1],v[3]);
  double err=fabs(remainder(ang,2*M_PI))*1000;
  int j=i-1;
  while(j>0&&errors[j-1]>err){errors[j]=errors[j-1];--j;}
  errors[j]=err;
 }
 double q50=qt(errors,n-2,.5),q85=qt(errors,n-2,.85);
 if(q50>c[10]||q85>c[11])flags|=2;
 if(n/(dt+1)<c[12])flags|=4;
 if(h<c[13]||h>c[14])flags|=8;
 if(high-low>c[15])flags|=16;
 out[0]=speed(d,dt);out[1]=d;out[2]=h;out[3]=q50;out[4]=q85;out[5]=low;out[6]=high;
 out[7]=flags||!k?0:floor(out[0]+.5);
 return finiteAll(out,8)?flags:-1;
}
