#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import os
import threading
import time
from datetime import datetime

import requests
import schedule
import telebot
from dotenv import load_dotenv

# Импортируем функцию из нашего модуля
from cbr_indicators import fetch_main_info

# Загружаем переменные из .env
load_dotenv()

# Получаем токен
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    raise ValueError("Токен не найден в переменных окружения!")

bot = telebot.TeleBot(TOKEN, parse_mode="html")
lock = threading.Lock()  # Для безопасного доступа к файлу

# Конфигурационный словарь для всех поддерживаемых операций
RATES = {
    "rub_usd": {
        "currency": "USD",
        "operation": "buy",
        "source_symbol": "₽",
        "target_symbol": "🇺🇸$",
        "description": "Рубли → Доллары США"
    },
    "usd_rub": {
        "currency": "USD",
        "operation": "sell",
        "source_symbol": "🇺🇸$",
        "target_symbol": "₽",
        "description": "Доллары США → Рубли"
    },
    "rub_eur": {
        "currency": "EUR",
        "operation": "buy",
        "source_symbol": "₽",
        "target_symbol": "🇪🇺€",
        "description": "Рубли → Евро"
    },
    "eur_rub": {
        "currency": "EUR",
        "operation": "sell",
        "source_symbol": "🇪🇺€",
        "target_symbol": "₽",
        "description": "Евро → Рубли"
    }
}


def get_daily_exchange_rate():
    """Загружает актуальный курс валют и сохраняет в файл"""
    try:
        response = requests.get('https://www.cbr-xml-daily.ru/daily_json.js', timeout=10)
        response.raise_for_status()

        with lock:
            with open("daily_data.json", "w", encoding="utf-8") as data_file:
                data_file.write(response.text)
        print("Курсы валют успешно обновлены")
    except Exception as e:
        print(f"Ошибка при обновлении курсов: {e}")


def get_exchange_rate():
    """Возвращает текущие курсы валют из файла"""
    try:
        with lock:
            with open("daily_data.json", "r", encoding="utf-8") as data_file:
                return json.load(data_file)
    except FileNotFoundError:
        raise Exception("Файл с курсами валют не найден")
    except json.JSONDecodeError:
        raise Exception("Ошибка чтения файла с курсами")


def schedule_updater():
    """Фоновая задача для регулярного обновления курсов"""
    schedule.every().day.at("11:31").do(get_daily_exchange_rate)
    while True:
        schedule.run_pending()
        time.sleep(60)


# Инициализация при старте
try:
    get_daily_exchange_rate()
except Exception as e:
    print(f"Критическая ошибка при запуске: {e}")
    exit(1)

# Запуск фонового потока
threading.Thread(target=schedule_updater, daemon=True).start()


def format_currency(value: float) -> str:
    """Форматирование денежных значений"""
    return f"{value:,.2f}".replace(",", " ").replace(".", ",")


# Обработчики команд
@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.reply_to(message, "Привет! Я бот для конвертации валют. Напишите /help для списка команд.")


@bot.message_handler(commands=['help'])
def send_help(message):
    help_text = """
Доступные команды:
/exchange_rate_now — текущий курс валют
/exchange_rate_yesterday — курс на предыдущий день
/convert_rub_usd — конвертировать рубли в USD
/convert_usd_rub — конвертировать USD в рубли
/convert_rub_eur — конвертировать рубли в EUR
/convert_eur_rub — конвертировать EUR в рубли
/cbr_indicators — ключевые индикаторы ЦБ РФ
"""
    bot.send_message(message.chat.id, help_text)


@bot.message_handler(commands=['exchange_rate_now'])
def exchange_rate_now(message):
    try:
        data = get_exchange_rate()
        date = datetime.fromisoformat(data["Date"]).strftime("%d.%m.%Y %H:%M")

        response = (
            f"<b>Курс ЦБ РФ на {date}</b>\n\n"
            f"🇺🇸 USD/RUB: {format_currency(data['Valute']['USD']['Value'])} ₽\n"
            f"🇪🇺 EUR/RUB: {format_currency(data['Valute']['EUR']['Value'])} ₽"
        )
        bot.reply_to(message, response)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Ошибка получения данных: {e}")


