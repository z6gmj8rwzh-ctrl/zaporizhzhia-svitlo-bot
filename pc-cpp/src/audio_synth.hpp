#pragma once
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <mutex>
#include <vector>

namespace nz {

enum class SfxId : uint8_t {
  Fire35mm,
  FlakBurst,
  KillBoom,
  MultiKill,
  ArmorClank,
  DecoyZap,
  Overheat,
  EmptyClick,
  PatriotSalvo,
  StingerLaunch,
  IrisLaunch,
  NasamsLaunch,
  HmgBurst,
  F16Pass,
  Su34Pass,
  EwPulse,
  MissileWarn,
  BanderolWarn,
  Fab3000Warn,
  KinzhalWarn,
  WaveStart,
  BallisticBoom,
  Fab3000Boom,
  BuildingHit,
  CitySiren,
  SamReloadStart,
  SamReloadDone,
  RepairStart,
  RepairDone,
  PlantHit,
  Buy,
  WaterSplash,
  Thunder,
  GameOver
};

// Lock-free-friendly procedural 44.1 kHz stereo PCM audio engine (zero external .wav files!)
class AudioSynth {
public:
  static constexpr int SAMPLE_RATE = 44100;

  struct Voice {
    enum Type { Tone, Noise, Siren, DroneBurst } type = Tone;
    float elapsed = 0.0f;
    float delay = 0.0f;
    float dur = 0.1f;
    float f0 = 440.0f;
    float f1 = 220.0f;
    float vol = 0.1f;
    float pan = 0.0f; // -1..+1
    float attack = 0.004f;
    int wave = 0; // 0=sine, 1=tri, 2=saw, 3=square
    float lpAlpha = 1.0f;
    float lpState = 0.0f;
    float hpAlpha = 0.0f;
    float hpPrevIn = 0.0f;
    float hpPrevOut = 0.0f;
    float phase = 0.0f;
  };

  std::atomic<bool> muted{false};
  std::atomic<float> dronePropLevel{0.0f};
  std::atomic<float> dronePropPan{0.0f};
  std::atomic<float> droneJetLevel{0.0f};
  std::atomic<float> droneJetPan{0.0f};

