"""Localization strings and helpers for Ukrainian (default), Russian, and English."""

from __future__ import annotations

DEFAULT_LANG = "uk"
SUPPORTED_LANGS: tuple[str, ...] = ("uk", "ru", "en")
DEFAULT_TONE = "standard"
SUPPORTED_TONES: tuple[str, ...] = ("standard", "lively")
SPECIAL_CHAT_TONES: dict[int, str] = {5954878430: "gordey"}

LANG_BUTTONS: tuple[tuple[str, str], ...] = (
    ("uk", "🇺🇦 Укр"),
    ("ru", "🇷🇺 Рус"),
    ("en", "🇬🇧 Eng"),
)

STRINGS: dict[str, dict[str, str]] = {
    "uk": {
        "btn_now": "⚡ Зараз",
        "btn_today": "📅 Сьогодні",
        "btn_tomorrow": "📆 Завтра",
        "btn_settings": "⚙️ Налаштування",
        "queue_btn": "Черга {q}",
        "queue_lookup_btn": "🔎 Дізнатися свою чергу (zoe.com.ua)",
        "choose_queue": "Оберіть вашу чергу (підчергу) у Запоріжжі:",
        "need_queue": "Спочатку оберіть вашу чергу ГПВ:",
        "queue_set": "✅ Чергу встановлено: <b>{q}</b>.",
        "queue_selected": (
            "✅ Обрано чергу <b>{q}</b>.\n"
            "Попередження надійде за <b>{mins} хв</b> до відключення (змінити: /settings)."
        ),
        "start_intro": (
            "⚡ <b>Бот сповіщень про відключення світла у Запоріжжі (АТ «Запоріжжяобленерго»)</b>\n\n"
            "Я автоматично попереджу вас перед плановим відключенням, повідомлю про повернення світла "
            "та оновлення графіка.\n\n"
        ),
        "start_has_queue": "Ваша поточна черга: <b>{q}</b>.\nКористуйтеся кнопками внизу або оберіть іншу чергу:",
        "start_pick_queue": "Для початку оберіть вашу чергу ГПВ (наприклад, <b>1.1</b>):",
        "menu_hint": "Швидке меню завжди доступне на клавіатурі нижче 👇",
        "help_text": (
            "ℹ️ <b>Команди бота</b>\n\n"
            "/now — статус світла прямо зараз\n"
            "/today — графік відключень на сьогодні\n"
            "/tomorrow — графік відключень на завтра\n"
            "/all — стан усіх 12 черг Запоріжжя зараз\n"
            "/stats — статистика відключень за 7 або 30 днів та рейтинг черг\n"
            "/game — міні-гра «Захист енергосистеми» (ППО Запоріжжя)\n"
            "/places — мої адреси (Дім, Друзі, Дівчина…)\n"
            "/queue — обрати або змінити чергу (1.1 – 6.2)\n"
            "/settings — час попередження, мова та інші опції\n\n"
            "• Дізнатися свою чергу за адресою: <a href='{zoe_url}'>zoe.com.ua/outage</a>\n"
            "• Офіційний канал ЗОЕ: <a href='{zoe_tg}'>Telegram ЗОЕ</a>\n"
            "• Поділитися графіком у будь-якому чаті: введіть <code>@svitlovszaporishia_bot 4.1</code>"
        ),
        "fetch_error": "⚠️ Не вдалося завантажити дані графіка. Спробуйте трохи пізніше.",
        "min_short": "хв",
        "hour_short": "год",
        "less_than_min": "менше хвилини",
        "not_selected": "не обрано",
        "yes": "так",
        "no": "ні",
        "status_paused": "⏸ на паузі",
        "status_active": "✅ активні",
        "toggle_restore_on": "🔔 Про включення світла: УВІМК",
        "toggle_restore_off": "🔕 Про включення світла: ВИМК",
        "toggle_change_on": "🔄 Про зміни графіка: УВІМК",
        "toggle_change_off": "🔕 Про зміни графіка: ВИМК",
        "toggle_pause_resume": "▶️ Відновити сповіщення",
        "toggle_pause_stop": "⏸ Пауза сповіщень",
        "toggle_card_on": "🖼 Картка-графік: УВІМК",
        "toggle_card_off": "🖼 Картка-графік: ВИМК",
        "btn_change_queue": "🔀 Змінити чергу",
        "btn_places": "📍 Мої місця (Дім, Друзі…)",
        "all_header": "⚡ <b>Усі черги Запоріжжя зараз ({time})</b>",
        "all_section_on": "🟢 <b>Світло є ({count}):</b>",
        "all_section_off": "🔴 <b>Світла немає ({count}):</b>",
        "all_until": "до {day_prefix}<b>{time}</b> (ще {dur})",
        "all_off_min_until": "мінімум до <b>{time}</b>",
        "all_on_clear": "без відключень за графіком",
        "all_no_data": "немає даних",
        "places_header": "📍 <b>Мої збережені місця:</b>\n",
        "places_empty": (
            "📍 <b>Мої місця</b>\n\n"
            "У вас поки немає збережених місць.\n"
            "Можна додати будь-які назви — наприклад: <i>Дім</i>, <i>Дівчина</i>, <i>Друзі</i>, <i>Робота</i> — "
            "щоб бачити стан світла по кожному з них в один клік."
        ),
        "places_hint": "Натисніть на місце нижче, щоб відкрити деталі, або додайте нове:",
        "btn_add_place": "➕ Додати місце",
        "btn_cancel": "✖️ Скасувати",
        "btn_back_settings": "⬅️ Назад у налаштування",
        "btn_back_queue": "⬅️ Назад ({q})",
        "place_ask_name": "✏️ Напишіть назву місця (наприклад: <b>Дім</b>, <b>Дівчина</b>, <b>Друзі</b>):",
        "place_pick_queue": "Оберіть чергу для «<b>{name}</b>»:",
        "place_limit_reached": "⚠️ Можна зберегти максимум 8 місць. Видаліть зайве, щоб додати нове.",
        "place_added": "✅ Місце «<b>{name}</b>» (черга <b>{q}</b>) збережено!",
        "card_queue_badge": "Черга {q}",
        "card_subtitle": "АТ «Запоріжжяобленерго»  •  Графік погодинних відключень",
        "card_provider_short": "АТ «Запоріжжяобленерго»",
        "card_timeline_label": "Графік на добу",
        "card_weekdays": "Пн,Вт,Ср,Чт,Пт,Сб,Нд",
        "card_legend_on": "Світло є",
        "card_legend_off": "Відключення",
        "card_legend_maybe": "Можливо",
        "card_no_outages": "На цей день відключення не заплановані",
        "card_total_off": "Без світла: {total}",
        "card_total_on": "Зі світлом: {total}",
        "card_stat_off": "Без світла",
        "card_stat_on": "Зі світлом",
        "settings_text": (
            "⚙️ <b>Налаштування сповіщень</b>\n\n"
            "• Черга: <b>{q}</b>\n"
            "• Мова інтерфейсу: <b>{lang_name}</b>\n"
            "• Характер бота: <b>{tone_name}</b>\n\n"
            "Оберіть інтервал, мову, характер або змініть чергу нижче:"
        ),
        "tone_standard": "Стандартний",
        "tone_lively": "Живий 🔥",
        "btn_tone_standard": "📋 Стандартний",
        "btn_tone_lively": "🔥 Живий",
        "tone_updated_standard": "📋 Характер бота: стандартний — чітко та офіційно.",
        "tone_updated_lively": "🔥 Характер бота: живий! Тепер попереджатиму по-нашому — по-запорізьки 😉",
        "lang_updated": "🌐 Мову змінено на українську.",
        "today_title": "Сьогодні",
        "tomorrow_title": "Завтра",
        "sched_unpublished": "📅 <b>{title} ({date}) — черга {q}</b>\n\n⏳ Графік на цей день ще не опубліковано.",
        "sched_no_data": "📅 <b>{title} ({date}) — черга {q}</b>\n\n⏳ Даних про графік на цей день поки немає.",
        "sched_header": "📅 <b>{title} ({date}) — черга {q}</b>",
        "avail_no_gpv": "🟢 На цей день відключення (ГПВ) не заплановані.",
        "avail_cached": "ℹ️ Показано збережений графік (нових оновлень поки не було).",
        "avail_failed": "⚠️ Не вдалося оновити дані із сайту, показано останній відомий графік.",
        "sched_no_outages": "\n🟢 Відключень за графіком на цей день немає.",
        "sched_no_light": "\n🔴 Протягом доби світла за графіком не передбачено.",
        "sched_maybe_suffix": " (можливо)",
        "sched_total_off": "\n⏱ Всього без світла: <b>{total}</b>",
        "sched_total_on": "\n💡 Всього зі світлом: <b>{total}</b>{longest}",
        "sched_longest_on": " (найдовше вікно: <b>{longest}</b>)",
        "btn_show_light": "🟢 Коли є світло",
        "btn_show_outages": "🔴 Показати відключення",
        "diff_added_inline": "➕ Додано: <b>{ranges}</b>",
        "diff_removed_inline": "➖ Скасовано: <s>{ranges}</s>",
        "sched_updated_at": "🕒 Оновлено: {updated}",
        "now_no_data": "⚡ <b>Зараз ({time}) — черга {q}</b>\n\n⏳ Графік на сьогодні поки недоступний.",
        "now_no_interval": "⚡ <b>Зараз ({time}) — черга {q}</b>\n\n⏳ Не вдалося визначити поточний інтервал.",
        "now_off_unknown_end": (
            "🔴 <b>Світла зараз немає</b> (черга {q})\n"
            "⏳ За поточними даними відключення щонайменше до {end}."
        ),
        "now_off_unknown_end_lively": (
            "🕯 <b>Світла зараз немає</b> (черга {q})\n"
            "⏳ Тримайся — за поточними даними сидимо щонайменше до {end}."
        ),
        "now_off_unknown_end_gordey": (
            "<b>Гордей, света нет — тотальный тильт</b> (очередь {q}).\n"
            "Комп отдыхает как минимум до {end}, ждём возвращения на кондиции."
        ),
        "now_off_planned": "Планове відключення",
        "now_off_maybe": "Можливе відключення",
        "now_off_detail": (
            "🔴 <b>Світла зараз немає</b> ({span}, черга {q})\n"
            "⏳ До включення: <b>{dur}</b> ({bar} {pct}%)\n"
            "🔌 Включення за графіком: {day_prefix}<b>{time}</b>"
        ),
        "now_off_detail_lively": (
            "🕯 <b>Сидимо в темряві</b> ({span}, черга {q})\n"
            "⏳ Тримайся, до світла: <b>{dur}</b> ({bar} {pct}%)\n"
            "🔌 Обіцяють повернути: {day_prefix}<b>{time}</b>"
        ),
        "now_off_detail_gordey": (
            "<b>Окак, Гордей. Света нет — комп ушёл в спячку</b> ({span}, очередь {q}).\n"
            "Монитор чёрный, подсветка потухла, минус свага. До включения осталось <b>{dur}</b> ({bar} {pct}%), "
            "вернуть обещают: {day_prefix}<b>{time}</b>. Можешь пока потрогать траву."
        ),
        "now_after_on_until": "💡 Потім світло буде: <b>{dur}</b> (до {until})",
        "now_rest_today": "📋 Далі сьогодні: {ranges}",
        "now_rest_none_today": "✅ Більше відключень сьогодні не заплановано",
        "now_checked_at": "🕒 Перевірено о {time}",
        "btn_now_refresh": "🔄 Оновити",
        "btn_now_today": "📅 На сьогодні",
        "now_on_clear": (
            "🟢 <b>Світло зараз є</b> (черга {q})\n"
            "✅ За опублікованим графіком відключень найближчим часом не очікується."
        ),
        "now_on_clear_lively": (
            "🟢 <b>Світло є — живемо!</b> (черга {q})\n"
            "😎 Найближчим часом відключень не видно — можна навіть пралку запускати."
        ),
        "now_on_clear_gordey": (
            "<b>Гордей, свет есть и отключений ноль</b> (очередь {q}).\n"
            "Что это за лев этот тигр — запускай комп на максимум, сегодня у видеокарты абсолютная имба и свага."
        ),
        "now_on_kind_off": "відключення",
        "now_on_kind_maybe": "можливе відключення",
        "now_on_detail": (
            "🟢 <b>Світло зараз є</b> (черга {q})\n\n"
            "⚠️ Наступне {kind}: {day_prefix}<b>{start} – {end}</b> (через <b>{dur}</b>)"
        ),
        "now_on_detail_lively": (
            "🟢 <b>Світло зараз є — лови момент!</b> (черга {q})\n\n"
            "⚡ Наступне {kind}: {day_prefix}<b>{start} – {end}</b> (ще є <b>{dur}</b>, встигни все зарядити 🔋)"
        ),
        "now_on_detail_gordey": (
            "<b>Гордей, свет есть — комп на кондициях</b> (очередь {q}).\n\n"
            "Но не обольщайся: {day_prefix}<b>{start} – {end}</b> будет {kind} (осталось <b>{dur}</b>). "
            "Катку не начинай, иначе словишь жёсткий минус вайб и окак."
        ),
        "at_word": "о",
        "alert_tomorrow_published": "📢 <b>Опубліковано графік на завтра!</b>\n\n{body}",
        "alert_tomorrow_published_lively": "📢 <b>Під'їхав графік на завтра!</b> Дивись, як будемо жити:\n\n{body}",
        "alert_tomorrow_published_gordey": (
            "<b>Гордей, подъехал график на завтра.</b> "
            "Чекай, в какие часы комп будет в прайме, а когда снова минус вайб:\n\n{body}"
        ),
        "alert_schedule_changed": "🔄 <b>Оновився графік відключень!</b>\n\n{body}",
        "alert_schedule_changed_lively": "🔄 <b>ЗОЕ знову перекроїло графік!</b> Лови свіжий розклад:\n\n{body}",
        "alert_schedule_changed_gordey": (
            "<b>Гордей, окак — ЗОЭ снова понерфило твой комп и перекроило график.</b> "
            "Держи свежее расписание:\n\n{body}"
        ),
        "alert_pre_off": (
            "⚠️ <b>Попередження про відключення світла!</b>\n"
            "Черга <b>{q}</b>: відключення о <b>{start}</b> (через {mins}).\n"
            "🕒 Орієнтовно до <b>{end}</b> ({dur})."
        ),
        "alert_pre_off_lively": (
            "⚡ <b>Тримайся, через {mins} рублять світло!</b>\n"
            "Черга <b>{q}</b>: о <b>{start}</b> гасне — став чайник, зберігай усе й кидай телефон на зарядку 🔋\n"
            "🕒 Мають повернути десь о <b>{end}</b> ({dur})."
        ),
        "alert_pre_off_gordey": (
            "<b>Гордей, аларм — через {mins} рубят свет</b> (очередь {q}).\n"
            "В <b>{start}</b> электричество делает окак до <b>{end}</b> ({dur}). "
            "Быстро доигрывай, сохраняйся и жми «Завершение работы», иначе твой SSD сегодня точно не на кондициях."
        ),
        "alert_restore": (
            "🟢 <b>Час включення світла!</b>\n"
            "За графіком для черги <b>{q}</b> електропостачання має відновитися о <b>{time}</b>.{extra}"
        ),
        "alert_restore_lively": (
            "💡 <b>Світло повернулось! Можна зніматися з павербанка 🎉</b>\n"
            "За графіком черга <b>{q}</b> вже зі світлом з <b>{time}</b>.{extra}"
        ),
        "alert_restore_gordey": (
            "<b>СЮДААА, ГОРДЕЙ! В {time} дали свет</b> (очередь {q}).\n"
            "Компик снова в прайме — залетай, жми кнопку питания, погнали делать контент.{extra}"
        ),
        "alert_restore_next": "\n⚡ Наступне відключення за графіком: {day_prefix}<b>{time}</b>.",
        "alert_restore_next_lively": "\n⏳ Лови момент — наступний блекаут {day_prefix}о <b>{time}</b>.",
        "alert_restore_next_gordey": "\nТолько без лишней суеты: следующий минус свет — {day_prefix}<b>{time}</b>.",
        "outlook_publish_hint": "🕒 Зазвичай ЗОЕ публікує його о <b>{start} – {end}</b> — щойно вийде, я одразу надішлю.",
        "outlook_header_samples": "🔮 <b>Прогноз за історією ({samples} дн.):</b>",
        "outlook_header": "🔮 <b>Прогноз за історією:</b>",
        "outlook_chance_line": "• Ймовірність відключень: <b>~{pct}%</b> ({level})",
        "outlook_risk_high": "🔴 висока",
        "outlook_risk_med": "🟡 середня",
        "outlook_risk_low": "🟢 низька",
        "outlook_peak_line": "• Пікові години ризику: <b>{start:02d}:00 – {end:02d}:00</b>",
        "outlook_quiet_line": "• Найспокійніше вікно: <b>{start:02d}:00 – {end:02d}:00</b>",
        "stats_empty": "📊 <b>Статистика за 7 днів</b>\n\n⏳ Історія відключень ще збирається. Спробуйте трохи пізніше.",
        "stats_header": "📊 <b>Статистика за {days} дн. ({start} – {end}) — черга {q}</b>",
        "stats_ranking_header": "🏆 <b>Рейтинг усіх 12 черг за {days} дн. ({start} – {end})</b>",
        "stats_total_line": "⏱ Всього без світла: <b>{total}</b> (в сер. {avg}/день)",
        "stats_clear_days_line": "🟢 Днів без відключень: <b>{clear} з {days}</b>",
        "stats_extremes_line": "📉 Найлегший: {min_day} (<b>{min_val}</b>) · 📈 Найважчий: {max_day} (<b>{max_val}</b>)",
        "stats_days_title": "<b>По днях:</b>",
        "stats_weeks_title": "<b>По тижнях:</b>",
        "stats_accumulating_note": "<i>ℹ️ У базі поки зібрано {have} з {target} дн. — історія поповнюється щодня.</i>",
        "stats_compare_title": "🏆 <b>Порівняння черг за {days} дн.:</b>",
        "stats_compare_least": "• Найменше без світла: <b>{q}</b> ({total})",
        "stats_compare_yours": "• Черга <b>{q}</b>: <b>{rank}-е місце з {count}</b> ({total})",
        "stats_compare_most": "• Найбільше без світла: <b>{q}</b> ({total})",
        "stats_ranking_footer": "<i>Від найменшої до найбільшої кількості годин без світла.</i>",
        "stats_today_tag": " (сьогодні)",
        "btn_stats": "📊 Статистика",
        "btn_stats_7d": "📅 7 дн.",
        "btn_stats_30d": "🗓 30 дн.",
        "btn_stats_ranking": "🏆 Рейтинг 12 черг",
        "btn_stats_details": "📊 Деталі по днях",
        "card_stats_title": "Статистика за {days} дн.",
        "card_stats_month_title": "Статистика за місяць ({days} дн.)",
        "card_stats_ranking_title": "Рейтинг 12 черг за {days} дн.",
        "card_stats_ranking_month_title": "Рейтинг 12 черг · місяць ({days} дн.)",
        "card_stats_kpi_off": "Всього без світла",
        "card_stats_kpi_avg": "в сер. {avg}/день",
        "card_stats_kpi_clear": "Без відключень",
        "card_stats_kpi_clear_val": "{clear} з {days} дн.",
        "card_stats_kpi_rank": "Позиція черги",
        "card_stats_kpi_rank_val": "#{rank} з {count}",
        "card_stats_chart_title": "Години без світла по днях",
        "card_stats_city_avg": "Середнє по місту: {avg}",
        "card_stats_best_worst": "Мін: {least_q} ({least_v})  •  Макс: {most_q} ({most_v})",
        "card_stats_ranking_sub": "Менше годин без світла — вище в рейтингу",
        "inl_now_title": "⚡ Зараз — черга {q}",
        "inl_place_now_title": "📍 {name} ({q}) — зараз",
        "inl_today_title": "📅 Сьогодні ({date}) — черга {q}",
        "inl_tomorrow_title": "📆 Завтра ({date}) — черга {q}",
        "inl_all_title": "⚡ Усі 12 черг Запоріжжя зараз",
        "inl_stats_title": "📊 Статистика за 7 дн. — черга {q}",
        "inl_stats_desc": "Підсумки тижня та місце черги серед 12 черг",
        "inl_all_brief": "🟢 Зі світлом: {on} · 🔴 Без світла: {off}",
        "inl_day_outages_brief": "🔴 {ranges} · Всього: {total}",
        "inl_day_clear_brief": "🟢 Відключень за графіком немає",
        "inl_day_unpub_brief": "⏳ Графік ще не опубліковано",
        "inl_day_unpub_outlook_brief": "⏳ Ще не опубліковано · 🔮 Прогноз ~{pct}%",
        "inl_now_on_prefix": "🟢 Світло є",
        "inl_now_off_prefix": "🔴 Світла немає",
        "inl_btn_open_bot": "🤖 Відкрити бота",
        "inl_pick_queue_btn": "⚙️ Обрати свою чергу в боті",
        "game_title": "🎯 <b>Захист енергосистеми — ППО Запоріжжя</b>",
        "game_desc": (
            "Збивайте зграї шахедів, броньовані дрони та крилаті ракети, "
            "щоб врятувати <b>ПС-330</b>, <b>ДніпроГЕС</b> і <b>ТЕС</b>.\n"
            "Стріляйте з <b>упредженням</b> і не допускайте перегріву стволів!"
        ),
        "game_your_best": "🏅 Ваш рекорд: <b>{score}</b> (хвиля {wave}, збито {kills}) · <b>#{rank}</b> у рейтингу",
        "game_no_best": "🎮 Ви ще не грали — відкрийте гру нижче та встановіть перший рекорд!",
        "game_lb_header": "🏆 <b>Топ захисників:</b>",
        "game_lb_empty": "<i>Поки немає рекордів — станьте першим у таблиці!</i>",
        "game_btn_play": "🎮 Грати — Захист ГЕС",
        "game_btn_refresh": "🔄 Оновити рейтинг",
        "game_no_domain": "⚠️ Веб-домен міні-гри ще не налаштований на сервері.",
    },
    "ru": {
        "btn_now": "⚡ Сейчас",
        "btn_today": "📅 Сегодня",
        "btn_tomorrow": "📆 Завтра",
        "btn_settings": "⚙️ Настройки",
        "queue_btn": "Очередь {q}",
        "queue_lookup_btn": "🔎 Узнать свою очередь (zoe.com.ua)",
        "choose_queue": "Выберите вашу очередь (подчередь) в Запорожье:",
        "need_queue": "Сначала выберите вашу очередь ГПВ:",
        "queue_set": "✅ Очередь установлена: <b>{q}</b>.",
        "queue_selected": (
            "✅ Выбрана очередь <b>{q}</b>.\n"
            "Предупреждение придёт за <b>{mins} мин</b> до отключения (изменить: /settings)."
        ),
        "start_intro": (
            "⚡ <b>Бот уведомлений об отключении света в Запорожье (ПАО «Запоріжжяобленерго»)</b>\n\n"
            "Я автоматически предупрежу вас перед плановым отключением, сообщу о включении света "
            "и обновлении графика.\n\n"
        ),
        "start_has_queue": "Ваша текущая очередь: <b>{q}</b>.\nИспользуйте кнопки внизу или выберите другую очередь:",
        "start_pick_queue": "Для начала выберите вашу очередь ГПВ (например, <b>1.1</b>):",
        "menu_hint": "Быстрое меню всегда доступно на клавиатуре ниже 👇",
        "help_text": (
            "ℹ️ <b>Команды бота</b>\n\n"
            "/now — статус света прямо сейчас\n"
            "/today — график отключений на сегодня\n"
            "/tomorrow — график отключений на завтра\n"
            "/all — статус всех 12 очередей Запорожья сейчас\n"
            "/stats — статистика отключений за 7 или 30 дней и рейтинг очередей\n"
            "/game — мини-игра «Защита энергосистемы» (ПВО Запорожья)\n"
            "/places — мои места (Дом, Друзья, Девушка…)\n"
            "/queue — выбрать или сменить очередь (1.1 – 6.2)\n"
            "/settings — время предупреждения, язык и другие опции\n\n"
            "• Узнать свою очередь по адресу: <a href='{zoe_url}'>zoe.com.ua/outage</a>\n"
            "• Официальный канал ЗОЕ: <a href='{zoe_tg}'>Telegram ЗОЕ</a>\n"
            "• Поделиться графиком в любом чате: введите <code>@svitlovszaporishia_bot 4.1</code>"
        ),
        "fetch_error": "⚠️ Не удалось загрузить данные графика. Попробуйте чуть позже.",
        "min_short": "мин",
        "hour_short": "ч",
        "less_than_min": "менее минуты",
        "not_selected": "не выбрана",
        "yes": "да",
        "no": "нет",
        "status_paused": "⏸ на паузе",
        "status_active": "✅ активны",
        "toggle_restore_on": "🔔 О включении света: ВКЛ",
        "toggle_restore_off": "🔕 О включении света: ВЫКЛ",
        "toggle_change_on": "🔄 Об изменениях графика: ВКЛ",
        "toggle_change_off": "🔕 Об изменениях графика: ВЫКЛ",
        "toggle_pause_resume": "▶️ Возобновить уведомления",
        "toggle_pause_stop": "⏸ Пауза уведомлений",
        "toggle_card_on": "🖼 Карточка-график: ВКЛ",
        "toggle_card_off": "🖼 Карточка-график: ВЫКЛ",
        "btn_change_queue": "🔀 Сменить очередь",
        "btn_places": "📍 Мои места (Дом, Друзья…)",
        "all_header": "⚡ <b>Все очереди Запорожья сейчас ({time})</b>",
        "all_section_on": "🟢 <b>Свет есть ({count}):</b>",
        "all_section_off": "🔴 <b>Света нет ({count}):</b>",
        "all_until": "до {day_prefix}<b>{time}</b> (ещё {dur})",
        "all_off_min_until": "минимум до <b>{time}</b>",
        "all_on_clear": "без отключений по графику",
        "all_no_data": "нет данных",
        "places_header": "📍 <b>Мои сохранённые места:</b>\n",
        "places_empty": (
            "📍 <b>Мои места</b>\n\n"
            "У вас пока нет сохранённых мест.\n"
            "Можно добавить любые названия — например: <i>Дом</i>, <i>Девушка</i>, <i>Друзья</i>, <i>Работа</i> — "
            "чтобы смотреть статус по каждому в один клик."
        ),
        "places_hint": "Нажмите на место ниже для деталей или добавьте новое:",
        "btn_add_place": "➕ Добавить место",
        "btn_cancel": "✖️ Отмена",
        "btn_back_settings": "⬅️ Назад в настройки",
        "btn_back_queue": "⬅️ Назад ({q})",
        "place_ask_name": "✏️ Напишите название места (например: <b>Дом</b>, <b>Девушка</b>, <b>Друзья</b>):",
        "place_pick_queue": "Выберите очередь для «<b>{name}</b>»:",
        "place_limit_reached": "⚠️ Можно сохранить максимум 8 мест. Удалите лишнее, чтобы добавить новое.",
        "place_added": "✅ Место «<b>{name}</b>» (очередь <b>{q}</b>) сохранено!",
        "card_queue_badge": "Очередь {q}",
        "card_subtitle": "ПАО «Запоріжжяобленерго»  •  График почасовых отключений",
        "card_provider_short": "ПАО «Запоріжжяобленерго»",
        "card_timeline_label": "График на сутки",
        "card_weekdays": "Пн,Вт,Ср,Чт,Пт,Сб,Вс",
        "card_legend_on": "Свет есть",
        "card_legend_off": "Отключение",
        "card_legend_maybe": "Возможно",
        "card_no_outages": "На этот день отключения не запланированы",
        "card_total_off": "Без света: {total}",
        "card_total_on": "Со светом: {total}",
        "card_stat_off": "Без света",
        "card_stat_on": "Со светом",
        "settings_text": (
            "⚙️ <b>Настройки уведомлений</b>\n\n"
            "• Очередь: <b>{q}</b>\n"
            "• Язык интерфейса: <b>{lang_name}</b>\n"
            "• Характер бота: <b>{tone_name}</b>\n\n"
            "Выберите интервал, язык, характер или смените очередь ниже:"
        ),
        "tone_standard": "Стандартный",
        "tone_lively": "Живой 🔥",
        "btn_tone_standard": "📋 Стандартный",
        "btn_tone_lively": "🔥 Живой",
        "tone_updated_standard": "📋 Характер бота: стандартный — чётко и официально.",
        "tone_updated_lively": "🔥 Характер бота: живой! Теперь буду предупреждать по-нашему — по-живому 😉",
        "lang_updated": "🌐 Язык изменён на русский.",
        "today_title": "Сегодня",
        "tomorrow_title": "Завтра",
        "sched_unpublished": "📅 <b>{title} ({date}) — очередь {q}</b>\n\n⏳ График на этот день ещё не опубликован.",
        "sched_no_data": "📅 <b>{title} ({date}) — очередь {q}</b>\n\n⏳ Данных о графике на этот день пока нет.",
        "sched_header": "📅 <b>{title} ({date}) — очередь {q}</b>",
        "avail_no_gpv": "🟢 На этот день отключения (ГПВ) не запланированы.",
        "avail_cached": "ℹ️ Показан сохранённый график (новых обновлений пока не было).",
        "avail_failed": "⚠️ Не удалось обновить данные с сайта, показан последний известный график.",
        "sched_no_outages": "\n🟢 Отключений по графику на этот день нет.",
        "sched_no_light": "\n🔴 В течение суток света по графику не предусмотрено.",
        "sched_maybe_suffix": " (возможно)",
        "sched_total_off": "\n⏱ Всего без света: <b>{total}</b>",
        "sched_total_on": "\n💡 Всего со светом: <b>{total}</b>{longest}",
        "sched_longest_on": " (самое длинное окно: <b>{longest}</b>)",
        "btn_show_light": "🟢 Когда есть свет",
        "btn_show_outages": "🔴 Показать отключения",
        "diff_added_inline": "➕ Добавлено: <b>{ranges}</b>",
        "diff_removed_inline": "➖ Отменено: <s>{ranges}</s>",
        "sched_updated_at": "🕒 Обновлено: {updated}",
        "now_no_data": "⚡ <b>Сейчас ({time}) — очередь {q}</b>\n\n⏳ График на сегодня пока недоступен.",
        "now_no_interval": "⚡ <b>Сейчас ({time}) — очередь {q}</b>\n\n⏳ Не удалось определить текущий интервал.",
        "now_off_unknown_end": (
            "🔴 <b>Света сейчас нет</b> (очередь {q})\n"
            "⏳ По текущим данным отключение как минимум до {end}."
        ),
        "now_off_unknown_end_lively": (
            "🕯 <b>Света сейчас нет</b> (очередь {q})\n"
            "⏳ Держись — по текущим данным сидим минимум до {end}."
        ),
        "now_off_unknown_end_gordey": (
            "<b>Гордей, света нет — тотальный тильт</b> (очередь {q}).\n"
            "Комп отдыхает как минимум до {end}, ждём возвращения на кондиции."
        ),
        "now_off_planned": "Плановое отключение",
        "now_off_maybe": "Возможное отключение",
        "now_off_detail": (
            "🔴 <b>Света сейчас нет</b> ({span}, очередь {q})\n"
            "⏳ До включения: <b>{dur}</b> ({bar} {pct}%)\n"
            "🔌 Включение по графику: {day_prefix}<b>{time}</b>"
        ),
        "now_off_detail_lively": (
            "🕯 <b>Сидим в темноте</b> ({span}, очередь {q})\n"
            "⏳ Держись, до света: <b>{dur}</b> ({bar} {pct}%)\n"
            "🔌 Обещают вернуть: {day_prefix}<b>{time}</b>"
        ),
        "now_off_detail_gordey": (
            "<b>Окак, Гордей. Света нет — комп ушёл в спячку</b> ({span}, очередь {q}).\n"
            "Монитор чёрный, подсветка потухла, минус свага. До включения осталось <b>{dur}</b> ({bar} {pct}%), "
            "вернуть обещают: {day_prefix}<b>{time}</b>. Можешь пока потрогать траву."
        ),
        "now_after_on_until": "💡 Потом свет будет: <b>{dur}</b> (до {until})",
        "now_rest_today": "📋 Далее сегодня: {ranges}",
        "now_rest_none_today": "✅ Больше отключений сегодня не запланировано",
        "now_checked_at": "🕒 Проверено в {time}",
        "btn_now_refresh": "🔄 Обновить",
        "btn_now_today": "📅 На сегодня",
        "now_on_clear": (
            "🟢 <b>Свет сейчас есть</b> (очередь {q})\n"
            "✅ По опубликованному графику отключений в ближайшее время не ожидается."
        ),
        "now_on_clear_lively": (
            "🟢 <b>Свет есть — живём!</b> (очередь {q})\n"
            "😎 В ближайшее время отключений не видно — можно даже стиралку запускать."
        ),
        "now_on_clear_gordey": (
            "<b>Гордей, свет есть и отключений ноль</b> (очередь {q}).\n"
            "Что это за лев этот тигр — запускай комп на максимум, сегодня у видеокарты абсолютная имба и свага."
        ),
        "now_on_kind_off": "отключение",
        "now_on_kind_maybe": "возможное отключение",
        "now_on_detail": (
            "🟢 <b>Свет сейчас есть</b> (очередь {q})\n\n"
            "⚠️ Следующее {kind}: {day_prefix}<b>{start} – {end}</b> (через <b>{dur}</b>)"
        ),
        "now_on_detail_lively": (
            "🟢 <b>Свет сейчас есть — лови момент!</b> (очередь {q})\n\n"
            "⚡ Следующее {kind}: {day_prefix}<b>{start} – {end}</b> (ещё есть <b>{dur}</b>, успей всё зарядить 🔋)"
        ),
        "now_on_detail_gordey": (
            "<b>Гордей, свет есть — комп на кондициях</b> (очередь {q}).\n\n"
            "Но не обольщайся: {day_prefix}<b>{start} – {end}</b> будет {kind} (осталось <b>{dur}</b>). "
            "Катку не начинай, иначе словишь жёсткий минус вайб и окак."
        ),
        "at_word": "в",
        "alert_tomorrow_published": "📢 <b>Опубликован график на завтра!</b>\n\n{body}",
        "alert_tomorrow_published_lively": "📢 <b>Подъехал график на завтра!</b> Смотри, как будем жить:\n\n{body}",
        "alert_tomorrow_published_gordey": (
            "<b>Гордей, подъехал график на завтра.</b> "
            "Чекай, в какие часы комп будет в прайме, а когда снова минус вайб:\n\n{body}"
        ),
        "alert_schedule_changed": "🔄 <b>Обновился график отключений!</b>\n\n{body}",
        "alert_schedule_changed_lively": "🔄 <b>ЗОЭ снова перекроило график!</b> Лови свежий расклад:\n\n{body}",
        "alert_schedule_changed_gordey": (
            "<b>Гордей, окак — ЗОЭ снова понерфило твой комп и перекроило график.</b> "
            "Держи свежее расписание:\n\n{body}"
        ),
        "alert_pre_off": (
            "⚠️ <b>Предупреждение об отключении света!</b>\n"
            "Очередь <b>{q}</b>: отключение в <b>{start}</b> (через {mins}).\n"
            "🕒 Ориентировочно до <b>{end}</b> ({dur})."
        ),
        "alert_pre_off_lively": (
            "⚡ <b>Держись, через {mins} рубят свет!</b>\n"
            "Очередь <b>{q}</b>: в <b>{start}</b> погаснет — ставь чайник, сохраняй всё и ставь телефон на зарядку 🔋\n"
            "🕒 Вернуть должны примерно в <b>{end}</b> ({dur})."
        ),
        "alert_pre_off_gordey": (
            "<b>Гордей, аларм — через {mins} рубят свет</b> (очередь {q}).\n"
            "В <b>{start}</b> электричество делает окак до <b>{end}</b> ({dur}). "
            "Быстро доигрывай, сохраняйся и жми «Завершение работы», иначе твой SSD сегодня точно не на кондициях."
        ),
        "alert_restore": (
            "🟢 <b>Время включения света!</b>\n"
            "По графику для очереди <b>{q}</b> электроснабжение должно возобновиться в <b>{time}</b>.{extra}"
        ),
        "alert_restore_lively": (
            "💡 <b>Свет вернулся! Можно слезать с павербанка 🎉</b>\n"
            "По графику очередь <b>{q}</b> уже со светом с <b>{time}</b>.{extra}"
        ),
        "alert_restore_gordey": (
            "<b>СЮДААА, ГОРДЕЙ! В {time} дали свет</b> (очередь {q}).\n"
            "Компик снова в прайме — залетай, жми кнопку питания, погнали делать контент.{extra}"
        ),
        "alert_restore_next": "\n⚡ Следующее отключение по графику: {day_prefix}<b>{time}</b>.",
        "alert_restore_next_lively": "\n⏳ Лови момент — следующий блэкаут {day_prefix}в <b>{time}</b>.",
        "alert_restore_next_gordey": "\nТолько без лишней суеты: следующий минус свет — {day_prefix}<b>{time}</b>.",
        "outlook_publish_hint": "🕒 Обычно ЗОЕ публикует его в <b>{start} – {end}</b> — как только выйдет, я сразу пришлю.",
        "outlook_header_samples": "🔮 <b>Прогноз по истории ({samples} дн.):</b>",
        "outlook_header": "🔮 <b>Прогноз по истории:</b>",
        "outlook_chance_line": "• Вероятность отключений: <b>~{pct}%</b> ({level})",
        "outlook_risk_high": "🔴 высокая",
        "outlook_risk_med": "🟡 средняя",
        "outlook_risk_low": "🟢 низкая",
        "outlook_peak_line": "• Пиковые часы риска: <b>{start:02d}:00 – {end:02d}:00</b>",
        "outlook_quiet_line": "• Самое спокойное окно: <b>{start:02d}:00 – {end:02d}:00</b>",
        "stats_empty": "📊 <b>Статистика за 7 дней</b>\n\n⏳ История отключений ещё собирается. Попробуйте чуть позже.",
        "stats_header": "📊 <b>Статистика за {days} дн. ({start} – {end}) — очередь {q}</b>",
        "stats_ranking_header": "🏆 <b>Рейтинг всех 12 очередей за {days} дн. ({start} – {end})</b>",
        "stats_total_line": "⏱ Всего без света: <b>{total}</b> (в ср. {avg}/день)",
        "stats_clear_days_line": "🟢 Дней без отключений: <b>{clear} из {days}</b>",
        "stats_extremes_line": "📉 Самый лёгкий: {min_day} (<b>{min_val}</b>) · 📈 Самый тяжёлый: {max_day} (<b>{max_val}</b>)",
        "stats_days_title": "<b>По дням:</b>",
        "stats_weeks_title": "<b>По неделям:</b>",
        "stats_accumulating_note": "<i>ℹ️ В базе пока собрано {have} из {target} дн. — история пополняется ежедневно.</i>",
        "stats_compare_title": "🏆 <b>Сравнение очередей за {days} дн.:</b>",
        "stats_compare_least": "• Меньше всего без света: <b>{q}</b> ({total})",
        "stats_compare_yours": "• Очередь <b>{q}</b>: <b>{rank}-е место из {count}</b> ({total})",
        "stats_compare_most": "• Больше всего без света: <b>{q}</b> ({total})",
        "stats_ranking_footer": "<i>От наименьшего к наибольшему количеству часов без света.</i>",
        "stats_today_tag": " (сегодня)",
        "btn_stats": "📊 Статистика",
        "btn_stats_7d": "📅 7 дн.",
        "btn_stats_30d": "🗓 30 дн.",
        "btn_stats_ranking": "🏆 Рейтинг 12 очередей",
        "btn_stats_details": "📊 Детали по дням",
        "card_stats_title": "Статистика за {days} дн.",
        "card_stats_month_title": "Статистика за месяц ({days} дн.)",
        "card_stats_ranking_title": "Рейтинг 12 очередей за {days} дн.",
        "card_stats_ranking_month_title": "Рейтинг 12 очередей · месяц ({days} дн.)",
        "card_stats_kpi_off": "Всего без света",
        "card_stats_kpi_avg": "в ср. {avg}/день",
        "card_stats_kpi_clear": "Без отключений",
        "card_stats_kpi_clear_val": "{clear} из {days} дн.",
        "card_stats_kpi_rank": "Позиция очереди",
        "card_stats_kpi_rank_val": "#{rank} из {count}",
        "card_stats_chart_title": "Часы без света по дням",
        "card_stats_city_avg": "Среднее по городу: {avg}",
        "card_stats_best_worst": "Мин: {least_q} ({least_v})  •  Макс: {most_q} ({most_v})",
        "card_stats_ranking_sub": "Меньше часов без света — выше в рейтинге",
        "inl_now_title": "⚡ Сейчас — очередь {q}",
        "inl_place_now_title": "📍 {name} ({q}) — сейчас",
        "inl_today_title": "📅 Сегодня ({date}) — очередь {q}",
        "inl_tomorrow_title": "📆 Завтра ({date}) — очередь {q}",
        "inl_all_title": "⚡ Все 12 очередей Запорожья сейчас",
        "inl_stats_title": "📊 Статистика за 7 дн. — очередь {q}",
        "inl_stats_desc": "Итоги недели и место очереди среди 12 очередей",
        "inl_all_brief": "🟢 Со светом: {on} · 🔴 Без света: {off}",
        "inl_day_outages_brief": "🔴 {ranges} · Всего: {total}",
        "inl_day_clear_brief": "🟢 Отключений по графику нет",
        "inl_day_unpub_brief": "⏳ График ещё не опубликован",
        "inl_day_unpub_outlook_brief": "⏳ Ещё не опубликован · 🔮 Прогноз ~{pct}%",
        "inl_now_on_prefix": "🟢 Свет есть",
        "inl_now_off_prefix": "🔴 Света нет",
        "inl_btn_open_bot": "🤖 Открыть бота",
        "inl_pick_queue_btn": "⚙️ Выбрать свою очередь в боте",
        "game_title": "🎯 <b>Защита энергосистемы — ПВО Запорожья</b>",
        "game_desc": (
            "Сбивайте стаи шахедов, бронированные дроны и крылатые ракеты, "
            "чтобы спасти <b>ПС-330</b>, <b>ДнепроГЭС</b> и <b>ТЭС</b>.\n"
            "Стреляйте на <b>упреждение</b> и не допускайте перегрева стволов!"
        ),
        "game_your_best": "🏅 Ваш рекорд: <b>{score}</b> (волна {wave}, сбито {kills}) · <b>#{rank}</b> в рейтинге",
        "game_no_best": "🎮 Вы ещё не играли — запустите игру ниже и поставьте первый рекорд!",
        "game_lb_header": "🏆 <b>Топ защитников:</b>",
        "game_lb_empty": "<i>Рекордов пока нет — станьте первым в таблице!</i>",
        "game_btn_play": "🎮 Играть — Защита ГЭС",
        "game_btn_refresh": "🔄 Обновить рейтинг",
        "game_no_domain": "⚠️ Веб-домен мини-игры ещё не настроен на сервере.",
    },
    "en": {
        "btn_now": "⚡ Now",
        "btn_today": "📅 Today",
        "btn_tomorrow": "📆 Tomorrow",
        "btn_settings": "⚙️ Settings",
        "queue_btn": "Queue {q}",
        "queue_lookup_btn": "🔎 Find my queue (zoe.com.ua)",
        "choose_queue": "Select your power outage queue in Zaporizhzhia:",
        "need_queue": "Please select your queue first:",
        "queue_set": "✅ Queue set to <b>{q}</b>.",
        "queue_selected": (
            "✅ Selected queue <b>{q}</b>.\n"
            "You will be warned <b>{mins} min</b> before outages (change in /settings)."
        ),
        "start_intro": (
            "⚡ <b>Zaporizhzhia Power Outage Alert Bot (Zaporizhzhiaoblenergo)</b>\n\n"
            "I will automatically warn you before scheduled outages, notify you when power returns, "
            "and alert on schedule updates.\n\n"
        ),
        "start_has_queue": "Your current queue: <b>{q}</b>.\nUse the buttons below or choose a different queue:",
        "start_pick_queue": "To get started, choose your outage queue (e.g. <b>1.1</b>):",
        "menu_hint": "Quick menu is always available on the keyboard below 👇",
        "help_text": (
            "ℹ️ <b>Bot Commands</b>\n\n"
            "/now — current power status\n"
            "/today — today's outage schedule\n"
            "/tomorrow — tomorrow's outage schedule\n"
            "/all — all 12 Zaporizhzhia queues status now\n"
            "/stats — 7-day & monthly outage stats and queue ranking\n"
            "/game — air-defense mini-game (Defend Power Plants)\n"
            "/places — saved places (Home, Friends…)\n"
            "/queue — choose or change queue (1.1 – 6.2)\n"
            "/settings — warning lead time, language & options\n\n"
            "• Check queue by address: <a href='{zoe_url}'>zoe.com.ua/outage</a>\n"
            "• Official ZOE channel: <a href='{zoe_tg}'>ZOE Telegram</a>\n"
            "• Share in any chat: type <code>@svitlovszaporishia_bot 4.1</code>"
        ),
        "fetch_error": "⚠️ Could not fetch schedule data. Please try again later.",
        "min_short": "min",
        "hour_short": "h",
        "less_than_min": "less than a minute",
        "not_selected": "not selected",
        "yes": "yes",
        "no": "no",
        "status_paused": "⏸ paused",
        "status_active": "✅ active",
        "toggle_restore_on": "🔔 Power restore alerts: ON",
        "toggle_restore_off": "🔕 Power restore alerts: OFF",
        "toggle_change_on": "🔄 Schedule change alerts: ON",
        "toggle_change_off": "🔕 Schedule change alerts: OFF",
        "toggle_pause_resume": "▶️ Resume notifications",
        "toggle_pause_stop": "⏸ Pause notifications",
        "toggle_card_on": "🖼 Schedule card image: ON",
        "toggle_card_off": "🖼 Schedule card image: OFF",
        "btn_change_queue": "🔀 Change queue",
        "btn_places": "📍 My places (Home, Friends…)",
        "all_header": "⚡ <b>All Zaporizhzhia queues right now ({time})</b>",
        "all_section_on": "🟢 <b>Power ON ({count}):</b>",
        "all_section_off": "🔴 <b>Power OFF ({count}):</b>",
        "all_until": "until {day_prefix}<b>{time}</b> ({dur} left)",
        "all_off_min_until": "at least until <b>{time}</b>",
        "all_on_clear": "no outages scheduled",
        "all_no_data": "no data",
        "places_header": "📍 <b>My saved places:</b>\n",
        "places_empty": (
            "📍 <b>My Places</b>\n\n"
            "You have no saved places yet.\n"
            "Add any custom labels — e.g. <i>Home</i>, <i>Girlfriend</i>, <i>Friends</i>, <i>Work</i> — "
            "to check power status for each in one tap."
        ),
        "places_hint": "Tap a place below for details, or add a new one:",
        "btn_add_place": "➕ Add place",
        "btn_cancel": "✖️ Cancel",
        "btn_back_settings": "⬅️ Back to settings",
        "btn_back_queue": "⬅️ Back ({q})",
        "place_ask_name": "✏️ Send a custom name for this place (e.g. <b>Home</b>, <b>Friends</b>, <b>Work</b>):",
        "place_pick_queue": "Select outage queue for «<b>{name}</b>»:",
        "place_limit_reached": "⚠️ Maximum 8 saved places allowed. Remove one to add another.",
        "place_added": "✅ Saved «<b>{name}</b>» (queue <b>{q}</b>)!",
        "card_queue_badge": "Queue {q}",
        "card_subtitle": "Zaporizhzhiaoblenergo  •  Hourly Outage Schedule",
        "card_provider_short": "Zaporizhzhiaoblenergo",
        "card_timeline_label": "24-hour schedule",
        "card_weekdays": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
        "card_legend_on": "Power ON",
        "card_legend_off": "Outage",
        "card_legend_maybe": "Possible",
        "card_no_outages": "No scheduled outages for this day",
        "card_total_off": "Without power: {total}",
        "card_total_on": "With power: {total}",
        "card_stat_off": "Outage",
        "card_stat_on": "Power ON",
        "settings_text": (
            "⚙️ <b>Notification Settings</b>\n\n"
            "• Queue: <b>{q}</b>\n"
            "• Language: <b>{lang_name}</b>\n"
            "• Bot tone: <b>{tone_name}</b>\n\n"
            "Choose lead time, language, tone, or change queue below:"
        ),
        "tone_standard": "Standard",
        "tone_lively": "Lively 🔥",
        "btn_tone_standard": "📋 Standard",
        "btn_tone_lively": "🔥 Lively",
        "tone_updated_standard": "📋 Bot tone: Standard — clear and official.",
        "tone_updated_lively": "🔥 Bot tone: Lively! Expect warmer, human-style updates 😉",
        "lang_updated": "🌐 Language changed to English.",
        "today_title": "Today",
        "tomorrow_title": "Tomorrow",
        "sched_unpublished": "📅 <b>{title} ({date}) — queue {q}</b>\n\n⏳ Schedule for this day is not published yet.",
        "sched_no_data": "📅 <b>{title} ({date}) — queue {q}</b>\n\n⏳ No schedule data available for this day yet.",
        "sched_header": "📅 <b>{title} ({date}) — queue {q}</b>",
        "avail_no_gpv": "🟢 No scheduled outages (GPV) for this day.",
        "avail_cached": "ℹ️ Showing saved schedule (no new updates yet).",
        "avail_failed": "⚠️ Failed to refresh from website, showing last known schedule.",
        "sched_no_outages": "\n🟢 No outages scheduled for this day.",
        "sched_no_light": "\n🔴 No power scheduled for this day.",
        "sched_maybe_suffix": " (possible)",
        "sched_total_off": "\n⏱ Total without power: <b>{total}</b>",
        "sched_total_on": "\n💡 Total with power: <b>{total}</b>{longest}",
        "sched_longest_on": " (longest window: <b>{longest}</b>)",
        "btn_show_light": "🟢 When power is ON",
        "btn_show_outages": "🔴 Show outages",
        "diff_added_inline": "➕ Added: <b>{ranges}</b>",
        "diff_removed_inline": "➖ Cancelled: <s>{ranges}</s>",
        "sched_updated_at": "🕒 Updated: {updated}",
        "now_no_data": "⚡ <b>Now ({time}) — queue {q}</b>\n\n⏳ Today's schedule is not available yet.",
        "now_no_interval": "⚡ <b>Now ({time}) — queue {q}</b>\n\n⏳ Could not determine current interval.",
        "now_off_unknown_end": (
            "🔴 <b>Power is currently OFF</b> (queue {q})\n"
            "⏳ According to current data, outage lasts at least until {end}."
        ),
        "now_off_unknown_end_lively": (
            "🕯 <b>Power is currently OFF</b> (queue {q})\n"
            "⏳ Hang tight — currently out at least until {end}."
        ),
        "now_off_unknown_end_gordey": (
            "<b>Гордей, света нет — тотальный тильт</b> (очередь {q}).\n"
            "Комп отдыхает как минимум до {end}, ждём возвращения на кондиции."
        ),
        "now_off_planned": "Scheduled outage",
        "now_off_maybe": "Possible outage",
        "now_off_detail": (
            "🔴 <b>Power is currently OFF</b> ({span}, queue {q})\n"
            "⏳ Until restore: <b>{dur}</b> ({bar} {pct}%)\n"
            "🔌 Scheduled restore: {day_prefix}<b>{time}</b>"
        ),
        "now_off_detail_lively": (
            "🕯 <b>Candlelight mode</b> ({span}, queue {q})\n"
            "⏳ Hang in there, power in: <b>{dur}</b> ({bar} {pct}%)\n"
            "🔌 Scheduled back: {day_prefix}<b>{time}</b>"
        ),
        "now_off_detail_gordey": (
            "<b>Окак, Гордей. Света нет — комп ушёл в спячку</b> ({span}, очередь {q}).\n"
            "Монитор чёрный, подсветка потухла, минус свага. До включения осталось <b>{dur}</b> ({bar} {pct}%), "
            "вернуть обещают: {day_prefix}<b>{time}</b>. Можешь пока потрогать траву."
        ),
        "now_after_on_until": "💡 Power will stay ON for: <b>{dur}</b> (until {until})",
        "now_rest_today": "📋 Later today: {ranges}",
        "now_rest_none_today": "✅ No more outages scheduled today",
        "now_checked_at": "🕒 Checked at {time}",
        "btn_now_refresh": "🔄 Refresh",
        "btn_now_today": "📅 Today",
        "now_on_clear": (
            "🟢 <b>Power is currently ON</b> (queue {q})\n"
            "✅ No outages expected in the published schedule."
        ),
        "now_on_clear_lively": (
            "🟢 <b>Power is ON — enjoy it!</b> (queue {q})\n"
            "😎 No outages in sight right now — even laundry is safe."
        ),
        "now_on_clear_gordey": (
            "<b>Гордей, свет есть и отключений ноль</b> (очередь {q}).\n"
            "Что это за лев этот тигр — запускай комп на максимум, сегодня у видеокарты абсолютная имба и свага."
        ),
        "now_on_kind_off": "outage",
        "now_on_kind_maybe": "possible outage",
        "now_on_detail": (
            "🟢 <b>Power is currently ON</b> (queue {q})\n\n"
            "⚠️ Next {kind}: {day_prefix}<b>{start} – {end}</b> (in <b>{dur}</b>)"
        ),
        "now_on_detail_lively": (
            "🟢 <b>Power is ON — make it count!</b> (queue {q})\n\n"
            "⚡ Next {kind}: {day_prefix}<b>{start} – {end}</b> (<b>{dur}</b> left to charge up 🔋)"
        ),
        "now_on_detail_gordey": (
            "<b>Гордей, свет есть — комп на кондициях</b> (очередь {q}).\n\n"
            "Но не обольщайся: {day_prefix}<b>{start} – {end}</b> будет {kind} (осталось <b>{dur}</b>). "
            "Катку не начинай, иначе словишь жёсткий минус вайб и окак."
        ),
        "at_word": "at",
        "alert_tomorrow_published": "📢 <b>Tomorrow's schedule published!</b>\n\n{body}",
        "alert_tomorrow_published_lively": "📢 <b>Tomorrow's schedule just dropped!</b> Here's the plan:\n\n{body}",
        "alert_tomorrow_published_gordey": (
            "<b>Гордей, подъехал график на завтра.</b> "
            "Чекай, в какие часы комп будет в прайме, а когда снова минус вайб:\n\n{body}"
        ),
        "alert_schedule_changed": "🔄 <b>Outage schedule updated!</b>\n\n{body}",
        "alert_schedule_changed_lively": "🔄 <b>ZOE reshuffled the schedule again!</b> Here's the latest:\n\n{body}",
        "alert_schedule_changed_gordey": (
            "<b>Гордей, окак — ЗОЭ снова понерфило твой комп и перекроило график.</b> "
            "Держи свежее расписание:\n\n{body}"
        ),
        "alert_pre_off": (
            "⚠️ <b>Power outage warning!</b>\n"
            "Queue <b>{q}</b>: outage at <b>{start}</b> (in {mins}).\n"
            "🕒 Expected until <b>{end}</b> ({dur})."
        ),
        "alert_pre_off_lively": (
            "⚡ <b>Heads up — lights go out in {mins}!</b>\n"
            "Queue <b>{q}</b>: power cuts at <b>{start}</b> — boil the kettle, save your work & plug in your phone 🔋\n"
            "🕒 Expected back around <b>{end}</b> ({dur})."
        ),
        "alert_pre_off_gordey": (
            "<b>Гордей, аларм — через {mins} рубят свет</b> (очередь {q}).\n"
            "В <b>{start}</b> электричество делает окак до <b>{end}</b> ({dur}). "
            "Быстро доигрывай, сохраняйся и жми «Завершение работы», иначе твой SSD сегодня точно не на кондициях."
        ),
        "alert_restore": (
            "🟢 <b>Power restore time!</b>\n"
            "According to schedule for queue <b>{q}</b>, power should return at <b>{time}</b>.{extra}"
        ),
        "alert_restore_lively": (
            "💡 <b>Power is back! Unplug that power bank 🎉</b>\n"
            "Queue <b>{q}</b> should be back online since <b>{time}</b>.{extra}"
        ),
        "alert_restore_gordey": (
            "<b>СЮДААА, ГОРДЕЙ! В {time} дали свет</b> (очередь {q}).\n"
            "Компик снова в прайме — залетай, жми кнопку питания, погнали делать контент.{extra}"
        ),
        "alert_restore_next": "\n⚡ Next scheduled outage: {day_prefix}<b>{time}</b>.",
        "alert_restore_next_lively": "\n⏳ Make it count — next outage {day_prefix}at <b>{time}</b>.",
        "alert_restore_next_gordey": "\nТолько без лишней суеты: следующий минус свет — {day_prefix}<b>{time}</b>.",
        "outlook_publish_hint": "🕒 ZOE usually publishes it around <b>{start} – {end}</b> — I'll notify you as soon as it's out.",
        "outlook_header_samples": "🔮 <b>Historical outlook ({samples} days):</b>",
        "outlook_header": "🔮 <b>Historical outlook:</b>",
        "outlook_chance_line": "• Outage probability: <b>~{pct}%</b> ({level})",
        "outlook_risk_high": "🔴 high",
        "outlook_risk_med": "🟡 medium",
        "outlook_risk_low": "🟢 low",
        "outlook_peak_line": "• Peak risk hours: <b>{start:02d}:00 – {end:02d}:00</b>",
        "outlook_quiet_line": "• Quietest window: <b>{start:02d}:00 – {end:02d}:00</b>",
        "stats_empty": "📊 <b>7-Day Statistics</b>\n\n⏳ Outage history is still being collected. Please check back shortly.",
        "stats_header": "📊 <b>{days}-Day Stats ({start} – {end}) — queue {q}</b>",
        "stats_ranking_header": "🏆 <b>All 12 Queues Ranking ({days}d, {start} – {end})</b>",
        "stats_total_line": "⏱ Total without power: <b>{total}</b> (avg {avg}/day)",
        "stats_clear_days_line": "🟢 Outage-free days: <b>{clear} of {days}</b>",
        "stats_extremes_line": "📉 Lightest: {min_day} (<b>{min_val}</b>) · 📈 Hardest: {max_day} (<b>{max_val}</b>)",
        "stats_days_title": "<b>By day:</b>",
        "stats_weeks_title": "<b>By week:</b>",
        "stats_accumulating_note": "<i>ℹ️ Collected {have} of {target} days so far — history builds daily.</i>",
        "stats_compare_title": "🏆 <b>Queue comparison ({days}d):</b>",
        "stats_compare_least": "• Least outage time: <b>{q}</b> ({total})",
        "stats_compare_yours": "• Queue <b>{q}</b>: <b>#{rank} of {count}</b> ({total})",
        "stats_compare_most": "• Most outage time: <b>{q}</b> ({total})",
        "stats_ranking_footer": "<i>Sorted from least to most total hours without power.</i>",
        "stats_today_tag": " (today)",
        "btn_stats": "📊 Statistics",
        "btn_stats_7d": "📅 7d",
        "btn_stats_30d": "🗓 30d",
        "btn_stats_ranking": "🏆 12-Queue Ranking",
        "btn_stats_details": "📊 Daily Details",
        "card_stats_title": "{days}-Day Statistics",
        "card_stats_month_title": "Monthly Statistics ({days}d)",
        "card_stats_ranking_title": "12-Queue Ranking ({days}d)",
        "card_stats_ranking_month_title": "Monthly 12-Queue Ranking ({days}d)",
        "card_stats_kpi_off": "Total without power",
        "card_stats_kpi_avg": "avg {avg}/day",
        "card_stats_kpi_clear": "Outage-free days",
        "card_stats_kpi_clear_val": "{clear} of {days}",
        "card_stats_kpi_rank": "Queue rank",
        "card_stats_kpi_rank_val": "#{rank} of {count}",
        "card_stats_chart_title": "Outage hours by day",
        "card_stats_city_avg": "City average: {avg}",
        "card_stats_best_worst": "Min: {least_q} ({least_v})  •  Max: {most_q} ({most_v})",
        "card_stats_ranking_sub": "Fewer outage hours ranks higher",
        "inl_now_title": "⚡ Now — queue {q}",
        "inl_place_now_title": "📍 {name} ({q}) — now",
        "inl_today_title": "📅 Today ({date}) — queue {q}",
        "inl_tomorrow_title": "📆 Tomorrow ({date}) — queue {q}",
        "inl_all_title": "⚡ All 12 Zaporizhzhia queues now",
        "inl_stats_title": "📊 7-Day Stats — queue {q}",
        "inl_stats_desc": "Weekly outage summary and rank among 12 queues",
        "inl_all_brief": "🟢 Power ON: {on} · 🔴 Power OFF: {off}",
        "inl_day_outages_brief": "🔴 {ranges} · Total: {total}",
        "inl_day_clear_brief": "🟢 No outages scheduled",
        "inl_day_unpub_brief": "⏳ Schedule not published yet",
        "inl_day_unpub_outlook_brief": "⏳ Not published yet · 🔮 Outlook ~{pct}%",
        "inl_now_on_prefix": "🟢 Power ON",
        "inl_now_off_prefix": "🔴 Power OFF",
        "inl_btn_open_bot": "🤖 Open bot",
        "inl_pick_queue_btn": "⚙️ Choose your queue in bot",
        "game_title": "🎯 <b>Power Grid Defense — Zaporizhzhia Air Defense</b>",
        "game_desc": (
            "Intercept Shahed swarms, armored drones, and cruise missiles "
            "to defend <b>Sub-330</b>, <b>DniproGES</b>, and the <b>Thermal Plant</b>.\n"
            "<b>Lead your shots</b> and watch barrel overheat!"
        ),
        "game_your_best": "🏅 Your best: <b>{score}</b> (wave {wave}, {kills} downed) · <b>#{rank}</b> overall",
        "game_no_best": "🎮 No runs yet — launch the game below and set the first record!",
        "game_lb_header": "🏆 <b>Top Defenders:</b>",
        "game_lb_empty": "<i>No scores yet — claim #1 on the leaderboard!</i>",
        "game_btn_play": "🎮 Play — Grid Defense",
        "game_btn_refresh": "🔄 Refresh leaderboard",
        "game_no_domain": "⚠️ Mini App HTTPS domain is not configured on the server yet.",
    },
}

