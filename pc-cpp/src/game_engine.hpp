#pragma once
#include "audio_synth.hpp"
#include "gfx.hpp"
#include "i18n.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace nz {

enum class GameMode : uint8_t { Menu, Playing, Shop, Paused, GameOver };
enum class OpticsMode : uint8_t { Vis = 0, Nvg = 1, Flir = 2 };
enum class WeatherMode : uint8_t { Clear = 0, Overcast = 1, Fog = 2, Rain = 3, Storm = 4 };
enum class EnemyKind : uint8_t {
  Shahed, Jet, Geran5, Banderol, Heavy, Kab, Fab3000, Missile, Ballistic, Kinzhal, Scout, Decoy
};
enum class SamKind : uint8_t { Patriot = 0, Manpads = 1, IrisT = 2, Nasams = 3 };
enum class AdMissileKind : uint8_t { Stinger, IrisT, Nasams, F16 };

struct Plant {
  int id = 0;
  float x = 0.0f, y = 0.0f;
  int hp = 2, maxHp = 2;
  float hitFlash = 0.0f;
  float repairTimer = 0.0f, repairMax = 0.0f;
};

struct Turret {
  float x = 0.0f, y = 0.0f;
  float angle = -1.570796f;
  float recoil = 0.0f, flash = 0.0f;
  int barrelAlt = 0;
  float radarAng = 0.0f;
};

struct BuildingWin {
  float wx = 0.0f, wy = 0.0f;
  bool warm = true, broken = false;
};

struct BuildingCrater {
  float ox = 0.0f, oy = 0.0f, r = 6.0f, phase = 0.0f;
};

struct Building {
  float x = 0.0f, w = 24.0f, h = 44.0f, origH = 44.0f;
  int zone = 0;
  bool hasAntenna = false, origAntenna = false;
  float depth = 0.8f;
  int hit = 0;
  float hitFlash = 0.0f, burnTimer = 0.0f;
  bool ruinedRoof = false;
  std::vector<BuildingWin> wins;
  std::vector<BuildingCrater> craters;
};

struct FarBuilding {
  float x = 0.0f, w = 28.0f, h = 50.0f;
  bool isCrane = false;
  float blinkPhase = 0.0f;
};

struct Star { float x, y, r, phase, spd; bool blue; };
struct Cloud { float x, y, scale, spd, depth; };
struct Raindrop { float x, y, len, spd, depth; };
struct Splash { float x, y, r, maxR, life, maxLife; };
struct LightningBolt { std::vector<Pt> pts; float life, maxLife; };

struct Enemy {
  EnemyKind kind = EnemyKind::Shahed;
  float x = 0.0f, y = 0.0f, baseX = 0.0f;
  float vx = 0.0f, vy = 0.0f, speed = 80.0f;
  int dir = 1;
  int hp = 1, maxHp = 1;
  float radius = 15.0f;
  int pts = 100;
  int targetId = 0;
  int targetBldIdx = -1;
  float bldX = 0.0f, bldY = 0.0f;
  float gKab = 0.0f;
  float age = 0.0f, phase = 0.0f, weaveAmp = 0.0f, weaveFreq = 2.0f;
  float hitFlash = 0.0f;
  bool fabShockKill = false;
  std::vector<Pt> trail;
};

struct Warning {
  EnemyKind kind = EnemyKind::Kab;
  int salvoId = 0;
  bool isLead = true;
  float x = 0.0f;
  int targetId = 0;
  int targetBldIdx = -1;
  float bldX = 0.0f, bldY = 0.0f;
  float timer = 10.0f, maxTimer = 10.0f;
  float speed = 150.0f;
  bool terminalWarned = false;
};

struct Shell {
  float x, y, sx, sy, tx, ty, vx, vy, timeLeft, maxTime;
};

struct PatriotMissile {
  float x, y, vx, vy, speed, life;
  int targetIdx = -1; // tracked dynamically by closest or ID; use stable pointer-free ID!
  uint32_t targetUid = 0;
  std::vector<Pt> trail;
};

struct AdMissile {
  AdMissileKind kind = AdMissileKind::Stinger;
  float x, y, vx, vy, speed, age, life;
  int dmg = 1;
  bool willMiss = false;
  uint32_t targetUid = 0;
  std::vector<Pt> trail;
};

struct MvgTracer { float x, y, vx, vy, life; };
struct Debris { float x, y, vx, vy, rot, vrot, w, h, life; Color col; bool burning; };
struct CityUnit { float x, targetX, phase; int dir, bldIdx; bool spraying; };
struct Su34Sortie { float x, y, vx, vy, dropX, age; int dir, count, dropped; bool ambient; std::vector<Pt> trail; };
struct DistantFlare { float x, y, vx, vy, life, maxLife; std::vector<Pt> trail; };
struct Mig31Sortie { float x, y, speed, age; int dir; std::vector<Pt> trail; };
struct F16Sortie { float x, y, speed, age; int dir, fired; float nextFire; std::vector<Pt> trail; };

struct BurstLobe { float ox, oy, sr; };
struct Burst {
  float x, y, r, maxR, life, maxLife, tilt;
  bool isPatriot;
  std::array<BurstLobe, 5> lobes;
};
struct Particle { float x, y, vx, vy, r, life, maxLife; Color col; bool glow; };
struct SmokePuff { float x, y, vx, vy, r, maxR, curR, life, maxLife; Color col; };
struct FloatText { float x, y, life, maxLife, size; Color col; std::string text; };
struct Reticle { float x, y, life, maxLife; };

struct LeaderboardEntry {
  std::string date;
  int score = 0;
  int wave = 1;
  int kills = 0;
  bool hardcore = false;
};

struct SaveProgress {
  std::string dayKey;
  int mKills = 0, mHeavy = 0, mClean = 0;
  bool mKillsDone = false, mHeavyDone = false, mCleanDone = false;
  bool medals[5] = {false, false, false, false, false}; // iron, fab, kinzhal, storm, ace50
  std::vector<LeaderboardEntry> leaderboard;
};

struct EnvPalette {
  Color skyTop, skyMid, skyHor;
  Color waterTop, waterBot;
  Color farBld, bldFront, bldSideR, bldSideL, bldRoof;
  Color fogRGB;
  float nightAmt = 1.0f, dayLight = 0.0f, sunsetGlow = 0.0f;
};

// Complete portable C++20 «Небо Запоріжжя» simulation engine
class GameEngine {
public:
  // Viewport & Ergonomic Widescreen Combat Sector
  float W = 1280.0f, H = 720.0f;
  float groundY = 636.0f, riverH = 22.0f;
  float playL = 230.0f, playR = 1050.0f, playW = 820.0f;
  float entityScale = 1.0f;
  float playX(float f) const { return playL + playW * f; }

  // Game & UI state
  Lang lang = Lang::RU;
  GameMode mode = GameMode::Menu;
  OpticsMode optics = OpticsMode::Vis;
  bool selectedHardcore = false;
  bool hardcore = false;
  int startTab = 0; // 0=LB, 1=Targets, 2=Missions
  int shopTab = 0;  // 0=Systems, 1=Ammo
  bool isFullscreen = false;

  // Combat counters
  int score = 0, uah = 0, wave = 1, kills = 0, shots = 0, hits = 0;
  int combo = 1, bestCombo = 1, missStreak = 0;
  bool waveNoLoss = true, waveBoss = false;
  int cleanWaves = 0;
  float heat = 0.0f, overheatTimer = 0.0f, lastShotAge = 1.0f;
  bool overheated = false;
  float patriotCharge = 30.0f;
  float ewActive = 0.0f, ewMax = 5.5f, ewCooldown = 0.0f;
  float f16Cooldown = 0.0f;
  int f16Count = 0;

  // Upgrades: cannon(1..5), fortify(0..3), mvg(0..3), ew(0..3), manpads(0..3), irist(0..3), nasams(0..3)
  int upgCannon = 1, upgFortify = 0, upgMvg = 0, upgEw = 0, upgManpads = 0, upgIrisT = 0, upgNasams = 0;
  // Ammo stockpiles
  int ammoGepard = 45, ammoMvg = 0, ammoPatriot = 4, ammoManpads = 0, ammoIrisT = 0, ammoNasams = 0;
  // SAM Canister clips & reload timers (0=Patriot, 1=Manpads, 2=IrisT, 3=Nasams)
  static constexpr int CLIP_MAX[4] = {4, 2, 3, 3};
  int clip[4] = {4, 0, 0, 0};
  float reload[4] = {0.0f, 0.0f, 0.0f, 0.0f};
  float reloadMax[4] = {6.0f, 5.5f, 8.5f, 9.0f};

  // Auto-AD timers & muzzle flashes
  float adMvgL = 1.5f, adMvgR = 2.1f, adMpL = 2.6f, adMpR = 4.2f, adIris = 3.6f, adNasams = 4.2f;
  float adMpLCd = 5.0f, adMpRCd = 5.0f, adIrisCd = 5.8f, adNasamsCd = 6.2f;
  float flMvgL = 0.0f, flMvgR = 0.0f, flMpL = 0.0f, flMpR = 0.0f, flIris = 0.0f, flNasams = 0.0f;
  float mvgAimL = -1.15f, mvgAimR = -2.0f;

  // Wave & spawning
  int waveRemToSpawn = 0, waveTotalPlanned = 0, waveSpawned = 0;
  int waveKabPacks = 0, waveBallisticSent = 0, waveFab3000Sent = 0, waveKinzhalSent = 0;
  int waveScoutSent = 0, waveBanderolSent = 0, waveGeran5Sent = 0;
  int nextSalvoId = 1;
  float spawnTimer = 0.0f, waveCooldown = 0.0f;

  // Visual FX & Camera
  float time = 0.0f;
  float shake = 0.0f, skyFlash = 0.0f, blackoutFlash = 0.0f, lightningFlash = 0.0f;
  float camX = 0.0f, camY = 0.0f, camZoom = 1.0f, camTargetZoom = 1.0f;
  float waveToastTimer = 0.0f;
  std::string waveToastMain, waveToastSub;
  float missionToastTimer = 0.0f;
  std::string missionToastText;
  bool lastRunNewRecord = false;
  int lastRunRank = 0;

  // Input
  float pointerX = 640.0f, pointerY = 300.0f;
  bool pointerDown = false;
  float autoFireCd = 0.0f;

  // Dynamic 24h Day/Night & Weather
  float dayPhase = 0.90f; // 0=midnight, 0.28=dawn, 0.50=noon, 0.75=sunset
  WeatherMode weather = WeatherMode::Clear;
  float weatherTimer = 18.0f;
  float fogAmt = 0.0f, targetFog = 0.0f;
  float rainAmt = 0.0f, targetRain = 0.0f;
  float overcastAmt = 0.0f, targetOvercast = 0.0f;
  float wind = 16.0f, targetWind = 16.0f;
  float boltTimer = 3.5f;
  float ambientSu34Cd = 5.0f;

  // Entities
  std::array<Plant, 3> plants;
  std::array<Turret, 2> turrets;
  std::vector<Star> stars;
  std::vector<Cloud> clouds;
  std::vector<Raindrop> raindrops;
  std::vector<FarBuilding> farBuildings;
  std::vector<Building> buildings;
  std::vector<Splash> splashes;
  std::vector<LightningBolt> bolts;

  struct EnemyWrap : Enemy { uint32_t uid = 0; };
  std::vector<EnemyWrap> enemies;
  std::vector<Warning> warnings;
  std::vector<Shell> shells;
  std::vector<PatriotMissile> patriots;
  std::vector<AdMissile> adMissiles;
  std::vector<MvgTracer> mvgTracers;
  std::vector<Debris> debris;
  std::vector<CityUnit> cityUnits;
  std::vector<Su34Sortie> su34Sorties;
  std::vector<DistantFlare> distantFlares;
  std::vector<Mig31Sortie> mig31Sorties;
  std::vector<F16Sortie> f16Sorties;
  std::vector<Burst> bursts;
  std::vector<Particle> particles;
  std::vector<SmokePuff> smokePuffs;
  std::vector<FloatText> floatTexts;
  std::vector<Reticle> reticles;

  SaveProgress progress;
  std::string savePath;
  AudioSynth* audio = nullptr;

  explicit GameEngine(AudioSynth* a = nullptr, uint32_t seed = 0) : audio(a) {
    if (seed == 0) seed = static_cast<uint32_t>(std::time(nullptr)) ^ 0x9E3779B9u;
    rng_.seed(seed);
    progress.dayKey = TodayKey();
    Resize(1280.0f, 720.0f);
    ResetPlantsAndTurrets();
  }

  float PanOf(float x) const {
    return std::clamp(((x - playL) / std::max(1.0f, playW)) * 2.0f - 1.0f, -0.88f, 0.88f);
  }
  void PlaySfx(SfxId id, float x, float param = 1.0f) {
    if (audio) audio->Play(id, PanOf(x), param);
  }

  // Upgrade costs & ammo caps (identical balanced economy!)
  int GetF16Cost() const { return std::min(2400, 1400 + f16Count * 250); }
  int MaxAmmoGepard() const { return 80 + (upgCannon - 1) * 20; }
  int MaxAmmoMvg() const { return 120 + upgMvg * 60; }
  int MaxAmmoPatriot() const { return 16; }
  int MaxAmmoManpads() const { return 10 + upgManpads * 4; }
  int MaxAmmoIrisT() const { return 6 + upgIrisT * 3; }
  int MaxAmmoNasams() const { return 6 + upgNasams * 3; }

  int GetSysLevel(int idx) const {
    switch (idx) {
      case 0: return upgCannon;
      case 1: return upgFortify;
      case 3: return upgMvg;
      case 4: return upgEw;
      case 5: return upgManpads;
      case 6: return upgIrisT;
      case 7: return upgNasams;
      default: return 0;
    }
  }
  int GetSysMaxLevel(int idx) const {
    if (idx == 0) return 5;
    if (idx == 1 || idx == 3 || idx == 4 || idx == 5 || idx == 6 || idx == 7) return 3;
    return 0;
  }
  int GetSysCost(int idx) const {
    static const int cCannon[4] = {450, 900, 1600, 2600};
    static const int cFort[3]   = {500, 1100, 2100};
    static const int cMvg[3]    = {550, 1050, 1800};
    static const int cEw[3]     = {950, 1700, 2700};
    static const int cMp[3]     = {700, 1400, 2400};
    static const int cIris[3]   = {1500, 2800, 4500};
    static const int cNas[3]    = {1100, 2200, 3600};
    switch (idx) {
      case 0: return upgCannon < 5 ? cCannon[upgCannon - 1] : -1;
      case 1: return upgFortify < 3 ? cFort[upgFortify] : -1;
      case 2: return 2800; // Flat 2 800 UAH full MAX HP timed repair crew!
      case 3: return upgMvg < 3 ? cMvg[upgMvg] : -1;
      case 4: return upgEw < 3 ? cEw[upgEw] : -1;
      case 5: return upgManpads < 3 ? cMp[upgManpads] : -1;
      case 6: return upgIrisT < 3 ? cIris[upgIrisT] : -1;
      case 7: return upgNasams < 3 ? cNas[upgNasams] : -1;
      case 8: return GetF16Cost();
      default: return -1;
    }
  }
  void GetAmmoPackSpec(int idx, int& qty, int& cost, int& cur, int& cap, bool& unlocked) const {
    switch (idx) {
      case 0: qty = 30; cost = 140; cur = ammoGepard;  cap = MaxAmmoGepard();  unlocked = true; break;
      case 1: qty = 60; cost = 110; cur = ammoMvg;     cap = MaxAmmoMvg();     unlocked = upgMvg > 0; break;
      case 2: qty = 4;  cost = 520; cur = ammoPatriot; cap = MaxAmmoPatriot(); unlocked = true; break;
      case 3: qty = 5;  cost = 260; cur = ammoManpads; cap = MaxAmmoManpads(); unlocked = upgManpads > 0; break;
      case 4: qty = 3;  cost = 420; cur = ammoIrisT;   cap = MaxAmmoIrisT();   unlocked = upgIrisT > 0; break;
      case 5: qty = 3;  cost = 380; cur = ammoNasams;  cap = MaxAmmoNasams();  unlocked = upgNasams > 0; break;
      default: qty = 0; cost = 0; cur = 0; cap = 0; unlocked = false; break;
    }
  }

  bool IsBrokeOutOfAmmo() const { return ammoGepard <= 0 && uah < 140; }

  int GetNextRepairPlantIdx() const {
    int best = -1;
    for (int i = 0; i < 3; ++i) {
      const auto& p = plants[i];
      if (p.hp >= p.maxHp || p.repairTimer > 0.0f) continue;
      if (best < 0 || p.hp < plants[best].hp) best = i;
    }
    return best;
  }
  float GetRepairDuration(const Plant& p) const {
    if (p.hp <= 0) return 15.0f;
    if (p.maxHp - p.hp >= 2) return 10.0f;
    return 5.0f;
  }
  bool AnyRepairActive() const {
    for (const auto& p : plants) if (p.repairTimer > 0.0f) return true;
    return false;
  }

