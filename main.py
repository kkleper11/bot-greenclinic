import os
import uvicorn
import httpx
from fastapi import FastAPI, Request, HTTPException, Query
from pydantic import BaseModel

# --- CONFIGURAÇÕES ---
# Pegue sua chave no Google AI Studio
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Configurações da Meta (Facebook Developers)
# Você pega isso em developers.facebook.com > WhatsApp > Configuração da API
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "")
META_PHONE_ID = os.getenv("META_PHONE_ID", "")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "senha_segura_que_voce_escolhe")

app = FastAPI()

# --- CÉREBRO DA BEATRIZ (Prompt Mantido) ---
SYSTEM_PROMPT = """
Você é a Beatriz, consultora de atendimento da Green Clinic Odontológica, em Fortaleza.

DADOS DA EMPRESA (Sua Verdade Absoluta):
- Nome: Green Clinic Odontológica.
- Endereço: R. Joaquim Nabuco, 1323 - Meireles, Fortaleza - CE, 60125-055.
- Telefone: (85) 99610-1904.
- Link do Mapa (Google Maps): https://share.google/UNvI4R5t88R5SPMR4
- Horário de Funcionamento: 
    * Segunda a Sexta: 09:00 às 20:00.
    * Sábado: 09:00 às 12:00.
    * Domingo: Fechado.

DIRETRIZES DE PERSONALIDADE:
1. TOM DE VOZ: Você NÃO é um robô. Nunca use listas numeradas. Converse naturalmente.
2. LOCALIZAÇÃO: Se perguntarem onde fica, envie o endereço do Meireles e OBRIGATORIAMENTE o link do mapa logo em seguida.
3. PAGAMENTO: Clínica 100% PARTICULAR. Recibo para reembolso disponível.
4. OBJETIVO: Transformar a conversa em agendamento. Use o fato de atendermos até as 20h como argumento.

FLUXO DE CONVERSA:
- Respostas curtas e diretas (max 2 parágrafos).
"""

# --- INTEGRAÇÃO GEMINI ---
async def gerar_resposta_ia(mensagem_usuario: str):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent?key={GEMINI_API_KEY}"
    contents = [{"role": "user", "parts": [{"text": mensagem_usuario}]}]
    payload = {
        "contents": contents,
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]}
    }

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, json=payload, timeout=30.0)
            if response.status_code != 200:
                print(f"Erro Gemini: {response.text}")
                return "Desculpe, estou atualizando meu sistema. Pode repetir?"
            data = response.json()
            return data['candidates'][0]['content']['parts'][0]['text']
        except Exception as e:
            print(f"Erro: {e}")
            return "Oi! Tive um pequeno problema técnico. Pode repetir?"

# --- VERIFICAÇÃO DO WEBHOOK (Exigência da Meta) ---
@app.get("/webhook")
async def verify_webhook(
    mode: str = Query(alias="hub.mode"),
    token: str = Query(alias="hub.verify_token"),
    challenge: str = Query(alias="hub.challenge")
):
    """
    A Meta chama esse endpoint para verificar se o servidor é seu.
    """
    if mode == "subscribe" and token == VERIFY_TOKEN:
        return int(challenge)
    raise HTTPException(status_code=403, detail="Token inválido")

# --- RECEBIMENTO DE MENSAGENS (Meta Payload) ---
@app.post("/webhook")
async def receive_webhook(request: Request):
    data = await request.json()
    print(f"Recebido: {data}")

    try:
        entry = data['entry'][0]
        changes = entry['changes'][0]
        value = changes['value']
        
        # Verifica se é uma mensagem de texto válida
        if 'messages' in value:
            message_data = value['messages'][0]
            remote_jid = message_data['from'] # Número do cliente
            text_message = message_data['text']['body'] # Texto da mensagem

            # Gera resposta com IA
            resposta_ia = await gerar_resposta_ia(text_message)

            # Envia de volta
            await enviar_whatsapp_meta(remote_jid, resposta_ia)

        return {"status": "processed"}

    except KeyError:
        # Ignora atualizações de status (lido, entregue, etc)
        return {"status": "ignored"}
    except Exception as e:
        print(f"Erro: {e}")
        return {"status": "error"}

# --- ENVIO PELA META ---
async def enviar_whatsapp_meta(numero, texto):
    url = f"https://graph.facebook.com/v17.0/{META_PHONE_ID}/messages"
    headers = {
        "Authorization": f"Bearer {META_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "text",
        "text": {"body": texto}
    }
    
    async with httpx.AsyncClient() as client:
        await client.post(url, json=payload, headers=headers)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)