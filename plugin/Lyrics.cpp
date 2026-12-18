#ifndef NOMINMAX
#define NOMINMAX
#endif

#include <windows.h>
#include <objidl.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

namespace Gdiplus
{
    using std::min;
    using std::max;
}

#include <gdiplus.h>
#include <FFGLSDK.h>

using Clock=std::chrono::steady_clock;
class Lyrics:public CFFGLPlugin {
    std::mutex mutex;
    std::string text="Lirik Resolume",font="Arial",cache;
    float p[10]={0,0,.18f,.15f,.12f,.25f,.5f,.5f,0,0};
    Clock::time_point start=Clock::now();
    ULONG_PTR gdip=0;
    GLuint texture=0,program=0,vao=0;
    static constexpr int W=1280,H=720;
    static std::wstring wide(const std::string& s){
        int n=MultiByteToWideChar(CP_UTF8,0,s.data(),(int)s.size(),nullptr,0);
        std::wstring w(n,L' ');
        if(n)MultiByteToWideChar(CP_UTF8,0,s.data(),(int)s.size(),w.data(),n);
        return w;
    }
    GLuint shader(GLenum kind,const char* src){
        GLuint s=glCreateShader(kind);glShaderSource(s,1,&src,nullptr);glCompileShader(s);
        GLint ok=0;glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
        if(!ok){glDeleteShader(s);return 0;}return s;
    }
    void raster(const std::wstring& line,const std::wstring& family,float size){
        Gdiplus::Bitmap bitmap(W,H,PixelFormat32bppPARGB);
        Gdiplus::Graphics g(&bitmap);g.Clear(Gdiplus::Color(0,0,0,0));
        g.SetTextRenderingHint(Gdiplus::TextRenderingHintAntiAliasGridFit);
        Gdiplus::Font f(family.c_str(),size,Gdiplus::FontStyleBold,Gdiplus::UnitPixel);
        Gdiplus::Font fallback(L"Arial",size,Gdiplus::FontStyleBold,Gdiplus::UnitPixel);
        Gdiplus::StringFormat fmt;fmt.SetAlignment(Gdiplus::StringAlignmentCenter);
        fmt.SetLineAlignment(Gdiplus::StringAlignmentCenter);
        Gdiplus::RectF box(40,20,W-80,H-40);
        Gdiplus::SolidBrush white(Gdiplus::Color(255,255,255,255));
        g.DrawString(line.c_str(),(INT)line.size(),f.GetLastStatus()==Gdiplus::Ok?&f:&fallback,box,&fmt,&white);
        Gdiplus::BitmapData data;Gdiplus::Rect rect(0,0,W,H);
        if(bitmap.LockBits(&rect,Gdiplus::ImageLockModeRead,PixelFormat32bppPARGB,&data)!=Gdiplus::Ok)return;
        std::vector<unsigned char> pixels(W*H*4);
        for(int y=0;y<H;++y)memcpy(pixels.data()+y*W*4,(unsigned char*)data.Scan0+y*data.Stride,W*4);
        bitmap.UnlockBits(&data);
        glTexSubImage2D(GL_TEXTURE_2D,0,0,0,W,H,GL_BGRA,GL_UNSIGNED_BYTE,pixels.data());
    }
public:
    Lyrics(){
        SetMinInputs(0);SetMaxInputs(0);
        SetParamInfo(0,"Text",FF_TYPE_TEXT,text.c_str());
        SetOptionParamInfo(1,"Animation",7,0);
        const char* names[]={"None","Typewriter","Fade In","Fade Out","Fade In Out","Slide Up","Zoom In"};
        for(unsigned i=0;i<7;++i)SetParamElementInfo(1,i,names[i],(float)i);
        SetParamInfof(2,"In Time",FF_TYPE_STANDARD);
        SetParamInfof(3,"Out Time",FF_TYPE_STANDARD);
        SetParamInfof(4,"Hold Time",FF_TYPE_STANDARD);
        SetParamInfof(5,"Font Size",FF_TYPE_STANDARD);
        SetParamInfof(6,"Position X",FF_TYPE_STANDARD);
        SetParamInfof(7,"Position Y",FF_TYPE_STANDARD);
        SetParamInfof(8,"Retrigger",FF_TYPE_EVENT);
        SetParamInfo(9,"Font",FF_TYPE_TEXT,font.c_str());
    }
    FFResult SetTextParameter(unsigned i,const char* v)override{
        std::lock_guard<std::mutex> l(mutex);
        if(i==0){text=v?v:"";start=Clock::now();}
        else if(i==9)font=v?v:"Arial";else return FF_FAIL;
        cache.clear();return FF_SUCCESS;
    }
    char* GetTextParameter(unsigned i)override{
        std::lock_guard<std::mutex> l(mutex);static thread_local std::string copy;
        copy=i==0?text:(i==9?font:"");return copy.data();
    }
    FFResult SetFloatParameter(unsigned i,float v)override{
        std::lock_guard<std::mutex> l(mutex);
        if(i==0||i>=9||!std::isfinite(v))return FF_FAIL;
        p[i]=std::clamp(v,0.f,i==1?6.f:1.f);
        if(i==8&&v>.5f)start=Clock::now();return FF_SUCCESS;
    }
    float GetFloatParameter(unsigned i)override{
        std::lock_guard<std::mutex> l(mutex);return i<10?p[i]:0;
    }
    FFResult InitGL(const FFGLViewportStruct* vp)override{
        CFFGLPlugin::InitGL(vp);
        Gdiplus::GdiplusStartupInput input;
        if(Gdiplus::GdiplusStartup(&gdip,&input,nullptr)!=Gdiplus::Ok)return FF_FAIL;
        const char* vs="#version 410 core\nout vec2 uv;void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);uv=p;gl_Position=vec4(p*2.-1.,0,1);}";
        const char* fs="#version 410 core\nin vec2 uv;out vec4 color;uniform sampler2D image;uniform float alpha,zoom,slide;uniform vec2 position;void main(){vec2 q=(uv-vec2(.5)-position-vec2(0,slide))/zoom+vec2(.5);if(any(lessThan(q,vec2(0)))||any(greaterThan(q,vec2(1)))){color=vec4(0);return;}color=texture(image,vec2(q.x,1.-q.y))*alpha;}";
        GLuint a=shader(GL_VERTEX_SHADER,vs),b=shader(GL_FRAGMENT_SHADER,fs);
        if(!a||!b){if(a)glDeleteShader(a);if(b)glDeleteShader(b);DeInitGL();return FF_FAIL;}
        program=glCreateProgram();glAttachShader(program,a);glAttachShader(program,b);glLinkProgram(program);
        glDeleteShader(a);glDeleteShader(b);GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);
        if(!ok){DeInitGL();return FF_FAIL;}
        GLint binding;glGetIntegerv(GL_TEXTURE_BINDING_2D,&binding);
        glGenTextures(1,&texture);glBindTexture(GL_TEXTURE_2D,texture);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,W,H,0,GL_BGRA,GL_UNSIGNED_BYTE,nullptr);
        glBindTexture(GL_TEXTURE_2D,binding);glGenVertexArrays(1,&vao);cache.clear();return FF_SUCCESS;
    }
    FFResult ProcessOpenGL(ProcessOpenGLStruct*)override{
        std::lock_guard<std::mutex> l(mutex);
        float t=std::chrono::duration<float>(Clock::now()-start).count();
        float in=.1f+4.9f*p[2],out=.1f+4.9f*p[3],hold=20*p[4];
        float progress=std::clamp(t/in,0.f,1.f),alpha=1,zoom=1,slide=0;
        int mode=(int)p[1];auto line=wide(text);
        if(mode==1){size_t n=(size_t)(line.size()*progress);if(n>0&&n<line.size()&&line[n-1]>=0xD800&&line[n-1]<=0xDBFF)--n;line.resize(n);}
        if(mode==2||mode==4||mode==5||mode==6)alpha=progress;
        if(mode==3)alpha=1-std::clamp((t-hold)/out,0.f,1.f);
        if(mode==4)alpha*=1-std::clamp((t-in-hold)/out,0.f,1.f);
        if(mode==5)slide=-.2f*(1-progress);
        if(mode==6)zoom=.6f+.4f*progress;
        GLint oldProgram,oldVao,oldActive,oldTexture,oldSampler,oldUnpack,oldRow,oldSkipRows,oldSkipPixels,oldPbo;
        glGetIntegerv(GL_CURRENT_PROGRAM,&oldProgram);glGetIntegerv(GL_VERTEX_ARRAY_BINDING,&oldVao);
        glGetIntegerv(GL_ACTIVE_TEXTURE,&oldActive);glActiveTexture(GL_TEXTURE0);
        glGetIntegerv(GL_TEXTURE_BINDING_2D,&oldTexture);glGetIntegerv(GL_SAMPLER_BINDING,&oldSampler);
        glGetIntegerv(GL_UNPACK_ALIGNMENT,&oldUnpack);glGetIntegerv(GL_UNPACK_ROW_LENGTH,&oldRow);
        glGetIntegerv(GL_UNPACK_SKIP_ROWS,&oldSkipRows);glGetIntegerv(GL_UNPACK_SKIP_PIXELS,&oldSkipPixels);
        glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&oldPbo);
        GLboolean blend=glIsEnabled(GL_BLEND),depth=glIsEnabled(GL_DEPTH_TEST),cull=glIsEnabled(GL_CULL_FACE);
        glDisable(GL_BLEND);glDisable(GL_DEPTH_TEST);glDisable(GL_CULL_FACE);
        glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);glPixelStorei(GL_UNPACK_ALIGNMENT,4);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
        glPixelStorei(GL_UNPACK_SKIP_ROWS,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
        glBindTexture(GL_TEXTURE_2D,texture);glBindSampler(0,0);
        std::string key=text+"|"+font+"|"+std::to_string(line.size())+"|"+std::to_string(p[5]);
        if(key!=cache){raster(line,wide(font),24+160*p[5]);cache=key;}
        glUseProgram(program);glBindVertexArray(vao);
        glUniform1i(glGetUniformLocation(program,"image"),0);
        glUniform1f(glGetUniformLocation(program,"alpha"),alpha);
        glUniform1f(glGetUniformLocation(program,"zoom"),zoom);
        glUniform1f(glGetUniformLocation(program,"slide"),slide);
        glUniform2f(glGetUniformLocation(program,"position"),(p[6]-.5f)*2,(p[7]-.5f)*2);
        glDrawArrays(GL_TRIANGLES,0,3);
        glBindVertexArray(oldVao);glUseProgram(oldProgram);glBindTexture(GL_TEXTURE_2D,oldTexture);
        glBindSampler(0,oldSampler);glActiveTexture(oldActive);
        glPixelStorei(GL_UNPACK_ALIGNMENT,oldUnpack);glPixelStorei(GL_UNPACK_ROW_LENGTH,oldRow);
        glPixelStorei(GL_UNPACK_SKIP_ROWS,oldSkipRows);glPixelStorei(GL_UNPACK_SKIP_PIXELS,oldSkipPixels);
        glBindBuffer(GL_PIXEL_UNPACK_BUFFER,oldPbo);
        if(blend)glEnable(GL_BLEND);if(depth)glEnable(GL_DEPTH_TEST);if(cull)glEnable(GL_CULL_FACE);
        return FF_SUCCESS;
    }
    FFResult DeInitGL()override{
        if(texture)glDeleteTextures(1,&texture);if(vao)glDeleteVertexArrays(1,&vao);if(program)glDeleteProgram(program);
        texture=vao=program=0;if(gdip)Gdiplus::GdiplusShutdown(gdip);gdip=0;return FF_SUCCESS;
    }
};
static CFFGLPluginInfo info(PluginFactory<Lyrics>,"PL01","Pakcol Lyrics",2,1,0,1,FF_SOURCE,
    "Animated lyrics source - experimental","Pakcol Lyrics OSC project");