  float SamSiteX(SamKind s) const {
    switch (s) {
      case SamKind::IrisT: return playX(0.265f);
      case SamKind::Nasams: return playX(0.735f);
      case SamKind::Manpads: return playX(0.075f);
      default: return playX(0.50f);
    }
  }
  float SamReloadDur(SamKind s) const {
    switch (s) {
      case SamKind::Patriot: return upgNasams >= 2 ? 5.0f : 6.0f;
      case SamKind::Manpads: return 5.5f - std::max(0, upgManpads - 1) * 0.65f;
      case SamKind::IrisT:   return 8.5f - std::max(0, upgIrisT - 1) * 1.0f;
      case SamKind::Nasams:  return 9.0f - std::max(0, upgNasams - 1) * 1.0f;
    }
    return 6.0f;
  }
  int SamAmmo(SamKind s) const {
    switch (s) {
      case SamKind::Patriot: return ammoPatriot;
      case SamKind::Manpads: return ammoManpads;
      case SamKind::IrisT:   return ammoIrisT;
      case SamKind::Nasams:  return ammoNasams;
    }
    return 0;
  }
  bool SamDeployed(SamKind s) const {
    switch (s) {
      case SamKind::Patriot: return true;
      case SamKind::Manpads: return upgManpads > 0;
      case SamKind::IrisT:   return upgIrisT > 0;
      case SamKind::Nasams:  return upgNasams > 0;
    }
    return false;
  }
  bool StartSamReload(SamKind s, bool silent = false, bool force = false) {
    int idx = static_cast<int>(s);
    if (reload[idx] > 0.0f) return false;
    int am = SamAmmo(s);
    int cl = clip[idx];
    if (am <= 0) return false;
    if (!force && cl > 0) return false;
    if (force && (cl >= CLIP_MAX[idx] || cl >= am)) return false;
    float dur = SamReloadDur(s) * (force ? 0.85f : 1.0f);
    clip[idx] = 0;
    reload[idx] = dur;
    reloadMax[idx] = dur;
    if (!silent) PlaySfx(SfxId::SamReloadStart, SamSiteX(s));
    return true;
  }
  bool CanManualReloadAnySam() const {
    for (int i = 0; i < 4; ++i) {
      SamKind s = static_cast<SamKind>(i);
      if (!SamDeployed(s) || reload[i] > 0.0f) continue;
      int am = SamAmmo(s);
      if (clip[i] > 0 && clip[i] < CLIP_MAX[i] && am > clip[i]) return true;
    }
    return false;
  }
  int TriggerManualSamReload() {
    if (mode != GameMode::Playing && mode != GameMode::Shop) return 0;
    int started = 0;
    for (int i = 0; i < 4; ++i) {
      SamKind s = static_cast<SamKind>(i);
      if (SamDeployed(s) && StartSamReload(s, started > 0, true)) ++started;
    }
    if (started > 0) {
      AddFloatText(playX(0.5f), groundY - 62.0f, GetStrings(lang).reloadAllSam, Color::Hex(0xFDE68A), 13.0f);
    }
    return started;
  }

  bool ActivateEwDome() {
    if (mode != GameMode::Playing) return false;
    if (upgEw <= 0 || ewActive > 0.0f || ewCooldown > 0.0f) return false;
    ewMax = (upgEw == 1) ? 5.5f : (upgEw == 2 ? 7.0f : 8.5f);
    ewActive = ewMax;
    ewCooldown = (upgEw == 1) ? 28.0f : (upgEw == 2 ? 24.0f : 20.0f);
    PlaySfx(SfxId::EwPulse, playX(0.5f));
    shake = std::max(shake, 5.0f);
    AddFloatText(playX(0.5f), H * 0.34f, GetStrings(lang).ewUsed, Color::Hex(0xC084FC), 16.0f);
    return true;
  }

  void SpawnF16Sortie() {
    int dir = Rand01() < 0.5f ? 1 : -1;
    float y = std::max(98.0f, groundY * (0.22f + Rand01() * 0.08f));
    f16Sorties.push_back({
      dir > 0 ? -70.0f : W + 70.0f, y, std::max(300.0f, W * 0.54f), 0.0f, dir, 0, 0.25f, {}
    });
    PlaySfx(SfxId::F16Pass, playX(0.5f));
    AddFloatText(playX(0.5f), H * 0.28f, GetStrings(lang).f16Incoming, Color::Hex(0x7DD3FC), 16.5f);
  }

  bool BuySystem(int idx) {
    if (mode != GameMode::Shop && mode != GameMode::Playing) return false;
    int cost = GetSysCost(idx);
    if (cost < 0 || uah < cost) return false;
    const auto& T = GetStrings(lang);

    if (idx == 2) {
      // Repair Crew: flat 2 800 UAH, 5/10/15s to MAX HP!
      if (AnyRepairActive()) return false;
      int pIdx = GetNextRepairPlantIdx();
      if (pIdx < 0) return false;
      uah -= cost;
      auto& p = plants[pIdx];
      float dur = GetRepairDuration(p);
      p.repairTimer = dur;
      p.repairMax = dur;
      PlaySfx(SfxId::RepairStart, p.x);
      AddParticles(p.x, p.y - 16.0f, Color::Hex(0x38BDF8), 16, 120.0f, 0.5f, true);
      AddFloatText(p.x, p.y - 52.0f, std::string(T.repairBusy) + " " + std::to_string((int)dur) + "c", Color::Hex(0x38BDF8), 13.5f);
      return true;
    }
    if (idx == 8) {
      if (f16Cooldown > 0.0f) return false;
      uah -= cost;
      ++f16Count;
      f16Cooldown = 30.0f;
      mode = GameMode::Playing;
      SpawnF16Sortie();
      return true;
    }
    uah -= cost;
    PlaySfx(SfxId::Buy, playX(0.5f));
    if (idx == 0) {
      ++upgCannon;
      ammoGepard = std::min(MaxAmmoGepard(), ammoGepard + 15);
      overheated = false; heat = 0.0f;
      for (const auto& tr : turrets) AddParticles(tr.x, tr.y - 12.0f, Color::Hex(0xFBBF24), 14, 130.0f, 0.55f, true);
      AddFloatText(playX(0.5f), groundY - 56.0f, "GEPARD LV." + std::to_string(upgCannon) + " (+15)", Color::Hex(0xFBBF24), 15.0f);
    } else if (idx == 1) {
      ++upgFortify;
      for (auto& p : plants) {
        p.maxHp = 2 + upgFortify;
        if (p.hp > 0) p.hp = std::min(p.maxHp, p.hp + 1);
        AddParticles(p.x, p.y - 18.0f, Color::Hex(0x4ADE80), 14, 130.0f, 0.55f, true);
      }
      AddFloatText(playX(0.5f), groundY - 62.0f, "+1 MAX HP", Color::Hex(0x4ADE80), 15.0f);
    } else if (idx == 3) {
      ++upgMvg;
      ammoMvg = std::min(MaxAmmoMvg(), ammoMvg + 50);
      adMvgL = 0.7f; adMvgR = 1.1f;
      AddParticles(playX(0.125f), groundY - 10.0f, Color::Hex(0xFBBF24), 16, 130.0f, 0.55f, true);
      AddFloatText(playX(0.18f), groundY - 46.0f, "MBG 12.7 LV." + std::to_string(upgMvg) + " (+50)", Color::Hex(0xFDE68A), 13.5f);
    } else if (idx == 4) {
      ++upgEw;
      ewCooldown = 0.0f;
      AddParticles(playX(0.5f), groundY - 20.0f, Color::Hex(0xC084FC), 22, 165.0f, 0.65f, true);
      AddFloatText(playX(0.5f), groundY - 56.0f, std::string(T.ewBtn) + " LV." + std::to_string(upgEw), Color::Hex(0xE9D5FF), 14.0f);
    } else if (idx == 5 || idx == 6 || idx == 7) {
      SamKind sk = (idx == 5) ? SamKind::Manpads : (idx == 6 ? SamKind::IrisT : SamKind::Nasams);
      int si = static_cast<int>(sk);
      bool wasDeployed = SamDeployed(sk);
      int starter = (idx == 5) ? 3 : 2;
      if (idx == 5) { ++upgManpads; ammoManpads = std::min(MaxAmmoManpads(), ammoManpads + starter); adMpL = 1.4f; adMpR = 2.4f; }
      else if (idx == 6) { ++upgIrisT; ammoIrisT = std::min(MaxAmmoIrisT(), ammoIrisT + starter); adIris = 1.6f; }
      else { ++upgNasams; ammoNasams = std::min(MaxAmmoNasams(), ammoNasams + starter); adNasams = 1.6f; }
      int curAm = SamAmmo(sk);
      if (!wasDeployed) {
        clip[si] = std::min(CLIP_MAX[si], curAm);
        reload[si] = 0.0f;
      } else if (clip[si] <= 0 && reload[si] <= 0.0f) {
        StartSamReload(sk, true);
      }
      float sx = SamSiteX(sk);
      AddParticles(sx, groundY - 12.0f, Color::Hex(0x38BDF8), 20, 155.0f, 0.6f, true);
      AddFloatText(sx, groundY - 48.0f, "+" + std::to_string(starter), Color::Hex(0x7DD3FC), 14.0f);
    }
    return true;
  }

  bool BuyAmmo(int idx) {
    if (mode != GameMode::Shop && mode != GameMode::Playing) return false;
    int qty, cost, cur, cap; bool unlocked;
    GetAmmoPackSpec(idx, qty, cost, cur, cap, unlocked);
    if (!unlocked || cur >= cap) return false;
    bool emerg = (idx == 0 && IsBrokeOutOfAmmo());
    int effCost = emerg ? 0 : cost;
    if (!emerg && uah < effCost) return false;
    uah -= effCost;
    int addQty = emerg ? 15 : qty;
    if (idx == 0) ammoGepard = std::min(cap, ammoGepard + addQty);
    else if (idx == 1) ammoMvg = std::min(cap, ammoMvg + addQty);
    else if (idx == 2) { ammoPatriot = std::min(cap, ammoPatriot + addQty); if (clip[0] <= 0 && reload[0] <= 0.0f) StartSamReload(SamKind::Patriot); }
    else if (idx == 3) { ammoManpads = std::min(cap, ammoManpads + addQty); if (clip[1] <= 0 && reload[1] <= 0.0f) StartSamReload(SamKind::Manpads); }
    else if (idx == 4) { ammoIrisT   = std::min(cap, ammoIrisT + addQty);   if (clip[2] <= 0 && reload[2] <= 0.0f) StartSamReload(SamKind::IrisT); }
    else if (idx == 5) { ammoNasams  = std::min(cap, ammoNasams + addQty);  if (clip[3] <= 0 && reload[3] <= 0.0f) StartSamReload(SamKind::Nasams); }
    PlaySfx(SfxId::Buy, playX(0.5f));
    return true;
  }

  bool CanAffordAnything() const {
    if (IsBrokeOutOfAmmo()) return true;
    if (!AnyRepairActive() && GetNextRepairPlantIdx() >= 0 && uah >= 2800) return true;
    if (f16Cooldown <= 0.0f && uah >= GetF16Cost()) return true;
    for (int i : {0, 1, 3, 4, 5, 6, 7}) {
      int c = GetSysCost(i);
      if (c > 0 && uah >= c) return true;
    }
    for (int i = 0; i < 6; ++i) {
      int q, c, cur, cap; bool u;
      GetAmmoPackSpec(i, q, c, cur, cap, u);
      if (u && cur < cap && uah >= c) return true;
    }
    return false;
  }

  void Resize(float w, float h) {
    float prevW = W, prevPlayL = playL, prevPlayW = playW, prevGroundY = groundY;
    bool hadScene = !buildings.empty();
    W = std::max(640.0f, w);
    H = std::max(440.0f, h);
    playW = std::min(W - 24.0f, std::clamp(H * 1.12f, 560.0f, 880.0f));
    playL = (W - playW) * 0.5f;
    playR = playL + playW;
    entityScale = std::clamp(std::min(playW, H) / 480.0f, 0.90f, 1.24f);
    groundY = H - 84.0f;
    riverH = 24.0f;

    if (!hadScene || mode == GameMode::Menu) {
      InitScenery();
    } else if (prevW > 0.0f) {
      float dx = (W - prevW) * 0.5f;
      for (auto& b : buildings) b.x += dx;
      for (auto& fb : farBuildings) fb.x += dx;
      // Remap active combat entities smoothly across window resize / F11 fullscreen!
      if (prevPlayW > 1.0f && prevGroundY > 1.0f) {
        auto mx = [&](float x) { return playL + ((x - prevPlayL) / prevPlayW) * playW; };
        auto my = [&](float y) { return (y / prevGroundY) * groundY; };
        for (auto& e : enemies) { e.x = mx(e.x); e.baseX = mx(e.baseX); e.y = my(e.y); if (e.bldX > 0) { e.bldX = mx(e.bldX); e.bldY = my(e.bldY); } e.trail.clear(); }
        for (auto& wn : warnings) { wn.x = mx(wn.x); if (wn.bldX > 0) { wn.bldX = mx(wn.bldX); wn.bldY = my(wn.bldY); } }
        for (auto& s : shells) { s.x = mx(s.x); s.y = my(s.y); s.sx = mx(s.sx); s.sy = my(s.sy); s.tx = mx(s.tx); s.ty = my(s.ty); }
        for (auto& p : patriots) { p.x = mx(p.x); p.y = my(p.y); p.trail.clear(); }
        for (auto& m : adMissiles) { m.x = mx(m.x); m.y = my(m.y); m.trail.clear(); }
        for (auto& d : debris) { d.x = mx(d.x); d.y = my(d.y); }
        for (auto& u : cityUnits) { u.x = mx(u.x); u.targetX = mx(u.targetX); }
      }
      // Ensure flanks stay covered with buildings on fullscreen widen
      float minBx = buildings.empty() ? 0.0f : buildings.front().x;
      float maxBx = buildings.empty() ? 0.0f : (buildings.back().x + buildings.back().w);
      while (minBx > -40.0f) {
        float bw = 18.0f + Rand01() * 24.0f, bh = 26.0f + Rand01() * 54.0f;
        minBx -= bw + 2.5f;
        buildings.insert(buildings.begin(), MakeBuilding(minBx, bw, bh, 0));
      }
      while (maxBx < W + 48.0f) {
        float bw = 18.0f + Rand01() * 24.0f, bh = 26.0f + Rand01() * 54.0f;
        buildings.push_back(MakeBuilding(maxBx + 2.5f, bw, bh, 2));
        maxBx += bw + 2.5f;
      }
    }
    plants[0].x = playX(0.18f); plants[0].y = groundY;
    plants[1].x = playX(0.50f); plants[1].y = groundY;
    plants[2].x = playX(0.82f); plants[2].y = groundY;
    turrets[0].x = playX(0.34f); turrets[0].y = groundY + 3.0f;
    turrets[1].x = playX(0.66f); turrets[1].y = groundY + 3.0f;
  }

  void StartGame() {
    hardcore = selectedHardcore;
    mode = GameMode::Playing;
    score = 0; uah = 0; wave = 1; kills = 0; shots = 0; hits = 0;
    combo = 1; bestCombo = 1; missStreak = 0;
    waveNoLoss = true; cleanWaves = 0; waveBoss = false;
    heat = 0.0f; overheated = false; overheatTimer = 0.0f; lastShotAge = 1.0f;
    patriotCharge = hardcore ? 15.0f : 30.0f;
    ewActive = 0.0f; ewMax = 5.5f; ewCooldown = 0.0f; f16Cooldown = 0.0f; f16Count = 0;
    upgCannon = 1; upgFortify = 0; upgMvg = 0; upgEw = 0; upgManpads = 0; upgIrisT = 0; upgNasams = 0;
    ammoGepard = hardcore ? 35 : 45; ammoMvg = 0; ammoPatriot = 4; ammoManpads = 0; ammoIrisT = 0; ammoNasams = 0;
    clip[0] = 4; clip[1] = 0; clip[2] = 0; clip[3] = 0;
    reload[0] = reload[1] = reload[2] = reload[3] = 0.0f;
    reloadMax[0] = 6.0f; reloadMax[1] = 5.5f; reloadMax[2] = 8.5f; reloadMax[3] = 9.0f;
    adMvgL = 1.5f; adMvgR = 2.1f; adMpL = 2.6f; adMpR = 4.2f; adIris = 3.6f; adNasams = 4.2f;
    flMvgL = flMvgR = flMpL = flMpR = flIris = flNasams = 0.0f;
    shake = 0.0f; skyFlash = 0.0f; blackoutFlash = 0.0f; lightningFlash = 0.0f;
    pointerDown = false; autoFireCd = 0.0f; waveCooldown = 0.0f;
    lastRunNewRecord = false; lastRunRank = 0;

    enemies.clear(); warnings.clear(); shells.clear(); patriots.clear(); adMissiles.clear();
    mvgTracers.clear(); debris.clear(); cityUnits.clear(); su34Sorties.clear();
    distantFlares.clear(); mig31Sorties.clear(); f16Sorties.clear();
    bursts.clear(); particles.clear(); smokePuffs.clear(); floatTexts.clear(); reticles.clear();
    bolts.clear(); splashes.clear();

    dayPhase = hardcore ? 0.02f : 0.72f;
    fogAmt = hardcore ? 0.55f : 0.0f;
    rainAmt = hardcore ? 0.90f : 0.0f;
    overcastAmt = hardcore ? 0.95f : 0.0f;
    SetWeather(hardcore ? WeatherMode::Storm : WeatherMode::Clear);
    for (auto& b : buildings) {
      b.h = b.origH; b.hasAntenna = b.origAntenna;
      b.hit = 0; b.hitFlash = 0.0f; b.burnTimer = 0.0f; b.ruinedRoof = false; b.craters.clear();
      for (auto& w : b.wins) w.broken = false;
    }
    ResetPlantsAndTurrets();
    StartWave(1);
  }

