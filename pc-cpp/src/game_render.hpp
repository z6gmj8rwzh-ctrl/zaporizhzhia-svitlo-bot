#pragma once
#include "game_engine.hpp"
#include <cstdio>
#include <iomanip>
#include <sstream>

namespace nz {

enum class UiAction : uint8_t {
  None = 0,
  StartGame,
  SetModeNormal,
  SetModeHardcore,
  SetStartTab,
  CycleLang,
  ToggleShop,
  CloseShop,
  SetShopTab,
  BuySys,
  BuyAmmo,
  FirePatriot,
  ActivateEw,
  ManualReload,
  CycleOptics,
  ToggleMute,
  TogglePause,
  ToggleFullscreen,
  RestartGame,
  BackToMenu
};

struct UiHit {
  Rect rect;
  UiAction action = UiAction::None;
  int arg = 0;
};

class GameRenderer {
public:
  std::vector<UiHit> hits;

  static std::string FmtInt(int v) {
    std::string s = std::to_string(v);
    int n = (int)s.size();
    std::string out;
    for (int i = 0; i < n; ++i) {
      if (i > 0 && (n - i) % 3 == 0 && s[i - 1] != '-') out += ' ';
      out += s[i];
    }
    return out;
  }

  static std::string Fmt1(float v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.1f", v);
    return buf;
  }

  bool HandleClick(GameEngine& g, float x, float y, bool& wantToggleFs) {
    for (int i = (int)hits.size() - 1; i >= 0; --i) {
      if (!hits[i].rect.Contains(x, y)) continue;
      const auto& h = hits[i];
      switch (h.action) {
        case UiAction::StartGame: g.StartGame(); return true;
        case UiAction::SetModeNormal: g.selectedHardcore = false; return true;
        case UiAction::SetModeHardcore: g.selectedHardcore = true; return true;
        case UiAction::SetStartTab: g.startTab = h.arg; return true;
        case UiAction::CycleLang: g.CycleLang(); g.WriteSave(); return true;
        case UiAction::ToggleShop: g.ToggleShop(); return true;
        case UiAction::CloseShop: if (g.mode == GameMode::Shop) g.mode = GameMode::Playing; return true;
        case UiAction::SetShopTab: g.shopTab = h.arg; return true;
        case UiAction::BuySys: g.BuySystem(h.arg); return true;
        case UiAction::BuyAmmo: g.BuyAmmo(h.arg); return true;
        case UiAction::FirePatriot: g.FirePatriotSalvo(); return true;
        case UiAction::ActivateEw: g.ActivateEwDome(); return true;
        case UiAction::ManualReload: g.TriggerManualSamReload(); return true;
        case UiAction::CycleOptics: g.CycleOptics(); return true;
        case UiAction::ToggleMute:
          if (g.audio) g.audio->muted.store(!g.audio->muted.load());
          return true;
        case UiAction::TogglePause: g.TogglePause(); return true;
        case UiAction::ToggleFullscreen: wantToggleFs = true; return true;
        case UiAction::RestartGame: g.StartGame(); return true;
        case UiAction::BackToMenu: g.mode = GameMode::Menu; return true;
        default: break;
      }
    }
    return false;
  }

