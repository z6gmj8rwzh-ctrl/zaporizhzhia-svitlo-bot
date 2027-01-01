#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace nz {

struct Color {
  float r = 1.0f, g = 1.0f, b = 1.0f, a = 1.0f;

  static constexpr Color RGBA(uint8_t r, uint8_t g, uint8_t b, float a = 1.0f) {
    return {r / 255.0f, g / 255.0f, b / 255.0f, a};
  }
  static constexpr Color Hex(uint32_t rgb, float a = 1.0f) {
    return {((rgb >> 16) & 0xFF) / 255.0f, ((rgb >> 8) & 0xFF) / 255.0f, (rgb & 0xFF) / 255.0f, a};
  }
  constexpr Color WithA(float na) const { return {r, g, b, na}; }
};

struct Pt {
  float x = 0.0f, y = 0.0f;
};

struct Rect {
  float x = 0.0f, y = 0.0f, w = 0.0f, h = 0.0f;
  bool Contains(float px, float py) const {
    return px >= x && px <= x + w && py >= y && py <= y + h;
  }
};

enum class TextAlign : uint8_t { Left, Center, Right };
enum class FontStyle : uint8_t { Ui, UiBold, Mono, MonoBold, Title };

// Clean portable hardware-accelerated vector graphics interface (Direct2D/DirectWrite on Windows, null sink in tests)
class IGfx {
public:
  virtual ~IGfx() = default;

  virtual void FillRect(float x, float y, float w, float h, Color c) = 0;
  virtual void StrokeRect(float x, float y, float w, float h, Color c, float lw = 1.0f) = 0;
  virtual void FillRectGradV(float x, float y, float w, float h, Color top, Color mid, Color bot) = 0;
  virtual void FillRectGradH(float x, float y, float w, float h, Color left, Color right) = 0;
  virtual void FillRoundRect(float x, float y, float w, float h, float rx, Color c) = 0;

  virtual void FillCircle(float cx, float cy, float r, Color c) = 0;
  virtual void StrokeCircle(float cx, float cy, float r, Color c, float lw = 1.0f) = 0;
  virtual void FillEllipse(float cx, float cy, float rx, float ry, Color c) = 0;
  virtual void StrokeEllipse(float cx, float cy, float rx, float ry, Color c, float lw = 1.0f) = 0;
  virtual void FillRadialGlow(float cx, float cy, float r, Color inner, Color mid, Color outer) = 0;

  virtual void FillPoly(const Pt* pts, int count, Color c) = 0;
  virtual void StrokePoly(const Pt* pts, int count, Color c, float lw = 1.0f, bool closed = true) = 0;
  virtual void Line(float x1, float y1, float x2, float y2, Color c, float lw = 1.0f) = 0;
  virtual void DashedLine(float x1, float y1, float x2, float y2, Color c, float lw = 1.2f, float dash = 7.0f, float gap = 5.0f) = 0;

  virtual void DrawTextUTF8(
      const std::string& text, float x, float y, float w, float h,
      float sizePx, Color c, FontStyle style = FontStyle::MonoBold,
      TextAlign align = TextAlign::Left, bool vCenter = false) = 0;

  virtual void PushTransform(float tx, float ty, float rotRad = 0.0f, float sx = 1.0f, float sy = 1.0f) = 0;
  virtual void PopTransform() = 0;
};

// Null graphics sink for ultra-fast headless C++ simulation unit tests
class NullGfx : public IGfx {
public:
  uint64_t drawCalls = 0;
  void FillRect(float, float, float, float, Color) override { ++drawCalls; }
  void StrokeRect(float, float, float, float, Color, float) override { ++drawCalls; }
  void FillRectGradV(float, float, float, float, Color, Color, Color) override { ++drawCalls; }
  void FillRectGradH(float, float, float, float, Color, Color) override { ++drawCalls; }
  void FillRoundRect(float, float, float, float, float, Color) override { ++drawCalls; }
  void FillCircle(float, float, float, Color) override { ++drawCalls; }
  void StrokeCircle(float, float, float, Color, float) override { ++drawCalls; }
  void FillEllipse(float, float, float, float, Color) override { ++drawCalls; }
  void StrokeEllipse(float, float, float, float, Color, float) override { ++drawCalls; }
  void FillRadialGlow(float, float, float, Color, Color, Color) override { ++drawCalls; }
  void FillPoly(const Pt*, int, Color) override { ++drawCalls; }
  void StrokePoly(const Pt*, int, Color, float, bool) override { ++drawCalls; }
  void Line(float, float, float, float, Color, float) override { ++drawCalls; }
  void DashedLine(float, float, float, float, Color, float, float, float) override { ++drawCalls; }
  void DrawTextUTF8(const std::string&, float, float, float, float, float, Color, FontStyle, TextAlign, bool) override { ++drawCalls; }
  void PushTransform(float, float, float, float, float) override { ++drawCalls; }
  void PopTransform() override {}
};

} // namespace nz