  void TogglePause() {
    if (mode == GameMode::Playing) { mode = GameMode::Paused; pointerDown = false; }
    else if (mode == GameMode::Paused) { mode = GameMode::Playing; }
  }
  void ToggleShop() {
    if (mode == GameMode::Playing) { mode = GameMode::Shop; pointerDown = false; }
    else if (mode == GameMode::Shop) { mode = GameMode::Playing; }
  }
  void CycleOptics() {
    optics = static_cast<OpticsMode>((static_cast<int>(optics) + 1) % 3);
  }
  void CycleLang() {
    lang = static_cast<Lang>((static_cast<int>(lang) + 1) % 3);
  }

  // Fire twin 35mm Gepard toward target (tx, ty)
  void FireAt(float tx, float ty) {
    if (mode != GameMode::Playing) return;
    if (ty > groundY - 22.0f) return;
    const auto& T = GetStrings(lang);
    if (overheated) { PlaySfx(SfxId::EmptyClick, tx); return; }
    if (ammoGepard <= 0) {
      PlaySfx(SfxId::EmptyClick, tx);
      AddFloatText(playX(0.5f), groundY - 56.0f, T.noAmmo35, Color::Hex(0xFB7185), 14.0f);
      return;
    }
    --ammoGepard;
    int tIdx = (std::fabs(tx - turrets[0].x) <= std::fabs(tx - turrets[1].x)) ? 0 : 1;
    auto& tr = turrets[tIdx];
    float dx = tx - tr.x, dy = ty - (tr.y - 9.0f);
    float dist = std::max(1.0f, std::hypot(dx, dy));
    float ang = std::atan2(dy, dx);
    tr.angle = ang;
    tr.recoil = 7.5f;
    tr.flash = 0.085f;
    tr.barrelAlt = 1 - tr.barrelAlt;

    float bOff = tr.barrelAlt ? 3.1f : -3.1f;
    float mx = tr.x + std::cos(ang) * 25.0f - std::sin(ang) * bOff;
    float my = (tr.y - 9.0f) + std::sin(ang) * 25.0f + std::cos(ang) * bOff;

    float shellSpd = std::max(740.0f, std::hypot(playW * 0.65f, groundY) * 1.18f) * (1.0f + (upgCannon - 1) * 0.08f);
    float ft = dist / shellSpd;
    shells.push_back({mx, my, mx, my, tx, ty, (dx / dist) * shellSpd, (dy / dist) * shellSpd, ft, ft});
    reticles.push_back({tx, ty, ft + 0.08f, ft + 0.08f});
    AddParticles(mx, my, Color::Hex(0xFDE047), 5, 85.0f, 0.16f, true);

    ++shots;
    lastShotAge = 0.0f;
    float heatAdd = std::max(10.5f, 18.5f - (upgCannon - 1) * 2.0f);
    heat = std::min(100.0f, heat + heatAdd);
    if (heat >= 100.0f) {
      overheated = true;
      overheatTimer = std::max(1.25f, 2.15f - (upgCannon - 1) * 0.2f);
      PlaySfx(SfxId::Overheat, tr.x);
      AddFloatText(tr.x, groundY - 38.0f, T.overheat, Color::Hex(0xFB7185), 14.0f);
    } else {
      PlaySfx(SfxId::Fire35mm, tr.x);
    }
  }

  void FirePatriotSalvo() {
    if (mode != GameMode::Playing) return;
    const auto& T = GetStrings(lang);
    if (ammoPatriot <= 0) {
      if (patriotCharge >= 100.0f) {
        PlaySfx(SfxId::EmptyClick, playX(0.5f));
        AddFloatText(playX(0.5f), groundY - 56.0f, T.noAmmoPatriot, Color::Hex(0xFB7185), 14.0f);
      }
      return;
    }
    if (reload[0] > 0.0f) {
      PlaySfx(SfxId::EmptyClick, playX(0.5f));
      return;
    }
    if (patriotCharge < 100.0f) return;
    if (clip[0] <= 0) { StartSamReload(SamKind::Patriot); return; }

    std::vector<size_t> cands;
    for (size_t i = 0; i < enemies.size(); ++i) {
      if (enemies[i].kind != EnemyKind::Decoy) cands.push_back(i);
    }
    if (cands.empty()) return;
    auto prio = [](EnemyKind k) -> float {
      switch (k) {
        case EnemyKind::Kinzhal: return 720.0f;
        case EnemyKind::Fab3000: return 660.0f;
        case EnemyKind::Ballistic: return 520.0f;
        case EnemyKind::Missile: return 260.0f;
        case EnemyKind::Banderol: return 220.0f;
        case EnemyKind::Kab: return 180.0f;
        case EnemyKind::Geran5: return 155.0f;
        case EnemyKind::Heavy: return 120.0f;
        case EnemyKind::Scout: return 110.0f;
        default: return 0.0f;
      }
    };
    std::sort(cands.begin(), cands.end(), [&](size_t a, size_t b) {
      return (prio(enemies[a].kind) + enemies[a].y) > (prio(enemies[b].kind) + enemies[b].y);
    });

    int count = std::min({CLIP_MAX[0], (int)cands.size(), clip[0], ammoPatriot});
    if (count <= 0) return;
    ammoPatriot -= count;
    clip[0] = std::max(0, std::min(ammoPatriot, clip[0] - count));
    patriotCharge = 0.0f;
    KickCamZoom(0.016f);
    PlaySfx(SfxId::PatriotSalvo, playX(0.5f));
    for (int i = 0; i < count; ++i) {
      const auto& origin = turrets[i % 2];
      const auto& tgt = enemies[cands[i]];
      bool isHyper = (tgt.kind == EnemyKind::Ballistic || tgt.kind == EnemyKind::Kinzhal);
      AddSmokePuff(origin.x, origin.y - 10.0f, 16.0f, Color::RGBA(224, 242, 254, 0.36f), 1.5f, -18.0f);
      patriots.push_back({
        origin.x, origin.y - 12.0f,
        (i % 2 == 0 ? -1.0f : 1.0f) * (55.0f + i * 28.0f),
        isHyper ? -460.0f : -310.0f,
        std::max(isHyper ? 960.0f : 720.0f, H * (isHyper ? 1.48f : 1.08f)),
        3.5f, -1, tgt.uid, {}
      });
    }
    if (clip[0] <= 0 && ammoPatriot > 0) StartSamReload(SamKind::Patriot);
  }

  // Main per-frame simulation update
  void Update(float dt) {
    dt = std::clamp(dt, 0.001f, 0.05f);
    UpdateCamera(dt);
    if (waveToastTimer > 0.0f) waveToastTimer = std::max(0.0f, waveToastTimer - dt);
    if (missionToastTimer > 0.0f) missionToastTimer = std::max(0.0f, missionToastTimer - dt);

    if (mode != GameMode::Playing) {
      time += dt * 0.72f;
      for (auto& cl : clouds) {
        cl.x += cl.spd * dt * 0.55f;
        if (cl.x > W + 150.0f) cl.x = -160.0f;
      }
      UpdateEnvironment(dt);
      UpdateSu34System(dt);
      for (auto& tr : turrets) tr.radarAng += dt * 2.8f;
      if (audio) {
        audio->dronePropLevel.store(0.0f, std::memory_order_relaxed);
        audio->droneJetLevel.store(0.0f, std::memory_order_relaxed);
      }
      return;
    }

    time += dt;
    if (shake > 0.0f) shake = std::max(0.0f, shake - dt * 28.0f);
    if (skyFlash > 0.0f) skyFlash = std::max(0.0f, skyFlash - dt * 2.4f);
    if (blackoutFlash > 0.0f) blackoutFlash = std::max(0.0f, blackoutFlash - dt * 1.9f);
    if (lightningFlash > 0.0f) lightningFlash = std::max(0.0f, lightningFlash - dt * 3.1f);
    if (ewActive > 0.0f) ewActive = std::max(0.0f, ewActive - dt);
    if (ewCooldown > 0.0f) ewCooldown = std::max(0.0f, ewCooldown - dt);
    if (f16Cooldown > 0.0f) f16Cooldown = std::max(0.0f, f16Cooldown - dt);

    for (auto& cl : clouds) {
      cl.x += cl.spd * dt;
      if (cl.x > W + 150.0f) cl.x = -160.0f;
    }
    UpdateEnvironment(dt);
    UpdateSu34System(dt);
    UpdateTacticalSupport(dt);

    // Hold-to-fire sustained Gepard bursts
    if (pointerDown && !overheated) {
      autoFireCd -= dt;
      if (autoFireCd <= 0.0f) {
        FireAt(pointerX, pointerY);
        autoFireCd = std::max(0.105f, 0.21f - (upgCannon - 1) * 0.024f);
      }
    }

    // Barrel heat & cooling
    lastShotAge += dt;
    if (overheated) {
      overheatTimer -= dt;
      heat = std::max(0.0f, (overheatTimer / std::max(0.2f, 2.15f - (upgCannon - 1) * 0.2f)) * 100.0f);
      if (overheatTimer <= 0.0f) { overheated = false; heat = 0.0f; }
    } else if (lastShotAge > 0.22f && heat > 0.0f) {
      heat = std::max(0.0f, heat - (34.0f + (upgCannon - 1) * 6.5f) * dt);
    }

    for (auto& tr : turrets) {
      tr.radarAng += dt * 3.8f;
      if (tr.recoil > 0.0f) tr.recoil = std::max(0.0f, tr.recoil - dt * 28.0f);
      if (tr.flash > 0.0f) tr.flash = std::max(0.0f, tr.flash - dt);
    }

    // Tick burning city blocks
    for (auto& b : buildings) {
      if (b.hitFlash > 0.0f) b.hitFlash = std::max(0.0f, b.hitFlash - dt * 1.35f);
      if (b.burnTimer > 0.0f) {
        b.burnTimer = std::max(0.0f, b.burnTimer - dt);
        if (Rand01() < dt * 2.0f) {
          AddSmokePuff(b.x + b.w * 0.5f, groundY - b.h - 4.0f, 10.0f, Color::RGBA(28, 32, 40, 0.44f), 2.2f, -15.0f);
        }
      }
    }

    // Tick power stations & active timed repair crews
    for (auto& pl : plants) {
      if (pl.hitFlash > 0.0f) pl.hitFlash = std::max(0.0f, pl.hitFlash - dt);
      if (pl.repairTimer > 0.0f) {
        pl.repairTimer = std::max(0.0f, pl.repairTimer - dt);
        if (Rand01() < dt * 10.0f) {
          particles.push_back({pl.x + 18.0f + (Rand01() - 0.5f) * 10.0f, pl.y - 12.0f, (Rand01() - 0.5f) * 60.0f, -35.0f - Rand01() * 40.0f, 1.6f, 0.22f, 0.22f, Color::Hex(0xE0F2FE), true});
        }
        if (pl.repairTimer <= 0.0f) {
          pl.repairMax = 0.0f;
          pl.hp = pl.maxHp;
          PlaySfx(SfxId::RepairDone, pl.x);
          AddParticles(pl.x, pl.y - 20.0f, Color::Hex(0x4ADE80), 26, 175.0f, 0.78f, true);
          AddFloatText(pl.x, pl.y - 52.0f, GetStrings(lang).repaired, Color::Hex(0x6EE7B7), 13.5f);
        }
      }
      if (pl.id == 2 && pl.hp > 0 && Rand01() < dt * 3.0f) {
        AddSmokePuff(pl.x - 16.0f + (Rand01() < 0.5f ? 0.0f : 28.0f), pl.y - 38.0f, 7.0f, Color::RGBA(203, 213, 225, 0.16f), 1.6f, -16.0f);
      }
      if (pl.hp == 1 && Rand01() < dt * 7.0f) {
        particles.push_back({pl.x + (Rand01() - 0.5f) * 26.0f, pl.y - 22.0f, (Rand01() - 0.5f) * 22.0f, -36.0f - Rand01() * 24.0f, 2.2f, 0.45f, 0.45f, Color::Hex(0xFB923C), true});
      }
    }

    // Wave spawning
    if (waveCooldown > 0.0f) {
      waveCooldown -= dt;
      if (waveCooldown <= 0.0f) StartWave(wave + 1);
    } else if (waveRemToSpawn > 0) {
      spawnTimer -= dt;
      if (spawnTimer <= 0.0f) {
        SpawnWavePacket();
        float minGap = std::max(0.26f, 1.30f - wave * 0.095f);
        spawnTimer = minGap * (0.72f + Rand01() * 0.52f);
      }
    } else if (enemies.empty() && warnings.empty()) {
      float hcM = hardcore ? 1.5f : 1.0f;
      int live = LivingPlantsCount();
      int bossPts = waveBoss ? 500 * std::max(1, wave / 5) : 0;
      int bossUah = waveBoss ? 450 : 0;
      int waveBonus = (int)std::round((150 * wave + live * 75) * hcM) + bossPts;
      int uahBonus = (int)std::round((120 + wave * 75 + live * 40 + bossUah) * (hardcore ? 1.1f : 1.0f));
      score += waveBonus;
      uah += uahBonus;
      if (waveNoLoss) {
        ++cleanWaves;
        RecordMission("clean", 1);
        if (cleanWaves >= 3) UnlockMedal(0); // Iron Shield
      }
      if (hardcore && wave >= 5) UnlockMedal(3); // Storm Master
      AddFloatText(playX(0.5f), H * 0.38f, (waveBoss ? std::string(GetStrings(lang).bossCleared) + " " : "") + "+" + std::to_string(waveBonus) + " · +" + std::to_string(uahBonus) + " ₴", Color::Hex(0x4ADE80), 16.0f);
      waveCooldown = 2.6f;
    }

    UpdateWarnings(dt);
    UpdateEnemies(dt);
    UpdateShells(dt);
    UpdatePatriots(dt);
    UpdateAutoAD(dt);
    UpdateParticlesAndFx(dt);
    UpdateDroneHum();
  }

  EnvPalette GetEnvPalette() const {
    float ph = std::fmod(std::fmod(dayPhase, 1.0f) + 1.0f, 1.0f);
    struct Key { float p; Color top, mid, hor, wt, wb, fb, bf, sr, sl, rf; };
    static const Key keys[] = {
      {0.00f, Color::RGBA(2,5,12),   Color::RGBA(7,16,34),   Color::RGBA(18,34,64),   Color::RGBA(11,28,54), Color::RGBA(3,7,16),   Color::RGBA(11,22,42), Color::RGBA(7,14,29),  Color::RGBA(14,26,46), Color::RGBA(4,8,18),  Color::RGBA(19,33,56)},
      {0.25f, Color::RGBA(16,36,72), Color::RGBA(78,74,104), Color::RGBA(220,124,78), Color::RGBA(76,64,76), Color::RGBA(18,22,38), Color::RGBA(42,42,60), Color::RGBA(20,24,38), Color::RGBA(54,46,56), Color::RGBA(14,16,28),Color::RGBA(68,58,70)},
      {0.50f, Color::RGBA(32,74,128),Color::RGBA(76,124,174),Color::RGBA(154,186,212),Color::RGBA(48,90,130),Color::RGBA(18,40,70), Color::RGBA(70,94,124),Color::RGBA(33,48,70), Color::RGBA(56,75,99), Color::RGBA(21,33,50),Color::RGBA(80,101,124)},
      {0.75f, Color::RGBA(24,28,62), Color::RGBA(98,52,82),  Color::RGBA(234,112,56), Color::RGBA(84,48,62), Color::RGBA(18,16,30), Color::RGBA(46,34,54), Color::RGBA(22,20,34), Color::RGBA(64,42,48), Color::RGBA(14,14,24),Color::RGBA(74,50,56)},
      {1.00f, Color::RGBA(2,5,12),   Color::RGBA(7,16,34),   Color::RGBA(18,34,64),   Color::RGBA(11,28,54), Color::RGBA(3,7,16),   Color::RGBA(11,22,42), Color::RGBA(7,14,29),  Color::RGBA(14,26,46), Color::RGBA(4,8,18),  Color::RGBA(19,33,56)}
    };
    int idx = 0;
    for (int i = 0; i < 4; ++i) if (ph >= keys[i].p && ph <= keys[i + 1].p) { idx = i; break; }
    const auto& k0 = keys[idx]; const auto& k1 = keys[idx + 1];
    float t = (ph - k0.p) / std::max(0.0001f, k1.p - k0.p);
    auto lerpC = [](Color a, Color b, float k) -> Color {
      return {a.r + (b.r - a.r) * k, a.g + (b.g - a.g) * k, a.b + (b.b - a.b) * k, 1.0f};
    };
    EnvPalette p;
    p.skyTop = lerpC(k0.top, k1.top, t);
    p.skyMid = lerpC(k0.mid, k1.mid, t);
    p.skyHor = lerpC(k0.hor, k1.hor, t);
    p.waterTop = lerpC(k0.wt, k1.wt, t);
    p.waterBot = lerpC(k0.wb, k1.wb, t);
    p.farBld = lerpC(k0.fb, k1.fb, t);
    p.bldFront = lerpC(k0.bf, k1.bf, t);
    p.bldSideR = lerpC(k0.sr, k1.sr, t);
    p.bldSideL = lerpC(k0.sl, k1.sl, t);
    p.bldRoof = lerpC(k0.rf, k1.rf, t);

    float dayL = std::clamp(std::sin(std::max(0.0f, (ph - 0.22f) / 0.60f) * 3.1415926f), 0.0f, 1.0f);
    if (ph < 0.22f || ph > 0.82f) dayL = 0.0f;
    p.dayLight = dayL;
    p.nightAmt = 1.0f - dayL;
    p.sunsetGlow = std::max(0.0f, 1.0f - std::fabs(ph - 0.27f) * 9.0f) + std::max(0.0f, 1.0f - std::fabs(ph - 0.75f) * 9.0f);
    p.sunsetGlow = std::min(1.0f, p.sunsetGlow);
    if (overcastAmt > 0.01f) {
      Color gloom = lerpC(Color::RGBA(14, 22, 34), Color::RGBA(92, 108, 126), dayL);
      p.skyTop = lerpC(p.skyTop, gloom, overcastAmt * 0.58f);
      p.skyMid = lerpC(p.skyMid, gloom, overcastAmt * 0.52f);
      p.skyHor = lerpC(p.skyHor, gloom, overcastAmt * 0.45f);
    }
    p.fogRGB = lerpC(Color::RGBA(28, 42, 62), Color::RGBA(172, 192, 212), dayL);
    return p;
  }

