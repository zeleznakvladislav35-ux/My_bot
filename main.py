import sqlite3
import telebot
import random
import time
from datetime import datetime, timedelta
from telebot import types

# ================= НАСТРОЙКИ (ТВОИ ДАННЫЕ) =================
TOKEN = "8346560702:AAFfAY_QdLnw6qXI6Y76A_16vByftZ6qXFA"
ADMIN_ID = 8357193409

MIN_WITHDRAW = 50       # Минималка на вывод (в Stars)
REFERRAL_REWARD = 3     # Награда за реферала (в Stars)

# Список заданий подписок
TASKS = {
    "sub_undegraaunt": {
        "title": "📢 Подписка на Undegraaunt",
        "channel": "@undegraaunt",
        "reward": 5,
        "url": "https://t.me/undegraaunt"
    }
}

bot = telebot.TeleBot(TOKEN)
user_states = {}

# ================= БАЗА ДАННЫХ =================
def init_db():
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance REAL DEFAULT 0,
            referrer_id INTEGER DEFAULT NULL,
            last_bonus TEXT DEFAULT NULL
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS completed_tasks (
            user_id INTEGER,
            task_id TEXT,
            PRIMARY KEY (user_id, task_id)
        )
    ''')
    conn.commit()
    conn.close()

def get_balance(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT balance FROM users WHERE user_id = ?', (user_id,))
    row = cursor.fetchone()
    conn.close()
    return round(row[0], 2) if row else 0.0

def add_user(user_id, referrer_id=None):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT user_id FROM users WHERE user_id = ?', (user_id,))
    exists = cursor.fetchone()
    if not exists:
        cursor.execute('INSERT INTO users (user_id, balance, referrer_id) VALUES (?, 0, ?)', (user_id, referrer_id))
        conn.commit()
        conn.close()
        return True
    conn.close()
    return False

def count_referrals(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM users WHERE referrer_id = ?', (user_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def update_balance(user_id, amount):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
    conn.commit()
    conn.close()

def reset_balance(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET balance = 0 WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()

def is_task_completed(user_id, task_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT 1 FROM completed_tasks WHERE user_id = ? AND task_id = ?', (user_id, task_id))
    row = cursor.fetchone()
    conn.close()
    return row is not None

def mark_task_completed(user_id, task_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('INSERT OR IGNORE INTO completed_tasks (user_id, task_id) VALUES (?, ?)', (user_id, task_id))
    conn.commit()
    conn.close()

# --- Логика Ежедневного бонуса ---
def can_get_bonus(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT last_bonus FROM users WHERE user_id = ?', (user_id,))
    row = cursor.fetchone()
    conn.close()

    if not row or not row[0]:
        return True, 0

    last_bonus_time = datetime.fromisoformat(row[0])
    now = datetime.now()
    delta = now - last_bonus_time

    if delta >= timedelta(hours=24):
        return True, 0
    else:
        seconds_left = int((timedelta(hours=24) - delta).total_seconds())
        return False, seconds_left

def set_bonus_time(user_id):
    conn = sqlite3.connect('bot_database.db')
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    cursor.execute('UPDATE users SET last_bonus = ? WHERE user_id = ?', (now_str, user_id))
    conn.commit()
    conn.close()

init_db()

# ================= МЕНЮ =================
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn1 = types.KeyboardButton("📋 Задания")
    btn2 = types.KeyboardButton("🎮 Игры")
    btn3 = types.KeyboardButton("🎁 Ежедневный бонус")
    btn4 = types.KeyboardButton("💰 Мой баланс")
    btn5 = types.KeyboardButton("👥 Рефералы")
    btn6 = types.KeyboardButton("💸 Вывод Stars")
    markup.add(btn1, btn2)
    markup.add(btn3)
    markup.add(btn4, btn5)
    markup.add(btn6)
    return markup

def games_menu():
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn1 = types.InlineKeyboardButton("🖱️ Тапалка / Кликер (+0.1 ⭐)", callback_data="game_clicker")
    btn2 = types.InlineKeyboardButton("🎁 Сундучки фортуны (До +3 ⭐)", callback_data="game_chests")
    btn3 = types.InlineKeyboardButton("🎲 Бросок кости (Выбей 6 -> +5 ⭐)", callback_data="game_dice")
    btn4 = types.InlineKeyboardButton("🎯 Меткий Дартс (Яблочко -> +3 ⭐)", callback_data="game_darts")
    markup.add(btn1, btn2, btn3, btn4)
    return markup

def check_sub(channel_username, user_id):
    try:
        member = bot.get_chat_member(channel_username, user_id)
        return member.status in ['member', 'administrator', 'creator']
    except Exception as e:
        print(f"[ОШИБКА ПРОВЕРКИ ПОДПИСКИ]: {e}")
        return False

# ================= ОБРАБОТКА КОМАНД =================
@bot.message_handler(commands=['start'])
def start_cmd(message):
    user_id = message.from_user.id
    user_states.pop(user_id, None)

    command_args = message.text.split()
    referrer_id = None
    if len(command_args) > 1:
        try:
            possible_referrer = int(command_args[1])
            if possible_referrer != user_id:
                referrer_id = possible_referrer
        except ValueError:
            pass

    is_new = add_user(user_id, referrer_id)

    if is_new and referrer_id:
        update_balance(referrer_id, REFERRAL_REWARD)
        try:
            bot.send_message(
                referrer_id,
                f"🎉 По вашей реферальной ссылке зарегистрировался новый пользователь!\nВам начислено **+{REFERRAL_REWARD} Stars ⭐**",
                parse_mode="Markdown"
            )
        except Exception:
            pass

    name = message.from_user.first_name or "друг"
    bot.send_message(
        message.chat.id,
        f"Привет, {name}! 👋\n\nВыбери раздел в меню ниже:",
        reply_markup=main_menu()
    )

@bot.message_handler(func=lambda message: True)
def handle_text(message):
    user_id = message.from_user.id
    text = message.text

    if user_states.get(user_id) == "waiting_for_details":
        user_states.pop(user_id, None)
        balance = get_balance(user_id)

        admin_text = (
            f"📥 **НОВАЯ ЗАЯВКА НА ВЫВОД!**\n\n"
            f"👤 Пользователь: @{message.from_user.username} (ID: `{user_id}`)\n"
            f"💰 Сумма: **{balance} Stars**\n"
            f"📝 Реквизиты:\n`{text}`"
        )
        try:
            bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")
            reset_balance(user_id)
            bot.send_message(
                message.chat.id, 
                "✅ **Заявка успешно принята!**\nБаланс списан, ожидай перевода.", 
                parse_mode="Markdown",
                reply_markup=main_menu()
            )
        except Exception as e:
            bot.send_message(message.chat.id, "❌ Ошибка при отправке заявки. Попробуй позже.")
        return

    if text == "📋 Задания":
        bot.send_message(message.chat.id, "🎯 **Список доступных заданий:**", parse_mode="Markdown")
        
        for task_id, task in TASKS.items():
            completed = is_task_completed(user_id, task_id)
            status_text = "✅ Выполнено" if completed else f"🎁 Награда: {task['reward']} Stars"
            
            inline_keyboard = types.InlineKeyboardMarkup()
            url_btn = types.InlineKeyboardButton("1. Перейти к каналу 📢", url=task['url'])
            
            if not completed:
                check_btn = types.InlineKeyboardButton("2. Проверить ✅", callback_data=f"check_{task_id}")
                inline_keyboard.add(url_btn)
                inline_keyboard.add(check_btn)
            else:
                inline_keyboard.add(url_btn)

            bot.send_message(
                message.chat.id,
                f"📌 **{task['title']}**\nСтатус: {status_text}",
                parse_mode="Markdown",
                reply_markup=inline_keyboard
            )

    elif text == "🎮 Игры":
        bot.send_message(
            message.chat.id,
            "🎰 **Игровой зал:**\nИграй в мини-игры и накапливай ⭐ Stars!",
            reply_markup=games_menu()
        )

    elif text == "🎁 Ежедневный бонус":
        can_get, seconds_left = can_get_bonus(user_id)
        if can_get:
            bonus_amount = random.randint(1, 3) # Случайный бонус 1-3 Stars
            update_balance(user_id, bonus_amount)
            set_bonus_time(user_id)
            bot.send_message(
                message.chat.id,
                f"🎉 **Забирай свой ежедневный подарок!**\n\nТебе выпало: **+{bonus_amount} Stars ⭐**\nПриходи снова через 24 часа!",
                parse_mode="Markdown"
            )
        else:
            hours = seconds_left // 3600
            minutes = (seconds_left % 3600) // 60
            bot.send_message(
                message.chat.id,
                f"⏳ **Ты уже забирал бонус сегодня!**\n\nСледующий подарок будет доступен через: **{hours} ч. {minutes} мин.**",
                parse_mode="Markdown"
            )

    elif text == "💰 Мой баланс":
        balance = get_balance(user_id)
        bot.send_message(message.chat.id, f"💳 Твой текущий баланс: **{balance} Stars ⭐**", parse_mode="Markdown")

    elif text == "👥 Рефералы":
        bot_info = bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start={user_id}"
        ref_count = count_referrals(user_id)

        msg_text = (
            f"👥 **Реферальная программа**\n\n"
            f"Приглашай друзей и получай **{REFERRAL_REWARD} Stars ⭐** за каждого!\n\n"
            f"📊 Твоя статистика:\n"
            f"• Приглашено друзей: **{ref_count}**\n\n"
            f"🔗 Твоя ссылка для приглашений:\n`{ref_link}`"
        )
        bot.send_message(message.chat.id, msg_text, parse_mode="Markdown")

    elif text == "💸 Вывод Stars":
        balance = get_balance(user_id)
        if balance < MIN_WITHDRAW:
            bot.send_message(
                message.chat.id, 
                f"❌ **Недостаточно средств!**\n\nМинималка: **{MIN_WITHDRAW} Stars**.\nТвой баланс: **{balance} Stars**.",
                parse_mode="Markdown"
            )
        else:
            user_states[user_id] = "waiting_for_details"
            bot.send_message(
                message.chat.id,
                f"🎉 Баланс: {balance} ⭐\n\nНапиши ответным сообщением свой **юзернейм или ID** для получения Stars:",
                reply_markup=types.ReplyKeyboardRemove()
            )

# ================= ОБРАБОТКА МИНИ-ИГР И КНОПОК =================
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    user_id = call.from_user.id

    # 1. Кликер (+0.1)
    if call.data == "game_clicker":
        update_balance(user_id, 0.1)
        new_balance = get_balance(user_id)
        bot.answer_callback_query(call.id, f"Тап! 🖱️ +0.1 Star! Баланс: {new_balance} ⭐", show_alert=False)

    # 2. Сундуки
    elif call.data == "game_chests":
        markup = types.InlineKeyboardMarkup()
        btn1 = types.InlineKeyboardButton("📦 Сундук 1", callback_data="open_chest")
        btn2 = types.InlineKeyboardButton("📦 Сундук 2", callback_data="open_chest")
        btn3 = types.InlineKeyboardButton("📦 Сундук 3", callback_data="open_chest")
        markup.add(btn1, btn2, btn3)
        bot.send_message(call.message.chat.id, "🎁 Выбери один из трех сундуков:", reply_markup=markup)

    elif call.data == "open_chest":
        prize = random.choice([0, 0, 1, 2, 3])
        if prize > 0:
            update_balance(user_id, prize)
            bot.send_message(call.message.chat.id, f"🎉 **Удача!** В сундуке нашлось **+{prize} Stars ⭐**!", parse_mode="Markdown")
        else:
            bot.send_message(call.message.chat.id, "🕸️ Упс! Этот сундук оказался пустым.")

    # 3. Кубик
    elif call.data == "game_dice":
        msg = bot.send_dice(call.message.chat.id, emoji="🎲")
        dice_value = msg.dice.value
        
        time.sleep(3)
        if dice_value == 6:
            reward = 5
            update_balance(user_id, reward)
            bot.send_message(call.message.chat.id, f"🔥 **ВЫПАЛО 6!** Победитель! Начислено **+{reward} Stars ⭐**!", parse_mode="Markdown")
        else:
            bot.send_message(call.message.chat.id, f"Выпало {dice_value}. Нужна **6** для приза! Попробуй еще раз.")

    # 4. Дартс
    elif call.data == "game_darts":
        msg = bot.send_dice(call.message.chat.id, emoji="🎯")
        dart_value = msg.dice.value
        
        time.sleep(3)
        if dart_value == 6:
            reward = 3
            update_balance(user_id, reward)
            bot.send_message(call.message.chat.id, f"🎯 **В ЯБЛОЧКО!** Отличный выстрел! Начислено **+{reward} Stars ⭐**!", parse_mode="Markdown")
        else:
            bot.send_message(call.message.chat.id, f"Мимо яблочка! Попробуй бросить еще раз.")

    # Проверка подписок
    elif call.data.startswith("check_"):
        task_id = call.data.replace("check_", "")
        if task_id in TASKS:
            task = TASKS[task_id]
            if is_task_completed(user_id, task_id):
                bot.answer_callback_query(call.id, "Вы уже получили награду!", show_alert=True)
                return

            if check_sub(task['channel'], user_id):
                update_balance(user_id, task['reward'])
                mark_task_completed(user_id, task_id)
                bot.answer_callback_query(call.id, f"Отлично! Начислено +{task['reward']} Stars ⭐", show_alert=True)
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text=f"✅ **{task['title']} — Выполнено!**\nНачислено +{task['reward']} Stars ⭐",
                    parse_mode="Markdown"
                )
            else:
                bot.answer_callback_query(call.id, f"❌ Вы еще не подписались на {task['channel']}!", show_alert=True)

# Запуск бота
print(">>> Бот с ежедневными бонусами запущен! <<<")
while True:
    try:
        bot.polling(none_stop=True, interval=1, timeout=30)
    except Exception as e:
        time.sleep(5)
  
