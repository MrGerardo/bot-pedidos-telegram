import os
import json
import gspread
import pytz # Importante para la hora exacta
from datetime import datetime
from oauth2client.service_account import ServiceAccountCredentials
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

# --- CONFIGURACIÓN ---
TOKEN = "8392999667:AAF9rocZJ_H1Iz2OxAzde0k7Xe_ErO7gbh4"
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")
OBRA, MATERIAL, CANTIDAD, PREGUNTA_OTRO = range(4)

sheet = None

def conectar_google():
    global sheet
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    google_json_raw = os.getenv("GOOGLE_SHEETS_JSON")
    try:
        if google_json_raw:
            info_claves = json.loads(google_json_raw.strip())
            if "private_key" in info_claves:
                info_claves["private_key"] = info_claves["private_key"].replace("\\n", "\n")
            creds = ServiceAccountCredentials.from_json_keyfile_dict(info_claves, scope)
            client = gspread.authorize(creds)
            # USANDO TU ID DE HOJA
            spreadsheet = client.open_by_key("1Vsb3qvs2jkJ_VVnty6n8MOiVp32vLsozGDXgC-kDrek")
            sheet = spreadsheet.get_worksheet(0)
            print("✅ CONEXIÓN EXITOSA POR ID")
    except Exception as e:
        print(f"❌ ERROR CONEXIÓN: {e}")

conectar_google()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🚧 **Nombre de la OBRA:**", parse_mode="Markdown")
    return OBRA

async def obra(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['obra'] = update.message.text
    context.user_data['pedidos_temporales'] = []
    await update.message.reply_text("🧱 **Qué MATERIAL?:**", parse_mode="Markdown")
    return MATERIAL

async def material(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['ultimo_material'] = update.message.text
    await update.message.reply_text("🔢 **Qué CANTIDAD?:**", parse_mode="Markdown")
    return CANTIDAD

async def cantidad(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['pedidos_temporales'].append({
        'material': context.user_data['ultimo_material'],
        'cantidad': update.message.text
    })
    
    # Definimos los botones
    reply_keyboard = [['SÍ ✅', 'NO ❌']]
    await update.message.reply_text(
        "➕ **¿Añadir más MATERIAL?**\n(Usa los botones SÍ ✅ o NO ❌ )", 
        reply_markup=ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True, resize_keyboard=True),
        parse_mode="Markdown"
    )
    return PREGUNTA_OTRO

async def decision_final(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global sheet
    opcion = update.message.text
    
    # HORA CORREGIDA (Zona horaria Madrid)
    zona_horaria = pytz.timezone('Europe/Madrid')
    ahora = datetime.now(zona_horaria)
    fecha_str = ahora.strftime("%d/%m/%Y")
    hora_str = ahora.strftime("%H:%M")

    if opcion == 'SÍ ✅':
        await update.message.reply_text("🧱 **Añade más MATERIAL:**", reply_markup=ReplyKeyboardRemove(), parse_mode="Markdown")
        return MATERIAL
    
    elif opcion == 'NO ❌':
        nombre_auto = update.message.from_user.first_name or "Usuario"
        obra_u = context.user_data.get('obra')
        pedidos = context.user_data.get('pedidos_temporales', [])

        if sheet:
            try:
                for p in pedidos:
                    sheet.append_row([fecha_str, hora_str, nombre_auto, update.message.chat_id, obra_u, p['material'], p['cantidad']])
            except Exception as e:
                print(f"❌ Error al escribir: {e}")

        resumen = (
            f"📋 *Resumen del pedido*\n\n"
            f"👤 {nombre_auto}\n"
            f"📍 {obra_u}\n"
            f"📅 {fecha_str} | ⏰ {hora_str}\n\n"
        )
        for p in pedidos:
            resumen += f"- {p['material']}: {p['cantidad']}\n"
        
        await update.message.reply_text(resumen, parse_mode="Markdown", reply_markup=ReplyKeyboardRemove())
        
        if ADMIN_CHAT_ID:
            await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text=f"🔔 *Nuevo pedido:* \n\n{resumen}", parse_mode="Markdown")

        await update.message.reply_text("✅ **Pedido registrado, te AVISAREMOS si hay existencias.**")
        return ConversationHandler.END
    
    else:
        # Si escribe cualquier otra cosa, le obligamos a usar el botón
        reply_keyboard = [['SÍ ✅', 'NO ❌']]
        await update.message.reply_text(
            "⚠️ **Por favor, usa los botones:**",
            reply_markup=ReplyKeyboardMarkup(reply_keyboard, one_time_keyboard=True, resize_keyboard=True),
            parse_mode="Markdown"
        )
        return PREGUNTA_OTRO

async def error_comando(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.via_bot: return
    await update.message.reply_text("⚠️ Usa **/pedidos** para comenzar.", parse_mode="Markdown")

if __name__ == '__main__':
    app = ApplicationBuilder().token(TOKEN).build()
    
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("pedidos", start)],
        states={
            OBRA: [MessageHandler(filters.TEXT & ~filters.COMMAND, obra)],
            MATERIAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, material)],
            CANTIDAD: [MessageHandler(filters.TEXT & ~filters.COMMAND, cantidad)],
            # Solo permitimos los textos exactos de los botones
            PREGUNTA_OTRO: [MessageHandler(filters.TEXT & ~filters.COMMAND, decision_final)],
        },
        fallbacks=[CommandHandler("pedidos", start)],
    )
    
    app.add_handler(conv_handler)
    app.add_handler(MessageHandler(filters.ALL, error_comando))
    app.run_polling()# Revision 2.0