  int TimeIndex() const {
    float ph = std::fmod(std::fmod(dayPhase, 1.0f) + 1.0f, 1.0f);
    if (ph < 0.22f || ph >= 0.83f) return 0; // Night
    if (ph < 0.34f) return 1; // Dawn
    if (ph < 0.69f) return 2; // Day
    return 3; // Dusk
  }

  int LivingPlantsCount() const {
    int n = 0; for (const auto& p : plants) if (p.hp > 0) ++n; return n;
  }
  int GridPct() const {
    int cur = 0, mx = 0;
    for (const auto& p : plants) { cur += p.hp; mx += p.maxHp; }
    return mx > 0 ? (int)std::round((float)cur * 100.0f / (float)mx) : 0;
  }
  int ActiveThreatsRemaining() const {
    int c = waveRemToSpawn + (int)warnings.size();
    for (const auto& e : enemies) if (e.kind != EnemyKind::Decoy) ++c;
    return c;
  }

  // Persistent save/load to %APPDATA%\NeboZaporizhzhia\save.txt
  void LoadSave(const std::string& path) {
    savePath = path;
    progress.dayKey = TodayKey();
    std::ifstream in(path);
    if (!in) return;
    std::string line, fileDay;
    while (std::getline(in, line)) {
      std::istringstream iss(line);
      std::string tag;
      iss >> tag;
      if (tag == "LANG") { int l = 0; iss >> l; lang = static_cast<Lang>(std::clamp(l, 0, 2)); }
      else if (tag == "DAY") { iss >> fileDay; }
      else if (tag == "MISSIONS" && fileDay == progress.dayKey) {
        int d0 = 0, d1 = 0, d2 = 0;
        iss >> progress.mKills >> d0 >> progress.mHeavy >> d1 >> progress.mClean >> d2;
        progress.mKillsDone = d0 != 0; progress.mHeavyDone = d1 != 0; progress.mCleanDone = d2 != 0;
      } else if (tag == "MEDALS") {
        for (int i = 0; i < 5; ++i) { int v = 0; iss >> v; progress.medals[i] = v != 0; }
      } else if (tag == "LB") {
        LeaderboardEntry e; int hc = 0;
        if (iss >> e.date >> e.score >> e.wave >> e.kills >> hc) {
          e.hardcore = hc != 0;
          progress.leaderboard.push_back(e);
        }
      }
    }
    SortLeaderboard();
  }
  void WriteSave() const {
    if (savePath.empty()) return;
    std::ofstream out(savePath, std::ios::trunc);
    if (!out) return;
    out << "LANG " << static_cast<int>(lang) << "\n";
    out << "DAY " << progress.dayKey << "\n";
    out << "MISSIONS " << progress.mKills << " " << (int)progress.mKillsDone
        << " " << progress.mHeavy << " " << (int)progress.mHeavyDone
        << " " << progress.mClean << " " << (int)progress.mCleanDone << "\n";
    out << "MEDALS";
    for (int i = 0; i < 5; ++i) out << " " << (int)progress.medals[i];
    out << "\n";
    for (const auto& e : progress.leaderboard) {
      out << "LB " << e.date << " " << e.score << " " << e.wave << " " << e.kills << " " << (int)e.hardcore << "\n";
    }
  }

  // Test/helper spawning hooks
  void ForceSpawnEnemy(EnemyKind kind, float startX = -1.0f) { SpawnEnemy(kind, startX); }
  void ForceDetonateFlak(float x, float y, bool isPatriot = false) { DetonateFlak(x, y, isPatriot); }

private:
  std::mt19937 rng_;
  uint32_t nextUid_ = 1;

  float Rand01() {
    return std::uniform_real_distribution<float>(0.0f, 1.0f)(rng_);
  }
  static std::string TodayKey() {
    std::time_t now = std::time(nullptr);
    std::tm tmv{};
#ifdef _WIN32
    localtime_s(&tmv, &now);
#else
    localtime_r(&now, &tmv);
#endif
    std::ostringstream os;
    os << (tmv.tm_year + 1900) << "-" << std::setw(2) << std::setfill('0') << (tmv.tm_mon + 1)
       << "-" << std::setw(2) << std::setfill('0') << tmv.tm_mday;
    return os.str();
  }
  void SortLeaderboard() {
    std::sort(progress.leaderboard.begin(), progress.leaderboard.end(),
              [](const LeaderboardEntry& a, const LeaderboardEntry& b) { return a.score > b.score; });
    if (progress.leaderboard.size() > 10) progress.leaderboard.resize(10);
  }

  void RecordMission(const char* kind, int delta) {
    const auto& T = GetStrings(lang);
    auto grant = [&](int idx, int reward) {
      uah += reward;
      missionToastText = std::string(T.missionDone) + ": " + T.missionNames[idx];
      missionToastTimer = 3.2f;
      PlaySfx(SfxId::Buy, playX(0.5f));
      WriteSave();
    };
    if (std::string(kind) == "kills" && !progress.mKillsDone) {
      progress.mKills = std::min(25, progress.mKills + delta);
      if (progress.mKills >= 25) { progress.mKillsDone = true; grant(0, 250); }
    } else if (std::string(kind) == "heavy" && !progress.mHeavyDone) {
      progress.mHeavy = std::min(3, progress.mHeavy + delta);
      if (progress.mHeavy >= 3) { progress.mHeavyDone = true; grant(1, 300); }
    } else if (std::string(kind) == "clean" && !progress.mCleanDone) {
      progress.mClean = std::min(3, progress.mClean + delta);
      if (progress.mClean >= 3) { progress.mCleanDone = true; grant(2, 350); }
    }
  }
  void UnlockMedal(int idx) {
    if (idx < 0 || idx >= 5 || progress.medals[idx]) return;
    progress.medals[idx] = true;
    const auto& T = GetStrings(lang);
    missionToastText = std::string(T.medalEarned) + ": " + T.medalNames[idx];
    missionToastTimer = 3.4f;
    PlaySfx(SfxId::RepairDone, playX(0.5f));
    WriteSave();
  }

  void KickCamZoom(float amt) { camTargetZoom = std::min(1.045f, std::max(camTargetZoom, 1.0f + amt)); }
  void UpdateCamera(float dt) {
    float tx = -((pointerX - W * 0.5f) / std::max(1.0f, W * 0.5f)) * 9.0f;
    float ty = -((pointerY - H * 0.5f) / std::max(1.0f, H * 0.5f)) * 5.0f;
    camX += (tx - camX) * std::min(1.0f, dt * 4.5f);
    camY += (ty - camY) * std::min(1.0f, dt * 4.5f);
    camZoom += (camTargetZoom - camZoom) * std::min(1.0f, dt * 11.0f);
    camTargetZoom += (1.0f - camTargetZoom) * std::min(1.0f, dt * 4.2f);
  }

  Building MakeBuilding(float x, float w, float h, int zone) {
    Building b;
    b.x = x; b.w = w; b.h = h; b.origH = h; b.zone = zone;
    b.hasAntenna = Rand01() < 0.24f; b.origAntenna = b.hasAntenna;
    b.depth = 0.65f + Rand01() * 0.35f;
    for (float wy = 7.0f; wy < h - 7.0f; wy += 8.5f) {
      for (float wx = 4.0f; wx < w - 5.0f; wx += 7.0f) {
        if (Rand01() < 0.45f) b.wins.push_back({wx, wy, Rand01() < 0.78f, false});
      }
    }
    return b;
  }

  void InitScenery() {
    stars.clear();
    for (int i = 0; i < 95; ++i) {
      stars.push_back({Rand01() * W, Rand01() * (groundY * 0.74f), 0.4f + Rand01() * 1.4f, Rand01() * 6.28f, 0.5f + Rand01() * 1.8f, Rand01() < 0.35f});
    }
    clouds.clear();
    for (int i = 0; i < 8; ++i) {
      float d = 0.25f + Rand01() * 0.45f;
      clouds.push_back({Rand01() * (W + 240.0f) - 120.0f, 48.0f + Rand01() * (groundY * 0.44f), (0.75f + Rand01() * 0.85f) * (0.75f + d * 0.5f), (4.0f + Rand01() * 7.0f) * (0.6f + d), d});
    }
    raindrops.clear();
    for (int i = 0; i < 120; ++i) {
      float d = 0.35f + Rand01() * 0.65f;
      raindrops.push_back({Rand01() * (W + 140.0f) - 40.0f, Rand01() * groundY, (9.0f + Rand01() * 14.0f) * (0.55f + d * 0.6f), 430.0f + Rand01() * 210.0f, d});
    }
    farBuildings.clear();
    for (float fx = -48.0f; fx < W + 64.0f;) {
      float fw = 22.0f + Rand01() * 36.0f, fh = 34.0f + Rand01() * 78.0f;
      farBuildings.push_back({fx, fw, fh, Rand01() < 0.14f, Rand01() * 6.28f});
      fx += fw + 3.0f + Rand01() * 8.0f;
    }
    buildings.clear();
    for (float bx = -36.0f; bx < W + 48.0f;) {
      float bw = 18.0f + Rand01() * 26.0f, bh = 26.0f + Rand01() * 58.0f;
      int zone = bx < playX(0.34f) ? 0 : (bx < playX(0.67f) ? 1 : 2);
      buildings.push_back(MakeBuilding(bx, bw, bh, zone));
      bx += bw + 2.5f;
    }
  }

  void ResetPlantsAndTurrets() {
    for (int i = 0; i < 3; ++i) {
      plants[i] = {i, playX(i == 0 ? 0.18f : (i == 1 ? 0.50f : 0.82f)), groundY, 2, 2, 0.0f, 0.0f, 0.0f};
    }
    turrets[0] = {playX(0.34f), groundY + 3.0f, -1.570796f, 0.0f, 0.0f, 0, 0.0f};
    turrets[1] = {playX(0.66f), groundY + 3.0f, -1.570796f, 0.0f, 0.0f, 0, 1.8f};
  }

  void SetWeather(WeatherMode w) {
    weather = w;
    if (w == WeatherMode::Clear)         { targetFog = 0.0f;  targetRain = 0.0f;  targetOvercast = 0.0f;  targetWind = 14.0f; }
    else if (w == WeatherMode::Overcast) { targetFog = 0.22f; targetRain = 0.0f;  targetOvercast = 0.58f; targetWind = 22.0f; }
    else if (w == WeatherMode::Fog)      { targetFog = 0.78f; targetRain = 0.0f;  targetOvercast = 0.48f; targetWind = 12.0f; }
    else if (w == WeatherMode::Rain)     { targetFog = 0.34f; targetRain = 0.72f; targetOvercast = 0.78f; targetWind = 42.0f; }
    else                                 { targetFog = 0.54f; targetRain = 1.00f; targetOvercast = 0.96f; targetWind = 72.0f; }
    weatherTimer = 18.0f + Rand01() * 14.0f;
  }

  void UpdateEnvironment(float dt) {
    if (hardcore && mode == GameMode::Playing) {
      dayPhase = 0.02f;
      if (weather != WeatherMode::Storm) SetWeather(WeatherMode::Storm);
    } else {
      dayPhase = std::fmod(dayPhase + dt / 155.0f, 1.0f);
      weatherTimer -= dt;
      if (weatherTimer <= 0.0f) {
        float r = Rand01();
        if (r < 0.32f) SetWeather(WeatherMode::Clear);
        else if (r < 0.52f) SetWeather(WeatherMode::Overcast);
        else if (r < 0.72f) SetWeather(WeatherMode::Fog);
        else if (r < 0.88f) SetWeather(WeatherMode::Rain);
        else SetWeather(WeatherMode::Storm);
      }
    }
    fogAmt += (targetFog - fogAmt) * std::min(1.0f, dt * 0.42f);
    rainAmt += (targetRain - rainAmt) * std::min(1.0f, dt * 0.55f);
    overcastAmt += (targetOvercast - overcastAmt) * std::min(1.0f, dt * 0.45f);
    wind += (targetWind - wind) * std::min(1.0f, dt * 0.65f);

    if (rainAmt > 0.02f) {
      for (auto& rd : raindrops) {
        rd.x -= wind * (1.2f + rd.depth) * dt;
        rd.y += rd.spd * (0.7f + rd.depth * 0.45f) * dt;
        if (rd.y > groundY + 4.0f) {
          if (Rand01() < rainAmt * 0.16f && splashes.size() < 26) {
            splashes.push_back({rd.x, groundY + 5.0f + Rand01() * (riverH - 6.0f), 1.5f, 6.0f + Rand01() * 5.0f, 0.38f, 0.38f});
          }
          rd.y = -14.0f; rd.x = Rand01() * (W + 140.0f) - 40.0f;
        }
        if (rd.x < -50.0f) rd.x += W + 140.0f;
      }
    }
    for (int i = (int)splashes.size() - 1; i >= 0; --i) {
      splashes[i].life -= dt;
      splashes[i].r = splashes[i].maxR * (1.0f - std::max(0.0f, splashes[i].life / splashes[i].maxLife));
      if (splashes[i].life <= 0.0f) splashes.erase(splashes.begin() + i);
    }
    if (weather == WeatherMode::Storm) {
      boltTimer -= dt;
      if (boltTimer <= 0.0f) {
        boltTimer = 4.2f + Rand01() * 6.5f;
        float bx = playL + Rand01() * playW;
        LightningBolt lb; lb.life = 0.28f; lb.maxLife = 0.28f;
        float curX = bx, curY = 0.0f;
        lb.pts.push_back({curX, curY});
        while (curY < groundY * 0.84f) {
          curY += 26.0f + Rand01() * 32.0f;
          curX += (Rand01() - 0.5f) * 44.0f;
          lb.pts.push_back({curX, curY});
        }
        bolts.push_back(std::move(lb));
        lightningFlash = 0.85f;
        if (mode == GameMode::Playing) PlaySfx(SfxId::Thunder, bx);
      }
    }
    for (int i = (int)bolts.size() - 1; i >= 0; --i) {
      bolts[i].life -= dt;
      if (bolts[i].life <= 0.0f) bolts.erase(bolts.begin() + i);
    }
  }

  void SpawnSu34Sortie(int side, int count, float dropX, bool ambient) {
    float y = ambient ? std::max(106.0f, groundY * 0.24f) : std::max(102.0f, groundY * 0.21f);
    float spd = std::max(88.0f, W * 0.145f);
    su34Sorties.push_back({
      side < 0 ? -70.0f : W + 70.0f, y,
      (float)(side < 0 ? 1 : -1) * spd, 0.0f,
      std::clamp(dropX, playX(0.22f), playX(0.78f)), 0.0f,
      side < 0 ? 1 : -1, count, 0, ambient, {}
    });
  }

  void UpdateSu34System(float dt) {
    ambientSu34Cd -= dt;
    if (ambientSu34Cd <= 0.0f && su34Sorties.size() < 2) {
      ambientSu34Cd = 13.0f + Rand01() * 10.0f;
      SpawnSu34Sortie(Rand01() < 0.5f ? -1 : 1, 0, playX(0.5f), true);
    }
    for (int i = (int)su34Sorties.size() - 1; i >= 0; --i) {
      auto& s = su34Sorties[i];
      s.age += dt;
      s.x += s.vx * dt;
      s.y += std::sin(s.age * 1.4f) * 5.0f * dt;
      s.trail.push_back({s.x, s.y});
      if (s.trail.size() > 26) s.trail.erase(s.trail.begin());
      bool pastDrop = (s.dir > 0 && s.x >= s.dropX) || (s.dir < 0 && s.x <= s.dropX);
      if (!s.ambient && pastDrop && s.dropped < s.count) {
        s.dropped = s.count;
        for (int k = 0; k < 4; ++k) {
          distantFlares.push_back({s.x, s.y + 4.0f, -s.vx * 0.25f + (Rand01() - 0.5f) * 35.0f, 38.0f + k * 14.0f, 1.5f, 1.5f, {}});
        }
      }
      if (s.x < -120.0f || s.x > W + 120.0f) su34Sorties.erase(su34Sorties.begin() + i);
    }
    for (int i = (int)distantFlares.size() - 1; i >= 0; --i) {
      auto& f = distantFlares[i];
      f.x += f.vx * dt; f.y += f.vy * dt; f.vy += 26.0f * dt; f.life -= dt;
      f.trail.push_back({f.x, f.y});
      if (f.trail.size() > 14) f.trail.erase(f.trail.begin());
      if (f.life <= 0.0f) distantFlares.erase(distantFlares.begin() + i);
    }
  }

