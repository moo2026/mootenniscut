// Inputs are registered before/current/after BGR8 arrays with n pixels each.
// Output is two consecutive n-byte masks, values 0 or 1. Candidate generation only.
// Y and centered chroma use integer approximations. This does not convert the export.
#include <cstdint>
#include <algorithm>
#include <cmath>
using namespace std;
struct YUV { int y, cb, cr; };
static inline YUV color(const uint8_t* p){
 const int y=(29*p[0]+150*p[1]+77*p[2]+128)>>8;
 return {y,(144*(p[0]-y))>>8,(183*(p[2]-y))>>8};
}
extern "C" __attribute__((visibility("default"))) void separate(const uint8_t* a,const uint8_t* p,const uint8_t* b,int n,uint8_t* masks){
 for(int i=0;i<n;i++,a+=3,p+=3,b+=3) {
  auto m=color(a),c=color(p),t=color(b);
  int dy=min(abs(c.y-m.y),abs(c.y-t.y)),dc=min(m.cb,t.cb)-c.cb;
  bool yellow=c.cb<-9&&c.cr>-49&&c.cr<14&&c.y>=76;
  bool contrast=dy>19&&c.y>=107&&c.cb<12&&abs(c.cr)<44;
  bool shifted=dc>=8&&c.cb<-3&&c.cr<15&&c.cr>-50&&c.y>65;
  masks[i]=yellow&&(dy>=15||dc>=11);
  masks[n+i]=contrast||shifted||masks[i];
 }
}
