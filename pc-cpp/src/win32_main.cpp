#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN

#include <windows.h>
#include <windowsx.h>
#include <d2d1.h>
#include <dwrite.h>
#include <dwmapi.h>
#include <mmsystem.h>
#include <shlobj.h>

#include "audio_synth.hpp"
#include "game_engine.hpp"
#include "game_render.hpp"

#include <atomic>
#include <cmath>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace nz {

static std::wstring Utf8ToWide(const std::string& s) {
  if (s.empty()) return {};
  int len = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), nullptr, 0);
  if (len <= 0) return {};
  std::wstring ws((size_t)len, L'\0');
  MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), ws.data(), len);
  return ws;
}

static D2D1_COLOR_F ToD2D(Color c) {
  return D2D1::ColorF(c.r, c.g, c.b, c.a);
}

// Hardware-accelerated Direct2D + DirectWrite implementation of IGfx (60-144 FPS on Windows 10/11!)
class D2DGfx : public IGfx {
public:
  ID2D1Factory* factory = nullptr;
  IDWriteFactory* dwrite = nullptr;
  ID2D1HwndRenderTarget* rt = nullptr;
  ID2D1SolidColorBrush* solid = nullptr;
  ID2D1StrokeStyle* dashedStyle = nullptr;
  std::vector<D2D1_MATRIX_3X2_F> xformStack;
  std::unordered_map<uint64_t, IDWriteTextFormat*> fontCache;