  void UpdateTacticalSupport(float dt) {
    // 1. Distant stratospheric MiG-31K carriers
    for (int i = (int)mig31Sorties.size() - 1; i >= 0; --i) {
      auto& mj = mig31Sorties[i];
      mj.age += dt;
      mj.x += mj.dir * mj.speed * dt;
      mj.trail.push_back({mj.x, mj.y});
      if (mj.trail.size() > 36) mj.trail.erase(mj.trail.begin());
      if (mj.x < -130.0f || mj.x > W + 130.0f) mig31Sorties.erase(mig31Sorties.begin() + i);
    }
    // 2. Friendly F-16 air-superiority interceptors
    for (int i = (int)f16Sorties.size() - 1; i >= 0; --i) {
      auto& f = f16Sorties[i];
      f.age += dt;
      f.x += f.dir * f.speed * dt;
      f.trail.push_back({f.x, f.y});
      if (f.trail.size() > 26) f.trail.erase(f.trail.begin());
      if (Rand01() < dt * 7.5f) {
        distantFlares.push_back({f.x - f.dir * 8.0f, f.y + 4.0f, -f.dir * 45.0f, 36.0f + Rand01() * 24.0f, 1.3f, 1.3f, {}});
      }
      if (f.fired < 3 && f.age >= f.nextFire) {
        f.nextFire = f.age + 0.24f;
        std::vector<size_t> cands;
        for (size_t ei = 0; ei < enemies.size(); ++ei) {
          const auto& e = enemies[ei];
          if (e.kind == EnemyKind::Decoy || e.kind == EnemyKind::Ballistic || e.kind == EnemyKind::Kinzhal) continue;
          if (e.y < 14.0f) continue;
          bool locked = false;
          for (const auto& m : adMissiles) if (m.targetUid == e.uid) { locked = true; break; }
          if (!locked) cands.push_back(ei);
        }
        if (!cands.empty()) {
          std::sort(cands.begin(), cands.end(), [&](size_t a, size_t b) {
            auto pr = [](EnemyKind k) { return k == EnemyKind::Fab3000 ? 600.0f : (k == EnemyKind::Missile ? 260.0f : (k == EnemyKind::Kab ? 220.0f : (k == EnemyKind::Scout ? 190.0f : 0.0f))); };
            return (pr(enemies[a].kind) + enemies[a].y) > (pr(enemies[b].kind) + enemies[b].y);
          });
          const auto& tgt = enemies[cands[0]];
          float ang = std::atan2(tgt.y - f.y, tgt.x - f.x);
          float sp = std::max(740.0f, H * 1.15f);
          adMissiles.push_back({AdMissileKind::F16, f.x, f.y + 6.0f, std::cos(ang) * sp, std::sin(ang) * sp, sp, 0.0f, 3.2f, 2, false, tgt.uid, {}});
          PlaySfx(SfxId::NasamsLaunch, f.x);
          ++f.fired;
        }
      }
      if (f.x < -130.0f || f.x > W + 130.0f) f16Sorties.erase(f16Sorties.begin() + i);
    }
    // 3. City Fire-Response Trucks extinguishing damaged background buildings ~2.2x faster!
    for (int i = (int)cityUnits.size() - 1; i >= 0; --i) {
      auto& u = cityUnits[i];
      u.phase += dt * 10.0f;
      Building* b = (u.bldIdx >= 0 && u.bldIdx < (int)buildings.size()) ? &buildings[u.bldIdx] : nullptr;
      if (!b || b->burnTimer <= 0.0f) {
        u.spraying = false;
        u.x += (u.x < W * 0.5f ? -1.0f : 1.0f) * 66.0f * dt;
        if (u.x < -40.0f || u.x > W + 40.0f) cityUnits.erase(cityUnits.begin() + i);
        continue;
      }
      float dx = u.targetX - u.x;
      if (std::fabs(dx) > 10.0f) {
        u.dir = dx > 0.0f ? 1 : -1;
        u.x += u.dir * 54.0f * dt;
      } else {
        u.spraying = true;
        b->burnTimer = std::max(0.0f, b->burnTimer - dt * 1.25f);
        if (Rand01() < dt * 7.0f) {
          particles.push_back({u.x, groundY - 6.0f, (Rand01() - 0.5f) * 26.0f, -55.0f - Rand01() * 35.0f, 1.5f, 0.35f, 0.35f, Color::Hex(0xBAE6FD), false});
        }
      }
    }
    // 4. Falling burning aircraft debris splashing into the Dnipro River!
    for (int i = (int)debris.size() - 1; i >= 0; --i) {
      auto& d = debris[i];
      d.vy += 320.0f * dt;
      d.x += d.vx * dt; d.y += d.vy * dt;
      d.rot += d.vrot * dt; d.life -= dt;
      if (d.burning && Rand01() < dt * 14.0f) {
        particles.push_back({d.x, d.y, (Rand01() - 0.5f) * 18.0f, -18.0f, 1.6f, 0.25f, 0.25f, Rand01() < 0.5f ? Color::Hex(0xFB923C) : Color::Hex(0xFDE047), true});
      }
      if (d.y >= groundY + 4.0f) {
        if (splashes.size() < 32) {
          splashes.push_back({d.x, groundY + 6.0f + Rand01() * (riverH - 8.0f), 2.5f, 14.0f + Rand01() * 7.0f, 0.55f, 0.55f});
        }
        PlaySfx(SfxId::WaterSplash, d.x);
        AddParticles(d.x, groundY + 4.0f, Color::Hex(0xE0F2FE), 6, 75.0f, 0.35f, false);
        debris.erase(debris.begin() + i);
      } else if (d.life <= 0.0f) {
        debris.erase(debris.begin() + i);
      }
    }
  }

  void StartWave(int w) {
    wave = w;
    waveBoss = (w > 0 && w % 5 == 0);
    waveNoLoss = true;
    int count = 8 + (int)std::floor(w * 3.8f + std::max(0, w - 3) * 1.6f);
    if (waveBoss) count = (int)std::round(count * 1.25f);
    if (hardcore) count = (int)std::round(count * 1.20f);
    waveRemToSpawn = count;
    waveTotalPlanned = count;
    waveSpawned = 0;
    waveKabPacks = 0; waveBallisticSent = 0; waveFab3000Sent = 0; waveKinzhalSent = 0;
    waveScoutSent = 0; waveBanderolSent = 0; waveGeran5Sent = 0;
    spawnTimer = 0.75f;
    const auto& T = GetStrings(lang);
    waveToastMain = waveBoss ? std::string(T.bossBanner) + " · " + T.wave + " " + std::to_string(w)
                             : std::string(T.wave) + " " + std::to_string(w) + (hardcore ? " [HC]" : "");
    waveToastSub = waveBoss ? T.bossSub : T.heroSub;
    waveToastTimer = waveBoss ? 2.8f : 1.75f;
    PlaySfx(SfxId::WaveStart, playX(0.5f));
  }

  int PickTargetBuilding() {
    std::vector<int> cands;
    for (int i = 0; i < (int)buildings.size(); ++i) {
      float cx = buildings[i].x + buildings[i].w * 0.5f;
      if (cx >= playL + 26.0f && cx <= playR - 26.0f && buildings[i].h >= 24.0f) cands.push_back(i);
    }
    if (cands.empty()) return -1;
    std::vector<int> tall;
    for (int i : cands) if (buildings[i].h >= 36.0f && buildings[i].hit < 2) tall.push_back(i);
    const auto& pool = tall.empty() ? cands : tall;
    return pool[(size_t)(Rand01() * pool.size()) % pool.size()];
  }

  void DamageBuilding(int bIdx, const Enemy& e) {
    if (bIdx < 0 || bIdx >= (int)buildings.size()) return;
    auto& b = buildings[bIdx];
    float cx = std::clamp(e.x, b.x + 4.0f, b.x + b.w - 4.0f);
    float topY = groundY - b.h;
    float hitY = std::clamp(e.y, topY + 3.0f, groundY - 10.0f);
    bool heavy = (e.kind == EnemyKind::Ballistic || e.kind == EnemyKind::Missile || e.kind == EnemyKind::Kab);
    ++b.hit;
    b.hitFlash = 0.62f;
    b.burnTimer = std::max(b.burnTimer, 28.0f + Rand01() * 14.0f);
    b.hasAntenna = false;
    float crR = heavy ? std::min(b.w * 0.44f, 9.5f) : std::min(b.w * 0.36f, 7.2f);
    if (hitY <= topY + b.h * 0.45f && b.h > 22.0f) {
      b.h = std::max(18.0f, b.h - std::min(heavy ? 18.0f : 11.0f, b.h * 0.28f));
      b.ruinedRoof = true;
    }
    float relX = std::clamp(cx - b.x, 3.0f, b.w - 3.0f);
    float relY = std::clamp(hitY - (groundY - b.h), 4.0f, b.h - 6.0f);
    if (b.craters.size() < 3) b.craters.push_back({relX, relY, crR, Rand01() * 6.28f});
    for (auto& win : b.wins) {
      if (heavy || std::hypot(win.wx - relX, win.wy - relY) < crR * 2.1f) win.broken = true;
    }
    combo = 1;
    shake = std::max(shake, heavy ? 15.0f : 10.0f);
    KickCamZoom(heavy ? 0.022f : 0.013f);
    skyFlash = std::max(skyFlash, heavy ? 0.34f : 0.22f);
    PlaySfx(SfxId::BuildingHit, cx);
    AddBurst(cx, hitY, heavy ? 48.0f : 34.0f, 0.46f, false);
    AddParticles(cx, hitY, Color::Hex(0xFB923C), heavy ? 28 : 18, 210.0f, 0.78f, true);
    AddParticles(cx, hitY, Color::Hex(0x94A3B8), 14, 145.0f, 0.65f, false);
    AddFloatText(cx, std::min(hitY - 22.0f, groundY - b.h - 14.0f), GetStrings(lang).buildingHit, Color::Hex(0xFB923C), 13.0f);
    // Dispatch fire truck!
    bool already = false;
    for (const auto& u : cityUnits) if (u.bldIdx == bIdx) { already = true; break; }
    if (!already && cityUnits.size() < 4) {
      bool fromL = cx < W * 0.5f;
      cityUnits.push_back({fromL ? -22.0f : W + 22.0f, cx, Rand01() * 6.28f, fromL ? 1 : -1, bIdx, false});
      PlaySfx(SfxId::CitySiren, cx);
    }
  }

  void SpawnWavePacket() {
    int maxCluster = wave >= 7 ? 4 : (wave >= 4 ? 3 : 2);
    float swarmChance = std::min(0.68f, 0.18f + wave * 0.075f);
    if (waveRemToSpawn >= 2 && Rand01() < swarmChance) {
      int cn = std::min(waveRemToSpawn, 2 + (maxCluster > 2 && Rand01() < 0.45f ? 1 : 0) + (maxCluster > 3 && Rand01() < 0.35f ? 1 : 0));
      float leadX = playL + 48.0f + Rand01() * (playW - 96.0f);
      bool pincer = Rand01() < 0.45f;
      for (int i = 0; i < cn; ++i) {
        float px = pincer ? (i % 2 == 0 ? playL + 28.0f + i * 16.0f : playR - 28.0f - i * 16.0f)
                          : std::clamp(leadX + (i - (cn - 1) * 0.5f) * 34.0f, playL + 26.0f, playR - 26.0f);
        EnemyKind k = EnemyKind::Shahed;
        float r = Rand01();
        if (wave >= 2 && r < 0.22f) k = EnemyKind::Geran5;
        else if (wave >= 2 && r < 0.48f) k = EnemyKind::Jet;
        else if (wave >= 3 && r < 0.58f) k = EnemyKind::Heavy;
        SpawnEnemy(k, px);
      }
      waveRemToSpawn -= cn;
    } else {
      SpawnEnemy(static_cast<EnemyKind>(255), -1.0f);
      waveRemToSpawn -= 1;
    }
  }