  void Play(SfxId id, float pan = 0.0f, float param = 1.0f) {
    if (muted.load(std::memory_order_relaxed)) return;
    pan = std::clamp(pan, -0.88f, 0.88f);
    std::lock_guard<std::mutex> lk(mtx_);
    if (voices_.size() > 96) {
      voices_.erase(voices_.begin(), voices_.begin() + 24);
    }

    auto addTone = [&](float f0, float f1, float dur, int wave, float vol, float p, float delay = 0.0f, float atk = 0.004f) {
      Voice v;
      v.type = Voice::Tone;
      v.f0 = f0; v.f1 = f1; v.dur = dur; v.wave = wave; v.vol = vol; v.pan = p; v.delay = delay; v.attack = atk;
      voices_.push_back(v);
    };
    auto addNoise = [&](float dur, float vol, float lpCutoff, float hpCutoff, float p, float delay = 0.0f, float atk = 0.003f) {
      Voice v;
      v.type = Voice::Noise;
      v.dur = dur; v.vol = vol; v.pan = p; v.delay = delay; v.attack = atk;
      v.lpAlpha = std::clamp((2.0f * 3.1415926f * lpCutoff) / (2.0f * 3.1415926f * lpCutoff + SAMPLE_RATE), 0.002f, 1.0f);
      v.hpAlpha = hpCutoff > 20.0f ? (float)SAMPLE_RATE / (2.0f * 3.1415926f * hpCutoff + SAMPLE_RATE) : 0.0f;
      voices_.push_back(v);
    };

    switch (id) {
      case SfxId::Fire35mm:
        // Heavy 35mm Oerlikon KDA thump + supersonic muzzle crack + brass casing ping
        addTone(165.0f, 44.0f, 0.11f, 2, 0.24f, pan, 0.0f, 0.002f);
        addTone(95.0f, 34.0f, 0.13f, 0, 0.22f, pan, 0.0f, 0.002f);
        addNoise(0.085f, 0.26f, 3600.0f, 420.0f, pan, 0.0f, 0.001f);
        addTone(2850.0f + (float)((rng_ = rng_ * 1664525u + 1013904223u) % 420u), 2100.0f, 0.045f, 1, 0.025f, pan, 0.055f, 0.002f);
        break;
      case SfxId::FlakBurst:
        // Airburst tungsten AHEAD detonation
        addTone(135.0f, 36.0f, 0.20f, 0, 0.22f, pan, 0.0f, 0.003f);
        addNoise(0.24f, 0.25f, 1900.0f, 180.0f, pan, 0.0f, 0.002f);
        addNoise(0.14f, 0.09f, 6200.0f, 2400.0f, pan, 0.02f, 0.004f);
        break;
      case SfxId::KillBoom: {
        float c = std::clamp(param, 1.0f, 6.0f);
        addTone(115.0f, 28.0f, 0.34f, 0, 0.26f, pan, 0.0f, 0.004f);
        addNoise(0.38f, 0.26f, 1400.0f, 90.0f, pan, 0.0f, 0.003f);
        addTone(420.0f + c * 65.0f, 640.0f + c * 80.0f, 0.12f, 1, 0.08f, pan, 0.04f, 0.005f);
        break;
      }
      case SfxId::MultiKill:
        addTone(520.0f, 780.0f, 0.13f, 1, 0.11f, pan, 0.0f);
        addTone(780.0f, 1180.0f, 0.18f, 1, 0.11f, pan, 0.08f);
        break;
      case SfxId::ArmorClank:
        addTone(1450.0f, 820.0f, 0.11f, 3, 0.08f, pan);
        addNoise(0.06f, 0.10f, 4500.0f, 1800.0f, pan);
        break;
      case SfxId::DecoyZap:
        addTone(760.0f, 190.0f, 0.22f, 2, 0.11f, pan);
        addTone(420.0f, 120.0f, 0.18f, 3, 0.07f, pan, 0.04f);
        break;
      case SfxId::Overheat:
        addNoise(0.55f, 0.14f, 3200.0f, 950.0f, 0.0f, 0.0f, 0.02f);
        addTone(520.0f, 280.0f, 0.35f, 2, 0.09f, 0.0f);
        break;
      case SfxId::EmptyClick:
        addTone(980.0f, 460.0f, 0.045f, 3, 0.09f, pan, 0.0f, 0.001f);
        addTone(620.0f, 320.0f, 0.04f, 3, 0.07f, pan, 0.055f, 0.001f);
        break;
      case SfxId::PatriotSalvo:
        for (int i = 0; i < 4; ++i) {
          float d = i * 0.085f;
          float p = (i % 2 == 0) ? -0.32f : 0.32f;
          addNoise(0.58f, 0.21f, 2600.0f, 340.0f, p, d, 0.012f);
          addTone(190.0f, 68.0f, 0.42f, 2, 0.13f, p, d, 0.008f);
        }
        break;
      case SfxId::StingerLaunch:
        addNoise(0.32f, 0.16f, 4200.0f, 900.0f, pan, 0.0f, 0.006f);
        addTone(620.0f, 1180.0f, 0.22f, 2, 0.07f, pan);
        break;
      case SfxId::IrisLaunch:
        addNoise(0.45f, 0.19f, 3200.0f, 520.0f, pan, 0.0f, 0.008f);
        addTone(260.0f, 540.0f, 0.32f, 2, 0.09f, pan);
        break;
      case SfxId::NasamsLaunch:
        addNoise(0.48f, 0.20f, 2800.0f, 380.0f, pan, 0.0f, 0.008f);
        addTone(220.0f, 110.0f, 0.35f, 2, 0.10f, pan);
        break;
      case SfxId::HmgBurst:
        for (int i = 0; i < 3; ++i) {
          float d = i * 0.068f;
          addNoise(0.055f, 0.15f, 3400.0f, 620.0f, pan, d, 0.001f);
          addTone(155.0f, 58.0f, 0.065f, 2, 0.12f, pan, d, 0.001f);
        }
        break;
      case SfxId::F16Pass:
        addNoise(1.45f, 0.22f, 1950.0f, 220.0f, pan, 0.0f, 0.18f);
        addTone(740.0f, 210.0f, 1.35f, 2, 0.085f, pan, 0.0f, 0.15f);
        addNoise(0.32f, 0.14f, 4600.0f, 1400.0f, pan, 0.35f, 0.01f);
        break;
      case SfxId::Su34Pass:
        addNoise(1.65f, 0.11f, 920.0f, 120.0f, pan, 0.0f, 0.25f);
        addTone(290.0f, 120.0f, 1.45f, 2, 0.045f, pan, 0.0f, 0.22f);
        break;
      case SfxId::EwPulse:
        addTone(820.0f, 115.0f, 0.72f, 2, 0.12f, 0.0f, 0.0f, 0.01f);
        addTone(410.0f, 68.0f, 0.78f, 0, 0.14f, 0.0f, 0.04f, 0.01f);
        addNoise(0.55f, 0.10f, 2400.0f, 900.0f, 0.0f, 0.0f, 0.03f);
        break;
      case SfxId::MissileWarn:
        addTone(880.0f, 1240.0f, 0.16f, 1, 0.09f, pan);
        addTone(1240.0f, 880.0f, 0.16f, 1, 0.09f, pan, 0.16f);
        break;
      case SfxId::BanderolWarn:
        addTone(680.0f, 1520.0f, 0.28f, 2, 0.075f, pan);
        break;
      case SfxId::Fab3000Warn:
        for (int i = 0; i < 3; ++i) {
          addTone(240.0f, 170.0f, 0.22f, 2, 0.14f, pan, i * 0.26f);
          addTone(480.0f, 340.0f, 0.20f, 3, 0.07f, pan, i * 0.26f);
        }
        break;
      case SfxId::KinzhalWarn:
        for (int i = 0; i < 4; ++i) {
          addTone(1180.0f, 860.0f, 0.11f, 3, 0.11f, pan, i * 0.135f);
        }
        break;
      case SfxId::WaveStart:
        addTone(320.0f, 480.0f, 0.28f, 1, 0.09f, 0.0f);
        addTone(480.0f, 640.0f, 0.34f, 1, 0.09f, 0.0f, 0.16f);
        break;
      case SfxId::BallisticBoom:
        addTone(98.0f, 22.0f, 0.65f, 0, 0.36f, pan, 0.0f, 0.004f);
        addNoise(0.75f, 0.34f, 1100.0f, 55.0f, pan, 0.0f, 0.004f);
        break;
      case SfxId::Fab3000Boom:
        // Massive 2.1s seismic FAB-3000 explosion + sub-bass shockwave + Dnipro river echo!
        addTone(74.0f, 17.0f, 1.45f, 0, 0.45f, pan, 0.0f, 0.006f);
        addTone(128.0f, 24.0f, 0.95f, 2, 0.26f, pan, 0.0f, 0.005f);
        addNoise(1.85f, 0.42f, 920.0f, 40.0f, pan, 0.0f, 0.005f);
        addNoise(1.20f, 0.20f, 540.0f, 40.0f, -pan * 0.5f, 0.42f, 0.06f);
        break;
      case SfxId::BuildingHit:
        addTone(88.0f, 26.0f, 0.55f, 0, 0.30f, pan, 0.0f, 0.004f);
        addNoise(0.72f, 0.28f, 1050.0f, 70.0f, pan, 0.0f, 0.003f);
        addNoise(0.28f, 0.12f, 5800.0f, 2200.0f, pan, 0.05f, 0.004f);
        break;
      case SfxId::CitySiren: {
        // Muffled European two-tone emergency siren
        for (int i = 0; i < 4; ++i) {
          float f = (i % 2 == 0) ? 540.0f : 405.0f;
          addTone(f, f, 0.34f, 1, 0.048f, pan, i * 0.36f, 0.02f);
        }
        break;
      }
      case SfxId::SamReloadStart:
        addTone(170.0f, 118.0f, 0.32f, 2, 0.09f, pan, 0.0f, 0.02f);
        addNoise(0.24f, 0.08f, 1400.0f, 380.0f, pan, 0.02f, 0.02f);
        break;
      case SfxId::SamReloadDone:
        addTone(520.0f, 680.0f, 0.09f, 1, 0.09f, pan, 0.0f);
        addTone(780.0f, 1040.0f, 0.14f, 1, 0.10f, pan, 0.09f);
        break;
      case SfxId::RepairStart:
        addNoise(0.28f, 0.11f, 2100.0f, 650.0f, pan);
        addTone(260.0f, 160.0f, 0.18f, 2, 0.08f, pan, 0.08f);
        break;
      case SfxId::RepairDone:
        addTone(440.0f, 554.0f, 0.11f, 1, 0.10f, pan, 0.0f);
        addTone(554.0f, 659.0f, 0.11f, 1, 0.10f, pan, 0.10f);
        addTone(659.0f, 880.0f, 0.18f, 1, 0.11f, pan, 0.20f);
        break;
      case SfxId::PlantHit:
        addTone(82.0f, 22.0f, 0.62f, 0, 0.38f, pan, 0.0f, 0.004f);
        addNoise(0.65f, 0.34f, 1300.0f, 60.0f, pan, 0.0f, 0.004f);
        addTone(1850.0f, 420.0f, 0.26f, 2, 0.10f, pan, 0.04f);
        break;
      case SfxId::Buy:
        addTone(640.0f, 860.0f, 0.08f, 1, 0.09f, 0.0f);
        addTone(860.0f, 1140.0f, 0.11f, 1, 0.09f, 0.0f, 0.065f);
        break;
      case SfxId::WaterSplash:
        addNoise(0.22f, 0.065f, 1850.0f, 420.0f, pan, 0.0f, 0.004f);
        addTone(260.0f, 115.0f, 0.10f, 0, 0.032f, pan);
        break;
      case SfxId::Thunder:
        addTone(62.0f, 24.0f, 1.35f, 0, 0.26f, pan, 0.0f, 0.05f);
        addNoise(1.55f, 0.22f, 420.0f, 35.0f, pan, 0.02f, 0.06f);
        break;
      case SfxId::GameOver:
        addTone(220.0f, 92.0f, 0.85f, 2, 0.16f, 0.0f);
        addTone(165.0f, 64.0f, 1.05f, 0, 0.20f, 0.0f, 0.22f);
        break;
    }
  }