@bot.message_handler(commands=['exchange_rate_yesterday'])
def exchange_rate_yesterday(message):
    try:
        data = get_exchange_rate()
        date = datetime.fromisoformat(data["PreviousDate"]).strftime("%d.%m.%Y")

        response = (
            f"<b>Курс ЦБ РФ на {date}</b>\n\n"
            f"🇺🇸 USD/RUB: {format_currency(data['Valute']['USD']['Previous'])} ₽\n"
            f"🇪🇺 EUR/RUB: {format_currency(data['Valute']['EUR']['Previous'])} ₽"
        )
        bot.send_message(message.chat.id, response)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Ошибка получения данных: {e}")


# Универсальный обработчик конвертации
def convert_handler(message, direction: str):
    try:
        if direction not in RATES:
            return bot.reply_to(message, "🚫 Операция не поддерживается")

        config = RATES[direction]
        user_input = message.text.strip().replace(",", ".")
        amount = float(user_input)

        if amount <= 0:
            raise ValueError("Сумма должна быть больше нуля")

        data = get_exchange_rate()
        valute = data["Valute"][config["currency"]]
        rate = valute["Value"]
        nominal = valute["Nominal"]

        if config["operation"] == "buy":
            result = (amount * nominal) / rate
        else:
            result = (amount * rate) / nominal

        currency_symbol = (
            config["target_symbol"].strip()
            if config["operation"] == "buy"
            else config["source_symbol"].strip()
        )
        rate_per_unit = rate / nominal

        response = (
            f"<b>{config['description']}</b>\n\n"
            f"{format_currency(amount)} {config['source_symbol']} ➔ "
            f"{format_currency(result)} {config['target_symbol']}\n\n"
            f"<i>Курс ЦБ: 1 {currency_symbol} = {format_currency(rate_per_unit)}₽</i>"
        )
        bot.send_message(message.chat.id, response)
    except ValueError:
        error_msg = bot.reply_to(message, "❌ Некорректная сумма. Введите положительное число:")
        bot.register_next_step_handler(error_msg, convert_handler, direction)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Ошибка: {e}")


@bot.message_handler(commands=['convert_rub_usd'])
def start_convert_rub_usd(message):
    msg = bot.reply_to(message, "Введите сумму в рублях:")
    bot.register_next_step_handler(msg, convert_handler, "rub_usd")


@bot.message_handler(commands=['convert_usd_rub'])
def start_convert_usd_rub(message):
    msg = bot.reply_to(message, "Введите сумму в USD:")
    bot.register_next_step_handler(msg, convert_handler, "usd_rub")


@bot.message_handler(commands=['convert_rub_eur'])
def start_convert_rub_eur(message):
    msg = bot.reply_to(message, "Введите сумму в рублях:")
    bot.register_next_step_handler(msg, convert_handler, "rub_eur")


@bot.message_handler(commands=['convert_eur_rub'])
def start_convert_eur_rub(message):
    msg = bot.reply_to(message, "Введите сумму в EUR:")
    bot.register_next_step_handler(msg, convert_handler, "eur_rub")


# Новый обработчик для ключевых индикаторов ЦБ РФ
@bot.message_handler(commands=['cbr_indicators'])
def send_cbr_indicators(message):
    try:
        lines = fetch_main_info()
        text = "<b>📊 *Ключевые индикаторы ЦБ РФ* </b>\n" + 27 * "—" + "\n" + "\n".join(lines)
        bot.reply_to(message, text)
    except Exception as e:
        bot.reply_to(message, f"⚠️ Ошибка при получении индикаторов: {e}")


if __name__ == "__main__":
    print("Бот запущен...")
    bot.infinity_polling()