  void SpawnEnemy(EnemyKind forced, float startX) {
    std::vector<int> alive;
    for (int i = 0; i < 3; ++i) if (plants[i].hp > 0) alive.push_back(i);
    if (alive.empty()) return;
    int tgtId = alive[(size_t)(Rand01() * alive.size()) % alive.size()];
    const auto& target = plants[tgtId];
    ++waveSpawned;

    EnemyKind kind = forced;
    if (static_cast<uint8_t>(forced) == 255) {
      int maxBall = wave < 5 ? 0 : (wave == 5 ? 1 : (wave <= 7 ? 2 : 2 + (wave - 6) / 2));
      int maxKab  = wave < 3 ? 0 : (wave == 3 ? 1 : (wave <= 5 ? 2 : (wave <= 7 ? 3 : 3 + (wave - 6) / 2)));
      int maxFab  = wave < 4 ? 0 : (wave >= 8 ? 2 : 1);
      int maxKinz = (wave >= 6 || waveBoss) ? (wave >= 10 ? 2 : 1) : 0;
      int maxScout = wave < 3 ? 0 : (wave >= 6 ? 2 : 1);
      float pFrac = (float)waveSpawned / std::max(1.0f, (float)waveTotalPlanned);
      bool hasScout = false;
      for (const auto& e : enemies) if (e.kind == EnemyKind::Scout) { hasScout = true; break; }

      if (waveBoss && waveScoutSent == 0 && waveSpawned == 2) kind = EnemyKind::Scout;
      else if (waveBoss && waveFab3000Sent == 0 && pFrac >= 0.42f) kind = EnemyKind::Fab3000;
      else if (waveBoss && waveKinzhalSent == 0 && pFrac >= 0.65f) kind = EnemyKind::Kinzhal;
      else if (wave >= 6 && waveKinzhalSent == 0 && waveSpawned >= 6) kind = EnemyKind::Kinzhal;
      else if (wave >= 5 && waveBallisticSent == 0 && waveSpawned >= (waveBoss ? 7 : 2)) kind = EnemyKind::Ballistic;
      else if (wave >= 4 && waveFab3000Sent == 0 && waveSpawned >= 5) kind = EnemyKind::Fab3000;
      else if (wave >= 3 && waveKabPacks == 0 && waveSpawned >= 2) kind = EnemyKind::Kab;
      else if (wave >= 3 && waveScoutSent == 0 && waveSpawned >= 3) kind = EnemyKind::Scout;
      else if (wave >= 3 && waveBanderolSent == 0 && waveSpawned >= 4) kind = EnemyKind::Banderol;
      else if (wave >= 2 && waveGeran5Sent == 0 && waveSpawned >= 3) kind = EnemyKind::Geran5;
      else {
        float r = Rand01();
        float kinzP = (wave >= 6 || waveBoss) && waveKinzhalSent < maxKinz ? 0.045f : 0.0f;
        float ballP = kinzP + (wave >= 5 ? std::min(0.18f, 0.08f + (wave - 5) * 0.022f) : 0.0f);
        float fabP  = ballP + (wave >= 4 && waveFab3000Sent < maxFab ? 0.055f : 0.0f);
        float kabP  = fabP  + (wave >= 3 && waveKabPacks < maxKab ? std::min(0.16f, 0.085f + (wave - 3) * 0.015f) : 0.0f);
        float misP  = kabP  + (wave >= 4 ? std::min(0.14f, 0.085f + (wave - 4) * 0.012f) : 0.0f);
        float bandP = misP  + (wave >= 3 ? std::min(0.14f, 0.08f + (wave - 3) * 0.014f) : 0.0f);
        float g5P   = bandP + (wave >= 2 ? std::min(0.15f, 0.095f + (wave - 2) * 0.012f) : 0.0f);
        if (r < kinzP) kind = EnemyKind::Kinzhal;
        else if (wave >= 5 && waveBallisticSent < maxBall && r < ballP) kind = EnemyKind::Ballistic;
        else if (wave >= 4 && waveFab3000Sent < maxFab && r < fabP) kind = EnemyKind::Fab3000;
        else if (wave >= 3 && waveKabPacks < maxKab && r < kabP) kind = EnemyKind::Kab;
        else if (wave >= 4 && r < misP) kind = EnemyKind::Missile;
        else if (wave >= 3 && r < bandP) kind = EnemyKind::Banderol;
        else if (wave >= 2 && r < g5P) kind = EnemyKind::Geran5;
        else if (wave >= 3 && waveScoutSent < maxScout && !hasScout && r < g5P + 0.06f) kind = EnemyKind::Scout;
        else if (wave >= 3 && r < g5P + 0.14f) kind = EnemyKind::Heavy;
        else if (wave >= 3 && r < g5P + 0.21f) kind = EnemyKind::Decoy;
        else if (wave >= 2 && r < g5P + 0.34f) kind = EnemyKind::Jet;
        else kind = EnemyKind::Shahed;
      }
    }

    float sx = startX >= 0.0f ? std::clamp(startX, playL + 24.0f, playR - 24.0f) : (playL + 24.0f + Rand01() * (playW - 48.0f));
    float baseSpeed = std::max(44.0f, H / 10.6f) * (1.0f + (wave - 1) * 0.075f) * (hardcore ? 1.18f : 1.0f);

    if (kind == EnemyKind::Kinzhal) {
      ++waveKinzhalSent;
      float delay = 14.0f + Rand01() * 4.0f;
      int side = Rand01() < 0.5f ? -1 : 1;
      float kx = std::clamp(target.x + (Rand01() - 0.5f) * 44.0f, playL + 36.0f, playR - 36.0f);
      mig31Sorties.push_back({side < 0 ? -70.0f : W + 70.0f, std::max(86.0f, groundY * 0.15f), std::max(310.0f, W * 0.58f), 0.0f, side < 0 ? 1 : -1, {}});
      PlaySfx(SfxId::KinzhalWarn, kx);
      PlaySfx(SfxId::Su34Pass, kx);
      warnings.push_back({EnemyKind::Kinzhal, nextSalvoId++, true, kx, tgtId, -1, 0, 0, delay, delay, baseSpeed * 3.65f, false});
      return;
    }
    if (kind == EnemyKind::Scout) {
      ++waveScoutSent;
      int dir = Rand01() < 0.5f ? 1 : -1;
      float scX = dir > 0 ? playL - 18.0f : playR + 18.0f;
      float scY = std::max(96.0f, groundY * (0.21f + Rand01() * 0.10f));
      float scSpd = std::max(60.0f, playW * 0.14f);
      EnemyWrap ew; ew.uid = nextUid_++; ew.kind = EnemyKind::Scout;
      ew.x = scX; ew.baseX = scX; ew.y = scY; ew.vx = dir * scSpd; ew.vy = 0.0f; ew.speed = scSpd; ew.dir = dir;
      ew.hp = 2; ew.maxHp = 2; ew.radius = 17.0f; ew.pts = 240; ew.targetId = tgtId; ew.phase = Rand01() * 6.28f;
      enemies.push_back(std::move(ew));
      return;
    }
    if (kind == EnemyKind::Ballistic) {
      ++waveBallisticSent;
      int salvoN = wave >= 7 ? 3 : (Rand01() < 0.55f ? 3 : 2);
      float delay = 10.0f + Rand01() * 9.0f;
      int sid = nextSalvoId++;
      PlaySfx(SfxId::WaveStart, playX(0.5f));
      for (int k = 0; k < salvoN; ++k) {
        int bIdx = (k == salvoN - 1 && salvoN >= 2 && Rand01() < 0.62f) ? PickTargetBuilding() : -1;
        float bxT = bIdx >= 0 ? (buildings[bIdx].x + buildings[bIdx].w * 0.5f) : plants[alive[(tgtId + k) % alive.size()]].x;
        float byT = bIdx >= 0 ? (groundY - buildings[bIdx].h * 0.58f) : 0.0f;
        float bx = std::clamp(bxT + (Rand01() - 0.5f) * 68.0f, playL + 28.0f, playR - 28.0f);
        float bd = delay + k * (0.48f + Rand01() * 0.25f);
        warnings.push_back({EnemyKind::Ballistic, sid, k == 0, bx, alive[(tgtId + k) % alive.size()], bIdx, bxT, byT, bd, bd, baseSpeed * 3.05f, false});
      }
      return;
    }
    if (kind == EnemyKind::Fab3000) {
      ++waveFab3000Sent;
      float delay = 10.0f + Rand01() * 4.0f;
      int side = Rand01() < 0.5f ? -1 : 1;
      float dropX = std::clamp(playX(0.34f + Rand01() * 0.32f), playL + 54.0f, playR - 54.0f);
      PlaySfx(SfxId::Fab3000Warn, dropX);
      PlaySfx(SfxId::Su34Pass, dropX);
      SpawnSu34Sortie(side, 1, dropX, false);
      int fabTgt = plants[1].hp > 0 ? 1 : tgtId;
      warnings.push_back({EnemyKind::Fab3000, nextSalvoId++, true, dropX, fabTgt, -1, 0, 0, delay, delay, baseSpeed * 1.18f, false});
      return;
    }
    if (kind == EnemyKind::Kab) {
      ++waveKabPacks;
      int packN = wave >= 7 ? (Rand01() < 0.5f ? 5 : 6) : (Rand01() < 0.5f ? 4 : 5);
      float delay = 10.0f + Rand01() * 10.0f;
      int sid = nextSalvoId++;
      int side = Rand01() < 0.5f ? -1 : 1;
      float anchorX = side < 0 ? (playL + 28.0f + Rand01() * playW * 0.2f) : (playR - 28.0f - Rand01() * playW * 0.2f);
      PlaySfx(SfxId::WaveStart, anchorX);
      PlaySfx(SfxId::Su34Pass, anchorX);
      SpawnSu34Sortie(side, packN, anchorX, false);
      for (int k = 0; k < packN; ++k) {
        int bIdx = (k > 0 && Rand01() < 0.34f) ? PickTargetBuilding() : -1;
        float bxT = bIdx >= 0 ? (buildings[bIdx].x + buildings[bIdx].w * 0.5f) : 0.0f;
        float byT = bIdx >= 0 ? (groundY - buildings[bIdx].h * 0.58f) : 0.0f;
        float bx = std::clamp(anchorX + (k - (packN - 1) * 0.5f) * 26.0f, playL + 24.0f, playR - 24.0f);
        float bd = delay + k * 0.55f;
        warnings.push_back({EnemyKind::Kab, sid, k == 0, bx, alive[(tgtId + k) % alive.size()], bIdx, bxT, byT, bd, bd, baseSpeed * 1.48f, false});
      }
      return;
    }
    if (kind == EnemyKind::Banderol || kind == EnemyKind::Missile) {
      if (kind == EnemyKind::Banderol) ++waveBanderolSent;
      int bIdx = Rand01() < 0.36f ? PickTargetBuilding() : -1;
      float bxT = bIdx >= 0 ? (buildings[bIdx].x + buildings[bIdx].w * 0.5f) : 0.0f;
      float byT = bIdx >= 0 ? (groundY - buildings[bIdx].h * 0.58f) : 0.0f;
      PlaySfx(kind == EnemyKind::Banderol ? SfxId::BanderolWarn : SfxId::MissileWarn, sx);
      float td = kind == EnemyKind::Banderol ? 0.85f : 0.90f;
      warnings.push_back({kind, nextSalvoId++, true, sx, tgtId, bIdx, bxT, byT, td, td, baseSpeed * (kind == EnemyKind::Banderol ? 1.92f : 2.25f), false});
      return;
    }

    float spd = baseSpeed, rad = 15.0f, wAmp = wave >= 2 ? (12.0f + std::min(22.0f, wave * 2.2f)) : 4.0f, wFreq = 2.0f;
    int hp = 1, pts = 100;
    if (kind == EnemyKind::Jet)         { spd = baseSpeed * 1.65f; rad = 14.0f; pts = 160; wAmp = 6.0f; }
    else if (kind == EnemyKind::Geran5) { ++waveGeran5Sent; spd = baseSpeed * 1.48f; hp = 2; rad = 16.0f; pts = 260; wAmp = 10.0f; wFreq = 2.5f; }
    else if (kind == EnemyKind::Heavy)  { spd = baseSpeed * 0.78f; hp = 2; rad = 20.0f; pts = 220; wAmp = 5.0f; }
    else if (kind == EnemyKind::Decoy)  { spd = baseSpeed * 1.15f; hp = 1; rad = 14.0f; pts = 0; wAmp = 34.0f; wFreq = 4.2f; }

    int bIdx = ((kind == EnemyKind::Geran5 && Rand01() < 0.28f) || (kind == EnemyKind::Jet && Rand01() < 0.20f)) ? PickTargetBuilding() : -1;
    float aimX = bIdx >= 0 ? (buildings[bIdx].x + buildings[bIdx].w * 0.5f) : target.x;
    float aimY = bIdx >= 0 ? (groundY - buildings[bIdx].h * 0.55f) : (target.y - 18.0f);
    float dx = aimX - sx, dy = aimY - (-22.0f);
    float d = std::max(1.0f, std::hypot(dx, dy));

    EnemyWrap ew; ew.uid = nextUid_++; ew.kind = kind;
    ew.x = sx; ew.baseX = sx; ew.y = -22.0f;
    ew.vx = (dx / d) * spd; ew.vy = (dy / d) * spd; ew.speed = spd;
    ew.hp = hp; ew.maxHp = hp; ew.radius = rad; ew.pts = pts;
    ew.targetId = tgtId; ew.targetBldIdx = bIdx; ew.bldX = aimX; ew.bldY = aimY;
    ew.phase = Rand01() * 6.28f; ew.weaveAmp = wAmp; ew.weaveFreq = wFreq;
    enemies.push_back(std::move(ew));
  }

  void UpdateWarnings(float dt) {
    for (int i = (int)warnings.size() - 1; i >= 0; --i) {
      auto& wn = warnings[i];
      wn.timer -= dt;
      if (!wn.terminalWarned && (wn.kind == EnemyKind::Ballistic || wn.kind == EnemyKind::Kinzhal) && wn.timer <= 1.8f) {
        wn.terminalWarned = true;
        PlaySfx(wn.kind == EnemyKind::Kinzhal ? SfxId::KinzhalWarn : SfxId::MissileWarn, wn.x);
      }
      if (wn.timer <= 0.0f) {
        const auto& target = plants[std::clamp(wn.targetId, 0, 2)];
        bool hasBld = wn.targetBldIdx >= 0 && wn.targetBldIdx < (int)buildings.size();
        float aimX = hasBld ? wn.bldX : target.x;
        float aimY = hasBld ? wn.bldY : (target.y - 18.0f);
        float dx = aimX - wn.x, dy = aimY - (-22.0f);
        float d = std::max(1.0f, std::hypot(dx, dy));

        EnemyWrap ew; ew.uid = nextUid_++; ew.kind = wn.kind;
        ew.x = wn.x; ew.baseX = wn.x; ew.y = -22.0f; ew.speed = wn.speed;
        ew.targetId = wn.targetId; ew.targetBldIdx = wn.targetBldIdx; ew.bldX = wn.bldX; ew.bldY = wn.bldY;
        ew.phase = Rand01() * 6.28f;
        if (wn.kind == EnemyKind::Kinzhal) {
          ew.vx = (dx / d) * wn.speed; ew.vy = (dy / d) * wn.speed;
          ew.hp = 2; ew.maxHp = 2; ew.radius = 15.0f; ew.pts = 550;
        } else if (wn.kind == EnemyKind::Ballistic) {
          ew.vx = (dx / d) * wn.speed; ew.vy = (dy / d) * wn.speed;
          ew.hp = 2; ew.maxHp = 2; ew.radius = 16.0f; ew.pts = 420;
        } else if (wn.kind == EnemyKind::Fab3000) {
          float fallT = std::max(2.4f, (groundY * 0.85f) / std::max(115.0f, wn.speed));
          ew.vx = dx / fallT; ew.vy = std::max(56.0f, wn.speed * 0.42f); ew.gKab = wn.speed * 0.62f;
          ew.hp = 4; ew.maxHp = 4; ew.radius = 23.0f; ew.pts = 650;
        } else if (wn.kind == EnemyKind::Kab) {
          float fallT = std::max(1.5f, (groundY * 0.85f) / std::max(130.0f, wn.speed));
          ew.vx = dx / fallT; ew.vy = std::max(68.0f, wn.speed * 0.46f); ew.gKab = wn.speed * 0.68f;
          ew.hp = 2; ew.maxHp = 2; ew.radius = 18.0f; ew.pts = 280;
        } else if (wn.kind == EnemyKind::Banderol) {
          ew.vx = (dx / d) * wn.speed; ew.vy = (dy / d) * wn.speed;
          ew.hp = 1; ew.maxHp = 1; ew.radius = 14.0f; ew.pts = 290; ew.weaveAmp = 14.0f; ew.weaveFreq = 3.2f;
        } else {
          ew.vx = (dx / d) * wn.speed; ew.vy = (dy / d) * wn.speed;
          ew.hp = 1; ew.maxHp = 1; ew.radius = 15.0f; ew.pts = 320;
        }
        enemies.push_back(std::move(ew));
        warnings.erase(warnings.begin() + i);
      }
    }
  }

  void UpdateEnemies(float dt) {
    bool scoutActive = false;
    for (const auto& en : enemies) if (en.kind == EnemyKind::Scout) { scoutActive = true; break; }
    bool ewJam = ewActive > 0.0f;

    for (int i = (int)enemies.size() - 1; i >= 0; --i) {
      auto& e = enemies[i];
      if (e.fabShockKill) {
        CreditEnemyKill(e, false, "", false);
        enemies.erase(enemies.begin() + i);
        continue;
      }
      e.age += dt;
      if (e.hitFlash > 0.0f) e.hitFlash = std::max(0.0f, e.hitFlash - dt);

      if (e.kind == EnemyKind::Scout) {
        e.baseX += e.vx * dt; e.x = e.baseX;
        e.y += std::sin(e.age * 1.9f + e.phase) * 9.0f * dt;
        if (e.x > playR - 24.0f && e.vx > 0.0f) { e.vx = -std::fabs(e.vx); e.dir = -1; }
        else if (e.x < playL + 24.0f && e.vx < 0.0f) { e.vx = std::fabs(e.vx); e.dir = 1; }
        e.trail.push_back({e.x, e.y});
        if (e.trail.size() > 14) e.trail.erase(e.trail.begin());
        continue;
      }

      bool hasBld = e.targetBldIdx >= 0 && e.targetBldIdx < (int)buildings.size();
      if (!hasBld && (e.targetId < 0 || e.targetId >= 3 || plants[e.targetId].hp <= 0)) {
        for (int p = 0; p < 3; ++p) if (plants[p].hp > 0) {
          e.targetId = p;
          float dx = plants[p].x - e.x, dy = (plants[p].y - 18.0f) - e.y;
          float d = std::max(1.0f, std::hypot(dx, dy));
          e.vx = (dx / d) * e.speed; e.vy = (dy / d) * e.speed;
          break;
        }
      }

      float sSpd = (scoutActive && (e.kind == EnemyKind::Kab || e.kind == EnemyKind::Fab3000 || e.kind == EnemyKind::Ballistic || e.kind == EnemyKind::Kinzhal)) ? 1.18f : 1.0f;
      bool ewSusc = ewJam && e.kind != EnemyKind::Ballistic && e.kind != EnemyKind::Kinzhal && e.kind != EnemyKind::Fab3000 && e.kind != EnemyKind::Decoy;

      if ((e.kind == EnemyKind::Kab || e.kind == EnemyKind::Fab3000) && e.gKab > 0.0f) {
        e.vy += e.gKab * sSpd * dt;
        if (!ewSusc) {
          float ax = hasBld ? e.bldX : plants[std::clamp(e.targetId, 0, 2)].x;
          float ay = hasBld ? e.bldY : (plants[std::clamp(e.targetId, 0, 2)].y - 18.0f);
          if (e.y < ay - 24.0f) {
            float desVx = (ax - e.baseX) / std::max(0.35f, (ay - e.y) / std::max(60.0f, e.vy));
            e.vx += (desVx - e.vx) * std::min(1.0f, dt * 1.9f);
          }
        }
      } else if (e.kind == EnemyKind::Ballistic || e.kind == EnemyKind::Kinzhal) {
        e.vy *= (1.0f + dt * (e.kind == EnemyKind::Kinzhal ? 0.30f : 0.22f));
      }

      if (ewSusc) {
        e.vx += std::sin(time * 9.5f + e.phase) * 185.0f * dt;
        e.baseX += e.vx * dt;
        e.y += e.vy * 0.72f * dt;
      } else {
        e.baseX += e.vx * sSpd * dt;
        e.y += e.vy * sSpd * dt;
      }
      float weave = e.weaveAmp > 0.0f ? std::sin(e.age * e.weaveFreq + e.phase) * e.weaveAmp : 0.0f;
      e.x = ewSusc ? (e.baseX + weave) : std::clamp(e.baseX + weave, playL + 14.0f, playR - 14.0f);
      if (ewSusc && (e.x < playL - 44.0f || e.x > playR + 44.0f)) {
        enemies.erase(enemies.begin() + i);
        continue;
      }
      e.trail.push_back({e.x, e.y});
      size_t maxT = (e.kind == EnemyKind::Kinzhal || e.kind == EnemyKind::Ballistic) ? 20 : 12;
      if (e.trail.size() > maxT) e.trail.erase(e.trail.begin());

      if (hasBld && e.y >= std::min(groundY - 16.0f, e.bldY > 0.0f ? e.bldY : (groundY - buildings[e.targetBldIdx].h * 0.55f))) {
        DamageBuilding(e.targetBldIdx, e);
        enemies.erase(enemies.begin() + i);
        continue;
      }
      if (e.y >= groundY - 14.0f) {
        if (e.kind == EnemyKind::Fab3000) {
          float fx = e.x;
          enemies.erase(enemies.begin() + i);
          DetonateFab3000Ground(fx);
          return;
        }
        if (e.kind != EnemyKind::Decoy) {
          int dmg = (e.kind == EnemyKind::Kinzhal) ? 3
                  : ((e.kind == EnemyKind::Heavy || e.kind == EnemyKind::Kab || e.kind == EnemyKind::Ballistic || e.kind == EnemyKind::Geran5 || e.kind == EnemyKind::Banderol) ? 2 : 1);
          int pIdx = std::clamp(e.targetId, 0, 2);
          if (plants[pIdx].hp <= 0) {
            for (int k = 0; k < 3; ++k) if (plants[k].hp > 0) { pIdx = k; break; }
          }
          DamagePlant(pIdx, dmg);
        }
        enemies.erase(enemies.begin() + i);
      }
    }
  }

