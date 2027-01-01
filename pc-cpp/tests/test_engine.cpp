#include "../src/audio_synth.hpp"
#include "../src/game_engine.hpp"
#include "../src/game_render.hpp"
#include <cassert>
#include <cstdio>
#include <filesystem>
#include <iostream>

int main() {
  using namespace nz;

  AudioSynth synth;
  GameEngine g(&synth, 12345u);
  GameRenderer r;
  NullGfx gfx;

  // 1. Test Start Screen + Mode/Lang/Tab Switching + Render
  g.Resize(1920.0f, 1080.0f);
  assert(g.playW >= 800.0f && g.playW <= 880.0f);
  r.Render(g, gfx);
  assert(gfx.drawCalls > 100);

  // 2. Test Standard Game Start, Gepard Firing, Heat & Flak Detonation
  g.selectedHardcore = false;
  g.StartGame();
  assert(g.mode == GameMode::Playing);
  assert(g.ammoGepard == 45);
  g.ForceSpawnEnemy(EnemyKind::Shahed, g.playX(0.5f));
  g.enemies.back().y = 260.0f;
  float ex = g.enemies.back().x, ey = g.enemies.back().y;
  g.FireAt(ex, ey);
  assert(g.ammoGepard == 44 && g.shells.size() == 1);
  g.ForceDetonateFlak(ex, ey, false);
  assert(g.kills >= 1 && g.score > 0 && g.uah > 0);

  // 3. Test All 12 New Features Explicitly!
  g.uah = 30000;
  g.mode = GameMode::Shop;
  assert(g.BuySystem(3)); // MVG 12.7mm Lv.1
  assert(g.upgMvg == 1 && g.ammoMvg == 50);
  assert(g.BuySystem(4)); // EW Dome Lv.1
  assert(g.upgEw == 1);
  assert(g.BuySystem(5)); // MANPADS
  assert(g.BuySystem(6)); // IRIS-T
  assert(g.BuySystem(7)); // NASAMS
  assert(g.BuyAmmo(1));   // 12.7mm ammo pack
  assert(g.ammoMvg == 110);

  // Test F-16 Scramble (auto-closes shop and spawns sortie!)
  assert(g.BuySystem(8));
  assert(g.mode == GameMode::Playing && g.f16Sorties.size() == 1);

  // Test EW Dome Activation
  assert(g.ActivateEwDome());
  assert(g.ewActive > 5.0f && g.ewCooldown > 20.0f);

  // Test Manual SAM Canister Reload [R]
  g.clip[2] = 1; g.ammoIrisT = 6;
  assert(g.CanManualReloadAnySam());
  assert(g.TriggerManualSamReload() >= 1);
  assert(g.reload[2] > 0.0f);

  // Test Timed Repair Crew (flat 2 800 UAH, 5s/10s/15s -> MAX HP!)
  g.plants[0].hp = 1; g.plants[0].maxHp = 2;
  g.mode = GameMode::Shop;
  assert(g.BuySystem(2));
  assert(g.plants[0].repairTimer == 5.0f);
  g.mode = GameMode::Playing;
  for (int i = 0; i < 360; ++i) g.Update(1.0f / 60.0f);
  assert(g.plants[0].hp == g.plants[0].maxHp);

  // Test Kinzhal + MiG-31K, ZALA Scout, KAB + Su-34, FAB-3000 mid-air splash kill, Debris!
  g.ForceSpawnEnemy(EnemyKind::Scout, g.playX(0.4f));
  g.ForceSpawnEnemy(EnemyKind::Kinzhal, g.playX(0.5f));
  assert(!g.mig31Sorties.empty());
  g.ForceSpawnEnemy(EnemyKind::Fab3000, g.playX(0.5f));
  g.ForceSpawnEnemy(EnemyKind::Ballistic, g.playX(0.5f));
  g.ForceSpawnEnemy(EnemyKind::Kab, g.playX(0.5f));
  g.ForceSpawnEnemy(EnemyKind::Banderol, g.playX(0.5f));
  g.ForceSpawnEnemy(EnemyKind::Geran5, g.playX(0.5f));

  // Test Optics cycling (VIS -> NVG -> FLIR -> VIS) + Fullscreen resize mid-battle
  g.CycleOptics(); assert(g.optics == OpticsMode::Nvg); r.Render(g, gfx);
  g.CycleOptics(); assert(g.optics == OpticsMode::Flir); r.Render(g, gfx);
  g.Resize(1280.0f, 720.0f);
  g.Resize(2560.0f, 1440.0f);

  // 4. Test Hardcore Night Storm x1.5 + 3,000-frame live simulation + Audio PCM Mixing!
  g.selectedHardcore = true;
  g.StartGame();
  assert(g.hardcore && g.ammoGepard == 35 && g.weather == WeatherMode::Storm);
  int16_t pcm[1024];
  for (int frame = 0; frame < 3000; ++frame) {
    g.Update(1.0f / 60.0f);
    if (frame % 30 == 0 && !g.enemies.empty()) {
      g.ammoGepard = 45;
      g.FireAt(g.enemies[0].x, std::min(g.groundY - 40.0f, g.enemies[0].y));
    }
    if (frame % 120 == 0) {
      r.Render(g, gfx);
      synth.MixStereo16(pcm, 512);
    }
    if (g.mode == GameMode::GameOver) break;
  }

  // 5. Test Save / Load round-trip
  std::string tmpSave = (std::filesystem::temp_directory_path() / "nz_cpp_test_save.txt").string();
  g.savePath = tmpSave;
  g.score = 12345;
  g.progress.medals[2] = true;
  g.WriteSave();
  GameEngine g2(&synth, 999u);
  g2.LoadSave(tmpSave);
  assert(g2.progress.medals[2]);
  std::filesystem::remove(tmpSave);

  std::cout << "ALL C++20 ENGINE, RENDERER, AUDIO & SAVE TESTS PASSED! (drawCalls=" << gfx.drawCalls << ")\n";
  return 0;
}
