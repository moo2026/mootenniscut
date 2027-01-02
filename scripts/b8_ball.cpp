// Tiny C ABI. All batch dimensions and data ownership remain with the video pipeline.
// Detection uses observed pixels only. A prediction is a search center, never a result.
using U = unsigned char;
static inline int lo(int a,int b){return a<b?a:b;}
static inline int hi(int a,int b){return a>b?a:b;}
static inline int median4(int a,int b,int c,int d) {
 return a+b+c+d-lo(lo(a,b),lo(c,d))-hi(hi(a,b),hi(c,d)); // twice trimmed mean
}
extern "C" __attribute__((visibility("default")))
int spot(const U* seq,int n,int h,int w,int t,float x,float y,float radius,float* out){
 if(!seq||!out||t<4||t>=n-4||w<15||h<15||!(x>=0&&x<w&&y>=0&&y<h&&radius>=3&&radius<=32))return 0;
 const int cx=int(x+.5f),cy=int(y+.5f);
 const int L=hi(cx-48,0),T=hi(cy-39,0),W=lo(w-L,cx+49-L),H=lo(h-T,cy+40-T);
 const long stride=long(w)*h*3;
 constexpr int S=104;
 alignas(64) float feature[80*S],tmp[80*S],score[80*S];
 for(int j=0;j<H;++j){
  const U* v=seq+stride*t+3*(long(T+j)*w+L);
  const U *a=v-4*stride,*b=v-2*stride,*c=v+2*stride,*d=v+4*stride;
  float* dst=feature+j*S;
  #pragma clang loop vectorize(enable)
  for(int k=0;k<W;k++){
   const int i=k*3;
   int db=2*v[i]-median4(a[i],b[i],c[i],d[i]);
   int dg=2*v[i+1]-median4(a[i+1],b[i+1],c[i+1],d[i+1]);
   int dr=2*v[i+2]-median4(a[i+2],b[i+2],c[i+2],d[i+2]);
   int chrom=2*dg+dr-3*db;
   int value=7*hi(chrom,0)+14*hi(dg,0)+5*hi(dr,0);
   bool good=(v[i+1]>62)&(v[i+1]+29>v[i+2])&(v[i+1]+10>v[i]);
   dst[k]=good?float(value)/60.f:0.f;
  }
  for(int k=2;k<W-2;k++)tmp[j*S+k]=(dst[k-2]+4*dst[k-1]+6*dst[k]+4*dst[k+1]+dst[k+2])/16.f;
 }
 const float inv=1.35f/(radius*radius);
 float peak=0;int mx=0,my=0;
 for(int j=2;j<H-2;j++){
  for(int k=2;k<W-2;k++){
   auto p=tmp+j*S+k;
   score[j*S+k]=(p[-2*S]+4*p[-S]+6*p[0]+4*p[S]+p[2*S])/16.f;
  }
  float dy=j+T-y;
  if(dy*dy>radius*radius)continue;
  for(int k=hi(2,cx-L-int(radius)-1);k<lo(W-2,cx-L+int(radius)+2);k++){
   float dx=k+L-x,rank=score[j*S+k]/(1.f+inv*(dx*dx+dy*dy));
   if(rank>peak){peak=rank;mx=k;my=j;}
  }
 }
 if(peak<5.5f)return 0;
 float cutoff=score[my*S+mx]*.37f;if(cutoff<6)cutoff=6;
 float sx=0,sy=0,mass=0,green=0,chroma=0;int area=0;
 for(int j=hi(2,my-8);j<=lo(H-3,my+8);j++)for(int k=hi(2,mx-15);k<=lo(W-3,mx+15);k++){
  if((k-mx)*(k-mx)*64+(j-my)*(j-my)*225>14400)continue;
  float v=score[j*S+k];if(v<=cutoff)continue;
  area++;mass+=v;sx+=k*v;sy+=j*v;
  auto p=seq+stride*t+3*(long(T+j)*w+k+L);
  auto sub=[&](int u){return p[u]-.5f*median4(p[u-4*stride],p[u-2*stride],p[u+2*stride],p[u+4*stride]);};
  float g=sub(1);chroma+=v*((2*g+sub(2))/3.f-sub(0));green+=v*g;
 }
 if(area<7||area>315)return 0;
 float u=sx/mass+L,v=sy/mass+T;
 if((u-x)*(u-x)+(v-y)*(v-y)>radius*radius)return 0;
 out[0]=u;out[1]=v;out[2]=peak;out[3]=area;out[4]=chroma/mass;out[5]=green/mass;
 return 1;
}