  void UpdateShells(float dt) {
    for (int i = (int)shells.size() - 1; i >= 0; --i) {
      auto& s = shells[i];
      s.x += s.vx * dt; s.y += s.vy * dt; s.timeLeft -= dt;
      if (s.timeLeft <= 0.0f) {
        float tx = s.tx, ty = s.ty;
        shells.erase(shells.begin() + i);
        DetonateFlak(tx, ty, false);
      }
    }
  }

  EnemyWrap* FindEnemyByUid(uint32_t uid, int* outIdx = nullptr) {
    for (size_t i = 0; i < enemies.size(); ++i) {
      if (enemies[i].uid == uid) {
        if (outIdx) *outIdx = (int)i;
        return &enemies[i];
      }
    }
    return nullptr;
  }

  void UpdatePatriots(float dt) {
    for (int i = (int)patriots.size() - 1; i >= 0; --i) {
      auto& p = patriots[i];
      p.life -= dt;
      EnemyWrap* tgt = FindEnemyByUid(p.targetUid);
      if (!tgt) {
        for (auto& e : enemies) if (e.kind != EnemyKind::Decoy) { p.targetUid = e.uid; tgt = &e; break; }
      }
      if (tgt) {
        float dx = tgt->x - p.x, dy = tgt->y - p.y;
        float dist = std::max(1.0f, std::hypot(dx, dy));
        p.vx += ((dx / dist) * p.speed - p.vx) * std::min(1.0f, dt * 12.0f);
        p.vy += ((dy / dist) * p.speed - p.vy) * std::min(1.0f, dt * 12.0f);
        if (dist < 24.0f) {
          float hx = tgt->x, hy = tgt->y;
          patriots.erase(patriots.begin() + i);
          DetonateFlak(hx, hy, true);
          continue;
        }
      }
      p.x += p.vx * dt; p.y += p.vy * dt;
      p.trail.push_back({p.x, p.y});
      if (p.trail.size() > 20) p.trail.erase(p.trail.begin());
      if (p.life <= 0.0f || p.y < -40.0f) patriots.erase(patriots.begin() + i);
    }
  }

  void UpdateAutoAD(float dt) {
    auto dec = [&](float& v) { if (v > 0.0f) v = std::max(0.0f, v - dt); };
    dec(flMvgL); dec(flMvgR); dec(flMpL); dec(flMpR); dec(flIris); dec(flNasams);

    bool scoutActive = false;
    for (const auto& e : enemies) if (e.kind == EnemyKind::Scout) { scoutActive = true; break; }
    float scoutMissAdd = scoutActive ? 0.08f : 0.0f;

    // 0. MVG 12.7mm Pickups (soft drones only!)
    if (upgMvg > 0) {
      float mvgCd = upgMvg == 1 ? 2.1f : (upgMvg == 2 ? 1.75f : 1.35f);
      auto tickMvg = [&](float& timer, float& flash, float& aim, float sx) {
        timer = std::max(0.0f, timer - dt);
        if (timer > 0.0f) return;
        if (ammoMvg <= 0) { timer = 0.5f; return; }
        int best = -1; float bestScore = -1e9f;
        for (size_t i = 0; i < enemies.size(); ++i) {
          const auto& e = enemies[i];
          if ((e.kind != EnemyKind::Shahed && e.kind != EnemyKind::Jet && e.kind != EnemyKind::Scout) || e.y < 36.0f) continue;
          float sc = e.y + (e.kind == EnemyKind::Scout ? 160.0f : 0.0f);
          if (sc > bestScore) { bestScore = sc; best = (int)i; }
        }
        if (best >= 0) {
          const auto& tgt = enemies[best];
          int rds = std::min(upgMvg >= 3 ? 4 : 3, ammoMvg);
          ammoMvg -= rds;
          timer = mvgCd; flash = 0.24f;
          float lx = tgt.x + tgt.vx * 0.24f, ly = tgt.y + tgt.vy * 0.24f;
          float baseAng = std::atan2(ly - (groundY - 12.0f), lx - sx);
          aim = baseAng;
          float sp = std::max(680.0f, H * 1.05f);
          for (int r = 0; r < rds; ++r) {
            float a = baseAng + (Rand01() - 0.5f) * 0.14f;
            mvgTracers.push_back({sx, groundY - 12.0f, std::cos(a) * sp, std::sin(a) * sp, 1.35f});
          }
          PlaySfx(SfxId::HmgBurst, sx);
        } else {
          timer = 0.35f;
        }
      };
      tickMvg(adMvgL, flMvgL, mvgAimL, playX(0.125f));
      if (upgMvg >= 2) tickMvg(adMvgR, flMvgR, mvgAimR, playX(0.875f));
    }
    // Update 12.7mm tracer impacts
    for (int i = (int)mvgTracers.size() - 1; i >= 0; --i) {
      auto& tr = mvgTracers[i];
      tr.x += tr.vx * dt; tr.y += tr.vy * dt; tr.life -= dt;
      bool hit = false;
      for (int j = (int)enemies.size() - 1; j >= 0; --j) {
        auto& e = enemies[j];
        if (e.kind != EnemyKind::Shahed && e.kind != EnemyKind::Jet && e.kind != EnemyKind::Scout) continue;
        if (std::hypot(e.x - tr.x, e.y - tr.y) <= e.radius * entityScale + 8.0f) {
          hit = true;
          e.hp -= 1;
          if (e.hp <= 0) {
            CreditEnemyKill(e, true, "MBG", false);
            PlaySfx(SfxId::KillBoom, e.x, 1.0f);
            enemies.erase(enemies.begin() + j);
          } else {
            e.hitFlash = 0.2f;
            AddParticles(e.x, e.y, Color::Hex(0xFDE047), 8, 120.0f, 0.3f, true);
          }
          break;
        }
      }
      if (hit || tr.life <= 0.0f || tr.y < -20.0f || tr.x < -20.0f || tr.x > W + 20.0f) {
        mvgTracers.erase(mvgTracers.begin() + i);
      }
    }

    // Mechanical SAM Canister Reload timers
    static const char* samNames[4] = {"PATRIOT", "PZRK", "IRIS-T", "NASAMS"};
    for (int si = 0; si < 4; ++si) {
      SamKind sk = static_cast<SamKind>(si);
      if (!SamDeployed(sk)) continue;
      if (reload[si] > 0.0f) {
        reload[si] = std::max(0.0f, reload[si] - dt);
        if (reload[si] <= 0.0f) {
          clip[si] = std::min(CLIP_MAX[si], SamAmmo(sk));
          float sx = SamSiteX(sk);
          PlaySfx(SfxId::SamReloadDone, sx);
          AddParticles(sx, groundY - 14.0f, si == 3 ? Color::Hex(0xFBBF24) : Color::Hex(0x38BDF8), 10, 95.0f, 0.42f, true);
          AddFloatText(sx, groundY - 40.0f, std::string(samNames[si]) + " " + GetStrings(lang).samReloaded, Color::Hex(0x7DD3FC), 12.0f);
        }
      } else if (clip[si] <= 0 && SamAmmo(sk) > 0) {
        StartSamReload(sk);
      }
    }

    auto pickTarget = [&](bool allowBallistic, bool preferHeavy) -> int {
      int best = -1; float bestScore = -1e9f;
      for (size_t i = 0; i < enemies.size(); ++i) {
        const auto& e = enemies[i];
        if (e.kind == EnemyKind::Decoy || e.y < 18.0f) continue;
        if (!allowBallistic && (e.kind == EnemyKind::Ballistic || e.kind == EnemyKind::Kinzhal)) continue;
        float s = e.y;
        if (preferHeavy) {
          if (e.kind == EnemyKind::Kinzhal) s += 720.0f;
          else if (e.kind == EnemyKind::Fab3000) s += 680.0f;
          else if (e.kind == EnemyKind::Ballistic) s += 620.0f;
          else if (e.kind == EnemyKind::Missile) s += 320.0f;
          else if (e.kind == EnemyKind::Banderol) s += 285.0f;
          else if (e.kind == EnemyKind::Kab) s += 260.0f;
          else if (e.kind == EnemyKind::Geran5) s += 210.0f;
          else if (e.kind == EnemyKind::Heavy) s += 160.0f;
          else if (e.kind == EnemyKind::Scout) s += 140.0f;
        } else {
          if (e.kind == EnemyKind::Fab3000) s += 180.0f;
          else if (e.kind == EnemyKind::Scout) s += 155.0f;
          else if (e.kind == EnemyKind::Banderol) s += 135.0f;
          else if (e.kind == EnemyKind::Kab) s += 120.0f;
          else if (e.kind == EnemyKind::Jet) s += 80.0f;
        }
        for (const auto& m : adMissiles) if (m.targetUid == e.uid) { s -= 260.0f; break; }
        if (s > bestScore) { bestScore = s; best = (int)i; }
      }
      return best;
    };

    // 1. MANPADS Stinger
    if (upgManpads > 0 && reload[1] <= 0.0f) {
      float cd = upgManpads == 1 ? 5.0f : (upgManpads == 2 ? 4.2f : 3.5f);
      auto tickMp = [&](float& t, float& cdMax, float& fl, float sx) {
        t = std::max(0.0f, t - dt);
        if (t > 0.0f) return;
        if (ammoManpads <= 0 || clip[1] <= 0 || reload[1] > 0.0f) { t = 0.45f; return; }
        int ti = pickTarget(false, false);
        if (ti < 0) { t = 0.4f; return; }
        const auto& tgt = enemies[ti];
        --ammoManpads; clip[1] = std::max(0, std::min(ammoManpads, clip[1] - 1));
        t = cd; cdMax = cd; fl = 0.22f;
        float ang = std::atan2((tgt.y - 10.0f) - (groundY - 10.0f), tgt.x - sx);
        float sp = std::max(490.0f, H * 0.78f);
        float mc = ((tgt.kind == EnemyKind::Jet || tgt.kind == EnemyKind::Kab || tgt.kind == EnemyKind::Missile || tgt.kind == EnemyKind::Banderol) ? 0.24f : 0.12f) + scoutMissAdd;
        adMissiles.push_back({AdMissileKind::Stinger, sx, groundY - 10.0f, std::cos(ang) * sp * 0.72f, std::sin(ang) * sp * 0.72f, sp, 0.0f, 3.4f, 1, Rand01() < mc, tgt.uid, {}});
        PlaySfx(SfxId::StingerLaunch, sx);
        if (clip[1] <= 0 && ammoManpads > 0) StartSamReload(SamKind::Manpads);
      };
      tickMp(adMpL, adMpLCd, flMpL, playX(0.075f));
      if (upgManpads >= 2) tickMp(adMpR, adMpRCd, flMpR, playX(0.925f));
    }

    // 2. IRIS-T SLM
    if (upgIrisT > 0 && reload[2] <= 0.0f) {
      float cd = upgIrisT == 1 ? 5.8f : (upgIrisT == 2 ? 4.9f : 4.2f);
      adIris = std::max(0.0f, adIris - dt);
      if (adIris <= 0.0f) {
        if (ammoIrisT <= 0 || clip[2] <= 0) { adIris = 0.45f; }
        else {
          int salvoN = std::min({upgIrisT >= 3 ? 2 : 1, clip[2], ammoIrisT});
          float ix = playX(0.265f);
          int fired = 0;
          for (int k = 0; k < salvoN; ++k) {
            int ti = pickTarget(upgIrisT >= 3, true);
            if (ti < 0) break;
            const auto& tgt = enemies[ti];
            --ammoIrisT; clip[2] = std::max(0, std::min(ammoIrisT, clip[2] - 1));
            ++fired;
            float mc = (tgt.kind == EnemyKind::Kinzhal ? 0.26f : (tgt.kind == EnemyKind::Ballistic ? 0.18f : 0.08f)) + scoutMissAdd;
            adMissiles.push_back({AdMissileKind::IrisT, ix + (k - (salvoN - 1) * 0.5f) * 4.5f, groundY - 18.0f, (k - (salvoN - 1) * 0.5f) * 26.0f, -310.0f, std::max(590.0f, H * 0.92f), 0.0f, 3.8f, upgIrisT >= 2 ? 2 : 1, Rand01() < mc, tgt.uid, {}});
          }
          if (fired > 0) {
            adIris = cd; adIrisCd = cd; flIris = 0.34f;
            PlaySfx(SfxId::IrisLaunch, ix);
            if (clip[2] <= 0 && ammoIrisT > 0) StartSamReload(SamKind::IrisT);
          } else adIris = 0.4f;
        }
      }
    }

    // 3. NASAMS AMRAAM
    if (upgNasams > 0 && reload[3] <= 0.0f) {
      float cd = upgNasams == 1 ? 6.2f : (upgNasams == 2 ? 5.3f : 4.5f);
      adNasams = std::max(0.0f, adNasams - dt);
      if (adNasams <= 0.0f) {
        if (ammoNasams <= 0 || clip[3] <= 0) { adNasams = 0.45f; }
        else {
          int ti = pickTarget(true, true);
          if (ti < 0) { adNasams = 0.4f; }
          else {
            const auto& tgt = enemies[ti];
            float nx = playX(0.735f);
            --ammoNasams; clip[3] = std::max(0, std::min(ammoNasams, clip[3] - 1));
            adNasams = cd; adNasamsCd = cd; flNasams = 0.32f;
            float ang = std::atan2(tgt.y - (groundY - 14.0f), tgt.x - nx);
            float mc = (tgt.kind == EnemyKind::Kinzhal ? 0.28f : (tgt.kind == EnemyKind::Ballistic ? 0.20f : 0.10f)) + scoutMissAdd;
            adMissiles.push_back({AdMissileKind::Nasams, nx, groundY - 14.0f, std::cos(ang) * 240.0f, -265.0f, std::max(670.0f, H * 1.04f), 0.0f, 3.6f, upgNasams >= 3 ? 2 : 1, Rand01() < mc, tgt.uid, {}});
            PlaySfx(SfxId::NasamsLaunch, nx);
            if (clip[3] <= 0 && ammoNasams > 0) StartSamReload(SamKind::Nasams);
          }
        }
      }
    }

    // Update all in-flight AD + F-16 missiles
    for (int i = (int)adMissiles.size() - 1; i >= 0; --i) {
      auto& m = adMissiles[i];
      m.age += dt; m.life -= dt;
      int eIdx = -1;
      EnemyWrap* tgt = FindEnemyByUid(m.targetUid, &eIdx);
      if (tgt) {
        float dx = tgt->x - m.x, dy = tgt->y - m.y;
        float dist = std::max(1.0f, std::hypot(dx, dy));
        if (m.willMiss && dist < 56.0f) {
          m.targetUid = 0; // missed decoyed / evaded!
        } else {
          float turn = m.kind == AdMissileKind::F16 ? 15.0f : 11.0f;
          m.vx += ((dx / dist) * m.speed - m.vx) * std::min(1.0f, dt * turn);
          m.vy += ((dy / dist) * m.speed - m.vy) * std::min(1.0f, dt * turn);
          if (dist < tgt->radius * entityScale + 12.0f) {
            tgt->hp -= m.dmg;
            AddBurst(tgt->x, tgt->y, 34.0f, 0.30f, m.kind == AdMissileKind::F16);
            if (tgt->hp <= 0) {
              const char* lbl = m.kind == AdMissileKind::F16 ? "F-16" : (m.kind == AdMissileKind::IrisT ? "IRIS-T" : (m.kind == AdMissileKind::Nasams ? "NASAMS" : "PZRK"));
              CreditEnemyKill(*tgt, true, lbl, false);
              PlaySfx(SfxId::KillBoom, tgt->x, 1.0f);
              enemies.erase(enemies.begin() + eIdx);
            } else {
              tgt->hitFlash = 0.25f;
              PlaySfx(SfxId::ArmorClank, tgt->x);
            }
            adMissiles.erase(adMissiles.begin() + i);
            continue;
          }
        }
      }
      m.x += m.vx * dt; m.y += m.vy * dt;
      m.trail.push_back({m.x, m.y});
      if (m.trail.size() > 16) m.trail.erase(m.trail.begin());
      if (m.life <= 0.0f || m.y < -60.0f || m.x < -60.0f || m.x > W + 60.0f) {
        adMissiles.erase(adMissiles.begin() + i);
      }
    }
  }

