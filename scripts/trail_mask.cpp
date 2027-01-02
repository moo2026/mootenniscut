// v09. Only the pixel loop lives here. Python owns timing, bounds and compositing.
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

extern "C" int trail_mask_v1(const double *p, int count, int x0, int y0,
                            int w, int h, double scale, double width_scale,
                            uint8_t *core, uint8_t *rim) {
    if (!p || !core || !rim || count<0 || w<1 || h<1 || x0<0 || y0<0 ||
        w>100000 || h>100000 || x0>100000 || y0>100000 ||
        !(scale>0 && scale<100 && width_scale>0 && width_scale<100)) return 0;
    const double softness=std::max(1.,3.4*scale);
    for (int c=0; c<count; ++c,p+=6) {
        for (int j=0;j<6;++j)
            if (!std::isfinite(p[j]) || std::abs(p[j])>1000000) return 0;
        if (p[4]<0 || p[5]<0 || p[5]>228) return 0;
        const double x=p[0], y=p[1], dx=p[2]-x, dy=p[3]-y;
        const double inv=1/std::max(dx*dx+dy*dy,.001);
        const double r=p[4]*width_scale/2, raw=p[5]/228;
        const double alpha=255*raw*(.72+.28*raw), extent=r+1.5*scale+softness/2;
        const int left=std::max(x0,int(std::floor(std::min(x,p[2])-extent)));
        const int right=std::min(x0+w,int(std::ceil(std::max(x,p[2])+extent))+1);
        const int top=std::max(y0,int(std::floor(std::min(y,p[3])-extent)));
        const int bottom=std::min(y0+h,int(std::ceil(std::max(y,p[3])+extent))+1);
        for (int j=top;j<bottom;++j) {
            const double b=j-y;
            for (int i=left;i<right;++i) {
                const double a=i-x, u=std::clamp((a*dx+b*dy)*inv,0.,1.);
                const double ax=a-u*dx, by=b-u*dy;
                if (std::abs(ax)>extent || std::abs(by)>extent) continue;
                const double d=std::hypot(ax,by);
                if (d>=extent) continue;
                const std::size_t k=std::size_t(j-y0)*w+(i-x0);
                const double edge=std::min(1.,.5+(r+1.5*scale-d)/softness);
                rim[k]=std::max(rim[k],uint8_t(std::nearbyint(alpha*.225*edge)));
                if (d<r+.5)
                    core[k]=std::max(core[k],uint8_t(std::nearbyint(alpha*.895*std::min(1.,r+.5-d))));
            }
        }
    }
    return 1;
}