  void Render(const GameEngine& g, IGfx& gfx) {
    hits.clear();
    const float W = g.W, H = g.H, groundY = g.groundY;
    const EnvPalette pal = g.GetEnvPalette();

    float shakeX = g.shake > 0.2f ? (std::sin(g.time * 73.0f) * g.shake * 0.65f) : 0.0f;
    float shakeY = g.shake > 0.2f ? (std::cos(g.time * 61.0f) * g.shake * 0.65f) : 0.0f;

    // LAYER 0: Dynamic 24h Sky Gradient
    gfx.FillRectGradV(-20.0f, -20.0f, W + 40.0f, H + 40.0f, pal.skyTop, pal.skyMid, pal.skyHor);

    // LAYER 1: Deep Sky — Stars, Moon/Sun, Radar Rings, Forked Storm Lightning
    float starVis = std::max(0.0f, pal.nightAmt * (1.0f - g.overcastAmt * 0.8f));
    if (starVis > 0.03f) {
      for (const auto& st : g.stars) {
        float tw = 0.45f + 0.55f * std::sin(g.time * st.spd + st.phase);
        Color c = st.blue ? Color::RGBA(196, 226, 255, tw * starVis * 0.88f)
                          : Color::RGBA(248, 250, 252, tw * starVis * 0.78f);
        gfx.FillCircle(st.x + g.camX * 0.16f, st.y + g.camY * 0.16f, st.r, c);
      }
    }
    // Moon at night / Sun in daylight
    if (pal.nightAmt > 0.15f) {
      float mx = g.playX(0.22f) + g.camX * 0.16f, my = std::max(88.0f, groundY * 0.24f) + g.camY * 0.16f;
      gfx.FillRadialGlow(mx, my, 46.0f, Color::RGBA(226, 232, 240, 0.20f * pal.nightAmt), Color::RGBA(148, 163, 184, 0.06f * pal.nightAmt), Color::RGBA(148, 163, 184, 0.0f));
      gfx.FillCircle(mx, my, 12.0f, Color::RGBA(241, 245, 249, 0.90f * pal.nightAmt));
      gfx.FillCircle(mx + 5.0f, my - 3.0f, 10.5f, pal.skyTop.WithA(0.95f * pal.nightAmt));
    } else if (pal.dayLight > 0.15f) {
      float sx = g.playX(0.76f), sy = std::max(95.0f, groundY * 0.25f);
      gfx.FillRadialGlow(sx, sy, 68.0f, Color::RGBA(255, 247, 210, 0.45f * pal.dayLight), Color::RGBA(253, 224, 71, 0.14f * pal.dayLight), Color::RGBA(253, 224, 71, 0.0f));
      gfx.FillCircle(sx, sy, 15.0f, Color::RGBA(255, 252, 235, 0.92f * pal.dayLight));
    }
    // Faint air-defense radar range arcs
    for (int r = 1; r <= 3; ++r) {
      gfx.StrokeCircle(W * 0.5f, groundY, std::min(W, H) * (0.28f * r), Color::RGBA(125, 211, 252, 0.06f), 1.0f);
    }
    // Clouds
    Color clCol = pal.dayLight > 0.45f ? Color::RGBA(226, 232, 240, 0.22f)
                                       : (pal.sunsetGlow > 0.35f ? Color::RGBA(218, 110, 96, 0.20f)
                                                                 : Color::RGBA(32, 52, 86, 0.26f));
    for (const auto& cl : g.clouds) {
      float cx = cl.x + g.camX * (0.25f + cl.depth * 0.2f);
      float cy = cl.y + g.camY * 0.22f;
      gfx.FillEllipse(cx, cy, 56.0f * cl.scale, 18.0f * cl.scale, clCol);
      gfx.FillEllipse(cx - 24.0f * cl.scale, cy + 4.0f * cl.scale, 38.0f * cl.scale, 14.0f * cl.scale, clCol);
      gfx.FillEllipse(cx + 26.0f * cl.scale, cy + 5.0f * cl.scale, 34.0f * cl.scale, 12.0f * cl.scale, clCol);
    }
    // Forked storm lightning
    for (const auto& lb : g.bolts) {
      float a = std::clamp(lb.life / lb.maxLife, 0.0f, 1.0f);
      if (lb.pts.size() >= 2) {
        gfx.StrokePoly(lb.pts.data(), (int)lb.pts.size(), Color::RGBA(125, 211, 252, a * 0.45f), 5.0f, false);
        gfx.StrokePoly(lb.pts.data(), (int)lb.pts.size(), Color::RGBA(248, 250, 252, a * 0.96f), 1.8f, false);
      }
    }

    // LAYER 2: Distant 3D Su-34, IR Flares & Stratospheric MiG-31K Carriers
    for (const auto& fl : g.distantFlares) {
      float a = std::clamp(fl.life / fl.maxLife, 0.0f, 1.0f);
      if (fl.trail.size() > 1) gfx.StrokePoly(fl.trail.data(), (int)fl.trail.size(), Color::RGBA(226, 232, 240, a * 0.35f), 1.2f, false);
      gfx.FillRadialGlow(fl.x, fl.y, 10.0f, Color::RGBA(255, 251, 235, a), Color::RGBA(251, 191, 36, a * 0.6f), Color::RGBA(249, 115, 22, 0.0f));
    }
    for (const auto& s : g.su34Sorties) {
      if (s.trail.size() > 1) gfx.StrokePoly(s.trail.data(), (int)s.trail.size(), Color::RGBA(203, 213, 225, 0.25f), 1.5f, false);
      gfx.PushTransform(s.x, s.y, 0.0f, (float)s.dir, 1.0f);
      Pt suPts[7] = {{14, 0}, {2, -3}, {-7, -10}, {-12, -9}, {-9, 0}, {-12, 9}, {-7, 10}};
      gfx.FillPoly(suPts, 7, Color::Hex(0x64748B, 0.85f));
      gfx.FillCircle(-11.0f, 0.0f, 3.0f, Color::RGBA(251, 146, 60, 0.85f));
      gfx.PopTransform();
      if (!s.ambient) gfx.DrawTextUTF8("SU-34", s.x - 24.0f, s.y - 20.0f, 48.0f, 12.0f, 8.5f, Color::Hex(0xFBBF24, 0.85f), FontStyle::MonoBold, TextAlign::Center);
    }
    for (const auto& mj : g.mig31Sorties) {
      if (mj.trail.size() > 1) gfx.StrokePoly(mj.trail.data(), (int)mj.trail.size(), Color::RGBA(186, 230, 253, 0.45f), 2.0f, false);
      gfx.PushTransform(mj.x, mj.y, 0.0f, (float)mj.dir, 1.0f);
      Pt ab[3] = {{-14, -2.5f}, {-30, 0}, {-14, 2.5f}};
      gfx.FillPoly(ab, 3, Color::Hex(0x38BDF8, 0.88f));
      Pt body[7] = {{19, 0}, {4, -3}, {-8, -11}, {-14, -10}, {-12, 0}, {-14, 10}, {-8, 11}};
      gfx.FillPoly(body, 7, Color::Hex(0x94A3B8, 0.92f));
      gfx.PopTransform();
      gfx.DrawTextUTF8("MiG-31K", mj.x - 30.0f, mj.y - 22.0f, 60.0f, 12.0f, 8.5f, Color::Hex(0x7DD3FC, 0.92f), FontStyle::MonoBold, TextAlign::Center);
    }

    // LAYER 3: Far Industrial Skyline & Volumetric Anti-Air Searchlights
    for (const auto& fb : g.farBuildings) {
      float fx = fb.x + g.camX * 0.42f + shakeX * 0.4f;
      gfx.FillRect(fx, groundY - fb.h, fb.w, fb.h + 18.0f, pal.farBld);
      if (fb.isCrane) {
        float cx = fx + fb.w * 0.5f, top = groundY - fb.h - 24.0f;
        gfx.Line(cx, groundY - fb.h, cx, top, Color::RGBA(100, 116, 139, 0.5f), 1.2f);
        gfx.Line(cx - 16.0f, top + 4.0f, cx + 24.0f, top - 2.0f, Color::RGBA(100, 116, 139, 0.5f), 1.1f);
        if (std::sin(g.time * 3.4f + fb.blinkPhase) > 0.25f) gfx.FillCircle(cx, top - 1.0f, 1.5f, Color::RGBA(248, 113, 113, 0.85f));
      }
    }
    float beamVis = std::clamp((pal.nightAmt - 0.12f) / 0.88f, 0.0f, 1.0f);
    if (beamVis > 0.03f) {
      for (int i = 0; i < 2; ++i) {
        float sx = g.playX(i == 0 ? 0.24f : 0.76f) + g.camX * 0.65f;
        float sweep = -1.570796f + std::sin(g.time * (0.68f + i * 0.21f) + i * 2.1f) * 0.60f;
        if ((int)g.enemies.size() > i) {
          float ang = std::atan2(g.enemies[i].y - groundY, g.enemies[i].x - sx);
          sweep = sweep * 0.45f + ang * 0.55f;
        }
        float len = H * 0.96f;
        Pt beam[3] = {
          {sx, groundY},
          {sx + std::cos(sweep - 0.065f) * len, groundY + std::sin(sweep - 0.065f) * len},
          {sx + std::cos(sweep + 0.065f) * len, groundY + std::sin(sweep + 0.065f) * len}
        };
        gfx.FillPoly(beam, 3, Color::RGBA(186, 230, 253, 0.09f * beamVis));
        Pt core[3] = {
          {sx, groundY},
          {sx + std::cos(sweep - 0.02f) * len * 0.8f, groundY + std::sin(sweep - 0.02f) * len * 0.8f},
          {sx + std::cos(sweep + 0.02f) * len * 0.8f, groundY + std::sin(sweep + 0.02f) * len * 0.8f}
        };
        gfx.FillPoly(core, 3, Color::RGBA(224, 242, 254, 0.08f * beamVis));
      }
    }

    // LAYER 3.8: Mid-Ground 3D Extruded Zaporizhzhia Skyline (destructible!)
    float cityVpX = W * 0.5f - g.camX * 2.2f;
    float winVis = std::clamp((pal.nightAmt - 0.16f) / 0.84f, 0.0f, 1.0f);
    for (const auto& b : g.buildings) {
      float bx = b.x + g.camX * 0.76f + shakeX * 0.72f;
      float topY = groundY - b.h;
      float cx = bx + b.w * 0.5f;
      float sideW = std::clamp((cityVpX - cx) * 0.048f * b.depth, -12.0f, 12.0f);
      float roofH = std::clamp(b.h * 0.08f, 2.5f, 6.0f);
      bool zoneLit = g.plants[std::clamp(b.zone, 0, 2)].hp > 0;

      Pt roof[4] = {{bx, topY}, {bx + b.w, topY}, {bx + b.w + sideW, topY - roofH}, {bx + sideW, topY - roofH}};
      gfx.FillPoly(roof, 4, pal.bldRoof);
      if (std::fabs(sideW) > 0.7f) {
        float ex = sideW > 0.0f ? (bx + b.w) : bx;
        Pt side[4] = {{ex, topY}, {ex + sideW, topY - roofH}, {ex + sideW, groundY + 4.0f}, {ex, groundY + 4.0f}};
        gfx.FillPoly(side, 4, sideW > 0.0f ? pal.bldSideR : pal.bldSideL);
      }
      gfx.FillRect(bx, topY, b.w, b.h + 4.0f, b.hitFlash > 0.0f ? Color::Hex(0xFB923C, 0.7f) : pal.bldFront);
      if (zoneLit && winVis > 0.05f) {
        for (const auto& w : b.wins) {
          if (w.broken || topY + w.wy > groundY - 4.0f) continue;
          Color wc = w.warm ? Color::RGBA(253, 224, 130, 0.68f * winVis) : Color::RGBA(186, 230, 253, 0.52f * winVis);
          gfx.FillRect(bx + w.wx, topY + w.wy, 3.0f, 4.0f, wc);
        }
      }
      for (const auto& cr : b.craters) {
        gfx.FillCircle(bx + cr.ox, topY + cr.oy, cr.r, Color::RGBA(8, 10, 14, 0.92f));
        if (b.burnTimer > 0.0f) {
          float fl = 0.65f + 0.35f * std::sin(g.time * 16.0f + cr.phase);
          gfx.FillRadialGlow(bx + cr.ox, topY + cr.oy, cr.r * 1.9f, Color::RGBA(255, 245, 190, fl), Color::RGBA(249, 115, 22, fl * 0.75f), Color::RGBA(220, 38, 38, 0.0f));
        }
      }
    }

    // LAYER 4: Dnipro River, Embankment, City Fire Trucks, Power Plants, AD Batteries & Active Combat!
    gfx.PushTransform(shakeX, shakeY, 0.0f, 1.0f, 1.0f);
    gfx.FillRectGradV(-30.0f, groundY, W + 60.0f, H - groundY + 40.0f, pal.waterTop, pal.waterBot, Color::Hex(0x030710));
    for (const auto& sp : g.splashes) {
      float a = std::clamp(sp.life / sp.maxLife, 0.0f, 1.0f);
      gfx.StrokeEllipse(sp.x, sp.y, sp.r, sp.r * 0.32f, Color::RGBA(224, 242, 254, a * 0.55f), 1.1f);
    }
    // Embankment concrete wall
    gfx.FillRect(-30.0f, groundY - 2.0f, W + 60.0f, 6.0f, Color::Hex(0x1E293B));
    gfx.Line(-30.0f, groundY - 2.0f, W + 30.0f, groundY - 2.0f, Color::RGBA(148, 163, 184, 0.35f), 1.0f);

    // Subtle wide-screen tactical combat corridor guides (`SEC-W` / `SEC-E`)
    if (W > g.playW + 70.0f && g.mode != GameMode::Menu) {
      float sTop = 64.0f;
      gfx.DashedLine(g.playL, sTop, g.playL, groundY - 6.0f, Color::RGBA(148, 163, 184, 0.16f), 1.0f, 4.0f, 8.0f);
      gfx.DashedLine(g.playR, sTop, g.playR, groundY - 6.0f, Color::RGBA(148, 163, 184, 0.16f), 1.0f, 4.0f, 8.0f);
      gfx.DrawTextUTF8("SEC-W", g.playL + 5.0f, sTop + 2.0f, 46.0f, 12.0f, 8.5f, Color::RGBA(148, 163, 184, 0.38f), FontStyle::MonoBold, TextAlign::Left);
      gfx.DrawTextUTF8("SEC-E", g.playR - 51.0f, sTop + 2.0f, 46.0f, 12.0f, 8.5f, Color::RGBA(148, 163, 184, 0.38f), FontStyle::MonoBold, TextAlign::Right);
    }

    // City Fire Trucks
    for (const auto& u : g.cityUnits) {
      gfx.PushTransform(u.x, groundY + 1.0f, 0.0f, (float)u.dir, 1.0f);
      gfx.FillRect(-8.0f, -5.0f, 16.0f, 4.5f, Color::Hex(0xDC2626));
      gfx.FillRect(3.0f, -7.5f, 4.5f, 3.0f, Color::Hex(0xF8FAFC));
      gfx.FillCircle(-4.5f, 0.2f, 1.7f, Color::Hex(0x0F172A));
      gfx.FillCircle(4.5f, 0.2f, 1.7f, Color::Hex(0x0F172A));
      bool rOn = std::sin(u.phase) > 0.0f;
      gfx.FillCircle(0.0f, -7.8f, 2.2f, rOn ? Color::Hex(0xEF4444) : Color::Hex(0x3B82F6));
      gfx.FillRadialGlow(0.0f, -7.8f, 14.0f, rOn ? Color::RGBA(239, 68, 68, 0.55f) : Color::RGBA(59, 130, 246, 0.55f), Color::RGBA(255, 255, 255, 0.0f), Color::RGBA(0, 0, 0, 0.0f));
      gfx.PopTransform();
    }

    // 3 Power Stations (ПС-330, ДніпроГЕС, ТЕС)
    for (const auto& p : g.plants) DrawPlant(g, gfx, p);

    // Autonomous Air-Defense Batteries (МВГ 12.7mm, ПЗРК, IRIS-T, NASAMS)
    DrawAutonomousAD(g, gfx);

    // Twin 35mm Gepard 1A2 Turrets
    for (const auto& tr : g.turrets) DrawTurret(g, gfx, tr);

    // Active EW Spoofing Dome (purple translucent hemisphere + rotating sweep!)
    if (g.ewActive > 0.0f) {
      float ewA = std::min(1.0f, g.ewActive / 0.6f);
      float domeR = std::max(g.playW * 0.56f, 240.0f);
      gfx.FillRadialGlow(W * 0.5f, groundY, domeR, Color::RGBA(168, 85, 247, 0.02f), Color::RGBA(168, 85, 247, 0.14f * ewA), Color::RGBA(192, 132, 252, 0.0f));
      gfx.StrokeCircle(W * 0.5f, groundY + 12.0f, domeR, Color::RGBA(192, 132, 252, 0.55f * ewA), 1.8f);
      gfx.StrokeCircle(W * 0.5f, groundY + 12.0f, domeR * (0.45f + 0.55f * std::fmod(g.time * 0.9f, 1.0f)), Color::RGBA(168, 85, 247, 0.34f * ewA), 1.2f);
    }

    // Friendly F-16 Sortie
    for (const auto& f : g.f16Sorties) {
      if (f.trail.size() > 1) gfx.StrokePoly(f.trail.data(), (int)f.trail.size(), Color::RGBA(186, 230, 253, 0.45f), 2.2f, false);
      gfx.PushTransform(f.x, f.y, 0.0f, (float)f.dir, 1.0f);
      Pt ab[3] = {{-16, -2.5f}, {-32, 0}, {-16, 2.5f}};
      gfx.FillPoly(ab, 3, Color::Hex(0xF97316, 0.92f));
      Pt f16[9] = {{20, 0}, {5, -3}, {-4, -14}, {-11, -13}, {-9, -3}, {-15, -7}, {-15, 7}, {-9, 3}, {-4, 14}};
      gfx.FillPoly(f16, 9, Color::Hex(0xCBD5E1));
      gfx.FillEllipse(7.0f, -1.5f, 4.5f, 1.6f, Color::Hex(0x38BDF8));
      gfx.PopTransform();
      gfx.DrawTextUTF8("F-16", f.x - 18.0f, f.y - 24.0f, 36.0f, 12.0f, 9.0f, Color::Hex(0x7DD3FC), FontStyle::MonoBold, TextAlign::Center);
    }

    // Incoming Threat Warnings (final 1.7-2.4s trajectory indicators)
    for (const auto& wn : g.warnings) {
      if ((wn.kind == EnemyKind::Kinzhal && wn.timer > 2.4f) || (wn.kind == EnemyKind::Fab3000 && wn.timer > 2.4f)
          || (wn.kind == EnemyKind::Ballistic && wn.timer > 2.0f) || (wn.kind == EnemyKind::Kab && wn.timer > 1.7f)) continue;
      float pulse = 0.5f + 0.5f * std::sin(g.time * 32.0f);
      float tx = (wn.targetBldIdx >= 0 && wn.targetBldIdx < (int)g.buildings.size()) ? wn.bldX : g.plants[std::clamp(wn.targetId, 0, 2)].x;
      float ty = (wn.targetBldIdx >= 0 && wn.targetBldIdx < (int)g.buildings.size()) ? wn.bldY : (groundY - 18.0f);
      Color lc = wn.kind == EnemyKind::Kinzhal ? Color::Hex(0x38BDF8, 0.55f + pulse * 0.4f)
               : (wn.kind == EnemyKind::Fab3000 ? Color::Hex(0xF97316, 0.55f + pulse * 0.4f)
               : (wn.kind == EnemyKind::Kab ? Color::Hex(0xFBBF24, 0.35f + pulse * 0.35f) : Color::Hex(0xF43F5E, 0.45f + pulse * 0.45f)));
      gfx.DashedLine(wn.x, 76.0f, tx, ty, lc, wn.kind == EnemyKind::Kinzhal || wn.kind == EnemyKind::Fab3000 ? 2.4f : 1.6f);
      float bx = std::clamp(wn.x, g.playL + 26.0f, g.playR - 26.0f);
      Pt tri[3] = {{bx, 82.0f}, {bx - 13.0f, 62.0f}, {bx + 13.0f, 62.0f}};
      gfx.FillPoly(tri, 3, lc.WithA(0.92f));
      const char* tag = wn.kind == EnemyKind::Kinzhal ? "M10" : (wn.kind == EnemyKind::Fab3000 ? "3000" : (wn.kind == EnemyKind::Banderol ? "S8" : "!"));
      gfx.DrawTextUTF8(tag, bx - 16.0f, 62.0f, 32.0f, 14.0f, 8.5f, Color::Hex(0xFFFFFF), FontStyle::MonoBold, TextAlign::Center);
    }

    // Smoke puffs
    for (const auto& sm : g.smokePuffs) {
      float a = std::clamp(sm.life / sm.maxLife, 0.0f, 1.0f);
      gfx.FillCircle(sm.x, sm.y, sm.curR, sm.col.WithA(sm.col.a * a));
    }

    // Enemies (depth-sorted)
    std::vector<size_t> order(g.enemies.size());
    for (size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::sort(order.begin(), order.end(), [&](size_t a, size_t b) { return g.enemies[a].y < g.enemies[b].y; });
    for (size_t idx : order) DrawEnemy(g, gfx, g.enemies[idx]);

    // Aim reticles
    for (const auto& rt : g.reticles) {
      float a = std::clamp(rt.life / rt.maxLife, 0.0f, 1.0f);
      float rad = 7.0f + (1.0f - a) * 10.0f;
      Color c = Color::RGBA(56, 189, 248, a * 0.85f);
      gfx.StrokeCircle(rt.x, rt.y, rad, c, 1.3f);
      gfx.Line(rt.x - rad - 4.0f, rt.y, rt.x - rad + 3.0f, rt.y, c, 1.3f);
      gfx.Line(rt.x + rad - 3.0f, rt.y, rt.x + rad + 4.0f, rt.y, c, 1.3f);
      gfx.Line(rt.x, rt.y - rad - 4.0f, rt.x, rt.y - rad + 3.0f, c, 1.3f);
      gfx.Line(rt.x, rt.y + rad - 3.0f, rt.x, rt.y + rad + 4.0f, c, 1.3f);
    }

    // 35mm Gepard Tracer Shells
    for (const auto& s : g.shells) {
      float segL = std::max(1.0f, std::hypot(s.x - s.sx, s.y - s.sy));
      float tf = std::max(0.0f, 1.0f - 110.0f / segL);
      float tx = s.sx + (s.x - s.sx) * tf, ty = s.sy + (s.y - s.sy) * tf;
      gfx.Line(s.sx, s.sy, s.x, s.y, Color::RGBA(148, 163, 184, 0.14f), 1.0f);
      gfx.Line(tx, ty, s.x, s.y, Color::RGBA(251, 146, 60, 0.85f), 2.4f);
      gfx.FillRadialGlow(s.x, s.y, 7.5f, Color::Hex(0xFFFFFF), Color::Hex(0xFDE047, 0.85f), Color::Hex(0xF97316, 0.0f));
    }

    // 12.7mm MVG Tracers
    for (const auto& tr : g.mvgTracers) {
      gfx.Line(tr.x, tr.y, tr.x - tr.vx * 0.032f, tr.y - tr.vy * 0.032f, Color::Hex(0xFEF08A, 0.95f), 1.8f);
    }

    // Patriot PAC-3 & Autonomous AD Missiles
    for (const auto& p : g.patriots) {
      if (p.trail.size() > 1) gfx.StrokePoly(p.trail.data(), (int)p.trail.size(), Color::RGBA(224, 242, 254, 0.65f), 2.4f, false);
      DrawInterceptor(gfx, p.x, p.y, p.vx, p.vy, Color::Hex(0x38BDF8), 1.15f);
    }
    for (const auto& m : g.adMissiles) {
      Color tc = m.kind == AdMissileKind::F16 ? Color::Hex(0x7DD3FC, 0.85f)
               : (m.kind == AdMissileKind::IrisT ? Color::Hex(0xBAE6FD, 0.72f)
               : (m.kind == AdMissileKind::Nasams ? Color::Hex(0xFEF08A, 0.72f) : Color::Hex(0xCBD5E1, 0.6f)));
      if (m.trail.size() > 1) gfx.StrokePoly(m.trail.data(), (int)m.trail.size(), tc, 2.0f, false);
      DrawInterceptor(gfx, m.x, m.y, m.vx, m.vy, tc, 0.92f);
    }

    // Falling burning aircraft debris
    for (const auto& d : g.debris) {
      gfx.PushTransform(d.x, d.y, d.rot, 1.0f, 1.0f);
      gfx.FillRect(-d.w * 0.5f, -d.h * 0.5f, d.w, d.h, d.col);
      if (d.burning) gfx.FillCircle(0.0f, 0.0f, 2.6f, Color::Hex(0xFB923C, 0.85f));
      gfx.PopTransform();
    }

    // Airburst Flak Explosions & 3D Shockwave Rings
    for (const auto& b : g.bursts) {
      float a = std::clamp(b.life / b.maxLife, 0.0f, 1.0f);
      float prog = 1.0f - a;
      if (prog < 0.78f) {
        float sa = 1.0f - prog / 0.78f;
        float sr = b.maxR * (0.3f + prog * 1.2f);
        gfx.StrokeEllipse(b.x, b.y, sr, sr * 0.44f, b.isPatriot ? Color::RGBA(224, 242, 254, sa * 0.6f) : Color::RGBA(254, 243, 199, sa * 0.48f), 1.8f);
      }
      for (const auto& lb : b.lobes) {
        float lx = b.x + lb.ox * prog, ly = b.y + lb.oy * prog;
        float lr = std::max(5.0f, b.r * lb.sr * 0.92f);
        if (b.isPatriot) gfx.FillRadialGlow(lx, ly, lr, Color::RGBA(255, 255, 255, a), Color::RGBA(125, 211, 252, a * 0.72f), Color::RGBA(14, 165, 233, 0.0f));
        else gfx.FillRadialGlow(lx, ly, lr, Color::RGBA(255, 253, 240, a), Color::RGBA(251, 146, 60, a * 0.75f), Color::RGBA(153, 27, 27, 0.0f));
      }
    }

    // Particles
    for (const auto& pt : g.particles) {
      float a = std::clamp(pt.life / pt.maxLife, 0.0f, 1.0f);
      gfx.FillCircle(pt.x, pt.y, pt.r, pt.col.WithA(a));
      if (pt.glow) gfx.Line(pt.x, pt.y, pt.x - pt.vx * 0.032f, pt.y - pt.vy * 0.032f, pt.col.WithA(a * 0.85f), pt.r * 0.85f);
    }

    // Floating combat callouts
    for (const auto& ft : g.floatTexts) {
      float a = std::clamp(ft.life / ft.maxLife, 0.0f, 1.0f);
      gfx.DrawTextUTF8(ft.text, ft.x - 160.0f, ft.y - 10.0f, 320.0f, 22.0f, ft.size, ft.col.WithA(a), FontStyle::MonoBold, TextAlign::Center);
    }
    gfx.PopTransform();

    // Dynamic Fog & Wind-Driven Rain
    if (g.fogAmt > 0.04f) {
      gfx.FillRectGradV(0.0f, 0.0f, W, groundY * 0.75f, pal.fogRGB.WithA(g.fogAmt * 0.34f), pal.fogRGB.WithA(g.fogAmt * 0.14f), pal.fogRGB.WithA(0.0f));
      gfx.FillRectGradV(0.0f, groundY - 52.0f, W, 64.0f, pal.fogRGB.WithA(0.0f), pal.fogRGB.WithA(g.fogAmt * 0.28f), pal.fogRGB.WithA(0.0f));
    }
    if (g.rainAmt > 0.02f) {
      float slant = -(g.wind * 2.2f) / 560.0f;
      Color rc = pal.dayLight > 0.45f ? Color::RGBA(241, 245, 249, g.rainAmt * 0.32f) : Color::RGBA(186, 230, 253, g.rainAmt * 0.26f);
      for (const auto& rd : g.raindrops) {
        gfx.Line(rd.x, rd.y, rd.x + slant * rd.len, rd.y + rd.len, rc, rd.depth > 0.65f ? 1.15f : 0.8f);
      }
    }

    // Screen Flashes
    if (g.skyFlash > 0.01f) gfx.FillRect(0, 0, W, H, Color::RGBA(253, 224, 71, g.skyFlash * 0.16f));
    if (g.lightningFlash > 0.01f) gfx.FillRect(0, 0, W, H, Color::RGBA(224, 242, 254, g.lightningFlash * 0.32f));
    if (g.blackoutFlash > 0.01f) gfx.FillRect(0, 0, W, H, Color::RGBA(225, 29, 72, g.blackoutFlash * 0.42f));

    // Military Optics Overlay: NVG (Gen-3 Green Phosphor) or FLIR (White-Hot Thermal Sight!)
    if (g.mode != GameMode::Menu && g.optics == OpticsMode::Nvg) {
      gfx.FillRect(0, 0, W, H, Color::RGBA(10, 74, 28, 0.34f));
      for (float sy = 0.0f; sy < H; sy += 4.0f) gfx.FillRect(0, sy, W, 1.0f, Color::RGBA(0, 18, 6, 0.18f));
      gfx.DrawTextUTF8("NVG // GEN-3", g.playL + 4.0f, 54.0f, 120.0f, 14.0f, 9.5f, Color::RGBA(134, 239, 172, 0.88f), FontStyle::MonoBold, TextAlign::Left);
    } else if (g.mode != GameMode::Menu && g.optics == OpticsMode::Flir) {
      gfx.FillRect(0, 0, W, H, Color::RGBA(12, 18, 26, 0.56f));
      // Piercing WHITE-HOT thermal signatures + target lock boxes cutting through fog & storm!
      for (const auto& e : g.enemies) {
        if (e.kind == EnemyKind::Decoy) continue;
        float hr = e.radius * g.entityScale * 1.15f;
        gfx.FillRadialGlow(e.x, e.y, hr * 1.55f, Color::RGBA(255, 255, 255, 0.98f), Color::RGBA(226, 232, 240, 0.65f), Color::RGBA(226, 232, 240, 0.0f));
        gfx.StrokeRect(e.x - hr, e.y - hr, hr * 2.0f, hr * 2.0f, Color::RGBA(255, 255, 255, 0.88f), 1.1f);
      }
      gfx.DrawTextUTF8("FLIR // WHOT", g.playL + 4.0f, 54.0f, 120.0f, 14.0f, 9.5f, Color::RGBA(248, 250, 252, 0.90f), FontStyle::MonoBold, TextAlign::Left);
    }

    // LAYER 6: HUD & Interactive PC Overlays
    if (g.mode != GameMode::Menu) DrawCombatHud(g, gfx);
    if (g.mode == GameMode::Menu) DrawStartScreen(g, gfx);
    else if (g.mode == GameMode::Shop) DrawArsenalModal(g, gfx);
    else if (g.mode == GameMode::Paused) DrawPauseModal(g, gfx);
    else if (g.mode == GameMode::GameOver) DrawGameOverModal(g, gfx);

    // Custom PC Tactical Aim Crosshair during active gameplay!
    if (g.mode == GameMode::Playing) DrawPcCrosshair(g, gfx);
  }

private:
  void AddHit(Rect r, UiAction a, int arg = 0) { hits.push_back({r, a, arg}); }

  void DrawPlant(const GameEngine& g, IGfx& gfx, const Plant& p) {
    bool alive = p.hp > 0;
    Color wall = !alive ? Color::Hex(0x1E293B) : (p.hitFlash > 0.0f ? Color::Hex(0xF43F5E) : Color::Hex(0x64748B));
    Color hi   = !alive ? Color::Hex(0x334155) : Color::Hex(0xCBD5E1);
    if (p.id == 0) {
      // ПС-330 Substation
      gfx.FillRect(p.x - 24, p.y - 18, 48, 18, Color::Hex(0x1E293B));
      gfx.FillRect(p.x - 18, p.y - 24, 14, 24, wall);
      gfx.FillRect(p.x + 4,  p.y - 24, 14, 24, wall);
      gfx.Line(p.x - 22, p.y - 34, p.x + 22, p.y - 34, hi, 1.5f);
      gfx.Line(p.x - 20, p.y - 18, p.x - 20, p.y - 36, hi, 1.5f);
      gfx.Line(p.x + 20, p.y - 18, p.x + 20, p.y - 36, hi, 1.5f);
      if (alive) gfx.FillCircle(p.x, p.y - 34, 2.5f, Color::Hex(0x38BDF8));
    } else if (p.id == 1) {
      // ДніпроГЕС Hydro Dam
      Pt dam[4] = {{p.x - 34, p.y}, {p.x - 26, p.y - 26}, {p.x + 26, p.y - 26}, {p.x + 34, p.y}};
      gfx.FillPoly(dam, 4, wall);
      gfx.FillRect(p.x - 24, p.y - 32, 48, 6, hi);
      for (int k = -2; k <= 2; ++k) {
        gfx.FillRect(p.x + k * 9.0f - 2.5f, p.y - 16, 5.0f, 14.0f, alive ? Color::Hex(0x0EA5E9, 0.72f) : Color::Hex(0x0F172A));
      }
    } else {
      // ТЕС Thermal Power Plant Cooling Towers + Chimney
      Pt t1[4] = {{p.x - 26, p.y}, {p.x - 21, p.y - 32}, {p.x - 9, p.y - 32}, {p.x - 4, p.y}};
      Pt t2[4] = {{p.x - 2, p.y}, {p.x + 3, p.y - 32}, {p.x + 15, p.y - 32}, {p.x + 20, p.y}};
      gfx.FillPoly(t1, 4, wall);
      gfx.FillPoly(t2, 4, wall);
      gfx.FillRect(p.x + 22, p.y - 40, 5.0f, 40.0f, hi);
      gfx.FillRect(p.x + 22, p.y - 34, 5.0f, 4.0f, Color::Hex(0xDC2626));
    }
    // Active Field Repair Crew Crane Truck & Progress Bar
    if (p.repairTimer > 0.0f) {
      float rx = p.x + 24.0f;
      gfx.FillRect(rx - 10, p.y - 7, 20, 6.5f, Color::Hex(0xD97706));
      gfx.Line(rx, p.y - 7, rx - 14, p.y - 22, Color::Hex(0xFBBF24), 2.0f);
      gfx.FillCircle(rx + 6, p.y - 8, 2.2f, std::sin(g.time * 16.0f) > 0 ? Color::Hex(0x38BDF8) : Color::Hex(0xFDE047));
      float prog = 1.0f - std::clamp(p.repairTimer / std::max(0.1f, p.repairMax), 0.0f, 1.0f);
      gfx.FillRect(p.x - 24, p.y - 46, 48, 5, Color::Hex(0x0F172A, 0.9f));
      gfx.FillRect(p.x - 24, p.y - 46, 48 * prog, 5, Color::Hex(0x38BDF8));
      gfx.DrawTextUTF8(Fmt1(p.repairTimer) + "c", p.x - 24, p.y - 58, 48, 12, 9.0f, Color::Hex(0x7DD3FC), FontStyle::MonoBold, TextAlign::Center);
    }
    // HP segment bar + name
    float segW = std::min(11.0f, 52.0f / std::max(2, p.maxHp));
    float gap = segW + 2.5f;
    float totW = (p.maxHp - 1) * gap;
    for (int h = 0; h < p.maxHp; ++h) {
      float sx = p.x - totW * 0.5f + h * gap - segW * 0.5f;
      Color hc = h < p.hp ? (p.hp == 1 ? Color::Hex(0xF59E0B) : (h >= 2 ? Color::Hex(0x38BDF8) : Color::Hex(0x10B981))) : Color::Hex(0x1E293B);
      gfx.FillRoundRect(sx, p.y + 5.0f, segW, 4.0f, 1.0f, hc);
    }
    gfx.DrawTextUTF8(GetStrings(g.lang).plants[p.id], p.x - 42.0f, p.y + 11.0f, 84.0f, 14.0f, 10.0f, alive ? Color::Hex(0xCBD5E1) : Color::Hex(0x475569), FontStyle::UiBold, TextAlign::Center);
  }

  void DrawTurret(const GameEngine& g, IGfx& gfx, const Turret& tr) {
    gfx.FillEllipse(tr.x, tr.y + 3.0f, 22.0f, 4.5f, Color::RGBA(2, 6, 14, 0.55f));
    Pt hull[4] = {{tr.x - 19, tr.y + 2}, {tr.x - 16, tr.y - 6}, {tr.x + 16, tr.y - 6}, {tr.x + 19, tr.y + 2}};
    gfx.FillPoly(hull, 4, Color::Hex(0x34403A));
    Pt tur[4] = {{tr.x - 11, tr.y - 6}, {tr.x - 8, tr.y - 15}, {tr.x + 8, tr.y - 15}, {tr.x + 12, tr.y - 6}};
    gfx.FillPoly(tur, 4, Color::Hex(0x4A5850));
    // Rotating search radar
    float dw = std::max(2.0f, std::fabs(std::cos(tr.radarAng)) * 9.0f);
    gfx.Line(tr.x - 3, tr.y - 15, tr.x - 3, tr.y - 22, Color::Hex(0x94A3B8), 1.4f);
    gfx.FillRect(tr.x - 3 - dw, tr.y - 24, dw * 2.0f, 2.5f, Color::Hex(0xCBD5E1));
    // Twin 35mm barrels
    gfx.PushTransform(tr.x, tr.y - 9.0f, tr.angle, 1.0f, 1.0f);
    float rec = tr.recoil * 0.65f;
    Color bCol = g.overheated ? Color::Hex(0xFB7185) : (g.upgCannon >= 4 ? Color::Hex(0xBAE6FD) : Color::Hex(0x94A3B8));
    gfx.FillRect(5.0f - rec, -4.0f, 20.0f, 2.2f, bCol);
    gfx.FillRect(5.0f - rec,  1.8f, 20.0f, 2.2f, bCol);
    if (tr.flash > 0.0f) {
      float fy = tr.barrelAlt == 0 ? -3.0f : 3.0f;
      gfx.FillRadialGlow(27.0f, fy, 18.0f, Color::Hex(0xFFFFFF), Color::Hex(0xFDE047, 0.85f), Color::Hex(0xEA580C, 0.0f));
    }
    gfx.PopTransform();
  }

  void DrawAutonomousAD(const GameEngine& g, IGfx& gfx) {
    auto drawBar = [&](float x, int ammo, int clp, float rld, float rldMax, const char* name, Color acc) {
      gfx.DrawTextUTF8(rld > 0.0f ? (std::string(name) + " " + Fmt1(rld) + "c") : (std::string(name) + " ×" + std::to_string(ammo)),
                       x - 32.0f, g.groundY + 12.0f, 64.0f, 12.0f, 8.0f, rld > 0.0f ? Color::Hex(0xFBBF24) : (ammo > 0 ? acc : Color::Hex(0xFB7185)),
                       FontStyle::MonoBold, TextAlign::Center);
      if (rld > 0.0f) {
        float p = 1.0f - std::clamp(rld / std::max(0.1f, rldMax), 0.0f, 1.0f);
        gfx.FillRect(x - 16.0f, g.groundY + 7.0f, 32.0f, 3.0f, Color::Hex(0x1E293B));
        gfx.FillRect(x - 16.0f, g.groundY + 7.0f, 32.0f * p, 3.0f, Color::Hex(0xF59E0B));
      } else {
        for (int c = 0; c < 3 && c < clp; ++c) gfx.FillRect(x - 8.0f + c * 6.0f, g.groundY + 7.0f, 4.0f, 2.5f, acc);
      }
    };
    // 0. MVG 12.7mm Pickups + Searchlights
    if (g.upgMvg > 0) {
      for (int s = 0; s < (g.upgMvg >= 2 ? 2 : 1); ++s) {
        float mx = g.playX(s == 0 ? 0.125f : 0.875f);
        float aim = (s == 0) ? g.mvgAimL : g.mvgAimR;
        if (g.ammoMvg > 0) {
          Pt beam[3] = {{mx, g.groundY - 10}, {mx + std::cos(aim - 0.11f) * 140.0f, g.groundY - 10 + std::sin(aim - 0.11f) * 140.0f}, {mx + std::cos(aim + 0.11f) * 140.0f, g.groundY - 10 + std::sin(aim + 0.11f) * 140.0f}};
          gfx.FillPoly(beam, 3, Color::RGBA(254, 249, 195, 0.12f));
        }
        gfx.FillRect(mx - 12, g.groundY - 6, 24, 6, Color::Hex(0x313B32));
        gfx.Line(mx, g.groundY - 9, mx + std::cos(aim) * 14.0f, g.groundY - 9 + std::sin(aim) * 14.0f, Color::Hex(0xCBD5E1), 2.0f);
        gfx.DrawTextUTF8("МВГ ×" + std::to_string(g.ammoMvg), mx - 28, g.groundY + 12, 56, 12, 8.0f, g.ammoMvg > 0 ? Color::Hex(0xFDE68A) : Color::Hex(0xFB7185), FontStyle::MonoBold, TextAlign::Center);
      }
    }
    // 1. MANPADS Stinger
    if (g.upgManpads > 0) {
      for (int s = 0; s < (g.upgManpads >= 2 ? 2 : 1); ++s) {
        float px = g.playX(s == 0 ? 0.075f : 0.925f);
        gfx.FillRect(px - 11, g.groundY - 6, 22, 6, Color::Hex(0x263029));
        gfx.Line(px - 3, g.groundY - 10, px + (s == 0 ? 8 : -8), g.groundY - (g.reload[1] > 0 ? 11.0f : 18.0f), g.reload[1] > 0 ? Color::Hex(0xFBBF24) : Color::Hex(0xA3A893), 2.2f);
        drawBar(px, g.ammoManpads, g.clip[1], g.reload[1], g.reloadMax[1], "ПЗРК", Color::Hex(0x86EFAC));
      }
    }
    // 2. IRIS-T SLM Vertical Launcher (tilts during canister reload!)
    if (g.upgIrisT > 0) {
      float ix = g.playX(0.265f);
      gfx.FillRect(ix - 18, g.groundY - 7, 36, 7, Color::Hex(0x2D3832));
      float tilt = g.reload[2] > 0.0f ? -0.82f : 0.0f;
      gfx.PushTransform(ix - 6, g.groundY - 7, tilt, 1.0f, 1.0f);
      gfx.FillRect(-6, -19, 14, 19, Color::Hex(0x3B4758));
      gfx.StrokeRect(-6, -19, 14, 19, g.reload[2] > 0 ? Color::Hex(0xF59E0B) : Color::Hex(0x7DD3FC), 1.0f);
      gfx.PopTransform();
      drawBar(ix, g.ammoIrisT, g.clip[2], g.reload[2], g.reloadMax[2], "IRIS-T", Color::Hex(0x7DD3FC));
    }
    // 3. NASAMS AMRAAM 6-cell Launcher (lowers horizontal during reload!)
    if (g.upgNasams > 0) {
      float nx = g.playX(0.735f);
      gfx.FillRect(nx - 16, g.groundY - 6, 32, 6, Color::Hex(0x2B352E));
      float tilt = g.reload[3] > 0.0f ? -0.05f : -0.48f;
      gfx.PushTransform(nx, g.groundY - 8, tilt, 1.0f, 1.0f);
      gfx.FillRect(-11, -9, 22, 10, Color::Hex(0x364239));
      gfx.StrokeRect(-11, -9, 22, 10, g.reload[3] > 0 ? Color::Hex(0xF59E0B) : Color::Hex(0xFBBF24), 1.0f);
      gfx.PopTransform();
      drawBar(nx, g.ammoNasams, g.clip[3], g.reload[3], g.reloadMax[3], "NASAMS", Color::Hex(0xFDE68A));
    }
  }

  void DrawInterceptor(IGfx& gfx, float x, float y, float vx, float vy, Color acc, float sc) {
    float ang = std::atan2(vy, vx);
    gfx.PushTransform(x, y, ang, sc, sc);
    gfx.FillRadialGlow(-10.0f, 0.0f, 11.0f, Color::Hex(0xFFFFFF), acc.WithA(0.85f), acc.WithA(0.0f));
    Pt body[5] = {{11, 0}, {6, -2}, {-9, -2}, {-9, 2}, {6, 2}};
    gfx.FillPoly(body, 5, Color::Hex(0xF8FAFC));
    gfx.PopTransform();
  }

  void DrawEnemy(const GameEngine& g, IGfx& gfx, const GameEngine::EnemyWrap& e) {
    float df = std::clamp((e.y + 22.0f) / std::max(1.0f, g.groundY), 0.0f, 1.0f);
    float zs = (0.70f + 0.52f * std::pow(df, 0.85f)) * g.entityScale;

    if (e.trail.size() > 1) {
      Color trC = e.kind == EnemyKind::Kinzhal ? Color::RGBA(56, 189, 248, 0.82f)
                : (e.kind == EnemyKind::Ballistic ? Color::RGBA(251, 146, 60, 0.72f)
                : (e.kind == EnemyKind::Fab3000 ? Color::RGBA(251, 191, 36, 0.52f)
                : Color::RGBA(148, 163, 184, 0.28f)));
      gfx.StrokePoly(e.trail.data(), (int)e.trail.size(), trC, e.kind == EnemyKind::Kinzhal || e.kind == EnemyKind::Ballistic ? 2.8f : 1.5f, false);
    }

    // ZALA Scout downward amber scanning laser cone!
    if (e.kind == EnemyKind::Scout) {
      float sw = std::sin(g.time * 2.8f + e.phase) * 32.0f;
      Pt cone[3] = {{e.x, e.y + 4.0f}, {e.x - 42.0f + sw, g.groundY}, {e.x + 42.0f + sw, g.groundY}};
      gfx.FillPoly(cone, 3, Color::RGBA(250, 204, 21, 0.08f));
      gfx.Line(e.x, e.y + 4.0f, e.x + sw, g.groundY, Color::RGBA(250, 204, 21, 0.28f), 1.0f);
    }

    float ang = (e.kind == EnemyKind::Scout) ? 0.0f : (std::atan2(e.vy, e.vx) - 1.570796f);
    gfx.PushTransform(e.x, e.y, ang, zs, zs);
    bool flash = e.hitFlash > 0.0f;

    if (e.kind == EnemyKind::Kinzhal) {
      gfx.FillRadialGlow(0.0f, 18.0f, 22.0f, Color::Hex(0xFFFFFF), Color::Hex(0x38BDF8, 0.88f), Color::Hex(0x0EA5E9, 0.0f));
      Pt body[5] = {{0, 26}, {4.5f, 5}, {4.2f, -19}, {-4.2f, -19}, {-4.5f, 5}};
      gfx.FillPoly(body, 5, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0xE0F2FE));
      Pt finL[3] = {{-4, -12}, {-10, -20}, {-4, -19}};
      Pt finR[3] = {{4, -12}, {10, -20}, {4, -19}};
      gfx.FillPoly(finL, 3, Color::Hex(0x38BDF8));
      gfx.FillPoly(finR, 3, Color::Hex(0x38BDF8));
    } else if (e.kind == EnemyKind::Ballistic) {
      gfx.FillRadialGlow(0.0f, 17.0f, 19.0f, Color::Hex(0xFFFFFF), Color::Hex(0xFB923C, 0.82f), Color::Hex(0xEF4444, 0.0f));
      Pt body[5] = {{0, 24}, {5, 6}, {4.5f, -18}, {-4.5f, -18}, {-5, 6}};
      gfx.FillPoly(body, 5, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0xF1F5F9));
      Pt fin[4] = {{-10, -18}, {10, -18}, {5, -12}, {-5, -12}};
      gfx.FillPoly(fin, 4, Color::Hex(0x64748B));
    } else if (e.kind == EnemyKind::Fab3000) {
      // Massive 3-ton FAB-3000 UMPK glide bomb
      Pt wing[4] = {{-24, -2}, {24, -2}, {20, 4}, {-20, 4}};
      gfx.FillPoly(wing, 4, Color::Hex(0xCBD5E1));
      Pt body[6] = {{0, 20}, {7, 10}, {6.5f, -16}, {-6.5f, -16}, {-7, 10}, {0, 20}};
      gfx.FillPoly(body, 6, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0x5B6656));
      gfx.FillRect(-6.5f, 4.0f, 13.0f, 3.0f, Color::Hex(0xEAB308));
      gfx.FillRect(-6.5f, 8.0f, 13.0f, 2.5f, Color::Hex(0xEF4444));
    } else if (e.kind == EnemyKind::Kab) {
      Pt wing[4] = {{-17, -1}, {17, -1}, {14, 3}, {-14, 3}};
      gfx.FillPoly(wing, 4, Color::Hex(0xCBD5E1));
      Pt body[5] = {{0, 15}, {4.5f, 6}, {4.0f, -13}, {-4.0f, -13}, {-4.5f, 6}};
      gfx.FillPoly(body, 5, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0x7C8777));
      gfx.FillRect(-4.0f, 4.0f, 8.0f, 2.2f, Color::Hex(0xEAB308));
    } else if (e.kind == EnemyKind::Scout) {
      gfx.PushTransform(0.0f, 0.0f, 0.0f, (float)e.dir, 1.0f);
      Pt wing[6] = {{14, 0}, {-8, -12}, {-12, -10}, {-4, 0}, {-12, 10}, {-8, 12}};
      gfx.FillPoly(wing, 6, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0xE2E8F0));
      gfx.FillCircle(4.0f, 1.5f, 2.6f, Color::Hex(0x1E293B));
      gfx.FillCircle(5.0f, 2.0f, 1.3f, Color::Hex(0xFACC15));
      gfx.PopTransform();
    } else if (e.kind == EnemyKind::Banderol) {
      float unfold = std::min(1.0f, e.age * 1.4f);
      gfx.FillRect(-16.0f * unfold, -2.0f, 32.0f * unfold, 3.0f, Color::Hex(0xCBD5E1));
      Pt body[5] = {{0, 15}, {3.2f, 5}, {2.8f, -14}, {-2.8f, -14}, {-3.2f, 5}};
      gfx.FillPoly(body, 5, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0x94A3B8));
      gfx.FillRect(-3.0f, 4.0f, 6.0f, 2.0f, Color::Hex(0xF97316));
      gfx.FillRadialGlow(0.0f, -16.0f, 8.0f, Color::Hex(0xFFFFFF), Color::Hex(0x38BDF8, 0.85f), Color::Hex(0x38BDF8, 0.0f));
    } else if (e.kind == EnemyKind::Geran5) {
      Pt wing[6] = {{-16, -2}, {0, 6}, {16, -2}, {14, -5}, {0, 1}, {-14, -5}};
      gfx.FillPoly(wing, 6, Color::Hex(0x64748B));
      Pt body[5] = {{0, 16}, {3.8f, 4}, {3.2f, -13}, {-3.2f, -13}, {-3.8f, 4}};
      gfx.FillPoly(body, 5, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0x475569));
      gfx.FillRadialGlow(0.0f, -15.0f, 9.0f, Color::Hex(0xFFFFFF), Color::Hex(0xF97316, 0.85f), Color::Hex(0xEA580C, 0.0f));
    } else if (e.kind == EnemyKind::Missile) {
      Pt wing[4] = {{-14, -2}, {14, -2}, {9, 3}, {-9, 3}};
      gfx.FillPoly(wing, 4, Color::Hex(0x94A3B8));
      Pt body[5] = {{0, 17}, {3.6f, 7}, {3.4f, -14}, {-3.4f, -14}, {-3.6f, 7}};
      gfx.FillPoly(body, 5, flash ? Color::Hex(0xFFFFFF) : Color::Hex(0xE2E8F0));
      gfx.FillRect(-3.4f, 6.0f, 6.8f, 2.0f, Color::Hex(0xDC2626));
      gfx.FillRadialGlow(0.0f, -16.0f, 9.0f, Color::Hex(0xFFFFFF), Color::Hex(0xFB923C, 0.85f), Color::Hex(0xEA580C, 0.0f));
    } else if (e.kind == EnemyKind::Decoy) {
      Pt dPts[4] = {{0, 13}, {12, -8}, {0, -4}, {-12, -8}};
      gfx.StrokePoly(dPts, 4, Color::RGBA(196, 181, 253, 0.72f), 1.4f, true);
      gfx.DrawTextUTF8("?", -8.0f, -6.0f, 16.0f, 14.0f, 11.0f, Color::Hex(0xE9D5FF), FontStyle::MonoBold, TextAlign::Center);
    } else {
      // Shahed-136 / Shahed-238 Jet / Heavy UAV delta-wing
      float sc = (e.kind == EnemyKind::Heavy) ? 1.28f : 1.0f;
      Pt delta[7] = {{0, 15 * sc}, {14 * sc, -9 * sc}, {12 * sc, -12 * sc}, {4 * sc, -8 * sc}, {-4 * sc, -8 * sc}, {-12 * sc, -12 * sc}, {-14 * sc, -9 * sc}};
      Color bc = flash ? Color::Hex(0xFFFFFF)
               : (e.kind == EnemyKind::Heavy ? Color::Hex(0xA3A893) : (e.kind == EnemyKind::Jet ? Color::Hex(0xCBD5E1) : Color::Hex(0x94A3B8)));
      gfx.FillPoly(delta, 7, bc);
      gfx.StrokePoly(delta, 7, e.kind == EnemyKind::Heavy ? Color::Hex(0xF59E0B) : Color::Hex(0x1E293B), 1.0f, true);
      if (e.kind == EnemyKind::Jet) {
        gfx.FillRadialGlow(0.0f, -12.0f, 9.0f, Color::Hex(0xFFFFFF), Color::Hex(0xF59E0B, 0.85f), Color::Hex(0xEA580C, 0.0f));
      } else {
        gfx.StrokeEllipse(0.0f, -10.0f * sc, 5.5f * sc, 1.8f, Color::RGBA(226, 232, 240, 0.75f), 1.2f);
      }
    }
    gfx.PopTransform();

    // Multi-HP bar above armored threats (FAB-3000 / Kinzhal / Ballistic / Heavy / KAB / Scout / Geran-5)
    if (e.maxHp > 1) {
      float bw = (e.kind == EnemyKind::Fab3000) ? 34.0f : 22.0f;
      float by = e.y - e.radius * zs - 9.0f;
      gfx.FillRect(e.x - bw * 0.5f, by, bw, 4.0f, Color::Hex(0x0F172A, 0.85f));
      float f = std::clamp((float)e.hp / (float)e.maxHp, 0.0f, 1.0f);
      gfx.FillRect(e.x - bw * 0.5f, by, bw * f, 4.0f, e.kind == EnemyKind::Fab3000 ? Color::Hex(0xF97316) : Color::Hex(0xFBBF24));
    }
  }

  void DrawPcCrosshair(const GameEngine& g, IGfx& gfx) {
    float cx = g.pointerX, cy = g.pointerY;
    Color col = g.overheated ? Color::Hex(0xF43F5E) : (g.ammoGepard <= 0 ? Color::Hex(0xFB7185) : Color::Hex(0x38BDF8, 0.92f));
    float r = 13.0f + g.heat * 0.06f;
    gfx.StrokeCircle(cx, cy, r, col.WithA(0.75f), 1.3f);
    gfx.Line(cx - r - 6.0f, cy, cx - r + 4.0f, cy, col, 1.5f);
    gfx.Line(cx + r - 4.0f, cy, cx + r + 6.0f, cy, col, 1.5f);
    gfx.Line(cx, cy - r - 6.0f, cx, cy - r + 4.0f, col, 1.5f);
    gfx.Line(cx, cy + r - 4.0f, cx, cy + r + 6.0f, col, 1.5f);
    gfx.FillCircle(cx, cy, 1.8f, Color::Hex(0xFDE047));
  }

  void DrawCombatHud(const GameEngine& g, IGfx& gfx) {
    const auto& T = GetStrings(g.lang);
    const float hudL = g.playL, hudR = g.playR, hudW = g.playW;
    const float topY = 10.0f;

    auto drawPill = [&](float x, float w, const char* lbl, const std::string& val, Color topCol, Color valCol) {
      gfx.FillRect(x, topY, w, 38.0f, Color::RGBA(9, 13, 19, 0.88f));
      gfx.StrokeRect(x, topY, w, 38.0f, Color::RGBA(148, 163, 184, 0.28f), 1.0f);
      gfx.FillRect(x, topY, w, 2.5f, topCol);
      gfx.DrawTextUTF8(lbl, x + 6.0f, topY + 4.0f, w - 12.0f, 11.0f, 8.0f, Color::Hex(0x8B95A3), FontStyle::MonoBold, TextAlign::Left);
      gfx.DrawTextUTF8(val, x + 6.0f, topY + 16.0f, w - 12.0f, 18.0f, 13.5f, valCol, FontStyle::MonoBold, TextAlign::Left);
    };

    // Left HUD group: Score, Wave, Targets, Combo
    float lx = hudL;
    drawPill(lx, 78.0f, T.score, FmtInt(g.score), Color::RGBA(148, 163, 184, 0.45f), Color::Hex(0xEEF1EC)); lx += 83.0f;
    drawPill(lx, 62.0f, T.wave, std::to_string(g.wave) + (g.hardcore ? " HC" : ""), g.waveBoss ? Color::Hex(0xF43F5E) : Color::RGBA(148, 163, 184, 0.45f), Color::Hex(0xEEF1EC)); lx += 67.0f;
    drawPill(lx, 56.0f, T.rem, std::to_string(g.ActiveThreatsRemaining()), Color::Hex(0xE11D48, 0.78f), Color::Hex(0xFDA4AF)); lx += 61.0f;
    drawPill(lx, 58.0f, "COMBO", "×" + std::to_string(g.combo), Color::Hex(0xD97706), Color::Hex(0xF59E0B));

    // Right HUD group: Budget, Grid, Optics, Fullscreen, Sound, Pause
    float rx = hudR;
    auto drawIconBtn = [&](float w, const std::string& lbl, Color border, Color bg, Color fg, UiAction act) {
      rx -= w;
      Rect r{rx, topY, w, 38.0f};
      bool hov = r.Contains(g.pointerX, g.pointerY);
      gfx.FillRect(r.x, r.y, r.w, r.h, hov ? Color::RGBA(24, 34, 48, 0.96f) : bg);
      gfx.StrokeRect(r.x, r.y, r.w, r.h, hov ? Color::Hex(0xCBD5E1) : border, 1.2f);
      gfx.DrawTextUTF8(lbl, r.x, r.y, r.w, r.h, 10.5f, fg, FontStyle::MonoBold, TextAlign::Center, true);
      AddHit(r, act);
      rx -= 5.0f;
    };
    drawIconBtn(38.0f, "II", Color::RGBA(148, 163, 184, 0.35f), Color::RGBA(9, 13, 19, 0.88f), Color::Hex(0xEEF1EC), UiAction::TogglePause);
    bool isMuted = g.audio && g.audio->muted.load();
    drawIconBtn(38.0f, isMuted ? "MUTE" : "SFX", isMuted ? Color::Hex(0xF43F5E) : Color::RGBA(148, 163, 184, 0.35f), Color::RGBA(9, 13, 19, 0.88f), isMuted ? Color::Hex(0xFDA4AF) : Color::Hex(0xEEF1EC), UiAction::ToggleMute);
    drawIconBtn(38.0f, g.isFullscreen ? "WIN" : "F11", Color::RGBA(148, 163, 184, 0.35f), Color::RGBA(9, 13, 19, 0.88f), Color::Hex(0x7DD3FC), UiAction::ToggleFullscreen);
    const char* optLbl = g.optics == OpticsMode::Nvg ? T.optNvg : (g.optics == OpticsMode::Flir ? T.optFlir : T.optVis);
    Color optBdr = g.optics == OpticsMode::Nvg ? Color::Hex(0x22C55E) : (g.optics == OpticsMode::Flir ? Color::Hex(0xF8FAFC) : Color::RGBA(148, 163, 184, 0.35f));
    drawIconBtn(44.0f, optLbl, optBdr, Color::RGBA(9, 13, 19, 0.90f), g.optics == OpticsMode::Nvg ? Color::Hex(0x4ADE80) : Color::Hex(0xF8FAFC), UiAction::CycleOptics);

    int gPct = g.GridPct();
    Color gCol = gPct > 65 ? Color::Hex(0x4ADE80) : (gPct > 30 ? Color::Hex(0xF59E0B) : Color::Hex(0xFB7185));
    rx -= 62.0f; drawPill(rx, 62.0f, T.grid, std::to_string(gPct) + "%", gCol, gCol); rx -= 5.0f;
    rx -= 88.0f; drawPill(rx, 88.0f, T.uah, FmtInt(g.uah) + " ₴", Color::Hex(0x22C55E), Color::Hex(0x4ADE80));

    // Weather / Time-of-day badge under right HUD
    std::string envStr = std::string(T.times[g.TimeIndex()]) + " · " + T.weathers[static_cast<int>(g.weather)];
    gfx.FillRect(hudR - 134.0f, 52.0f, 134.0f, 18.0f, Color::RGBA(9, 13, 19, 0.78f));
    gfx.FillRect(hudR - 2.0f, 52.0f, 2.0f, 18.0f, g.weather == WeatherMode::Storm ? Color::Hex(0xF43F5E) : Color::Hex(0x7DD3FC));
    gfx.DrawTextUTF8(envStr, hudR - 130.0f, 52.0f, 124.0f, 18.0f, 8.5f, Color::Hex(0xCBD5E1), FontStyle::MonoBold, TextAlign::Right, true);

    // Compact Alert Ticker (Kinzhal / FAB-3000 / Ballistic / KAB / ZALA)
    float ay = 52.0f;
    auto drawChip = [&](const std::string& msg, Color bdr, Color bg, Color fg) {
      float cw = std::min(hudW - 40.0f, 360.0f);
      float cx = g.W * 0.5f - cw * 0.5f;
      gfx.FillRect(cx, ay, cw, 20.0f, bg);
      gfx.StrokeRect(cx, ay, cw, 20.0f, bdr, 1.1f);
      gfx.FillRect(cx, ay, 3.0f, 20.0f, bdr);
      gfx.DrawTextUTF8(msg, cx + 8.0f, ay, cw - 16.0f, 20.0f, 9.5f, fg, FontStyle::MonoBold, TextAlign::Center, true);
      ay += 23.0f;
    };
    float minKinz = 1e9f, minFab = 1e9f, minBall = 1e9f, minKab = 1e9f;
    for (const auto& wn : g.warnings) {
      if (wn.kind == EnemyKind::Kinzhal) minKinz = std::min(minKinz, wn.timer);
      else if (wn.kind == EnemyKind::Fab3000) minFab = std::min(minFab, wn.timer);
      else if (wn.kind == EnemyKind::Ballistic) minBall = std::min(minBall, wn.timer);
      else if (wn.kind == EnemyKind::Kab) minKab = std::min(minKab, wn.timer);
    }
    if (minKinz < 999.0f) drawChip(std::string(T.kinzhalAlert) + "  " + std::to_string((int)std::ceil(minKinz)) + "c", Color::Hex(0x38BDF8), Color::RGBA(36, 8, 30, 0.92f), Color::Hex(0xE0F2FE));
    if (minFab  < 999.0f) drawChip(std::string(T.fab3000Alert) + "  " + std::to_string((int)std::ceil(minFab)) + "c", Color::Hex(0xF97316), Color::RGBA(56, 12, 12, 0.92f), Color::Hex(0xFEF08A));
    if (minBall < 999.0f) drawChip(std::string(T.ballisticAlert) + "  " + std::to_string((int)std::ceil(minBall)) + "c", Color::Hex(0xF43F5E), Color::RGBA(32, 6, 14, 0.88f), Color::Hex(0xFFE4E6));
    if (minKab  < 999.0f) drawChip(std::string(T.kabAlert) + "  " + std::to_string((int)std::ceil(minKab)) + "c", Color::Hex(0xF59E0B), Color::RGBA(32, 20, 6, 0.84f), Color::Hex(0xFEF3C7));
    for (const auto& e : g.enemies) {
      if (e.kind == EnemyKind::Scout) { drawChip(T.scoutAlert, Color::Hex(0xEAB308), Color::RGBA(26, 22, 6, 0.86f), Color::Hex(0xFDE68A)); break; }
    }

    // Wave banner & Mission toast
    if (g.waveToastTimer > 0.0f) {
      float a = std::min(1.0f, g.waveToastTimer);
      gfx.DrawTextUTF8(g.waveToastMain, g.W * 0.5f - 280.0f, g.H * 0.16f, 560.0f, 28.0f, 21.0f, (g.waveBoss ? Color::Hex(0xFDA4AF) : Color::Hex(0xF4F5F0)).WithA(a), FontStyle::Title, TextAlign::Center);
      gfx.DrawTextUTF8(g.waveToastSub, g.W * 0.5f - 300.0f, g.H * 0.16f + 28.0f, 600.0f, 18.0f, 10.5f, Color::Hex(0xFBBF24, a), FontStyle::MonoBold, TextAlign::Center);
    }
    if (g.missionToastTimer > 0.0f) {
      float tw = 340.0f, tx = g.W * 0.5f - tw * 0.5f;
      gfx.FillRect(tx, 78.0f, tw, 24.0f, Color::RGBA(6, 28, 16, 0.94f));
      gfx.StrokeRect(tx, 78.0f, tw, 24.0f, Color::Hex(0x4ADE80), 1.2f);
      gfx.DrawTextUTF8(g.missionToastText, tx + 8.0f, 78.0f, tw - 16.0f, 24.0f, 10.0f, Color::Hex(0xFEF08A), FontStyle::MonoBold, TextAlign::Center, true);
    }

    // Floating Quick Actions above right Bottom HUD: EW Dome [E] + Manual SAM Reload [R]
    float qx = hudR, qy = g.H - 86.0f;
    if (g.upgEw > 0) {
      float bw = 132.0f; qx -= bw;
      Rect r{qx, qy, bw, 24.0f};
      bool act = g.ewActive > 0.0f, ready = !act && g.ewCooldown <= 0.0f;
      std::string lbl = act ? (std::string(T.ewActive) + " " + Fmt1(g.ewActive) + "c")
                            : (ready ? std::string(T.ewBtn) : ("РЭБ " + std::to_string((int)std::ceil(g.ewCooldown)) + "c"));
      gfx.FillRect(r.x, r.y, r.w, r.h, act ? Color::RGBA(6, 36, 20, 0.94f) : (ready ? Color::RGBA(36, 14, 58, 0.94f) : Color::RGBA(10, 14, 22, 0.85f)));
      gfx.StrokeRect(r.x, r.y, r.w, r.h, act ? Color::Hex(0x4ADE80) : (ready ? Color::Hex(0xA855F7) : Color::RGBA(100, 116, 139, 0.5f)), 1.2f);
      gfx.DrawTextUTF8(lbl, r.x, r.y, r.w, r.h, 9.5f, act ? Color::Hex(0xBBF7D0) : (ready ? Color::Hex(0xE9D5FF) : Color::Hex(0x64748B)), FontStyle::MonoBold, TextAlign::Center, true);
      if (ready) AddHit(r, UiAction::ActivateEw);
      qx -= 8.0f;
    }
    if (g.CanManualReloadAnySam()) {
      float bw = 128.0f; qx -= bw;
      Rect r{qx, qy, bw, 24.0f};
      gfx.FillRect(r.x, r.y, r.w, r.h, Color::RGBA(36, 24, 6, 0.92f));
      gfx.StrokeRect(r.x, r.y, r.w, r.h, Color::Hex(0xF59E0B), 1.2f);
      gfx.DrawTextUTF8(T.reloadAllSam, r.x, r.y, r.w, r.h, 9.5f, Color::Hex(0xFDE68A), FontStyle::MonoBold, TextAlign::Center, true);
      AddHit(r, UiAction::ManualReload);
    }

    // Bottom Tactical Control Bar (Heat/35mm, Arsenal [B], Patriot [SPC/ПКМ])
    float botY = g.H - 54.0f;
    // Left: Gepard 35mm Heat + Shells
    Rect heatR{hudL, botY, 232.0f, 44.0f};
    gfx.FillRect(heatR.x, heatR.y, heatR.w, heatR.h, g.overheated ? Color::RGBA(36, 10, 18, 0.92f) : Color::RGBA(9, 13, 19, 0.88f));
    gfx.StrokeRect(heatR.x, heatR.y, heatR.w, heatR.h, g.overheated ? Color::Hex(0xE11D48) : (g.ammoGepard <= 0 ? Color::Hex(0xE11D48) : Color::RGBA(148, 163, 184, 0.28f)), 1.1f);
    gfx.DrawTextUTF8(g.overheated ? T.overheat : T.heat, heatR.x + 8, heatR.y + 6, 100, 14, 9.5f, g.overheated ? Color::Hex(0xFDA4AF) : Color::Hex(0x8B95A3), FontStyle::MonoBold, TextAlign::Left);
    gfx.DrawTextUTF8("35ММ: " + std::to_string(g.ammoGepard) + " · " + std::to_string((int)g.heat) + "%", heatR.x + 90, heatR.y + 6, 134, 14, 10.0f, g.ammoGepard <= 10 ? Color::Hex(0xFB7185) : Color::Hex(0x4ADE80), FontStyle::MonoBold, TextAlign::Right);
    gfx.FillRect(heatR.x + 8, heatR.y + 28, heatR.w - 16, 7.0f, Color::Hex(0x0F172A));
    gfx.FillRect(heatR.x + 8, heatR.y + 28, (heatR.w - 16) * std::clamp(g.heat / 100.0f, 0.0f, 1.0f), 7.0f, g.heat > 75.0f ? Color::Hex(0xE11D48) : Color::Hex(0xF59E0B));

    // Center: Arsenal Button [B]
    bool canBuy = g.CanAffordAnything();
    Rect shopR{g.W * 0.5f - 78.0f, botY, 156.0f, 44.0f};
    gfx.FillRect(shopR.x, shopR.y, shopR.w, shopR.h, canBuy ? Color::RGBA(26, 20, 8, 0.94f) : Color::RGBA(8, 17, 14, 0.92f));
    gfx.StrokeRect(shopR.x, shopR.y, shopR.w, shopR.h, canBuy ? Color::Hex(0xF59E0B) : Color::Hex(0x22C55E), 1.4f);
    gfx.FillRect(shopR.x, shopR.y, shopR.w, 2.5f, canBuy ? Color::Hex(0xFBBF24) : Color::Hex(0x22C55E));
    gfx.DrawTextUTF8(std::string(T.arsenal) + " [B]", shopR.x, shopR.y + 5, shopR.w, 14, 10.0f, canBuy ? Color::Hex(0xFDE68A) : Color::Hex(0x86EFAC), FontStyle::MonoBold, TextAlign::Center);
    gfx.DrawTextUTF8(FmtInt(g.uah) + " ₴", shopR.x, shopR.y + 21, shopR.w, 18, 13.5f, Color::Hex(0xF8FAFC), FontStyle::MonoBold, TextAlign::Center);
    AddHit(shopR, UiAction::ToggleShop);

    // Right: Patriot Salvo Button [SPC / ПКМ]
    Rect patR{hudR - 210.0f, botY, 210.0f, 44.0f};
    bool pRld = g.reload[0] > 0.0f;
    bool pReady = !pRld && g.patriotCharge >= 100.0f && g.ammoPatriot > 0 && g.clip[0] > 0;
    Color pBg = pReady ? Color::Hex(0xD97706) : (pRld ? Color::RGBA(36, 22, 6, 0.92f) : (g.ammoPatriot <= 0 ? Color::RGBA(32, 8, 16, 0.92f) : Color::RGBA(9, 13, 19, 0.88f)));
    Color pBdr = pReady ? Color::Hex(0xFDE047) : (pRld ? Color::Hex(0xF59E0B) : (g.ammoPatriot <= 0 ? Color::Hex(0xE11D48) : Color::RGBA(148, 163, 184, 0.32f)));
    gfx.FillRect(patR.x, patR.y, patR.w, patR.h, pBg);
    gfx.StrokeRect(patR.x, patR.y, patR.w, patR.h, pBdr, 1.3f);
    std::string pTxt = pRld ? (std::string(T.patriot) + " " + T.reloadShort + " " + Fmt1(g.reload[0]) + "c")
                            : (pReady ? (std::string(T.patriot) + " " + T.ready + " [SPC]")
                                      : (std::string(T.patriot) + " " + std::to_string((int)g.patriotCharge) + "% · ×" + std::to_string(g.ammoPatriot)));
    gfx.DrawTextUTF8(pTxt, patR.x + 6, patR.y + 6, patR.w - 12, 16, 10.0f, pReady ? Color::Hex(0x090D13) : (pRld ? Color::Hex(0xFDE68A) : Color::Hex(0xEEF1EC)), FontStyle::MonoBold, TextAlign::Center);
    float pFrac = pRld ? (1.0f - std::clamp(g.reload[0] / std::max(0.1f, g.reloadMax[0]), 0.0f, 1.0f)) : std::clamp(g.patriotCharge / 100.0f, 0.0f, 1.0f);
    gfx.FillRect(patR.x + 10, patR.y + 29, patR.w - 20, 6.0f, pReady ? Color::RGBA(9, 13, 19, 0.4f) : Color::Hex(0x0F172A));
    gfx.FillRect(patR.x + 10, patR.y + 29, (patR.w - 20) * pFrac, 6.0f, pReady ? Color::Hex(0x090D13) : (pRld ? Color::Hex(0xF59E0B) : Color::Hex(0x94A3B8)));
    AddHit(patR, UiAction::FirePatriot);
  }

  void DrawStartScreen(const GameEngine& g, IGfx& gfx) {
    const auto& T = GetStrings(g.lang);
    gfx.FillRect(0, 0, g.W, g.H, Color::RGBA(4, 7, 12, 0.56f));

    float cw = std::min(g.W - 48.0f, 920.0f);
    float cx = (g.W - cw) * 0.5f;

    // Top telemetry bar + Language & Fullscreen switches
    gfx.Line(cx, 44.0f, cx + cw, 44.0f, Color::RGBA(148, 163, 184, 0.25f), 1.0f);
    gfx.FillCircle(cx + 6.0f, 28.0f, 3.5f, Color::Hex(0xEF4444));
    gfx.DrawTextUTF8(T.sectorBar, cx + 18.0f, 20.0f, 380.0f, 18.0f, 10.5f, Color::Hex(0xCBD5E1, 0.85f), FontStyle::MonoBold, TextAlign::Left);

    Rect langR{cx + cw - 144.0f, 14.0f, 66.0f, 24.0f};
    gfx.FillRect(langR.x, langR.y, langR.w, langR.h, Color::RGBA(14, 20, 29, 0.9f));
    gfx.StrokeRect(langR.x, langR.y, langR.w, langR.h, Color::Hex(0xF59E0B, 0.65f), 1.0f);
    gfx.DrawTextUTF8(std::string("LANG: ") + T.code, langR.x, langR.y, langR.w, langR.h, 9.5f, Color::Hex(0xFDE68A), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(langR, UiAction::CycleLang);

    Rect fsR{cx + cw - 72.0f, 14.0f, 72.0f, 24.0f};
    gfx.FillRect(fsR.x, fsR.y, fsR.w, fsR.h, Color::RGBA(14, 20, 29, 0.9f));
    gfx.StrokeRect(fsR.x, fsR.y, fsR.w, fsR.h, Color::Hex(0x38BDF8, 0.65f), 1.0f);
    gfx.DrawTextUTF8(g.isFullscreen ? "WINDOW" : "F11 FULL", fsR.x, fsR.y, fsR.w, fsR.h, 9.5f, Color::Hex(0x7DD3FC), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(fsR, UiAction::ToggleFullscreen);

    // 2-Column Side-by-Side PC Command Console
    float midY = g.H * 0.48f;
    float leftW = cw * 0.47f;
    float rightW = cw * 0.49f;
    float rx = cx + cw - rightW;

    // Left Hero Block
    float hy = midY - 125.0f;
    gfx.DrawTextUTF8(T.heroKicker, cx, hy, leftW, 16.0f, 10.5f, Color::Hex(0xF59E0B), FontStyle::MonoBold, TextAlign::Left);
    gfx.DrawTextUTF8(T.title, cx, hy + 20.0f, leftW, 48.0f, 36.0f, Color::Hex(0xF4F5F0), FontStyle::Title, TextAlign::Left);
    gfx.Line(cx, hy + 72.0f, cx + 220.0f, hy + 72.0f, Color::RGBA(203, 213, 225, 0.35f), 1.0f);
    gfx.DrawTextUTF8(T.startBrief, cx, hy + 82.0f, leftW, 38.0f, 11.0f, Color::Hex(0xCBD5E1, 0.88f), FontStyle::Ui, TextAlign::Left);

    // Mode Toggle (Standard vs Hardcore Night Storm x1.5)
    Rect mNorm{cx, hy + 132.0f, 124.0f, 30.0f};
    Rect mHc{cx + 130.0f, hy + 132.0f, 200.0f, 30.0f};
    gfx.FillRect(mNorm.x, mNorm.y, mNorm.w, mNorm.h, !g.selectedHardcore ? Color::RGBA(217, 119, 6, 0.28f) : Color::RGBA(8, 12, 18, 0.82f));
    gfx.StrokeRect(mNorm.x, mNorm.y, mNorm.w, mNorm.h, !g.selectedHardcore ? Color::Hex(0xF59E0B) : Color::RGBA(148, 163, 184, 0.3f), 1.2f);
    gfx.DrawTextUTF8(T.modeNormal, mNorm.x, mNorm.y, mNorm.w, mNorm.h, 10.5f, !g.selectedHardcore ? Color::Hex(0xF8FAFC) : Color::Hex(0x8B95A3), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(mNorm, UiAction::SetModeNormal);

    gfx.FillRect(mHc.x, mHc.y, mHc.w, mHc.h, g.selectedHardcore ? Color::RGBA(190, 18, 60, 0.38f) : Color::RGBA(8, 12, 18, 0.82f));
    gfx.StrokeRect(mHc.x, mHc.y, mHc.w, mHc.h, g.selectedHardcore ? Color::Hex(0xF43F5E) : Color::RGBA(148, 163, 184, 0.3f), 1.2f);
    gfx.DrawTextUTF8(T.modeHardcore, mHc.x, mHc.y, mHc.w, mHc.h, 10.5f, g.selectedHardcore ? Color::Hex(0xFFE4E6) : Color::Hex(0x8B95A3), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(mHc, UiAction::SetModeHardcore);

    // Big Amber Start CTA
    Rect startR{cx, hy + 178.0f, 330.0f, 48.0f};
    bool sHov = startR.Contains(g.pointerX, g.pointerY);
    gfx.FillRect(startR.x, startR.y, startR.w, startR.h, sHov ? Color::Hex(0xFBBF24) : Color::Hex(0xD97706));
    gfx.StrokeRect(startR.x, startR.y, startR.w, startR.h, Color::Hex(0xFEF3C7, 0.65f), 1.2f);
    gfx.DrawTextUTF8(T.startBtn, startR.x, startR.y, startR.w, startR.h, 15.0f, Color::Hex(0x090C10), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(startR, UiAction::StartGame);

    // Right Tactical Dock (3 Tabs: Leaderboard / Targets / Missions+Medals)
    float dockH = 310.0f;
    float dy = midY - dockH * 0.5f;
    gfx.FillRect(rx, dy, rightW, dockH, Color::RGBA(8, 12, 18, 0.90f));
    gfx.StrokeRect(rx, dy, rightW, dockH, Color::RGBA(148, 163, 184, 0.32f), 1.1f);
    gfx.FillRect(rx, dy, rightW, 2.5f, Color::Hex(0xD97706));

    const char* tNames[3] = {T.tabLb, T.tabTargets, T.tabMissions};
    float tw = rightW / 3.0f;
    for (int t = 0; t < 3; ++t) {
      Rect tr{rx + t * tw, dy + 2.5f, tw, 30.0f};
      bool act = g.startTab == t;
      gfx.FillRect(tr.x, tr.y, tr.w, tr.h, act ? Color::RGBA(217, 119, 6, 0.16f) : Color::RGBA(4, 7, 11, 0.65f));
      if (act) gfx.FillRect(tr.x, tr.y + tr.h - 2.0f, tr.w, 2.0f, Color::Hex(0xF59E0B));
      gfx.DrawTextUTF8(tNames[t], tr.x, tr.y, tr.w, tr.h, 10.0f, act ? Color::Hex(0xEEF1EC) : Color::Hex(0x8B95A3), FontStyle::MonoBold, TextAlign::Center, true);
      AddHit(tr, UiAction::SetStartTab, t);
    }

    float py = dy + 42.0f;
    if (g.startTab == 0) {
      if (g.progress.leaderboard.empty()) {
        gfx.DrawTextUTF8(T.lbEmpty, rx + 14, py + 24, rightW - 28, 22, 11.5f, Color::Hex(0x8B95A3), FontStyle::Mono, TextAlign::Center);
      } else {
        int showN = std::min(8, (int)g.progress.leaderboard.size());
        for (int i = 0; i < showN; ++i) {
          const auto& e = g.progress.leaderboard[i];
          float ry = py + i * 31.0f;
          gfx.FillRect(rx + 10, ry, rightW - 20, 26.0f, Color::RGBA(14, 20, 29, 0.85f));
          gfx.FillRect(rx + 10, ry, 3.0f, 26.0f, i == 0 ? Color::Hex(0xF59E0B) : (i == 1 ? Color::Hex(0xCBD5E1) : Color::Hex(0x475569)));
          gfx.DrawTextUTF8("#" + std::to_string(i + 1) + "  " + e.date + (e.hardcore ? " [HC]" : ""), rx + 20, ry, 180, 26, 10.5f, Color::Hex(0xCBD5E1), FontStyle::MonoBold, TextAlign::Left, true);
          gfx.DrawTextUTF8(FmtInt(e.score) + " · W" + std::to_string(e.wave) + " · " + std::to_string(e.kills) + "k", rx + 180, ry, rightW - 200, 26, 11.0f, Color::Hex(0xF8FAFC), FontStyle::MonoBold, TextAlign::Right, true);
        }
      }
    } else if (g.startTab == 1) {
      float colW = (rightW - 26.0f) * 0.5f;
      for (int i = 0; i < 13; ++i) {
        int col = i % 2, row = i / 2;
        float lx = rx + 10.0f + col * (colW + 6.0f);
        float ly = py + row * 36.5f;
        gfx.FillRect(lx, ly, colW, 32.0f, Color::RGBA(14, 20, 29, 0.82f));
        gfx.StrokeRect(lx, ly, colW, 32.0f, Color::RGBA(71, 85, 105, 0.48f), 0.8f);
        gfx.DrawTextUTF8(T.legendNames[i], lx + 6, ly + 3, colW - 12, 13, 9.0f, (i == 6 || i == 9) ? Color::Hex(0xFBBF24) : Color::Hex(0xEEF1EC), FontStyle::MonoBold, TextAlign::Left);
        gfx.DrawTextUTF8(T.legendDescs[i], lx + 6, ly + 16, colW - 12, 13, 8.5f, Color::Hex(0x8B95A3), FontStyle::Ui, TextAlign::Left);
      }
    } else {
      const int vals[3] = {g.progress.mKills, g.progress.mHeavy, g.progress.mClean};
      const int maxs[3] = {25, 3, 3};
      const bool dones[3] = {g.progress.mKillsDone, g.progress.mHeavyDone, g.progress.mCleanDone};
      for (int i = 0; i < 3; ++i) {
        float my = py + i * 44.0f;
        gfx.FillRect(rx + 12, my, rightW - 24, 36.0f, dones[i] ? Color::RGBA(8, 28, 16, 0.9f) : Color::RGBA(14, 20, 29, 0.86f));
        gfx.FillRect(rx + 12, my, 3.0f, 36.0f, dones[i] ? Color::Hex(0x22C55E) : Color::Hex(0xF59E0B));
        gfx.DrawTextUTF8(T.missionNames[i], rx + 22, my, rightW - 106, 36.0f, 10.5f, Color::Hex(0xEEF1EC), FontStyle::UiBold, TextAlign::Left, true);
        gfx.DrawTextUTF8(dones[i] ? "OK" : (std::to_string(vals[i]) + "/" + std::to_string(maxs[i])), rx + rightW - 80, my, 58, 36.0f, 11.0f, dones[i] ? Color::Hex(0x4ADE80) : Color::Hex(0xFDE68A), FontStyle::MonoBold, TextAlign::Right, true);
      }
      // 5 Permanent Medals
      float medY = py + 148.0f;
      gfx.Line(rx + 12, medY - 8, rx + rightW - 12, medY - 8, Color::RGBA(148, 163, 184, 0.2f), 1.0f);
      float mx = rx + 12.0f, my = medY;
      for (int m = 0; m < 5; ++m) {
        float mw = (rightW - 36.0f) * 0.5f;
        if (m % 2 == 0 && m > 0) { mx = rx + 12.0f; my += 32.0f; }
        bool ear = g.progress.medals[m];
        gfx.FillRect(mx, my, mw, 26.0f, ear ? Color::RGBA(42, 29, 8, 0.92f) : Color::RGBA(10, 15, 24, 0.8f));
        gfx.StrokeRect(mx, my, mw, 26.0f, ear ? Color::Hex(0xFBBF24) : Color::RGBA(71, 85, 105, 0.45f), 1.0f);
        gfx.DrawTextUTF8(std::string(ear ? "[★] " : "[ ] ") + T.medalNames[m], mx + 6, my, mw - 12, 26.0f, 9.5f, ear ? Color::Hex(0xFDE68A) : Color::Hex(0x64748B), FontStyle::MonoBold, TextAlign::Left, true);
        mx += mw + 10.0f;
      }
    }

    // Bottom PC Hotkeys Footer
    gfx.DrawTextUTF8(T.pcControlsHint, cx, g.H - 34.0f, cw, 20.0f, 10.0f, Color::Hex(0x94A3B8, 0.88f), FontStyle::Mono, TextAlign::Center);
  }

  void DrawArsenalModal(const GameEngine& g, IGfx& gfx) {
    const auto& T = GetStrings(g.lang);
    gfx.FillRect(0, 0, g.W, g.H, Color::RGBA(4, 7, 12, 0.82f));

    float mw = std::min(g.W - 40.0f, 780.0f);
    float mh = std::min(g.H - 40.0f, 560.0f);
    float mx = (g.W - mw) * 0.5f, my = (g.H - mh) * 0.5f;

    gfx.FillRect(mx, my, mw, mh, Color::RGBA(9, 13, 19, 0.97f));
    gfx.StrokeRect(mx, my, mw, mh, Color::RGBA(148, 163, 184, 0.35f), 1.2f);
    gfx.FillRect(mx, my, mw, 3.0f, Color::Hex(0xD97706));

    // Header + Balance
    gfx.DrawTextUTF8(T.shopTitle, mx + 18, my + 12, 320, 26, 20.0f, Color::Hex(0xF4F5F0), FontStyle::Title, TextAlign::Left);
    gfx.FillRect(mx + mw - 148, my + 12, 130, 28, Color::RGBA(6, 24, 14, 0.94f));
    gfx.StrokeRect(mx + mw - 148, my + 12, 130, 28, Color::Hex(0x22C55E), 1.1f);
    gfx.DrawTextUTF8(FmtInt(g.uah) + " ₴", mx + mw - 148, my + 12, 130, 28, 14.0f, Color::Hex(0x4ADE80), FontStyle::MonoBold, TextAlign::Center, true);

    // Tabs: Systems / Ammo
    float tabW = (mw - 36.0f) * 0.5f;
    for (int t = 0; t < 2; ++t) {
      Rect tr{mx + 18.0f + t * tabW, my + 48.0f, tabW, 30.0f};
      bool act = g.shopTab == t;
      gfx.FillRect(tr.x, tr.y, tr.w, tr.h, act ? Color::RGBA(217, 119, 6, 0.18f) : Color::RGBA(4, 7, 11, 0.72f));
      gfx.StrokeRect(tr.x, tr.y, tr.w, tr.h, Color::RGBA(148, 163, 184, 0.25f), 1.0f);
      if (act) gfx.FillRect(tr.x, tr.y + tr.h - 2.0f, tr.w, 2.0f, Color::Hex(0xF59E0B));
      gfx.DrawTextUTF8(t == 0 ? T.shopSys : T.shopAmmo, tr.x, tr.y, tr.w, tr.h, 11.0f, act ? Color::Hex(0xF8FAFC) : Color::Hex(0x8B95A3), FontStyle::MonoBold, TextAlign::Center, true);
      AddHit(tr, UiAction::SetShopTab, t);
    }

    // Live Stockpile Strip + Manual Reload SAM button
    std::string strip = "35ММ: " + std::to_string(g.ammoGepard) + "/" + std::to_string(g.MaxAmmoGepard())
      + "  |  12.7: " + (g.upgMvg > 0 ? std::to_string(g.ammoMvg) : "-")
      + "  |  PATRIOT: " + std::to_string(g.ammoPatriot)
      + "  |  ПЗРК: " + (g.upgManpads > 0 ? std::to_string(g.ammoManpads) : "-")
      + "  |  IRIS-T: " + (g.upgIrisT > 0 ? std::to_string(g.ammoIrisT) : "-")
      + "  |  NASAMS: " + (g.upgNasams > 0 ? std::to_string(g.ammoNasams) : "-");
    gfx.DrawTextUTF8(strip, mx + 18, my + 84, mw - 180, 18, 9.5f, Color::Hex(0xCBD5E1), FontStyle::MonoBold, TextAlign::Left, true);
    if (g.CanManualReloadAnySam()) {
      Rect rr{mx + mw - 168, my + 82, 150, 22};
      gfx.FillRect(rr.x, rr.y, rr.w, rr.h, Color::RGBA(36, 24, 6, 0.94f));
      gfx.StrokeRect(rr.x, rr.y, rr.w, rr.h, Color::Hex(0xF59E0B), 1.0f);
      gfx.DrawTextUTF8(T.reloadAllSam, rr.x, rr.y, rr.w, rr.h, 9.0f, Color::Hex(0xFDE68A), FontStyle::MonoBold, TextAlign::Center, true);
      AddHit(rr, UiAction::ManualReload);
    }

    // 3-Column Zero-Scroll Card Grid (9 systems OR 6 ammo packs!)
    float gx = mx + 18.0f, gy = my + 110.0f;
    int cols = 3;
    float gap = 10.0f;
    float cardW = (mw - 36.0f - gap * (cols - 1)) / (float)cols;
    float cardH = g.shopTab == 0 ? 122.0f : 162.0f;

    if (g.shopTab == 0) {
      for (int i = 0; i < 9; ++i) {
        int col = i % 3, row = i / 3;
        Rect cr{gx + col * (cardW + gap), gy + row * (cardH + gap), cardW, cardH};
        int cost = g.GetSysCost(i);
        int lv = g.GetSysLevel(i), maxLv = g.GetSysMaxLevel(i);
        bool maxed = (maxLv > 0 && lv >= maxLv);
        bool busy = (i == 2 && (g.AnyRepairActive() || g.GetNextRepairPlantIdx() < 0))
                 || (i == 8 && g.f16Cooldown > 0.0f);
        bool canBuy = !maxed && !busy && cost >= 0 && g.uah >= cost;

        gfx.FillRect(cr.x, cr.y, cr.w, cr.h, Color::RGBA(14, 20, 29, 0.94f));
        gfx.StrokeRect(cr.x, cr.y, cr.w, cr.h, canBuy ? Color::Hex(0x22C55E) : Color::RGBA(71, 85, 105, 0.52f), 1.0f);
        gfx.FillRect(cr.x, cr.y, cr.w, 2.5f, maxed ? Color::Hex(0xF59E0B) : (canBuy ? Color::Hex(0x22C55E) : Color::RGBA(100, 116, 139, 0.45f)));

        gfx.DrawTextUTF8(T.sysNames[i], cr.x + 8, cr.y + 7, cr.w - 16, 16, 10.0f, Color::Hex(0xEEF1EC), FontStyle::MonoBold, TextAlign::Left);
        std::string sub = maxLv > 0 ? ("LV. " + std::to_string(lv) + "/" + std::to_string(maxLv))
                                    : (i == 2 ? (g.AnyRepairActive() ? std::string(T.repairBusy) : "5/10/15c -> MAX HP")
                                              : (g.f16Cooldown > 0.0f ? ("CD " + std::to_string((int)std::ceil(g.f16Cooldown)) + "c") : std::string(T.f16Ready)));
        gfx.DrawTextUTF8(sub, cr.x + 8, cr.y + 23, cr.w - 16, 14, 9.0f, Color::Hex(0xFBBF24), FontStyle::MonoBold, TextAlign::Left);
        gfx.DrawTextUTF8(T.sysDescs[i], cr.x + 8, cr.y + 40, cr.w - 16, 44, 9.5f, Color::Hex(0x94A3B8), FontStyle::Ui, TextAlign::Left);

        Rect br{cr.x + 8, cr.y + cr.h - 30, cr.w - 16, 24};
        gfx.FillRect(br.x, br.y, br.w, br.h, canBuy ? Color::Hex(0x16A34A) : Color::RGBA(15, 23, 42, 0.92f));
        gfx.StrokeRect(br.x, br.y, br.w, br.h, canBuy ? Color::Hex(0x4ADE80) : Color::RGBA(71, 85, 105, 0.6f), 1.0f);
        std::string bTxt = maxed ? std::string(T.shopMax) : (busy ? "---" : (std::string(T.shopBuy) + " · " + FmtInt(cost) + " ₴"));
        gfx.DrawTextUTF8(bTxt, br.x, br.y, br.w, br.h, 10.0f, canBuy ? Color::Hex(0x041209) : Color::Hex(0x64748B), FontStyle::MonoBold, TextAlign::Center, true);
        if (canBuy) AddHit(br, UiAction::BuySys, i);
      }
    } else {
      for (int i = 0; i < 6; ++i) {
        int col = i % 3, row = i / 3;
        Rect cr{gx + col * (cardW + gap), gy + row * (cardH + gap), cardW, cardH};
        int qty, cost, cur, cap; bool unl;
        g.GetAmmoPackSpec(i, qty, cost, cur, cap, unl);
        bool full = unl && cur >= cap;
        bool emerg = (i == 0 && g.IsBrokeOutOfAmmo());
        bool canBuy = unl && !full && (emerg || g.uah >= cost);

        gfx.FillRect(cr.x, cr.y, cr.w, cr.h, Color::RGBA(14, 20, 29, 0.94f));
        gfx.StrokeRect(cr.x, cr.y, cr.w, cr.h, canBuy ? Color::Hex(0x22C55E) : Color::RGBA(71, 85, 105, 0.52f), 1.0f);
        gfx.FillRect(cr.x, cr.y, cr.w, 2.5f, full ? Color::Hex(0xF59E0B) : (canBuy ? Color::Hex(0x22C55E) : Color::RGBA(100, 116, 139, 0.45f)));

        gfx.DrawTextUTF8(T.ammoNames[i], cr.x + 8, cr.y + 10, cr.w - 16, 18, 10.5f, Color::Hex(0xEEF1EC), FontStyle::MonoBold, TextAlign::Left);
        std::string st = unl ? ("БК: " + std::to_string(cur) + " / " + std::to_string(cap)) : std::string(T.shopNeedSys);
        gfx.DrawTextUTF8(st, cr.x + 8, cr.y + 32, cr.w - 16, 16, 10.0f, cur <= 0 && unl ? Color::Hex(0xFB7185) : Color::Hex(0xFBBF24), FontStyle::MonoBold, TextAlign::Left);
        gfx.DrawTextUTF8(T.ammoDescs[i], cr.x + 8, cr.y + 56, cr.w - 16, 56, 10.0f, Color::Hex(0x94A3B8), FontStyle::Ui, TextAlign::Left);

        Rect br{cr.x + 8, cr.y + cr.h - 34, cr.w - 16, 26};
        gfx.FillRect(br.x, br.y, br.w, br.h, canBuy ? Color::Hex(0x16A34A) : Color::RGBA(15, 23, 42, 0.92f));
        gfx.StrokeRect(br.x, br.y, br.w, br.h, canBuy ? Color::Hex(0x4ADE80) : Color::RGBA(71, 85, 105, 0.6f), 1.0f);
        std::string bTxt = !unl ? std::string(T.shopNeedSys) : (full ? std::string(T.shopFull) : (emerg ? std::string(T.emergReserve) : ("+" + std::to_string(qty) + " · " + FmtInt(cost) + " ₴")));
        gfx.DrawTextUTF8(bTxt, br.x, br.y, br.w, br.h, 10.5f, canBuy ? Color::Hex(0x041209) : Color::Hex(0x64748B), FontStyle::MonoBold, TextAlign::Center, true);
        if (canBuy) AddHit(br, UiAction::BuyAmmo, i);
      }
    }

    // Close / Return to Combat button
    Rect closeR{mx + 18, my + mh - 46, mw - 36, 34};
    gfx.FillRect(closeR.x, closeR.y, closeR.w, closeR.h, Color::Hex(0xD97706));
    gfx.DrawTextUTF8(T.shopClose, closeR.x, closeR.y, closeR.w, closeR.h, 12.5f, Color::Hex(0x090C10), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(closeR, UiAction::CloseShop);
  }

  void DrawPauseModal(const GameEngine& g, IGfx& gfx) {
    const auto& T = GetStrings(g.lang);
    gfx.FillRect(0, 0, g.W, g.H, Color::RGBA(4, 7, 12, 0.80f));
    Rect c{g.W * 0.5f - 210.0f, g.H * 0.5f - 135.0f, 420.0f, 270.0f};
    gfx.FillRect(c.x, c.y, c.w, c.h, Color::RGBA(9, 13, 19, 0.96f));
    gfx.StrokeRect(c.x, c.y, c.w, c.h, Color::RGBA(148, 163, 184, 0.35f), 1.2f);
    gfx.FillRect(c.x, c.y, c.w, 3.0f, Color::Hex(0xD97706));
    gfx.DrawTextUTF8(T.pauseTitle, c.x, c.y + 20, c.w, 30, 22.0f, Color::Hex(0xF4F5F0), FontStyle::Title, TextAlign::Center);
    gfx.DrawTextUTF8(T.pauseDesc, c.x + 20, c.y + 56, c.w - 40, 34, 11.5f, Color::Hex(0x94A3B8), FontStyle::Ui, TextAlign::Center);

    Rect bRes{c.x + 30, c.y + 104, c.w - 60, 40};
    gfx.FillRect(bRes.x, bRes.y, bRes.w, bRes.h, Color::Hex(0xD97706));
    gfx.DrawTextUTF8(T.resumeBtn, bRes.x, bRes.y, bRes.w, bRes.h, 13.0f, Color::Hex(0x090C10), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(bRes, UiAction::TogglePause);

    Rect bRest{c.x + 30, c.y + 154, (c.w - 70) * 0.5f, 36};
    gfx.FillRect(bRest.x, bRest.y, bRest.w, bRest.h, Color::RGBA(20, 28, 40, 0.92f));
    gfx.StrokeRect(bRest.x, bRest.y, bRest.w, bRest.h, Color::RGBA(148, 163, 184, 0.4f), 1.0f);
    gfx.DrawTextUTF8(T.restartBtn, bRest.x, bRest.y, bRest.w, bRest.h, 11.0f, Color::Hex(0xEEF1EC), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(bRest, UiAction::RestartGame);

    Rect bMenu{c.x + 40 + (c.w - 70) * 0.5f, c.y + 154, (c.w - 70) * 0.5f, 36};
    gfx.FillRect(bMenu.x, bMenu.y, bMenu.w, bMenu.h, Color::RGBA(20, 28, 40, 0.92f));
    gfx.StrokeRect(bMenu.x, bMenu.y, bMenu.w, bMenu.h, Color::RGBA(148, 163, 184, 0.4f), 1.0f);
    gfx.DrawTextUTF8(T.menuBtn, bMenu.x, bMenu.y, bMenu.w, bMenu.h, 11.0f, Color::Hex(0xEEF1EC), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(bMenu, UiAction::BackToMenu);

    Rect bFs{c.x + 30, c.y + 204, c.w - 60, 34};
    gfx.FillRect(bFs.x, bFs.y, bFs.w, bFs.h, Color::RGBA(14, 24, 38, 0.9f));
    gfx.StrokeRect(bFs.x, bFs.y, bFs.w, bFs.h, Color::Hex(0x38BDF8, 0.65f), 1.0f);
    gfx.DrawTextUTF8(g.isFullscreen ? "WINDOWED [F11]" : "FULLSCREEN [F11]", bFs.x, bFs.y, bFs.w, bFs.h, 10.5f, Color::Hex(0x7DD3FC), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(bFs, UiAction::ToggleFullscreen);
  }

  void DrawGameOverModal(const GameEngine& g, IGfx& gfx) {
    const auto& T = GetStrings(g.lang);
    gfx.FillRect(0, 0, g.W, g.H, Color::RGBA(4, 7, 12, 0.84f));
    Rect c{g.W * 0.5f - 230.0f, g.H * 0.5f - 210.0f, 460.0f, 420.0f};
    gfx.FillRect(c.x, c.y, c.w, c.h, Color::RGBA(9, 13, 19, 0.97f));
    gfx.StrokeRect(c.x, c.y, c.w, c.h, Color::Hex(0xE11D48, 0.7f), 1.3f);
    gfx.FillRect(c.x, c.y, c.w, 3.0f, Color::Hex(0xE11D48));

    gfx.DrawTextUTF8(T.overTitle, c.x, c.y + 18, c.w, 30, 24.0f, Color::Hex(0xFB7185), FontStyle::Title, TextAlign::Center);
    gfx.DrawTextUTF8(T.overDesc, c.x + 20, c.y + 52, c.w - 40, 20, 12.0f, Color::Hex(0x94A3B8), FontStyle::Ui, TextAlign::Center);

    int acc = g.shots > 0 ? (int)std::round((float)g.hits * 100.0f / (float)g.shots) : 0;
    const char* sLbls[4] = {T.score, T.wave, T.rem, "ACC"};
    std::string sVals[4] = {FmtInt(g.score), std::to_string(g.wave), std::to_string(g.kills), std::to_string(acc) + "%"};
    float tw = (c.w - 58.0f) / 4.0f;
    for (int i = 0; i < 4; ++i) {
      float tx = c.x + 20.0f + i * (tw + 6.0f);
      gfx.FillRect(tx, c.y + 84, tw, 50, Color::RGBA(14, 20, 29, 0.92f));
      gfx.StrokeRect(tx, c.y + 84, tw, 50, Color::RGBA(71, 85, 105, 0.55f), 1.0f);
      gfx.DrawTextUTF8(sLbls[i], tx, c.y + 90, tw, 12, 8.5f, Color::Hex(0x8B95A3), FontStyle::MonoBold, TextAlign::Center);
      gfx.DrawTextUTF8(sVals[i], tx, c.y + 106, tw, 22, 15.0f, i == 0 ? Color::Hex(0xF59E0B) : (i == 2 ? Color::Hex(0x4ADE80) : Color::Hex(0xF8FAFC)), FontStyle::MonoBold, TextAlign::Center);
    }

    // Top 5 Local PC Leaderboard
    float ly = c.y + 148.0f;
    int showN = std::min(5, (int)g.progress.leaderboard.size());
    for (int i = 0; i < showN; ++i) {
      const auto& e = g.progress.leaderboard[i];
      gfx.FillRect(c.x + 20, ly + i * 28.0f, c.w - 40, 24.0f, Color::RGBA(14, 20, 29, 0.85f));
      gfx.DrawTextUTF8("#" + std::to_string(i + 1) + "  " + e.date + (e.hardcore ? " [HC]" : ""), c.x + 30, ly + i * 28.0f, 200, 24.0f, 10.5f, Color::Hex(0xCBD5E1), FontStyle::MonoBold, TextAlign::Left, true);
      gfx.DrawTextUTF8(FmtInt(e.score) + " · W" + std::to_string(e.wave), c.x + 220, ly + i * 28.0f, c.w - 250, 24.0f, 11.0f, Color::Hex(0xF8FAFC), FontStyle::MonoBold, TextAlign::Right, true);
    }

    Rect bRetry{c.x + 20, c.y + c.h - 94, c.w - 40, 40};
    gfx.FillRect(bRetry.x, bRetry.y, bRetry.w, bRetry.h, Color::Hex(0xD97706));
    gfx.DrawTextUTF8(T.retryBtn, bRetry.x, bRetry.y, bRetry.w, bRetry.h, 13.5f, Color::Hex(0x090C10), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(bRetry, UiAction::RestartGame);

    Rect bMenu{c.x + 20, c.y + c.h - 46, c.w - 40, 32};
    gfx.FillRect(bMenu.x, bMenu.y, bMenu.w, bMenu.h, Color::RGBA(20, 28, 40, 0.9f));
    gfx.StrokeRect(bMenu.x, bMenu.y, bMenu.w, bMenu.h, Color::RGBA(148, 163, 184, 0.4f), 1.0f);
    gfx.DrawTextUTF8(T.menuBtn, bMenu.x, bMenu.y, bMenu.w, bMenu.h, 11.0f, Color::Hex(0xCBD5E1), FontStyle::MonoBold, TextAlign::Center, true);
    AddHit(bMenu, UiAction::BackToMenu);
  }
};

} // namespace nz