  void DetonateFlak(float x, float y, bool isPatriot) {
    float baseR = std::clamp(std::min(playW, H) * 0.128f * entityScale, 46.0f, 74.0f);
    float maxR = isPatriot ? baseR * 1.25f : std::max(42.0f, (baseR - std::min(10.0f, (wave - 1) * 0.9f)) * (1.0f + (upgCannon - 1) * 0.07f));
    AddBurst(x, y, maxR, 0.38f, isPatriot);
    KickCamZoom(isPatriot ? 0.018f : 0.007f);
    skyFlash = std::max(skyFlash, isPatriot ? 0.22f : 0.12f);
    AddSmokePuff(x, y, maxR * 0.38f, isPatriot ? Color::RGBA(186, 230, 253, 0.22f) : Color::RGBA(51, 65, 85, 0.38f), 2.1f, -9.0f);
    PlaySfx(SfxId::FlakBurst, x);
    AddParticles(x, y, isPatriot ? Color::Hex(0x7DD3FC) : Color::Hex(0xFDE047), isPatriot ? 22 : 14, 195.0f, 0.44f, true);

    int killsHere = 0; bool hitReal = false, hitDecoy = false;
    for (int i = (int)enemies.size() - 1; i >= 0; --i) {
      auto& e = enemies[i];
      float d = std::hypot(e.x - x, e.y - y);
      if (d <= maxR + e.radius * entityScale) {
        if (e.kind == EnemyKind::Decoy) {
          if (!isPatriot) {
            hitDecoy = true;
            AddParticles(e.x, e.y, Color::Hex(0xC084FC), 16, 150.0f, 0.48f, true);
            AddFloatText(e.x, e.y, GetStrings(lang).decoyHit, Color::Hex(0xD8B4FE), 13.0f);
            PlaySfx(SfxId::DecoyZap, e.x);
            enemies.erase(enemies.begin() + i);
          }
          continue;
        }
        hitReal = true;
        bool apCore = !isPatriot && upgCannon >= 4 && d <= maxR * 0.34f;
        e.hp -= (isPatriot || apCore) ? 2 : 1;
        if (e.hp <= 0) {
          ++killsHere;
          CreditEnemyKill(e, false, "", isPatriot);
          enemies.erase(enemies.begin() + i);
        } else {
          e.hitFlash = 0.25f; e.y -= 14.0f;
          AddParticles(e.x, e.y, Color::Hex(0xFBBF24), 14, 180.0f, 0.4f, true);
          AddFloatText(e.x, e.y - 12.0f, GetStrings(lang).armorCrack, Color::Hex(0xFDBA74), 12.0f);
          PlaySfx(SfxId::ArmorClank, e.x);
        }
      }
    }
    if (hitDecoy) {
      combo = 1; missStreak = 0; heat = std::min(100.0f, heat + 12.0f);
    } else if (killsHere > 0) {
      ++hits; missStreak = 0;
      combo = std::min(6, combo + killsHere);
      bestCombo = std::max(bestCombo, combo);
      PlaySfx(SfxId::KillBoom, x, (float)combo);
      if (killsHere >= 2) {
        int bonus = killsHere * 120 * combo;
        score += bonus;
        patriotCharge = std::min(100.0f, patriotCharge + killsHere * 6.0f);
        shake = std::min(13.0f, 4.5f + killsHere * 3.0f);
        PlaySfx(SfxId::MultiKill, x);
        AddFloatText(x, y - 32.0f, "MULTI ×" + std::to_string(killsHere) + " +" + std::to_string(bonus), Color::Hex(0x38BDF8), 16.5f);
      } else {
        shake = std::max(shake, 3.8f);
      }
    } else if (hitReal) {
      ++hits; missStreak = 0;
    } else if (!isPatriot) {
      ++missStreak;
      if (missStreak >= 2) combo = 1;
    }
  }

  int UahForEnemy(EnemyKind k) const {
    int base = 40;
    switch (k) {
      case EnemyKind::Fab3000: base = 380; break;
      case EnemyKind::Kinzhal: base = 340; break;
      case EnemyKind::Ballistic: base = 260; break;
      case EnemyKind::Missile: base = 185; break;
      case EnemyKind::Scout: base = 185; break;
      case EnemyKind::Banderol: base = 165; break;
      case EnemyKind::Kab: base = 160; break;
      case EnemyKind::Geran5: base = 140; break;
      case EnemyKind::Heavy: base = 115; break;
      case EnemyKind::Jet: base = 75; break;
      default: base = 40; break;
    }
    return hardcore ? (int)std::round(base * 1.1f / 5.0f) * 5 : base;
  }

  void SpawnDebris(float x, float y, EnemyKind k) {
    int n = (k == EnemyKind::Fab3000) ? 6 : ((k == EnemyKind::Heavy || k == EnemyKind::Ballistic || k == EnemyKind::Kinzhal) ? 4 : 2);
    for (int i = 0; i < n; ++i) {
      if (debris.size() > 36) debris.erase(debris.begin());
      debris.push_back({
        x, y, (Rand01() - 0.5f) * 150.0f, -45.0f - Rand01() * 85.0f,
        Rand01() * 6.28f, (Rand01() - 0.5f) * 14.0f,
        4.5f + Rand01() * 5.5f, 2.2f + Rand01() * 2.5f, 2.8f + Rand01() * 0.8f,
        k == EnemyKind::Fab3000 ? Color::Hex(0x5B6656) : Color::Hex(0x64748B),
        Rand01() < 0.82f
      });
    }
  }

  void CreditEnemyKill(const EnemyWrap& e, bool isAutoAd, const char* adLbl, bool byPatriot) {
    const auto& T = GetStrings(lang);
    ++kills;
    float mult = (float)(isAutoAd ? std::min(2, combo) : combo) * (hardcore ? 1.5f : 1.0f);
    int gained = (int)std::round(e.pts * mult);
    score += gained;
    int rawU = UahForEnemy(e.kind);
    int uGain = isAutoAd ? std::max(15, (int)std::round(rawU * 0.7f / 5.0f) * 5) : rawU;
    uah += uGain;
    float nBoost = 1.0f + upgNasams * 0.12f;
    float pAdd = (e.kind == EnemyKind::Fab3000 ? 30.0f : (e.kind == EnemyKind::Kinzhal ? 28.0f : (e.kind == EnemyKind::Ballistic ? 24.0f : (e.kind == EnemyKind::Kab || e.kind == EnemyKind::Scout ? 16.0f : 10.0f)))) * nBoost;
    patriotCharge = std::min(100.0f, patriotCharge + pAdd);
    SpawnDebris(e.x, e.y, e.kind);

    RecordMission("kills", 1);
    if (e.kind == EnemyKind::Kab || e.kind == EnemyKind::Banderol || e.kind == EnemyKind::Fab3000) RecordMission("heavy", 1);
    if (e.kind == EnemyKind::Fab3000 && !byPatriot) UnlockMedal(1);
    if (e.kind == EnemyKind::Kinzhal) UnlockMedal(2);
    if (kills >= 50) UnlockMedal(4);

    if (e.kind == EnemyKind::Fab3000) {
      PlaySfx(SfxId::Fab3000Boom, e.x);
      KickCamZoom(0.045f);
      skyFlash = std::max(skyFlash, 0.74f);
      shake = std::max(shake, 24.0f);
      for (int k = 0; k < 3; ++k) AddBurst(e.x, e.y, 168.0f - k * 38.0f, 0.78f - k * 0.12f, k == 2);
      AddParticles(e.x, e.y, Color::Hex(0xFFFFFF), 32, 350.0f, 0.95f, true);
      AddParticles(e.x, e.y, Color::Hex(0xFB923C), 48, 310.0f, 1.15f, true);
      for (auto& other : enemies) {
        if (other.uid == e.uid || other.kind == EnemyKind::Decoy || other.fabShockKill) continue;
        if (std::hypot(other.x - e.x, other.y - e.y) <= 165.0f + other.radius) {
          other.hp -= 2; other.hitFlash = 0.35f;
          if (other.hp <= 0) other.fabShockKill = true;
        }
      }
      AddFloatText(e.x, e.y - 38.0f, T.fab3000Down, Color::Hex(0xFDE047), 17.0f);
    } else if (e.kind == EnemyKind::Kinzhal) {
      PlaySfx(SfxId::BallisticBoom, e.x);
      KickCamZoom(0.032f); skyFlash = std::max(skyFlash, 0.52f); shake = std::max(shake, 16.0f);
      AddParticles(e.x, e.y, Color::Hex(0x38BDF8), 36, 320.0f, 0.9f, true);
      AddFloatText(e.x, e.y - 32.0f, T.kinzhalDown, Color::Hex(0x38BDF8), 16.0f);
    } else if (e.kind == EnemyKind::Scout) {
      AddParticles(e.x, e.y, Color::Hex(0xFDE047), 22, 200.0f, 0.65f, true);
      AddFloatText(e.x, e.y - 26.0f, T.scoutDown, Color::Hex(0xFDE047), 13.5f);
    } else if (e.kind == EnemyKind::Ballistic) {
      PlaySfx(SfxId::BallisticBoom, e.x);
      KickCamZoom(0.025f); skyFlash = std::max(skyFlash, 0.36f); shake = std::max(shake, 11.0f);
      AddParticles(e.x, e.y, Color::Hex(0xE0F2FE), 30, 300.0f, 0.85f, true);
      AddFloatText(e.x, e.y - 30.0f, T.ballisticDown, Color::Hex(0x7DD3FC), 15.0f);
    } else if (e.kind == EnemyKind::Kab) {
      PlaySfx(SfxId::BallisticBoom, e.x);
      AddParticles(e.x, e.y, Color::Hex(0xFBBF24), 26, 240.0f, 0.72f, true);
      AddFloatText(e.x, e.y - 28.0f, T.kabDown, Color::Hex(0xFDE047), 14.0f);
    } else {
      AddParticles(e.x, e.y, e.kind == EnemyKind::Banderol ? Color::Hex(0x38BDF8) : Color::Hex(0xFB7185), 22, 230.0f, 0.65f, true);
    }
    std::string pref = (adLbl && adLbl[0]) ? (std::string(adLbl) + " ") : "";
    AddFloatText(e.x, e.y - 6.0f, pref + "+" + std::to_string(gained) + " · +" + std::to_string(uGain) + " ₴", isAutoAd ? Color::Hex(0x4ADE80) : Color::Hex(0xFDE047), 13.5f);
  }

  void DetonateFab3000Ground(float x) {
    PlaySfx(SfxId::Fab3000Boom, x);
    combo = 1; shake = 34.0f; KickCamZoom(0.055f); skyFlash = 0.96f; blackoutFlash = 0.86f;
    float bigR = std::max(playW * 0.95f, 360.0f);
    for (int k = 0; k < 3; ++k) AddBurst(x, groundY - 20.0f - k * 14.0f, bigR * (1.0f - k * 0.24f), 0.95f - k * 0.14f, false);
    AddParticles(x, groundY - 20.0f, Color::Hex(0xFFFBEB), 44, 380.0f, 1.1f, true);
    AddParticles(x, groundY - 24.0f, Color::Hex(0xFB923C), 60, 340.0f, 1.2f, true);
    for (auto& p : plants) { p.hp = 0; p.repairTimer = 0.0f; p.repairMax = 0.0f; p.hitFlash = 0.75f; }
    AddFloatText(playX(0.5f), H * 0.34f, GetStrings(lang).fab3000Impact, Color::Hex(0xFB7185), 17.5f);
    TriggerGameOver();
  }

  void DamagePlant(int pIdx, int dmg) {
    auto& p = plants[pIdx];
    if (p.hp <= 0) return;
    waveNoLoss = false;
    p.hp = std::max(0, p.hp - dmg);
    p.hitFlash = 0.48f;
    if (p.repairTimer > 0.0f && p.hp == 0) {
      p.repairTimer = std::min(15.0f, p.repairTimer + 5.0f);
      p.repairMax = std::max(p.repairMax, p.repairTimer);
    }
    combo = 1; shake = 18.0f; KickCamZoom(0.026f); blackoutFlash = 0.46f;
    PlaySfx(SfxId::PlantHit, p.x);
    AddParticles(p.x, p.y - 18.0f, Color::Hex(0xF43F5E), 32, 260.0f, 0.85f, true);
    AddParticles(p.x, p.y - 22.0f, Color::Hex(0x38BDF8), 16, 220.0f, 0.65f, true);
    if (LivingPlantsCount() == 0) TriggerGameOver();
  }

  void TriggerGameOver() {
    if (mode == GameMode::GameOver) return;
    mode = GameMode::GameOver;
    pointerDown = false;
    PlaySfx(SfxId::GameOver, playX(0.5f));
    if (score > 0) {
      int prevBest = progress.leaderboard.empty() ? 0 : progress.leaderboard[0].score;
      LeaderboardEntry e{TodayKey(), score, wave, kills, hardcore};
      progress.leaderboard.push_back(e);
      SortLeaderboard();
      lastRunNewRecord = (score > prevBest);
      lastRunRank = 0;
      for (size_t i = 0; i < progress.leaderboard.size(); ++i) {
        if (progress.leaderboard[i].score == score && progress.leaderboard[i].wave == wave) {
          lastRunRank = (int)i + 1; break;
        }
      }
      WriteSave();
    }
  }

  void UpdateParticlesAndFx(float dt) {
    for (int i = (int)bursts.size() - 1; i >= 0; --i) {
      auto& b = bursts[i];
      b.life -= dt;
      b.r = b.maxR * (1.0f - std::pow(std::max(0.0f, b.life / b.maxLife), 1.6f));
      if (b.life <= 0.0f) bursts.erase(bursts.begin() + i);
    }
    for (int i = (int)particles.size() - 1; i >= 0; --i) {
      auto& p = particles[i];
      p.x += p.vx * dt; p.y += p.vy * dt; p.vy += 120.0f * dt; p.life -= dt;
      if (p.life <= 0.0f) particles.erase(particles.begin() + i);
    }
    for (int i = (int)smokePuffs.size() - 1; i >= 0; --i) {
      auto& s = smokePuffs[i];
      s.x += s.vx * dt; s.y += s.vy * dt; s.life -= dt;
      s.curR = s.r + (s.maxR - s.r) * (1.0f - std::max(0.0f, s.life / s.maxLife));
      if (s.life <= 0.0f) smokePuffs.erase(smokePuffs.begin() + i);
    }
    for (int i = (int)floatTexts.size() - 1; i >= 0; --i) {
      floatTexts[i].y -= 32.0f * dt; floatTexts[i].life -= dt;
      if (floatTexts[i].life <= 0.0f) floatTexts.erase(floatTexts.begin() + i);
    }
    for (int i = (int)reticles.size() - 1; i >= 0; --i) {
      reticles[i].life -= dt;
      if (reticles[i].life <= 0.0f) reticles.erase(reticles.begin() + i);
    }
  }

  void UpdateDroneHum() {
    if (!audio) return;
    float pMax = 0.0f, pX = playX(0.5f), jMax = 0.0f, jX = playX(0.5f);
    for (const auto& e : enemies) {
      float r = std::clamp(e.y / std::max(1.0f, groundY), 0.0f, 1.0f);
      if (e.kind == EnemyKind::Shahed || e.kind == EnemyKind::Heavy) {
        if (r > pMax) { pMax = r; pX = e.x; }
      } else if (e.kind == EnemyKind::Jet || e.kind == EnemyKind::Geran5 || e.kind == EnemyKind::Banderol || e.kind == EnemyKind::Missile) {
        if (r > jMax) { jMax = r; jX = e.x; }
      }
    }
    audio->dronePropLevel.store(pMax * 0.9f, std::memory_order_relaxed);
    audio->dronePropPan.store(PanOf(pX), std::memory_order_relaxed);
    audio->droneJetLevel.store(jMax * 0.9f, std::memory_order_relaxed);
    audio->droneJetPan.store(PanOf(jX), std::memory_order_relaxed);
  }

  void AddBurst(float x, float y, float maxR, float life, bool isPat) {
    Burst b; b.x = x; b.y = y; b.r = 8.0f; b.maxR = maxR; b.life = life; b.maxLife = life; b.isPatriot = isPat;
    b.tilt = (Rand01() - 0.5f) * 0.4f;
    for (int k = 0; k < 5; ++k) {
      float a = (float)k / 5.0f * 6.28318f + Rand01() * 0.7f;
      b.lobes[k] = {std::cos(a) * maxR * 0.28f, std::sin(a) * maxR * 0.28f, 0.45f + Rand01() * 0.35f};
    }
    bursts.push_back(b);
  }
  void AddParticles(float x, float y, Color c, int count, float spd, float life, bool glow) {
    if (particles.size() > 420) particles.erase(particles.begin(), particles.begin() + 100);
    for (int i = 0; i < count; ++i) {
      float a = Rand01() * 6.28318f, sp = (0.22f + Rand01() * 0.88f) * spd;
      particles.push_back({x, y, std::cos(a) * sp, std::sin(a) * sp, 1.0f + Rand01() * 2.6f, life, life, c, glow});
    }
  }
  void AddSmokePuff(float x, float y, float r, Color c, float life, float vy) {
    if (smokePuffs.size() > 70) smokePuffs.erase(smokePuffs.begin());
    smokePuffs.push_back({x, y, (Rand01() - 0.5f) * 14.0f, vy, r, r * 2.1f, r, life, life, c});
  }
  void AddFloatText(float x, float y, const std::string& txt, Color c, float sz) {
    floatTexts.push_back({x, y, 1.25f, 1.25f, sz, c, txt});
  }
};

} // namespace nz
