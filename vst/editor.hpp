// The editor owns no threads. Its controls use host edit gestures for automation.
class RackView final : public EditorView {
    HWND panel=nullptr,sliders[N]{},labels[N]{},title=nullptr; WNDPROC prior=nullptr;
    HBRUSH bg=nullptr;HFONT font=nullptr,bold=nullptr;
    int page=0;
    HWND stream=nullptr;
    Feed& feed(){return static_cast<Fx*>(getController())->feed;}
    COLORREF tone()const{return RGB((recipe.color>>16)&255,(recipe.color>>8)&255,recipe.color&255);}
    void refresh(){
        for(int i=0;i<N;i++){
            double v=controller->getParamNormalized(page*N+i);
            char txt[128];std::snprintf(txt,sizeof txt,"%s     %.2f %s",controls[i].name,plain(i,v),controls[i].unit);
            char prev[128]{};GetWindowTextA(labels[i],prev,128);
            if(std::strcmp(txt,prev)){SetWindowTextA(labels[i],txt);SetScrollPos(sliders[i],SB_CTL,int(std::round(1000*v)),TRUE);}
        }
    }
    static LRESULT CALLBACK handle(HWND w,UINT msg,WPARAM wp,LPARAM lp){
        auto r=(RackView*)GetWindowLongPtrW(w,GWLP_USERDATA);
        if(!r)return DefWindowProcW(w,msg,wp,lp);
        switch(msg){
            case WM_ERASEBKGND:{RECT b;GetClientRect(w,&b);FillRect((HDC)wp,&b,r->bg);return 1;}
            case WM_CTLCOLORSTATIC:
                SetTextColor((HDC)wp,(HWND)lp==r->title?r->tone():RGB(234,230,251));
                SetBkMode((HDC)wp,TRANSPARENT);return (LRESULT)r->bg;
            case WM_TIMER:r->refresh();return 0;
            case WM_COMMAND:
                if(LOWORD(wp)>=1&&LOWORD(wp)<=recipe.count){
                    r->page=LOWORD(wp)-1;r->refresh();return 0;
                }
                if(LOWORD(wp)>=70&&LOWORD(wp)<=73){
                    int idx=LOWORD(wp)-70;
                    bool on=r->feed().attach(idx);
                    SetWindowTextW(r->stream,on?(idx==0?L"Live  /  Vocal":idx==1?L"Live  /  Beat":L"Live  /  Master"):
                        (idx==3?L"Nova Live   /   Выкл.":L"Запусти Live в студии"));
                    return 0;
                }
                if(LOWORD(wp)==5){
                    for(int i=0;i<N;i++)r->edit(i,norm(i,recipe.stage[r->page][i]));
                    r->refresh();return 0;
                }
                break;
            case WM_HSCROLL:
                for(int i=0;i<N;i++)if((HWND)lp==r->sliders[i]){
                    int code=LOWORD(wp),v=GetScrollPos(r->sliders[i],SB_CTL);
                    if(code==SB_THUMBTRACK||code==SB_THUMBPOSITION)v=HIWORD(wp);
                    else if(code==SB_LINELEFT||code==SB_PAGELEFT)v-=code==SB_LINELEFT?2:50;
                    else if(code==SB_LINERIGHT||code==SB_PAGERIGHT)v+=code==SB_LINERIGHT?2:50;
                    else return 0;
                    r->edit(i,std::clamp(.001*v,0.,1.));r->refresh();return 0;
                }
                break;
            case WM_NCDESTROY:r->panel=nullptr;break;
        }
        return CallWindowProcW(r->prior,w,msg,wp,lp);
    }
    void edit(int i,double value){
        ParamID id=page*N+i;
        controller->beginEdit(id);controller->setParamNormalized(id,value);
        controller->performEdit(id,value);controller->endEdit(id);
    }
    void clear(){
        feed().detach();
        if(panel){KillTimer(panel,1);DestroyWindow(panel);panel=nullptr;}
        if(font){DeleteObject(font);font=nullptr;}
        if(bold){DeleteObject(bold);bold=nullptr;}
        if(bg){DeleteObject(bg);bg=nullptr;}
    }
public:
    RackView(Fx* fx):EditorView(fx){setRect(ViewRect(0,0,664,599));}
    ~RackView()override{clear();}
    tresult PLUGIN_API isPlatformTypeSupported(FIDString type)override{
        return type&&!std::strcmp(type,kPlatformTypeHWND)?kResultOk:kResultFalse;
    }
    tresult PLUGIN_API removed()override{clear();return EditorView::removed();}
    tresult PLUGIN_API attached(void* parent,FIDString type)override{
        if(!parent||panel||isPlatformTypeSupported(type)!=kResultOk)return kResultFalse;
        panel=CreateWindowW(L"STATIC",L"",WS_CHILD|WS_CLIPCHILDREN,0,0,664,554,(HWND)parent,nullptr,ghInst,nullptr);
        if(!panel)return kResultFalse;
        SetWindowLongPtrW(panel,GWLP_USERDATA,(LONG_PTR)this);
        prior=(WNDPROC)SetWindowLongPtrW(panel,GWLP_WNDPROC,(LONG_PTR)handle);
        bg=CreateSolidBrush(RGB(19,18,29));
        font=CreateFontW(-15,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
        bold=CreateFontW(-19,0,0,0,FW_BOLD,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
        auto add=[&](const wchar_t* cls,const wchar_t* txt,int x,int y,int w,int h,int id){
            HWND child=CreateWindowW(cls,txt,WS_CHILD|WS_VISIBLE,x,y,w,h,panel,(HMENU)(INT_PTR)id,ghInst,nullptr);
            SendMessageW(child,WM_SETFONT,(WPARAM)(id==9?bold:font),TRUE);return child;
        };
        wchar_t s[72]{};MultiByteToWideChar(CP_UTF8,0,recipe.name,-1,s,72);
        title=add(L"STATIC",s,20,15,370,32,9);
        for(unsigned i=0;i<recipe.count;i++){
            wchar_t digit[]={wchar_t('1'+i),0};add(L"BUTTON",digit,404+43*i,11,38,31,i+1);
        }
        add(L"BUTTON",L"Сброс",546,11,94,31,5);
        for(int i=0;i<N;i++){
            int x=20+320*(i/9),y=59+54*(i%9);
            labels[i]=add(L"STATIC",L"",x,y,300,22,20+i);
            sliders[i]=add(L"SCROLLBAR",L"",x,y+22,300,17,50+i);
            SetScrollRange(sliders[i],SB_CTL,0,1000,FALSE);
        }
        stream=add(L"STATIC",L"Nova Live   /   Выкл.",20,554,219,26,15);
        const wchar_t* bus[]={L"Vocal",L"Beat",L"Master",L"Выкл."};
        for(int i=0;i<4;i++)add(L"BUTTON",bus[i],250+98*i,549,92,32,70+i);
        refresh();SetTimer(panel,1,90,nullptr);ShowWindow(panel,SW_SHOW);
        return EditorView::attached(parent,type);
    }
};
IPlugView* PLUGIN_API Fx::createView(FIDString type){
    return type&&!std::strcmp(type,ViewType::kEditor)?new RackView(this):nullptr;
}