  bool Init() {
    if (FAILED(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, &factory))) return false;
    if (FAILED(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory), reinterpret_cast<IUnknown**>(&dwrite)))) return false;
    float dashes[2] = {6.0f, 5.0f};
    D2D1_STROKE_STYLE_PROPERTIES props = D2D1::StrokeStyleProperties(
      D2D1_CAP_STYLE_FLAT, D2D1_CAP_STYLE_FLAT, D2D1_CAP_STYLE_FLAT,
      D2D1_LINE_JOIN_MITER, 10.0f, D2D1_DASH_STYLE_CUSTOM, 0.0f);
    factory->CreateStrokeStyle(&props, dashes, 2, &dashedStyle);
    return true;
  }

  bool EnsureTarget(HWND hwnd) {
    if (rt) return true;
    RECT rc{};
    GetClientRect(hwnd, &rc);
    D2D1_SIZE_U sz = D2D1::SizeU((UINT32)std::max<LONG>(1, rc.right - rc.left),
                                 (UINT32)std::max<LONG>(1, rc.bottom - rc.top));
    D2D1_RENDER_TARGET_PROPERTIES rtProps = D2D1::RenderTargetProperties();
    rtProps.dpiX = 96.0f;
    rtProps.dpiY = 96.0f;
    D2D1_HWND_RENDER_TARGET_PROPERTIES hwndProps = D2D1::HwndRenderTargetProperties(hwnd, sz, D2D1_PRESENT_OPTIONS_NONE);
    if (FAILED(factory->CreateHwndRenderTarget(rtProps, hwndProps, &rt))) return false;
    rt->SetAntialiasMode(D2D1_ANTIALIAS_MODE_PER_PRIMITIVE);
    rt->SetTextAntialiasMode(D2D1_TEXT_ANTIALIAS_MODE_CLEARTYPE);
    if (FAILED(rt->CreateSolidColorBrush(D2D1::ColorF(1, 1, 1, 1), &solid))) return false;
    return true;
  }

  void ResizeTarget(UINT w, UINT h) {
    if (rt && w > 0 && h > 0) rt->Resize(D2D1::SizeU(w, h));
  }

  void DiscardTarget() {
    if (solid) { solid->Release(); solid = nullptr; }
    if (rt) { rt->Release(); rt = nullptr; }
  }

  void Shutdown() {
    DiscardTarget();
    for (auto& kv : fontCache) if (kv.second) kv.second->Release();
    fontCache.clear();
    if (dashedStyle) { dashedStyle->Release(); dashedStyle = nullptr; }
    if (dwrite) { dwrite->Release(); dwrite = nullptr; }
    if (factory) { factory->Release(); factory = nullptr; }
  }

  IDWriteTextFormat* GetFont(float sizePx, FontStyle st, TextAlign al, bool vCenter) {
    uint64_t key = ((uint64_t)(int)std::round(sizePx * 2.0f) << 16)
                 | ((uint64_t)static_cast<uint8_t>(st) << 8)
                 | ((uint64_t)static_cast<uint8_t>(al) << 4)
                 | (uint64_t)(vCenter ? 1 : 0);
    auto it = fontCache.find(key);
    if (it != fontCache.end()) return it->second;

    const wchar_t* family = (st == FontStyle::Mono || st == FontStyle::MonoBold) ? L"Consolas" : L"Segoe UI";
    DWRITE_FONT_WEIGHT weight = (st == FontStyle::Title) ? DWRITE_FONT_WEIGHT_BLACK
                              : ((st == FontStyle::UiBold || st == FontStyle::MonoBold) ? DWRITE_FONT_WEIGHT_BOLD : DWRITE_FONT_WEIGHT_NORMAL);
    IDWriteTextFormat* fmt = nullptr;
    if (SUCCEEDED(dwrite->CreateTextFormat(family, nullptr, weight, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, sizePx, L"ru-RU", &fmt))) {
      fmt->SetTextAlignment(al == TextAlign::Center ? DWRITE_TEXT_ALIGNMENT_CENTER
                          : (al == TextAlign::Right ? DWRITE_TEXT_ALIGNMENT_TRAILING : DWRITE_TEXT_ALIGNMENT_LEADING));
      fmt->SetParagraphAlignment(vCenter ? DWRITE_PARAGRAPH_ALIGNMENT_CENTER : DWRITE_PARAGRAPH_ALIGNMENT_NEAR);
      fmt->SetWordWrapping(DWRITE_WORD_WRAPPING_WRAP);
      fontCache[key] = fmt;
    }
    return fmt;
  }

  void FillRect(float x, float y, float w, float h, Color c) override {
    solid->SetColor(ToD2D(c));
    rt->FillRectangle(D2D1::RectF(x, y, x + w, y + h), solid);
  }
  void StrokeRect(float x, float y, float w, float h, Color c, float lw) override {
    solid->SetColor(ToD2D(c));
    rt->DrawRectangle(D2D1::RectF(x, y, x + w, y + h), solid, lw);
  }
  void FillRoundRect(float x, float y, float w, float h, float rx, Color c) override {
    solid->SetColor(ToD2D(c));
    rt->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(x, y, x + w, y + h), rx, rx), solid);
  }
  void FillRectGradV(float x, float y, float w, float h, Color top, Color mid, Color bot) override {
    D2D1_GRADIENT_STOP stops[3] = {
      {0.0f, ToD2D(top)}, {0.52f, ToD2D(mid)}, {1.0f, ToD2D(bot)}
    };
    ID2D1GradientStopCollection* col = nullptr;
    if (FAILED(rt->CreateGradientStopCollection(stops, 3, &col))) { FillRect(x, y, w, h, mid); return; }
    ID2D1LinearGradientBrush* br = nullptr;
    if (SUCCEEDED(rt->CreateLinearGradientBrush(D2D1::LinearGradientBrushProperties(D2D1::Point2F(x, y), D2D1::Point2F(x, y + h)), col, &br))) {
      rt->FillRectangle(D2D1::RectF(x, y, x + w, y + h), br);
      br->Release();
    }
    col->Release();
  }
  void FillRectGradH(float x, float y, float w, float h, Color left, Color right) override {
    D2D1_GRADIENT_STOP stops[2] = {{0.0f, ToD2D(left)}, {1.0f, ToD2D(right)}};
    ID2D1GradientStopCollection* col = nullptr;
    if (FAILED(rt->CreateGradientStopCollection(stops, 2, &col))) { FillRect(x, y, w, h, left); return; }
    ID2D1LinearGradientBrush* br = nullptr;
    if (SUCCEEDED(rt->CreateLinearGradientBrush(D2D1::LinearGradientBrushProperties(D2D1::Point2F(x, y), D2D1::Point2F(x + w, y)), col, &br))) {
      rt->FillRectangle(D2D1::RectF(x, y, x + w, y + h), br);
      br->Release();
    }
    col->Release();
  }
  void FillCircle(float cx, float cy, float r, Color c) override {
    solid->SetColor(ToD2D(c));
    rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), r, r), solid);
  }
  void StrokeCircle(float cx, float cy, float r, Color c, float lw) override {
    solid->SetColor(ToD2D(c));
    rt->DrawEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), r, r), solid, lw);
  }
  void FillEllipse(float cx, float cy, float rx, float ry, Color c) override {
    solid->SetColor(ToD2D(c));
    rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), rx, ry), solid);
  }
  void StrokeEllipse(float cx, float cy, float rx, float ry, Color c, float lw) override {
    solid->SetColor(ToD2D(c));
    rt->DrawEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), rx, ry), solid, lw);
  }
  void FillRadialGlow(float cx, float cy, float r, Color inner, Color mid, Color outer) override {
    if (r < 0.5f) return;
    D2D1_GRADIENT_STOP stops[3] = {{0.0f, ToD2D(inner)}, {0.42f, ToD2D(mid)}, {1.0f, ToD2D(outer)}};
    ID2D1GradientStopCollection* col = nullptr;
    if (FAILED(rt->CreateGradientStopCollection(stops, 3, &col))) { FillCircle(cx, cy, r, mid); return; }
    ID2D1RadialGradientBrush* br = nullptr;
    if (SUCCEEDED(rt->CreateRadialGradientBrush(D2D1::RadialGradientBrushProperties(D2D1::Point2F(cx, cy), D2D1::Point2F(0, 0), r, r), col, &br))) {
      rt->FillEllipse(D2D1::Ellipse(D2D1::Point2F(cx, cy), r, r), br);
      br->Release();
    }
    col->Release();
  }
  void FillPoly(const Pt* pts, int count, Color c) override {
    if (count < 3) return;
    ID2D1PathGeometry* geo = nullptr;
    if (FAILED(factory->CreatePathGeometry(&geo))) return;
    ID2D1GeometrySink* sink = nullptr;
    if (SUCCEEDED(geo->Open(&sink))) {
      sink->BeginFigure(D2D1::Point2F(pts[0].x, pts[0].y), D2D1_FIGURE_BEGIN_FILLED);
      for (int i = 1; i < count; ++i) sink->AddLine(D2D1::Point2F(pts[i].x, pts[i].y));
      sink->EndFigure(D2D1_FIGURE_END_CLOSED);
      sink->Close();
      sink->Release();
      solid->SetColor(ToD2D(c));
      rt->FillGeometry(geo, solid);
    }
    geo->Release();
  }
  void StrokePoly(const Pt* pts, int count, Color c, float lw, bool closed) override {
    if (count < 2) return;
    solid->SetColor(ToD2D(c));
    for (int i = 1; i < count; ++i) {
      rt->DrawLine(D2D1::Point2F(pts[i - 1].x, pts[i - 1].y), D2D1::Point2F(pts[i].x, pts[i].y), solid, lw);
    }
    if (closed && count > 2) {
      rt->DrawLine(D2D1::Point2F(pts[count - 1].x, pts[count - 1].y), D2D1::Point2F(pts[0].x, pts[0].y), solid, lw);
    }
  }
  void Line(float x1, float y1, float x2, float y2, Color c, float lw) override {
    solid->SetColor(ToD2D(c));
    rt->DrawLine(D2D1::Point2F(x1, y1), D2D1::Point2F(x2, y2), solid, lw);
  }
  void DashedLine(float x1, float y1, float x2, float y2, Color c, float lw, float, float) override {
    solid->SetColor(ToD2D(c));
    rt->DrawLine(D2D1::Point2F(x1, y1), D2D1::Point2F(x2, y2), solid, lw, dashedStyle);
  }
  void DrawTextUTF8(const std::string& text, float x, float y, float w, float h, float sizePx, Color c, FontStyle style, TextAlign align, bool vCenter) override {
    if (text.empty()) return;
    IDWriteTextFormat* fmt = GetFont(sizePx, style, align, vCenter);
    if (!fmt) return;
    std::wstring ws = Utf8ToWide(text);
    solid->SetColor(ToD2D(c));
    rt->DrawTextW(ws.c_str(), (UINT32)ws.size(), fmt, D2D1::RectF(x, y, x + w, y + h), solid, D2D1_DRAW_TEXT_OPTIONS_CLIP);
  }
  void PushTransform(float tx, float ty, float rotRad, float sx, float sy) override {
    D2D1_MATRIX_3X2_F cur;
    rt->GetTransform(&cur);
    xformStack.push_back(cur);
    D2D1_MATRIX_3X2_F m = D2D1::Matrix3x2F::Scale(sx, sy)
                        * D2D1::Matrix3x2F::Rotation(rotRad * 57.2957795f)
                        * D2D1::Matrix3x2F::Translation(tx, ty)
                        * cur;
    rt->SetTransform(m);
  }
  void PopTransform() override {
    if (xformStack.empty()) return;
    rt->SetTransform(xformStack.back());
    xformStack.pop_back();
  }
};

