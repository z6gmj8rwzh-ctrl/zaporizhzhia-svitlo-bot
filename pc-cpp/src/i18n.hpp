#pragma once
#include <string>

namespace nz {

enum class Lang : int { RU = 0, UK = 1, EN = 2 };

struct Strings {
  const char* code;
  const char* title;
  const char* sectorBar;
  const char* heroKicker;
  const char* heroSub;
  const char* startBrief;
  const char* modeNormal;
  const char* modeHardcore;
  const char* startBtn;
  const char* tabLb;
  const char* tabTargets;
  const char* tabMissions;
  const char* score;
  const char* wave;
  const char* rem;
  const char* uah;
  const char* grid;
  const char* heat;
  const char* overheat;
  const char* arsenal;
  const char* patriot;
  const char* ready;
  const char* pauseTitle;
  const char* pauseDesc;
  const char* resumeBtn;
  const char* restartBtn;
  const char* menuBtn;
  const char* overTitle;
  const char* overDesc;
  const char* retryBtn;
  const char* shopTitle;
  const char* shopSys;
  const char* shopAmmo;
  const char* shopClose;
  const char* shopBuy;
  const char* shopMax;
  const char* shopNeedSys;
  const char* shopFull;
  const char* emergReserve;
  const char* reloadAllSam;
  const char* reloadShort;
  const char* samReloaded;
  const char* ewBtn;
  const char* ewActive;
  const char* ewUsed;
  const char* f16Incoming;
  const char* f16Ready;
  const char* bossBanner;
  const char* bossSub;
  const char* bossCleared;
  const char* kinzhalAlert;
  const char* kinzhalDown;
  const char* scoutAlert;
  const char* scoutDown;
  const char* fab3000Alert;
  const char* fab3000Down;
  const char* fab3000Impact;
  const char* ballisticAlert;
  const char* ballisticDown;
  const char* kabAlert;
  const char* kabDown;
  const char* banderolDown;
  const char* geran5Down;
  const char* buildingHit;
  const char* repaired;
  const char* repairBusy;
  const char* armorCrack;
  const char* decoyHit;
  const char* noAmmo35;
  const char* noAmmoPatriot;
  const char* missionDone;
  const char* medalEarned;
  const char* lbEmpty;
  const char* optVis;
  const char* optNvg;
  const char* optFlir;
  const char* pcControlsHint;
  const char* plants[3];
  const char* times[4];
  const char* weathers[5];
  const char* sysNames[9];
  const char* sysDescs[9];
  const char* ammoNames[6];
  const char* ammoDescs[6];
  const char* missionNames[3];
  const char* medalNames[5];
  const char* legendNames[13];
  const char* legendDescs[13];
};

inline const Strings& GetStrings(Lang lang) {
  static const Strings RU = {
    "RU",
    "НЕБО ЗАПОРОЖЬЯ",
    "СЕКТОР 061 // ЗАПОРОЖЬЕ // PC EDITION",
    "ПВО ЭНЕРГОСИСТЕМЫ // ГЭС · ПС-330 · ТЭС",
    "БОЕВОЕ ДЕЖУРСТВО",
    "ЛКМ — 35мм Gepard (удержание = очередь) · ПКМ/SPACE — Patriot · B — Арсенал · F11 — Фуллскрин",
    "СТАНДАРТ",
    "ХАРДКОР · ШТОРМ ×1.5",
    "НАЧАТЬ ДЕЖУРСТВО",
    "РЕЙТИНГ",
    "ЦЕЛИ (13)",
    "ЗАДАЧИ",
    "ОЧКИ",
    "ВОЛНА",
    "ЦЕЛИ",
    "БЮДЖЕТ",
    "СЕТЬ",
    "НАГРЕВ",
    "ПЕРЕГРЕВ",
    "АРСЕНАЛ",
    "PATRIOT",
    "ЗАЛП ГОТОВ",
    "ПАУЗА",
    "Боевое дежурство приостановлено · ESC — продолжить · F11 — полный экран",
    "ПРОДОЛЖИТЬ",
    "ЗАНОВО",
    "В МЕНЮ",
    "БЛЕКАУТ",
    "Все 3 энергообъекта выведены из строя.",
    "ПОВТОРИТЬ ВЫЛЕТ",
    "АРСЕНАЛ ПВО",
    "ВООРУЖЕНИЕ",
    "БОЕКОМПЛЕКТ",
    "ВЕРНУТЬСЯ В БОЙ [B]",
    "КУПИТЬ",
    "МАКС",
    "НЕТ СИСТЕМЫ",
    "ПОЛНЫЙ БК",
    "РЕЗЕРВ 0 ₴",
    "ДОЗАРЯДИТЬ ЗРК [R]",
    "ЗАРЯД",
    "ЗАРЯЖЕН!",
    "КУПОЛ РЭБ [E]",
    "РЭБ АКТИВЕН",
    "КУПОЛ РЭБ // ПОМЕХИ!",
    "F-16 // ПЕРЕХВАТ!",
    "ВЫЗВАТЬ",
    "МАССИРОВАННЫЙ НАЛЁТ",
    "БОСС-ВОЛНА // РОИ · КАБЫ · ФАБ-3000 · БАЛЛИСТИКА · КИНЖАЛ",
    "НАЛЁТ ОТБИТ!",
    "ВЗЛЁТ МИГ-31К // ПУСК КИНЖАЛА!",
    "КИНЖАЛ ПЕРЕХВАЧЕН!",
    "ZALA В НЕБЕ // +18% СКОРОСТЬ РАКЕТ",
    "РАЗВЕДЧИК ZALA СБИТ!",
    "СБРОС ФАБ-3000 (ПРИШИБ / БУРЧАК)!",
    "ФАБ-3000 УНИЧТОЖЕН!!",
    "ФАБ-3000 // БАЗА УНИЧТОЖЕНА!",
    "УГРОЗА БАЛЛИСТИКИ (ТАГАНРОГ / ВОРОНЕЖ)",
    "БАЛЛИСТИКА СБИТА!",
    "ПУСК КАБ (ПРИШИБ / БУРЧАК)",
    "КАБ СБИТ",
    "БАНДЕРОЛЬ СБИТА",
    "ГЕРАНЬ-5 СБИТА",
    "ПРИЛЁТ В ДОМ!",
    "МАКС HP // ВОССТАНОВЛЕНО",
    "РЕМОНТ ИДЁТ",
    "БРОНЯ ПРОБИТА",
    "ОБМАНКА // -КОМБО",
    "НЕТ 35ММ СНАРЯДОВ! [B]",
    "НЕТ РАКЕТ PATRIOT! [B]",
    "ЗАДАЧА ВЫПОЛНЕНА",
    "МЕДАЛЬ ПОЛУЧЕНА",
    "Пока нет рекордов — стань #01",
    "VIS",
    "ПНВ",
    "FLIR",
    "ЛКМ Огонь · ПКМ/Space Patriot · B Арсенал · E РЭБ · R Дозарядка · V Оптика · F11 Экран · M Звук",
    {"ПС-330", "ДнепроГЭС", "ТЭС"},
    {"НОЧЬ", "РАССВЕТ", "ДЕНЬ", "ЗАКАТ"},
    {"ЯСНО", "ОБЛАЧНО", "ТУМАН", "ДОЖДЬ", "ГРОЗА"},
    {
      "1. ПУШКИ GEPARD 35ММ",
      "2. УКРЕПЛЕНИЕ СТАНЦИЙ",
      "3. РЕМОНТНАЯ БРИГАДА",
      "4. МВГ 12.7-ММ ПИКАПЫ",
      "5. КУПОЛ РЭБ (СПУФИНГ)",
      "6. ПЗРК STINGER",
      "7. ЗРК IRIS-T SLM",
      "8. ЗРК NASAMS AMRAAM",
      "9. ВЫЗОВ F-16 (ПЕРЕХВАТ)"
    },
    {
      "Скорострельность, меньше перегрев, Ур.4+ бронебой AHEAD",
      "+1 макс. HP всем 3 электростанциям (до 5 HP)",
      "Чинит станцию до МАКС HP за 5/10/15с (фикс. 2 800 ₴)",
      "Мобильные пулемёты 12.7мм против Шахедов и ZALA (+50 БК)",
      "Сбивает GPS дронам и КАБам на 5.5–8.5с (кнопка E)",
      "Фланговые ПЗРК (кассета 2 шт., +3 ИК-ракеты)",
      "Вертикальный ЗРК (кассета 3 шт., против КАБ и КР)",
      "6-трубный AMRAAM (против баллистики и Кинжала)",
      "Проход F-16 на форсаже: 3 AIM-120 + ИК-ловушки (КД 30с)"
    },
    {
      "1. 35ММ СНАРЯДЫ GEPARD",
      "2. 12.7-ММ ПАТРОНЫ МВГ",
      "3. РАКЕТЫ PATRIOT PAC-3",
      "4. РАКЕТЫ ПЗРК STINGER",
      "5. РАКЕТЫ IRIS-T SLM",
      "6. РАКЕТЫ NASAMS AMRAAM"
    },
    {
      "+30 снарядов AHEAD (расход на ручную стрельбу)",
      "+60 бронебойных патронов 12.7-мм для пикапов МВГ",
      "+4 противоракеты для залпа Patriot PAC-3",
      "+5 ИК-ракет для мобильных расчётов ПЗРК",
      "+3 вертикальные ракеты для батареи IRIS-T",
      "+3 ракеты AMRAAM для пусковой NASAMS"
    },
    {
      "Сбить 25 воздушных целей (+250 ₴)",
      "Сбить 3 КАБ / Бандероли / ФАБ (+300 ₴)",
      "Отразить 3 волны без потерь (+350 ₴)"
    },
    {
      "ЖЕЛЕЗНЫЙ ЩИТ",
      "ОХОТНИК НА ФАБ",
      "ПЕРЕХВАТ КИНЖАЛА",
      "ХОЗЯИН ШТОРМА",
      "АС ПВО (50+)"
    },
    {
      "SHAHED-136", "SHAHED-238", "ГЕРАНЬ-5", "S8000 БАНДЕРОЛЬ",
      "ТЯЖЁЛЫЙ БПЛА", "КАБ (УМПК)", "ФАБ-3000 (УМПК)", "КРЫЛАТАЯ РАКЕТА",
      "ИСКАНДЕР-М", "Х-47М2 КИНЖАЛ", "ZALA РАЗВЕДЧИК", "ЛОЖНАЯ ЦЕЛЬ (?)", "PATRIOT PAC-3"
    },
    {
      "1 HP · роевой дрон-камикадзе", "1 HP · реактивный 1.65×", "2 HP · реактивный ударный (-2 HP)", "1 HP · мини-КР, крылья (-2 HP)",
      "2 HP · тяжёлый БПЛА (-2 HP)", "2 HP · пачка 4–6 бомб (-2 HP)", "4 HP · ОДИНОЧНАЯ, СНОСИТ ВСЮ БАЗУ!", "Сверхзвуковая КР · упреждение",
      "Залп 2–3 ракеты · Patriot #1", "МиГ-31К гиперзвук (-3 HP) · Patriot!", "2 HP · ускоряет ракеты +18%", "РЭБ-обманка · не стрелять!", "4 противоракеты · ПКМ / SPACE"
    }
  };

  static const Strings UK = {
    "UK",
    "НЕБО ЗАПОРІЖЖЯ",
    "СЕКТОР 061 // ЗАПОРІЖЖЯ // PC EDITION",
    "ППО ЕНЕРГОСИСТЕМИ // ГЕС · ПС-330 · ТЕС",
    "БОЙОВЕ ЧЕРГУВАННЯ",
    "ЛКМ — 35мм Gepard (утримання = черга) · ПКМ/SPACE — Patriot · B — Арсенал · F11 — Повний екран",
    "СТАНДАРТ",
    "ХАРДКОР · ШТОРМ ×1.5",
    "ПОЧАТИ ЧЕРГУВАННЯ",
    "РЕЙТИНГ",
    "ЦІЛІ (13)",
    "ЗАДАЧІ",
    "ОЧКИ",
    "ХВИЛЯ",
    "ЦІЛІ",
    "БЮДЖЕТ",
    "МЕРЕЖА",
    "НАГРІВ",
    "ПЕРЕГРІВ",
    "АРСЕНАЛ",
    "PATRIOT",
    "ЗАЛП ГОТОВИЙ",
    "ПАУЗА",
    "Бойове чергування призупинено · ESC — продовжити · F11 — повний екран",
    "ПРОДОВЖИТИ",
    "ЗАНОВО",
    "У МЕНЮ",
    "БЛЕКАУТ",
    "Усі 3 енергооб'єкти виведено з ладу.",
    "ПОВТОРИТИ ВИЛІТ",
    "АРСЕНАЛ ППО",
    "ОЗБРОЄННЯ",
    "БОЄКОМПЛЕКТ",
    "ПОВЕРНУТИСЯ В БІЙ [B]",
    "КУПИТИ",
    "МАКС",
    "НЕМАЄ СИСТЕМИ",
    "ПОВНИЙ БК",
    "РЕЗЕРВ 0 ₴",
    "ДОЗАРЯДИТИ ЗРК [R]",
    "ЗАРЯД",
    "ЗАРЯДЖЕНО!",
    "КУПОЛ РЕБ [E]",
    "РЕБ АКТИВНИЙ",
    "КУПОЛ РЕБ // ЗАВАДИ!",
    "F-16 // ПЕРЕХОПЛЕННЯ!",
    "ВИКЛИКАТИ",
    "МАСОВАНИЙ НАЛІТ",
    "БОС-ХВИЛЯ // РОЇ · КАБИ · ФАБ-3000 · БАЛІСТИКА · КИНЖАЛ",
    "НАЛІТ ВІДБИТО!",
    "ЗЛІТ МІГ-31К // ПУСК КИНЖАЛУ!",
    "КИНЖАЛ ПЕРЕХОПЛЕНО!",
    "ZALA У НЕБІ // +18% ШВИДКІСТЬ РАКЕТ",
    "РОЗВІДНИК ZALA ЗБИТО!",
    "СКИД ФАБ-3000 (ПРИШИБ / БУРЧАК)!",
    "ФАБ-3000 ЗНИЩЕНО!!",
    "ФАБ-3000 // БАЗУ ЗНИЩЕНО!",
    "ЗАГРОЗА БАЛІСТИКИ (ТАГАНРОГ / ВОРОНЕЖ)",
    "БАЛІСТИКУ ЗБИТО!",
    "ПУСК КАБ (ПРИШИБ / БУРЧАК)",
    "КАБ ЗБИТО",
    "БАНДЕРОЛЬ ЗБИТО",
    "ГЕРАНЬ-5 ЗБИТО",
    "ПРИЛІТ У БУДИНОК!",
    "МАКС HP // ВІДНОВЛЕНО",
    "РЕМОНТ ТРИВАЄ",
    "БРОНЮ ПРОБИТО",
    "ОБМАНКА // -КОМБО",
    "НЕМАЄ 35ММ СНАРЯДІВ! [B]",
    "НЕМАЄ РАКЕТ PATRIOT! [B]",
    "ЗАДАЧУ ВИКОНАНО",
    "МЕДАЛЬ ОТРИМАНО",
    "Ще немає рекордів — стань #01",
    "VIS",
    "ПНБ",
    "FLIR",
    "ЛКМ Вогонь · ПКМ/Space Patriot · B Арсенал · E РЕБ · R Дозарядка · V Оптика · F11 Екран · M Звук",
    {"ПС-330", "ДніпроГЕС", "ТЕС"},
    {"НІЧ", "СВІТАНОК", "ДЕНЬ", "ЗАХІД"},
    {"ЯСНО", "ХМАРНО", "ТУМАН", "ДОЩ", "ГРОЗА"},
    {
      "1. ГАРМАТИ GEPARD 35ММ",
      "2. УКРІПЛЕННЯ СТАНЦІЙ",
      "3. РЕМОНТНА БРИГАДА",
      "4. МВГ 12.7-ММ ПІКАПИ",
      "5. КУПОЛ РЕБ (СПУФІНГ)",
      "6. ПЗРК STINGER",
      "7. ЗРК IRIS-T SLM",
      "8. ЗРК NASAMS AMRAAM",
      "9. ВИКЛИК F-16 (ПЕРЕХОПЛЕННЯ)"
    },
    {
      "Швидкострільність, менше нагріву, Рів.4+ бронебій AHEAD",
      "+1 макс. HP усім 3 електростанціям (до 5 HP)",
      "Лагодить станцію до МАКС HP за 5/10/15с (фікс. 2 800 ₴)",
      "Мобільні кулемети 12.7мм проти Шахедів і ZALA (+50 БК)",
      "Збиває GPS дронам і КАБам на 5.5–8.5с (клавіша E)",
      "Флангові ПЗРК (касета 2 шт., +3 ІЧ-ракети)",
      "Вертикальний ЗРК (касета 3 шт., проти КАБ та КР)",
      "6-трубний AMRAAM (проти балістики та Кинжалу)",
      "Прохід F-16 на форсажі: 3 AIM-120 + ІЧ-пастки (КД 30с)"
    },
    {
      "1. 35ММ СНАРЯДИ GEPARD",
      "2. 12.7-ММ НАБОЇ МВГ",
      "3. РАКЕТИ PATRIOT PAC-3",
      "4. РАКЕТИ ПЗРК STINGER",
      "5. РАКЕТИ IRIS-T SLM",
      "6. РАКЕТИ NASAMS AMRAAM"
    },
    {
      "+30 снарядів AHEAD (витрата на ручну стрільбу)",
      "+60 бронебійних набоїв 12.7-мм для пікапів МВГ",
      "+4 протиракети для залпу Patriot PAC-3",
      "+5 ІЧ-ракет для мобільних розрахунків ПЗРК",
      "+3 вертикальні ракети для батареї IRIS-T",
      "+3 ракети AMRAAM для пускової NASAMS"
    },
    {
      "Збити 25 повітряних цілей (+250 ₴)",
      "Збити 3 КАБ / Бандеролі / ФАБ (+300 ₴)",
      "Відбити 3 хвилі без втрат (+350 ₴)"
    },
    {
      "ЗАЛІЗНИЙ ЩИТ",
      "МИСЛИВЕЦЬ НА ФАБ",
      "ПЕРЕХОПЛЕННЯ КИНЖАЛУ",
      "ВОЛОДАР ШТОРМУ",
      "АС ППО (50+)"
    },
    {
      "SHAHED-136", "SHAHED-238", "ГЕРАНЬ-5", "S8000 БАНДЕРОЛЬ",
      "ВАЖКИЙ БПЛА", "КАБ (УМПК)", "ФАБ-3000 (УМПК)", "КРИЛАТА РАКЕТА",
      "ІСКАНДЕР-М", "Х-47М2 КИНЖАЛ", "ZALA РОЗВІДНИК", "ХИБНА ЦІЛЬ (?)", "PATRIOT PAC-3"
    },
    {
      "1 HP · ройовий дрон-камікадзе", "1 HP · реактивний 1.65×", "2 HP · реактивний ударний (-2 HP)", "1 HP · міні-КР, крила (-2 HP)",
      "2 HP · важкий БПЛА (-2 HP)", "2 HP · пачка 4–6 бомб (-2 HP)", "4 HP · ОДИНОЧНА, ЗНОСИТЬ УСЮ БАЗУ!", "Надзвукова КР · випередження",
      "Залп 2–3 ракети · Patriot #1", "МіГ-31К гіперзвук (-3 HP) · Patriot!", "2 HP · прискорює ракети +18%", "РЕБ-обманка · не стріляти!", "4 протиракети · ПКМ / SPACE"
    }
  };

  static const Strings EN = {
    "EN",
    "SKY OF ZAPORIZHZHIA",
    "SECTOR 061 // ZAPORIZHZHIA // PC EDITION",
    "AIR DEFENSE // DNIPROGES · SUB-330 · THERMAL",
    "COMBAT ALERT",
    "LMB — 35mm Gepard (hold = burst) · RMB/SPACE — Patriot · B — Arsenal · F11 — Fullscreen",
    "STANDARD",
    "HARDCORE · STORM ×1.5",
    "START INTERCEPT",
    "LEADERBOARD",
    "TARGETS (13)",
    "MISSIONS",
    "SCORE",
    "WAVE",
    "TARGETS",
    "BUDGET",
    "GRID",
    "HEAT",
    "OVERHEAT",
    "ARSENAL",
    "PATRIOT",
    "SALVO READY",
    "PAUSED",
    "Air defense paused · ESC — Resume · F11 — Toggle Fullscreen",
    "RESUME",
    "RESTART",
    "MAIN MENU",
    "BLACKOUT",
    "All 3 power stations have been knocked offline.",
    "DEPLOY AGAIN",
    "AD ARSENAL",
    "SYSTEMS",
    "AMMUNITION",
    "RETURN TO COMBAT [B]",
    "BUY",
    "MAX",
    "LOCKED",
    "FULL AMMO",
    "RESERVE 0 ₴",
    "RELOAD SAMS [R]",
    "RLD",
    "LOADED!",
    "EW DOME [E]",
    "EW JAMMING",
    "EW DOME // SPOOFING!",
    "F-16 // INTERCEPT!",
    "SCRAMBLE",
    "MASS MISSILE RAID",
    "BOSS WAVE // SWARMS · KABS · FAB-3000 · BALLISTIC · KINZHAL",
    "RAID REPELLED!",
    "MIG-31K TAKEOFF // KINZHAL LAUNCH!",
    "KINZHAL INTERCEPTED!",
    "ZALA SCOUT // +18% MISSILE SPEED",
    "ZALA SCOUT DOWN!",
    "FAB-3000 DROP DETECTED!",
    "FAB-3000 DESTROYED!!",
    "FAB-3000 IMPACT // BASE WIPED!",
    "BALLISTIC SALVO ALERT (TAGANROG / VORONEZH)",
    "BALLISTIC INTERCEPTED!",
    "KAB SALVO LAUNCHED",
    "KAB DESTROYED",
    "BANDEROL DOWN",
    "GERAN-5 DOWN",
    "BUILDING HIT!",
    "MAX HP // RESTORED",
    "REPAIRING",
    "ARMOR CRACKED",
    "DECOY // -COMBO",
    "OUT OF 35MM SHELLS! [B]",
    "OUT OF PATRIOT MISSILES! [B]",
    "MISSION COMPLETE",
    "MEDAL EARNED",
    "No runs logged yet — claim #01",
    "VIS",
    "NVG",
    "FLIR",
    "LMB Fire · RMB/Space Patriot · B Arsenal · E EW Dome · R Reload SAMs · V Optics · F11 Fullscreen · M Mute",
    {"Sub-330", "DniproGES", "Thermal"},
    {"NIGHT", "DAWN", "DAY", "DUSK"},
    {"CLEAR", "OVERCAST", "FOG", "RAIN", "STORM"},
    {
      "1. GEPARD 35MM GUNS",
      "2. FORTIFY STATIONS",
      "3. REPAIR CREW",
      "4. MVG 12.7MM PICKUPS",
      "5. EW SPOOFING DOME",
      "6. MANPADS STINGER",
      "7. IRIS-T SLM SAM",
      "8. NASAMS AMRAAM",
      "9. F-16 SCRAMBLE"
    },
    {
      "Faster fire rate, cooler barrels, Lv.4+ AP AHEAD",
      "+1 max HP to all 3 power stations (up to 5 HP)",
      "Restores station to MAX HP in 5/10/15s (flat 2 800 ₴)",
      "Mobile 12.7mm HMG teams vs Shahed & ZALA (+50 rds)",
      "Spoofs GPS on drones & KABs for 5.5–8.5s (key E)",
      "Flank MANPADS (2-tube clip, +3 IR missiles)",
      "Vertical-launch SAM (3-tube clip, vs KAB & cruise)",
      "6-cell AMRAAM launcher (anti-ballistic & Kinzhal)",
      "Afterburner F-16 pass: 3 AIM-120 + flares (30s CD)"
    },
    {
      "1. 35MM GEPARD SHELLS",
      "2. 12.7MM MVG BELTS",
      "3. PATRIOT PAC-3 PACK",
      "4. STINGER IR PACK",
      "5. IRIS-T SLM PACK",
      "6. NASAMS AMRAAM PACK"
    },
    {
      "+30 AHEAD 35mm shells (consumed on manual fire)",
      "+60 armor-piercing 12.7mm rounds for MVG pickups",
      "+4 anti-ballistic interceptors for Patriot salvo",
      "+5 shoulder-fired IR missiles for MANPADS teams",
      "+3 vertical-launch missiles for IRIS-T battery",
      "+3 radar-guided AMRAAMs for NASAMS battery"
    },
    {
      "Down 25 air targets (+250 ₴)",
      "Down 3 KAB / Banderol / FAB (+300 ₴)",
      "Clear 3 waves with no losses (+350 ₴)"
    },
    {
      "IRON SHIELD",
      "FAB HUNTER",
      "KINZHAL SLAYER",
      "STORM MASTER",
      "AIR DEFENSE ACE"
    },
    {
      "SHAHED-136", "SHAHED-238", "GERAN-5", "S8000 BANDEROL",
      "HEAVY UAV", "KAB (UMPK)", "FAB-3000 (UMPK)", "CRUISE MISSILE",
      "ISKANDER-M", "KH-47M2 KINZHAL", "ZALA RECON UAV", "EW DECOY (?)", "PATRIOT PAC-3"
    },
    {
      "1 HP · 2-stroke swarm UAV", "1 HP · jet afterburner 1.65×", "2 HP · jet strike UAV (-2 HP)", "1 HP · mini-cruise (-2 HP)",
      "2 HP · heavy armored (-2 HP)", "2 HP · 4–6 glide pack (-2 HP)", "4 HP · SOLO DROP, WIPES BASE!", "Supersonic cruise · lead shots",
      "2–3 missile salvo · Patriot #1", "MiG-31K Mach-10 (-3 HP) · Patriot!", "2 HP · buffs missiles +18%", "EW chaff echo · do not fire!", "4 interceptors · RMB / SPACE"
    }
  };

  if (lang == Lang::UK) return UK;
  if (lang == Lang::EN) return EN;
  return RU;
}

} // namespace nz
