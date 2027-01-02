// C ABI v1. Python owns the packed buffers for the duration of each call.
// Four independent stripes on macOS. The portable build uses a serial loop.
#if defined(__APPLE__) && !defined(MT_PORTABLE)
#define MT_ACCELERATE
#include <Accelerate/Accelerate.h>
#include <dispatch/dispatch.h>
#endif
#include <algorithm>
#include <cstdint>
#include <cmath>
#include <vector>

using namespace std;
extern "C" int mt_dsp_version(){return 1;}
template<class F> static void stripe(int n, F fn){
#ifdef MT_ACCELERATE
  int nt=min(n,4);
  if(nt<=1){fn(0,n);return;}
  dispatch_apply(nt,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t t){
    fn(int(t*n/nt),int((t+1)*n/nt));
  });
#else
  fn(0,n);
#endif
}
static inline float sm(float t){
  t=clamp(t,0.f,1.f);return t*t*(3.f-2.f*t);
}
// Slots are t-2, t-1, t+1, t+2. Ignore missing or rejected neighbours.
extern "C" void accumulate5(int n,const uint8_t* center,const uint8_t** other,
 const uint8_t** mask,const float* lut,const uint8_t* protected_mask,float* keep,float* mean){
 stripe(n,[=](int lo,int hi){
  for(int i=lo;i<hi;i++){
   int p=i*3;
   float v0=center[p],v1=center[p+1],v2=center[p+2],den=1.f;
   for(int j=0;j<4;j++){
    if(!other[j])continue;
    float w=lut[mask[j][i]+((j==0||j==3)?256:0)];
    v0+=other[j][p]*w;v1+=other[j][p+1]*w;v2+=other[j][p+2]*w;
    den+=w;
   }
   float k=max(sm((protected_mask[i]-8)/16.f),keep[i]);keep[i]=k;
   v0/=den;v1/=den;v2/=den;
   mean[p]=v0+k*(center[p]-v0);
   mean[p+1]=v1+k*(center[p+1]-v1);
   mean[p+2]=v2+k*(center[p+2]-v2);
  }
 });
}
extern "C" void finish(int n,const uint8_t* center,const float* mean,const float* low,
 const float* wide,const float* lum,const float* edge,const float* keep,const float* coeff,uint8_t* out){
 const float temporal=coeff[0],hi=coeff[1],md=coeff[2],chroma=coeff[3],th=coeff[4];
 stripe(n,[=](int a,int b){
  for(int i=a;i<b;i++){
   int p=3*i;
   float flat=(1-sm((edge[i]-1.6f)/th))*(1-keep[i]);
   float shadow=1-sm((lum[i]-50)/132.f);
   float w=flat*(.54f+.46f*shadow),color=flat*(.81f+.19f*shadow);
   float fine[3],mid[3];
   for(int k=0;k<3;++k){fine[k]=mean[p+k]-low[p+k];mid[k]=low[p+k]-wide[p+k];}
   float fy=fine[0]*.114f+fine[1]*.587f+fine[2]*.299f;
   float my=mid[0]*.114f+mid[1]*.587f+mid[2]*.299f;
   float loss=w*hi*fy+w*md*my;
   for(int k=0;k<3;k++){
    float base=center[p+k];
    float result=base+(mean[p+k]-base)*temporal;
    result-=loss;
    result-=chroma*color*(fine[k]-fy+.52f*(mid[k]-my));
    out[p+k]=uint8_t(nearbyintf(clamp(result,0.f,255.f)));
   }
  }
 });
}
#ifdef MT_ACCELERATE
// 8192-point real FFT, 512-sample hop. Keep only the bins that may change.
constexpr int N=8192, H=512, B=393, L=13;
struct Setup {
 FFTSetup fft=vDSP_create_fftsetup(L,kFFTRadix2);
 ~Setup(){if(fft)vDSP_destroy_fftsetup(fft);}
};
static FFTSetup plan(){static Setup setup;return setup.fft;}
extern "C" int analyse_bins(int m,int ch,const float* src,const float* win,float* power,float* cache){
 FFTSetup fft=plan();
 if(!fft||m<1||m>65536||ch<1||ch>2)return -1;
 stripe(m,[=](int a,int b){
   alignas(64) float re[N/2],im[N/2],time[N];
   DSPSplitComplex spectrum{re,im};
   float half=.5f;
   for(int j=a;j<b;j++){
     float* y=power+j*B;
     for(int k=0;k<ch;k++){
       const float* x=src+size_t(j)*H*ch+k;
       for(int i=0;i<N;i++)time[i]=x[i*ch]*win[i];
       vDSP_ctoz((const DSPComplex*)time,2,&spectrum,1,N/2);
       vDSP_fft_zrip(fft,&spectrum,1,L,FFT_FORWARD);
       // Drop packed Nyquist and undo the vDSP real forward factor of two.
       im[0]=0;
       vDSP_vsmul(re,1,&half,re,1,B);vDSP_vsmul(im,1,&half,im,1,B);
       if(cache){
        auto c=cache+(size_t(j)*ch+k)*2*B;
        copy_n(re,B,c);copy_n(im,B,c+B);
       }
       for(int i=0;i<B;i++){
         float v=re[i]*re[i]+im[i]*im[i];
         y[i]=k?(v+y[i])*.5f:v;
       }
     }
   }
 });
 return 0;
}
extern "C" int reconstruct(int m,int ch,const float* cache,const float* gain,const float* win,float* out){
 FFTSetup fft=plan();
 if(!fft||m<1||m>65536||ch<1||ch>2)return -1;
 // Disjoint output ranges. Compute the 15 overlapping frames at the left edge locally.
 stripe(m,[=](int a,int b){
   alignas(64) float re[N/2],im[N/2],time[N];
   DSPSplitComplex spectrum{re,im};
   const int limit=(b==m?(m-1)*H+N:b*H);
   for(int j=max(0,a-15);j<b;j++){
     int lo=max(0,(a-j)*H),hi=min(N,limit-j*H);
     for(int k=0;k<ch;k++){
       auto c=cache+(size_t(j)*ch+k)*2*B;
       for(int i=0;i<B;i++){
         float d=gain[j*B+i]-1.f;
         re[i]=c[i]*d;im[i]=c[i+B]*d;
       }
       fill(re+B,re+N/2,0);fill(im+B,im+N/2,0);
       vDSP_fft_zrip(fft,&spectrum,1,L,FFT_INVERSE);
       vDSP_ztoc(&spectrum,1,(DSPComplex*)time,2,N/2);
       float *dst=out+size_t(j)*H*ch+k;
       for(int i=lo;i<hi;i++)dst[i*ch]+=time[i]*win[i];
     }
   }
 });
 return 0;
}
static int reflect_index(int i,int n){
 if (i<0)return -1-i;
 if (i>=n)return 2*n-i-1;
 return i;
}
extern "C" int make_gain(int m,const float* mask,const float* floor,const float* limits,
   const double* kernels,float amount,float* gain) try {
 if(m<16||m>65536)return -1;
 vector<float> first(size_t(m)*B),second(size_t(m)*B);
 const auto *k1=kernels,*k2=k1+11,*k3=k2+7;
 stripe(m,[&](int a,int b){
   for(int t=a;t<b;t++){
     auto x=first.data()+t*B;
     for(int j=0;j<B;j++) {
       double sum=0;
       for(int k=-5;k<=5;k++)sum+=mask[reflect_index(t+k,m)*B+j]*k1[k+5];
       x[j]=float(sum)/(floor[j]+1e-10f);
     }
     auto y=second.data()+t*B;
     for(int j=0;j<B;j++){
       double sum=0;
       for(int k=-3;k<=3;k++)sum+=x[reflect_index(j+k,B)]*k2[k+3];
       y[j]=min(float(sum)/4.8f,1e5f);
     }
     float ex[B];fill_n(ex,B,2.6f);
     int len=B;
     vvpowf(x,ex,y,&len);
     for(int j=0;j<B;j++)y[j]=1/(1+x[j]);
   }
 });
 stripe(m,[&](int a,int b){
   for(int t=a;t<b;t++){
     auto y=gain+t*B;
     for(int j=0;j<B;j++){
       double sum=0;
       for(int k=-7;k<=7;k++)sum+=second[reflect_index(t+k,m)*B+j]*k3[k+7];
       y[j]=(-amount*.11512925465f)*(limits[B+j]+limits[j]*float(sum));
     }
     int len=B;vvexpf(y,y,&len);
   }
 });
 return 0;
} catch (...) {
 // Never propagate allocation failures through ctypes.
 return -1;
}
#endif