// Background real-time WinMM stereo PCM audio thread (zero external audio libraries!)
class WinAudioPlayer {
public:
  AudioSynth& synth;
  std::atomic<bool> running{false};
  std::thread th;
  HWAVEOUT hwo = nullptr;

  explicit WinAudioPlayer(AudioSynth& s) : synth(s) {}

  bool Start() {
    WAVEFORMATEX wfx{};
    wfx.wFormatTag = WAVE_FORMAT_PCM;
    wfx.nChannels = 2;
    wfx.nSamplesPerSec = AudioSynth::SAMPLE_RATE;
    wfx.wBitsPerSample = 16;
    wfx.nBlockAlign = 4;
    wfx.nAvgBytesPerSec = AudioSynth::SAMPLE_RATE * 4;
    if (waveOutOpen(&hwo, WAVE_MAPPER, &wfx, 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR) {
      hwo = nullptr;
      return false;
    }
    running.store(true);
    th = std::thread([this]() { Run(); });
    return true;
  }

  void Stop() {
    running.store(false);
    if (th.joinable()) th.join();
    if (hwo) {
      waveOutReset(hwo);
      waveOutClose(hwo);
      hwo = nullptr;
    }
  }

private:
  void Run() {
    constexpr int NUM_BUFS = 4;
    constexpr int FRAMES = 512; // ~11.6 ms buffer!
    std::vector<int16_t> pcm[NUM_BUFS];
    WAVEHDR hdrs[NUM_BUFS]{};
    for (int i = 0; i < NUM_BUFS; ++i) {
      pcm[i].assign(FRAMES * 2, 0);
      hdrs[i].lpData = reinterpret_cast<LPSTR>(pcm[i].data());
      hdrs[i].dwBufferLength = (DWORD)(pcm[i].size() * sizeof(int16_t));
      waveOutPrepareHeader(hwo, &hdrs[i], sizeof(WAVEHDR));
      synth.MixStereo16(pcm[i].data(), FRAMES);
      waveOutWrite(hwo, &hdrs[i], sizeof(WAVEHDR));
    }
    while (running.load(std::memory_order_relaxed)) {
      bool queued = false;
      for (int i = 0; i < NUM_BUFS; ++i) {
        if (hdrs[i].dwFlags & WHDR_DONE) {
          synth.MixStereo16(pcm[i].data(), FRAMES);
          waveOutWrite(hwo, &hdrs[i], sizeof(WAVEHDR));
          queued = true;
        }
      }
      if (!queued) Sleep(3);
    }
    waveOutReset(hwo);
    for (int i = 0; i < NUM_BUFS; ++i) waveOutUnprepareHeader(hwo, &hdrs[i], sizeof(WAVEHDR));
  }
};

struct AppContext {
  HWND hwnd = nullptr;
  AudioSynth synth;
  WinAudioPlayer audio{synth};
  GameEngine game{&synth};
  GameRenderer renderer;
  D2DGfx gfx;
  bool fsActive = false;
  bool cursorHidden = false;
  DWORD savedStyle = WS_OVERLAPPEDWINDOW;
  RECT savedRect{100, 100, 1380, 820};
};

static std::string GetSaveFilePath() {
  wchar_t appData[MAX_PATH]{};
  if (SUCCEEDED(SHGetFolderPathW(nullptr, CSIDL_APPDATA, nullptr, 0, appData))) {
    std::wstring dir = std::wstring(appData) + L"\\NeboZaporizhzhia";
    CreateDirectoryW(dir.c_str(), nullptr);
    std::wstring full = dir + L"\\save.txt";
    int len = WideCharToMultiByte(CP_UTF8, 0, full.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (len > 1) {
      std::string out((size_t)(len - 1), '\0');
      WideCharToMultiByte(CP_UTF8, 0, full.c_str(), -1, out.data(), len - 1, nullptr, nullptr);
      return out;
    }
  }
  return "nebo_zaporizhzhia_save.txt";
}

static void ToggleBorderlessFullscreen(AppContext& app) {
  if (!app.fsActive) {
    app.savedStyle = (DWORD)GetWindowLongPtrW(app.hwnd, GWL_STYLE);
    GetWindowRect(app.hwnd, &app.savedRect);
    MONITORINFO mi{}; mi.cbSize = sizeof(mi);
    GetMonitorInfoW(MonitorFromWindow(app.hwnd, MONITOR_DEFAULTTOPRIMARY), &mi);
    SetWindowLongPtrW(app.hwnd, GWL_STYLE, (LONG_PTR)(WS_POPUP | WS_VISIBLE));
    SetWindowPos(app.hwnd, HWND_TOP,
                 mi.rcMonitor.left, mi.rcMonitor.top,
                 mi.rcMonitor.right - mi.rcMonitor.left,
                 mi.rcMonitor.bottom - mi.rcMonitor.top,
                 SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    app.fsActive = true;
  } else {
    SetWindowLongPtrW(app.hwnd, GWL_STYLE, (LONG_PTR)(app.savedStyle | WS_VISIBLE));
    SetWindowPos(app.hwnd, HWND_NOTOPMOST,
                 app.savedRect.left, app.savedRect.top,
                 app.savedRect.right - app.savedRect.left,
                 app.savedRect.bottom - app.savedRect.top,
                 SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    app.fsActive = false;
  }
  app.game.isFullscreen = app.fsActive;
}

static void SyncCursor(AppContext& app, bool inClient) {
  bool wantHide = inClient && app.game.mode == GameMode::Playing && app.game.pointerY > 52.0f && app.game.pointerY < app.game.H - 60.0f;
  if (wantHide && !app.cursorHidden) { ShowCursor(FALSE); app.cursorHidden = true; }
  else if (!wantHide && app.cursorHidden) { ShowCursor(TRUE); app.cursorHidden = false; }
}

static LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  auto* app = reinterpret_cast<AppContext*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
  switch (msg) {
    case WM_SIZE:
      if (app) {
        UINT w = LOWORD(lp), h = HIWORD(lp);
        if (w > 0 && h > 0) {
          app->gfx.ResizeTarget(w, h);
          app->game.Resize((float)w, (float)h);
        }
      }
      return 0;
    case WM_MOUSEMOVE:
      if (app) {
        app->game.pointerX = (float)GET_X_LPARAM(lp);
        app->game.pointerY = (float)GET_Y_LPARAM(lp);
        SyncCursor(*app, true);
      }
      return 0;
    case WM_LBUTTONDOWN:
      if (app) {
        float x = (float)GET_X_LPARAM(lp), y = (float)GET_Y_LPARAM(lp);
        app->game.pointerX = x; app->game.pointerY = y;
        bool wantFs = false;
        if (app->renderer.HandleClick(app->game, x, y, wantFs)) {
          if (wantFs) ToggleBorderlessFullscreen(*app);
          SyncCursor(*app, true);
          return 0;
        }
        if (app->game.mode == GameMode::Playing) {
          SetCapture(hwnd);
          app->game.pointerDown = true;
          app->game.autoFireCd = 0.22f;
          app->game.FireAt(x, y);
        }
      }
      return 0;
    case WM_LBUTTONUP:
      if (app) {
        ReleaseCapture();
        app->game.pointerDown = false;
      }
      return 0;
    case WM_RBUTTONDOWN:
      if (app && app->game.mode == GameMode::Playing) {
        app->game.FirePatriotSalvo();
      }
      return 0;
    case WM_KEYDOWN:
      if (app) {
        bool altDown = (GetKeyState(VK_MENU) & 0x8000) != 0;
        if (wp == VK_F11 || (wp == 'F' && !(lp & 0x40000000)) || (wp == VK_RETURN && altDown)) {
          ToggleBorderlessFullscreen(*app);
        } else if (wp == VK_SPACE) {
          if (app->game.mode == GameMode::Playing) app->game.FirePatriotSalvo();
          else if (app->game.mode == GameMode::Menu) app->game.StartGame();
        } else if (wp == 'B' || wp == VK_TAB) {
          app->game.ToggleShop();
        } else if (wp == 'E') {
          app->game.ActivateEwDome();
        } else if (wp == 'R') {
          app->game.TriggerManualSamReload();
        } else if (wp == 'V') {
          app->game.CycleOptics();
        } else if (wp == 'M') {
          app->synth.muted.store(!app->synth.muted.load());
        } else if (wp == 'P' || wp == VK_ESCAPE) {
          if (app->game.mode == GameMode::Shop) app->game.mode = GameMode::Playing;
          else if (app->game.mode == GameMode::Playing || app->game.mode == GameMode::Paused) app->game.TogglePause();
        } else if (app->game.mode == GameMode::Shop && wp >= '1' && wp <= '9') {
          int idx = (int)(wp - '1');
          if (app->game.shopTab == 0) app->game.BuySystem(idx);
          else if (idx < 6) app->game.BuyAmmo(idx);
        }
        SyncCursor(*app, true);
      }
      return 0;
    case WM_ACTIVATE:
      if (app && LOWORD(wp) == WA_INACTIVE) {
        app->game.pointerDown = false;
        SyncCursor(*app, false);
      }
      return 0;
    case WM_DESTROY:
      if (app) SyncCursor(*app, false);
      PostQuitMessage(0);
      return 0;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}

} // namespace nz

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE, PWSTR, int nCmdShow) {
  SetProcessDPIAware();
  CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);

  nz::AppContext app;
  if (!app.gfx.Init()) {
    MessageBoxW(nullptr, L"Failed to initialize Direct2D / DirectWrite.", L"Nebo Zaporizhzhia", MB_ICONERROR);
    return 1;
  }

  WNDCLASSEXW wc{}; wc.cbSize = sizeof(wc);
  wc.style = CS_HREDRAW | CS_VREDRAW;
  wc.lpfnWndProc = nz::WndProc;
  wc.hInstance = hInst;
  wc.hIcon = LoadIconW(hInst, MAKEINTRESOURCEW(101));
  wc.hIconSm = LoadIconW(hInst, MAKEINTRESOURCEW(101));
  wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
  wc.lpszClassName = L"NeboZaporizhzhiaWndClass";
  RegisterClassExW(&wc);

  RECT wr{0, 0, 1280, 720};
  AdjustWindowRect(&wr, WS_OVERLAPPEDWINDOW, FALSE);
  int winW = wr.right - wr.left, winH = wr.bottom - wr.top;
  int sx = std::max(0, (GetSystemMetrics(SM_CXSCREEN) - winW) / 2);
  int sy = std::max(0, (GetSystemMetrics(SM_CYSCREEN) - winH) / 2);

  app.hwnd = CreateWindowExW(
    0, wc.lpszClassName, L"НЕБО ЗАПОРІЖЖЯ — ППО PC Edition",
    WS_OVERLAPPEDWINDOW, sx, sy, winW, winH,
    nullptr, nullptr, hInst, nullptr);
  if (!app.hwnd) return 1;

  // Enable native Windows 10/11 dark title bar!
  BOOL dark = TRUE;
  DwmSetWindowAttribute(app.hwnd, 20, &dark, sizeof(dark));

  SetWindowLongPtrW(app.hwnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(&app));
  app.game.LoadSave(nz::GetSaveFilePath());
  app.game.Resize(1280.0f, 720.0f);
  app.audio.Start();

  ShowWindow(app.hwnd, nCmdShow);
  UpdateWindow(app.hwnd);

  LARGE_INTEGER freq{}, last{};
  QueryPerformanceFrequency(&freq);
  QueryPerformanceCounter(&last);

  MSG msg{};
  bool quit = false;
  while (!quit) {
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
      if (msg.message == WM_QUIT) { quit = true; break; }
      TranslateMessage(&msg);
      DispatchMessageW(&msg);
    }
    if (quit) break;

    LARGE_INTEGER now{};
    QueryPerformanceCounter(&now);
    float dt = (float)((double)(now.QuadPart - last.QuadPart) / (double)freq.QuadPart);
    last = now;

    app.game.Update(dt);

    if (app.gfx.EnsureTarget(app.hwnd)) {
      app.gfx.rt->BeginDraw();
      app.gfx.rt->SetTransform(D2D1::Matrix3x2F::Identity());
      app.renderer.Render(app.game, app.gfx);
      HRESULT hr = app.gfx.rt->EndDraw();
      if (hr == D2DERR_RECREATE_TARGET) app.gfx.DiscardTarget();
    }
    Sleep(1);
  }

  app.game.WriteSave();
  app.audio.Stop();
  app.gfx.Shutdown();
  CoUninitialize();
  return 0;
}
