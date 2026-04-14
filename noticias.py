import yfinance as yf
import anthropic
import urllib.request
import json
import datetime
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "app.log")

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_KEY")

import logging
from logging.handlers import RotatingFileHandler
import sys

# Configuração de Logging (partilhada com o resto do sistema)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        RotatingFileHandler(LOG_FILE, maxBytes=5*1024*1024, backupCount=2, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

SETORES = {
    "Tecnologia": ["AAPL", "MSFT", "NVDA", "META", "GOOGL"],
    "Saude": ["JNJ", "PFE", "UNH", "ABBV", "SYK"],
    "Energia": ["XOM", "CVX", "NEE", "DUK", "SO"],
    "Financas": ["JPM", "BAC", "GS", "MS", "BLK"],
    "Consumo": ["MCD", "COST", "NKE", "WMT", "PG"],
    "Industria": ["CAT", "GE", "BA", "HON", "MMM"],
    "Materias Primas": ["RIO", "NEM", "FCX", "BHP", "AA"],
    "Imobiliario": ["AMT", "PLD", "EQIX", "PSA", "CCI"],
    "Telecomunicacoes": ["T", "VZ", "TMUS", "DIS", "NFLX"],
    "Cripto": ["BTC-USD", "ETH-USD"]
}

def enviar_telegram(mensagem):
    try:
        url = "https://api.telegram.org/bot" + TOKEN + "/sendMessage"
        dados = json.dumps({"chat_id": CHAT_ID, "text": mensagem}).encode("utf-8")
        req = urllib.request.Request(url, data=dados, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=12)
        logging.info("Telegram (Noticias): Mensagem enviada.")
    except Exception as e:
        logging.error("Erro Telegram (Noticias): %s", str(e))

def buscar_noticias(simbolo):
    try:
        ativo = yf.Ticker(simbolo)
        noticias = ativo.news
        titulos = []
        for n in noticias[:5]:
            titulo = n.get("content", {}).get("title", "")
            if titulo:
                titulos.append(titulo)
        return titulos
    except:
        return []

def analisar_sentimento_com_ia(setor, noticias_texto):
    try:
        cliente = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        prompt = f"""Analisa estas notícias sobre o setor/empresa {setor} e responde APENAS com um JSON puro (sem markdown):
        {{
            "sentimento": "POSITIVO" | "NEUTRO" | "NEGATIVO",
            "score_conviccao": 0-100,
            "razao": "explicação curta",
            "risco_setorial": "ALTO" | "MEDIO" | "BAIXO"
        }}
        
        Notícias:
        {noticias_texto}"""

        resposta = cliente.messages.create(
            model="claude-3-5-haiku-latest",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}]
        )
        texto = resposta.content[0].text

        import re
        json_match = re.search(r"\{.*?\}", texto, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
        return None
    except Exception as e:
        print("Erro IA: " + str(e))
        return None

def analisar_setores():
    agora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    print("=" * 55)
    print("  ANALISE DE NOTICIAS POR SETOR")
    print("  " + agora)
    print("=" * 55)

    resultados = []

    for setor, simbolos in SETORES.items():
        print("\nA analisar setor: " + setor + "...")
        todas_noticias = []

        for simbolo in simbolos:
            noticias = buscar_noticias(simbolo)
            todas_noticias.extend(noticias)

        if not todas_noticias:
            print("  Sem noticias encontradas")
            continue

        noticias_texto = "\n".join(todas_noticias[:10])
        print("  " + str(len(todas_noticias)) + " noticias encontradas")
        print("  A analisar com IA...")

        analise = analisar_sentimento_com_ia(setor, noticias_texto)

        if analise:
            print("  Sentimento: " + str(analise.get("sentimento", "?")))
            print("  Score: " + str(analise.get("score", 0)))
            print("  Perspetiva: " + str(analise.get("perspetiva_longo_prazo", "?")))
            resultados.append({
                "setor": setor,
                "analise": analise,
                "num_noticias": len(todas_noticias)
            })
        else:
            print("  Erro na analise IA")

    return resultados

def gerar_relatorio(resultados):
    agora = datetime.datetime.now().strftime("%d/%m/%Y")
    positivos = [r for r in resultados if r["analise"].get("sentimento") == "POSITIVO"]
    neutros = [r for r in resultados if r["analise"].get("sentimento") == "NEUTRO"]
    negativos = [r for r in resultados if r["analise"].get("sentimento") == "NEGATIVO"]
    positivos_sorted = sorted(positivos, key=lambda x: x["analise"].get("score", 0), reverse=True)
    negativos_sorted = sorted(negativos, key=lambda x: x["analise"].get("score", 0))

    msg = "ANALISE DE NOTICIAS - " + agora + "\n"
    msg += "-" * 28 + "\n\n"
    msg += "MELHORES SETORES\n"
    if positivos_sorted:
        for r in positivos_sorted:
            score = r["analise"].get("score", 0)
            perspetiva = r["analise"].get("perspetiva_longo_prazo", "?")
            razao = r["analise"].get("razao", "")
            msg += "\n+ " + r["setor"] + " | Score: " + str(score) + "/100\n"
            msg += "  Perspetiva: " + perspetiva + "\n"
            msg += "  " + razao + "\n"
    else:
        msg += "Nenhum setor positivo\n"

    msg += "\nSETORES NEUTROS\n"
    for r in neutros:
        score = r["analise"].get("score", 0)
        msg += "  " + r["setor"] + " | Score: " + str(score) + "/100\n"

    msg += "\nSETORES A EVITAR\n"
    if negativos_sorted:
        for r in negativos_sorted:
            score = r["analise"].get("score", 0)
            razao = r["analise"].get("razao", "")
            msg += "\n- " + r["setor"] + " | Score: " + str(score) + "/100\n"
            msg += "  " + razao + "\n"
    else:
        msg += "Nenhum setor negativo\n"

    msg += "\n" + "-" * 28 + "\n"
    msg += "Setores analisados: " + str(len(resultados)) + "\n"
    msg += "Positivos: " + str(len(positivos)) + "\n"
    msg += "Neutros: " + str(len(neutros)) + "\n"
    msg += "Negativos: " + str(len(negativos)) + "\n"
    return msg

# MAIN
resultados = analisar_setores()

if resultados:
    logging.info("A gerar relatorio de setores...")
    relatorio = gerar_relatorio(resultados)
    logging.info("Relatorio gerado. A enviar para o Telegram...")
    enviar_telegram(relatorio)
else:
    logging.warning("Sem dados suficientes para analise de noticias.")

# Fim de script