LANG_DISPLAY_NAMES = {
    "uk": "Українська 🇺🇦",
    "ru": "Русский 🇷🇺",
    "en": "English 🇬🇧",
}


def normalize_lang(lang: str | None) -> str:
    if lang in SUPPORTED_LANGS:
        return lang
    return DEFAULT_LANG


def normalize_tone(tone: str | None) -> str:
    if tone in SUPPORTED_TONES:
        return tone
    return DEFAULT_TONE


def effective_tone_for_chat(chat_id: int | None, user_tone: str | None) -> str:
    if chat_id is not None and chat_id in SPECIAL_CHAT_TONES:
        return SPECIAL_CHAT_TONES[chat_id]
    return normalize_tone(user_tone)


def t(lang: str | None, key: str, **kwargs: object) -> str:
    code = normalize_lang(lang)
    template = STRINGS[code][key]
    return template.format(**kwargs) if kwargs else template


def t_tone(lang: str | None, tone: str | None, key: str, **kwargs: object) -> str:
    code = normalize_lang(lang)
    if tone and tone != DEFAULT_TONE:
        variant_key = f"{key}_{tone}"
        if variant_key in STRINGS[code]:
            return t(code, variant_key, **kwargs)
    return t(code, key, **kwargs)


def format_duration_localized(minutes: int, lang: str | None = DEFAULT_LANG) -> str:
    code = normalize_lang(lang)
    if minutes <= 0:
        return t(code, "less_than_min")
    hours, mins = divmod(minutes, 60)
    h_unit = t(code, "hour_short")
    m_unit = t(code, "min_short")
    parts: list[str] = []
    if hours:
        parts.append(f"{hours} {h_unit}")
    if mins:
        parts.append(f"{mins} {m_unit}")
    return " ".join(parts)


def format_hours_total_localized(minutes: int, lang: str | None = DEFAULT_LANG) -> str:
    code = normalize_lang(lang)
    hours = minutes / 60
    h_unit = t(code, "hour_short")
    if hours.is_integer():
        return f"{int(hours)} {h_unit}"
    return f"{hours:.1f} {h_unit}"