  // Mix N stereo 16-bit PCM frames (interleaved L, R)
  void MixStereo16(int16_t* out, int frames) {
    const bool isMuted = muted.load(std::memory_order_relaxed);
    if (isMuted) {
      std::fill(out, out + frames * 2, int16_t(0));
      return;
    }
    const float propLvl = dronePropLevel.load(std::memory_order_relaxed);
    const float propPan = dronePropPan.load(std::memory_order_relaxed);
    const float jetLvl = droneJetLevel.load(std::memory_order_relaxed);
    const float jetPan = droneJetPan.load(std::memory_order_relaxed);

    constexpr float dt = 1.0f / (float)SAMPLE_RATE;
    constexpr float TWO_PI = 6.28318530718f;

    std::lock_guard<std::mutex> lk(mtx_);
    for (int f = 0; f < frames; ++f) {
      float L = 0.0f, R = 0.0f;

      // Continuous proximity-scaled Shahed 2-stroke buzz + turbine whine
      if (propLvl > 0.004f) {
        propPhase1_ += 116.0f * dt;
        propPhase2_ += 233.5f * dt;
        if (propPhase1_ > 1.0f) propPhase1_ -= 1.0f;
        if (propPhase2_ > 1.0f) propPhase2_ -= 1.0f;
        float s = ((propPhase1_ * 2.0f - 1.0f) * 0.6f + std::sin(propPhase2_ * TWO_PI) * 0.4f) * propLvl * 0.068f;
        L += s * (1.0f - std::max(0.0f, propPan));
        R += s * (1.0f + std::min(0.0f, propPan));
      }
      if (jetLvl > 0.004f) {
        jetPhase_ += 430.0f * dt;
        if (jetPhase_ > 1.0f) jetPhase_ -= 1.0f;
        float n = NextRandFloat();
        jetLp_ += 0.12f * (n - jetLp_);
        float s = (jetLp_ * 0.72f + std::sin(jetPhase_ * TWO_PI) * 0.28f) * jetLvl * 0.078f;
        L += s * (1.0f - std::max(0.0f, jetPan));
        R += s * (1.0f + std::min(0.0f, jetPan));
      }

      for (size_t i = 0; i < voices_.size();) {
        Voice& v = voices_[i];
        if (v.delay > 0.0f) {
          v.delay -= dt;
          ++i;
          continue;
        }
        v.elapsed += dt;
        if (v.elapsed >= v.dur) {
          voices_[i] = voices_.back();
          voices_.pop_back();
          continue;
        }
        float t = v.elapsed / v.dur;
        float env = (v.elapsed < v.attack)
          ? (v.elapsed / std::max(0.0005f, v.attack))
          : std::pow(1.0f - t, 1.45f);

        float sample = 0.0f;
        if (v.type == Voice::Tone) {
          float freq = v.f0 + (v.f1 - v.f0) * t;
          v.phase += freq * dt;
          if (v.phase >= 1.0f) v.phase -= std::floor(v.phase);
          if (v.wave == 0) sample = std::sin(v.phase * TWO_PI);
          else if (v.wave == 1) sample = 1.0f - 4.0f * std::fabs(v.phase - 0.5f);
          else if (v.wave == 2) sample = v.phase * 2.0f - 1.0f;
          else sample = (v.phase < 0.5f) ? 0.85f : -0.85f;
        } else {
          float n = NextRandFloat();
          v.lpState += v.lpAlpha * (n - v.lpState);
          float s = v.lpState;
          if (v.hpAlpha > 0.0f) {
            float hp = v.hpAlpha * (v.hpPrevOut + s - v.hpPrevIn);
            v.hpPrevIn = s;
            v.hpPrevOut = hp;
            s = hp;
          }
          sample = s;
        }
        sample *= v.vol * env;
        float gL = 0.707f * (1.0f - v.pan * 0.65f);
        float gR = 0.707f * (1.0f + v.pan * 0.65f);
        L += sample * gL;
        R += sample * gR;
        ++i;
      }

      // Soft analog tanh limiter so even FAB-3000 + Patriot salvo never clips harshly!
      L = std::tanh(L * 1.15f);
      R = std::tanh(R * 1.15f);
      out[f * 2 + 0] = static_cast<int16_t>(std::clamp(L, -1.0f, 1.0f) * 32000.0f);
      out[f * 2 + 1] = static_cast<int16_t>(std::clamp(R, -1.0f, 1.0f) * 32000.0f);
    }
  }

private:
  float NextRandFloat() {
    rng_ ^= rng_ << 13;
    rng_ ^= rng_ >> 17;
    rng_ ^= rng_ << 5;
    return (static_cast<float>(rng_ & 0xFFFF) / 32768.0f) - 1.0f;
  }

  std::mutex mtx_;
  std::vector<Voice> voices_;
  uint32_t rng_ = 0x5A17D391u;
  float propPhase1_ = 0.0f;
  float propPhase2_ = 0.0f;
  float jetPhase_ = 0.0f;
  float jetLp_ = 0.0f;
};

} // namespace nz
