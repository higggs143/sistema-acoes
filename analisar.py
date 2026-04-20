import yfinance as yf
import urllib.request
import json
import datetime
import os
import concurrent.futures
from dotenv import load_dotenv
import anthropic
import numpy as np

load_dotenv()

# Caminho absoluto para a pasta do script
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_KEY")
FICHEIRO_ALERTAS = os.path.join(BASE_DIR, "alertas_enviados.json")
LOG_FILE = os.path.join(BASE_DIR, "app.log")

import logging
from logging.handlers import RotatingFileHandler
import sys

# Configuração de Logging Profissional
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        RotatingFileHandler(LOG_FILE, maxBytes=10*1024*1024, backupCount=5, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

acoes = [
    "AAPL", "MSFT", "GOOGL", "NVDA", "META", "AMZN", "TSM", "ASML",
    "JNJ", "PFE", "UNH", "ABBV", "LLY", "XOM", "CVX", "JPM", "BRK-B", "V",
    "COST", "MCD", "NKE", "MA", "BAC", "WMT", "PG", "KO", "PEP",
    "ADBE", "CRM", "AMD", "AVGO", "CAT", "DE", "HON", "GE", 
    "GS", "LMT", "RTX", "TSLA", "DIS", "NFLX",
    "MC.PA", "SAP.DE", "NOVO-B.CO"
]
etfs_cripto = ["SXR8.DE", "EQAC.DE", "4GLD.DE", "BTC-USD", "ETH-USD", "SOL-USD"]

# Mapeamento de Setores (Fase 3)
SETORES_ATV = {
    "Tecnologia": ["AAPL", "MSFT", "NVDA", "META", "GOOGL", "TSM", "ASML", "ADBE", "AMD", "AVGO", "CRM", "SAP.DE"],
    "Saude": ["JNJ", "PFE", "UNH", "ABBV", "LLY", "NOVO-B.CO"],
    "Financas": ["JPM", "BAC", "GS", "V", "MA", "BRK-B"],
    "Consumo/Luxo": ["WMT", "COST", "PG", "KO", "PEP", "MCD", "NKE", "MC.PA"],
    "Industria/Energia": ["XOM", "CVX", "CAT", "DE", "HON", "GE", "LMT", "RTX"],
    "Entretenimento/Auto": ["TSLA", "DIS", "NFLX"],
    "Cripto/ETFs": ["BTC-USD", "ETH-USD", "SOL-USD", "SXR8.DE", "EQAC.DE", "4GLD.DE"]
}

def obter_setor(simbolo):
    for setor, simbolos in SETORES_ATV.items():
        if simbolo in simbolos: return setor
    return "Outros"

def carregar_alertas():
    if os.path.exists(FICHEIRO_ALERTAS):
        with open(FICHEIRO_ALERTAS, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def guardar_alertas(alertas):
    with open(FICHEIRO_ALERTAS, "w", encoding="utf-8") as f:
        json.dump(alertas, f)

def ja_enviado_hoje(alertas_guardados, simbolo, sinal):
    hoje = datetime.datetime.now().strftime("%Y-%m-%d")
    chave = simbolo + "_" + sinal
    return alertas_guardados.get(chave) == hoje

def marcar_como_enviado(alertas_guardados, simbolo, sinal):
    hoje = datetime.datetime.now().strftime("%Y-%m-%d")
    chave = simbolo + "_" + sinal
    alertas_guardados[chave] = hoje

def enviar_telegram(mensagem):
    try:
        url = "https://api.telegram.org/bot" + TOKEN + "/sendMessage"
        dados = json.dumps({"chat_id": CHAT_ID, "text": mensagem}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=dados, headers={"Content-Type": "application/json; charset=utf-8"})
        urllib.request.urlopen(req, timeout=15)
        logging.info("Telegram: Mensagem enviada com sucesso.")
    except Exception as e:
        logging.error("Erro ao enviar para Telegram: %s", str(e))

def enviar_telegram_lista(lista, gerar_func):
    LIMITE = 10
    for i in range(0, len(lista), LIMITE):
        parte = lista[i:i+LIMITE]
        enviar_telegram(gerar_func(parte))

def calcular_rsi(precos, periodo=14):
    delta = precos.diff()
    ganho = delta.where(delta > 0, 0).rolling(periodo).mean()
    perda = -delta.where(delta < 0, 0).rolling(periodo).mean()
    rs = ganho / perda
    return 100 - (100 / (1 + rs))

def calcular_macd(precos):
    ema12 = precos.ewm(span=12).mean()
    ema26 = precos.ewm(span=26).mean()
    macd = ema12 - ema26
    sinal = macd.ewm(span=9).mean()
    return macd.iloc[-1], sinal.iloc[-1]

def verificar_vix():
    try:
        vix = yf.Ticker("^VIX").history(period="1d")
        if vix.empty: return 20
        valor = vix["Close"].iloc[-1]
        logging.info("Indice VIX (Medo): %.2f", valor)
        return valor
    except Exception as e:
        logging.error("Erro ao obter VIX: %s", str(e))
        return 20 # Neutro

def verificar_macro():
    """Retorna True se o ambiente macro for favoravel (DXY e Yields estáveis ou a cair)"""
    try:
        # DXY (Dólar) e 10Y Yield (Taxa de Juro)
        dxy = yf.Ticker("DX-Y.NYB").history(period="5d")
        yield10 = yf.Ticker("^TNX").history(period="5d")
        
        if dxy.empty or yield10.empty: return True, 0, 0
        
        dxy_var = (dxy["Close"].iloc[-1] - dxy["Close"].iloc[0]) / dxy["Close"].iloc[0]
        yield_var = (yield10["Close"].iloc[-1] - yield10["Close"].iloc[0]) / yield10["Close"].iloc[0]
        
        # Se o dólar ou os juros subirem mais de 2% em 5 dias, é sinal de perigo
        macro_ok = dxy_var < 0.02 and yield_var < 0.02
        return macro_ok, dxy_var, yield_var
    except Exception as e:
        logging.warning("Erro na analise macro: %s", str(e))
        return True, 0, 0

def calcular_forca_relativa(dados_ativo, dados_spy):
    """Retorna a performance relativa do ativo vs SPY nos últimos 20 dias"""
    try:
        ret_ativo = (dados_ativo["Close"].iloc[-1] - dados_ativo["Close"].iloc[-20]) / dados_ativo["Close"].iloc[-20]
        ret_spy = (dados_spy["Close"].iloc[-1] - dados_spy["Close"].iloc[-20]) / dados_spy["Close"].iloc[-20]
        return ret_ativo - ret_spy # Alpha positivo = melhor que o mercado
    except:
        return 0

def calcular_vwap(dados):
    try:
        vwap = (dados["Close"] * dados["Volume"]).rolling(20).sum() / dados["Volume"].rolling(20).sum()
        return vwap.iloc[-1]
    except:
        return dados["Close"].iloc[-1]

def calcular_atr(dados, periodo=14):
    try:
        high_low = dados['High'] - dados['Low']
        high_close = np.abs(dados['High'] - dados['Close'].shift())
        low_close = np.abs(dados['Low'] - dados['Close'].shift())
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = np.max(ranges, axis=1)
        return true_range.rolling(periodo).mean()
    except:
        return pd.Series(0, index=dados.index)

def calcular_stop_loss(dados, preco, sinal="COMPRAR"):
    # REVERSÃO PARA LÓGICA VENCEDORA (Simplicidade = Performance)
    if sinal == "SHORT":
        sl = round(preco * 1.05, 2) # 5% Stop no Short
        tp = round(preco * 0.90, 2) # 10% Alvo no Short (Recompra)
    else: # COMPRAR / LONG
        sl = round(preco * 0.85, 2) # 15% Stop no Long
        tp = round(preco * 1.15, 2) # 15% Alvo no Long
        
    pct_risco = round(abs(preco - sl) / preco * 100, 1)
    return sl, tp, pct_risco

def calcular_estocastico(dados, periodo=14):
    high = dados["High"].rolling(periodo).max()
    low = dados["Low"].rolling(periodo).min()
    k = ((dados["Close"] - low) / (high - low)) * 100
    return k, k.rolling(3).mean()

def calcular_adx(dados, periodo=14):
    high = dados["High"]
    low = dados["Low"]
    close = dados["Close"]
    plus_dm = high.diff()
    minus_dm = low.diff() * -1
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0)
    tr1 = high - low
    tr2 = abs(high - close.shift())
    tr3 = abs(low - close.shift())
    tr = tr1.combine(tr2, max).combine(tr3, max)
    atr = tr.ewm(span=periodo).mean()
    plus_di = 100 * (plus_dm.ewm(span=periodo).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(span=periodo).mean() / atr)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = dx.ewm(span=periodo).mean()
    return adx.iloc[-1], plus_di.iloc[-1], minus_di.iloc[-1]

def calcular_bollinger(precos, periodo=20):
    mm = precos.rolling(periodo).mean()
    std = precos.rolling(periodo).std()
    return mm + (std * 2), mm, mm - (std * 2)

def calcular_mfi(dados, periodo=14):
    try:
        tp = (dados["High"] + dados["Low"] + dados["Close"]) / 3
        mf = tp * dados["Volume"]
        delta_tp = tp.diff()
        pos_mf = mf.where(delta_tp > 0, 0).rolling(periodo).sum()
        neg_mf = mf.where(delta_tp < 0, 0).rolling(periodo).sum()
        mfi = 100 - (100 / (1 + (pos_mf / neg_mf)))
        return mfi.iloc[-1]
    except:
        return 50

def calcular_squeeze(dados):
    try:
        close = dados["Close"]
        # Bollinger Bands
        bb_sup, mm20, bb_inf = calcular_bollinger(close)
        # Keltner Channels (Atr based)
        tr = (dados["High"] - dados["Low"]).combine(abs(dados["High"] - close.shift()), max).combine(abs(dados["Low"] - close.shift()), max)
        atr = tr.rolling(20).mean()
        kc_sup = mm20 + (atr * 1.5)
        kc_inf = mm20 - (atr * 1.5)
        # Squeeze detection
        squeeze = (bb_inf > kc_inf) and (bb_sup < kc_sup)
        return squeeze
    except:
        return False

def calcular_ichimoku(dados):
    try:
        high_9 = dados["High"].rolling(window=9).max()
        low_9 = dados["Low"].rolling(window=9).min()
        tenkan = (high_9 + low_9) / 2
        high_26 = dados["High"].rolling(window=26).max()
        low_26 = dados["Low"].rolling(window=26).min()
        kijun = (high_26 + low_26) / 2
        preco = dados["Close"].iloc[-1]
        bullish = preco > tenkan.iloc[-1] and preco > kijun.iloc[-1]
        return bullish
    except:
        return False

def verificar_tendencia_mercado():
    try:
        spy = yf.Ticker("SPY")
        dados = spy.history(period="1y")
        if dados.empty: return True
        sma200 = dados["Close"].rolling(200).mean().iloc[-1]
        preco = dados["Close"].iloc[-1]
        return preco > sma200
    except:
        return True

def minimo_52_semanas(dados):
    minimo = dados["Low"].rolling(252).min().iloc[-1]
    preco = dados["Close"].iloc[-1]
    return minimo, ((preco - minimo) / minimo) * 100

def calcular_stop_loss(dados, preco):
    high = dados["High"]
    low = dados["Low"]
    close = dados["Close"]
    tr1 = high - low
    tr2 = abs(high - close.shift())
    tr3 = abs(low - close.shift())
    tr = tr1.combine(tr2, max).combine(tr3, max)
    atr = tr.rolling(14).mean().iloc[-1]
    stop_final = max(round(preco - (atr * 2.5), 2), round(dados["Low"].rolling(20).min().iloc[-1], 2), round(preco * 0.85, 2))
    risco = preco - stop_final
    take_profit = round(preco + (risco * 2), 2)
    pct_risco = round(((preco - stop_final) / preco) * 100, 1)
    return stop_final, take_profit, pct_risco

def calcular_risco(rsi, beta, de_ratio, preco, b_inf, b_sup):
    pontos = 0
    if beta is None:
        pontos += 1
    elif beta > 2.0:
        pontos += 3
    elif beta > 1.5:
        pontos += 2
    elif beta > 1.0:
        pontos += 1
    if rsi < 20 or rsi > 80:
        pontos += 3
    elif rsi < 30 or rsi > 70:
        pontos += 2
    elif rsi < 35 or rsi > 65:
        pontos += 1
    if de_ratio is None:
        pontos += 1
    elif de_ratio > 2.0:
        pontos += 3
    elif de_ratio > 1.0:
        pontos += 2
    elif de_ratio > 0.5:
        pontos += 1
    if b_inf and b_sup:
        amplitude = b_sup - b_inf
        if amplitude > 0:
            posicao = (preco - b_inf) / amplitude
            if posicao < 0:
                pontos += 3
            elif posicao < 0.1:
                pontos += 2
            elif posicao < 0.2:
                pontos += 1
    if pontos <= 3:
        return "BAIXO"
    elif pontos <= 6:
        return "MEDIO"
    else:
        return "ALTO"

def emoji_risco(risco):
    if risco == "BAIXO":
        return "\U0001f7e2"
    elif risco == "MEDIO":
        return "\U0001f7e1"
    else:
        return "\U0001f534"

def calcular_dcf(info):
    try:
        fcf = info.get("freeCashflow")
        acoes_total = info.get("sharesOutstanding")
        crescimento = info.get("earningsGrowth") or info.get("revenueGrowth") or 0.05
        if not fcf or not acoes_total or acoes_total == 0:
            return None, None
        crescimento = min(max(crescimento, -0.05), 0.30)
        taxa_desconto = 0.10
        taxa_terminal = 0.03
        
        def fluxo_descontado(cres, desc):
            vp = 0
            fcf_a = fcf
            for ano in range(1, 11):
                fcf_a = fcf_a * (1 + cres)
                vp += fcf_a / ((1 + desc) ** ano)
            fcf_t = fcf_a * (1 + taxa_terminal)
            vt = fcf_t / (desc - taxa_terminal)
            vt_pv = vt / ((1 + desc) ** 10)
            return (vp + vt_pv) / acoes_total

        valor_base = round(fluxo_descontado(crescimento, taxa_desconto), 2)
        # Margem de Segurança (Cenário Conservador: +2% na taxa de desconto)
        valor_conservador = round(fluxo_descontado(crescimento, 0.12), 2)
        
        return valor_base, valor_conservador
    except:
        return None, None

def obter_insider_institutional(ativo):
    try:
        info = ativo.info
        institutional_pct = info.get("institutionPercentHeld")
        insider_pct = info.get("heldPercentInsiders")

        # Insider transactions recentes
        insider_compras = 0
        insider_vendas = 0
        try:
            insider_df = ativo.insider_transactions
            if insider_df is not None and not insider_df.empty:
                for _, row in insider_df.iterrows():
                    shares = row.get("shares", 0) or 0
                    if shares > 0:
                        insider_compras += 1
                    elif shares < 0:
                        insider_vendas += 1
        except:
            pass

        insider_sinal = None
        if insider_compras > insider_vendas and insider_compras > 0:
            insider_sinal = "COMPRANDO"
        elif insider_vendas > insider_compras and insider_vendas > 0:
            insider_sinal = "VENDENDO"

        inst_pct_fmt = round(institutional_pct * 100, 1) if institutional_pct else None
        insider_pct_fmt = round(insider_pct * 100, 1) if insider_pct else None

        return inst_pct_fmt, insider_pct_fmt, insider_sinal, insider_compras, insider_vendas
    except:
        return None, None, None, 0, 0

def calcular_obv(dados):
    try:
        obv = (np.sign(dados["Close"].diff()) * dados["Volume"]).fillna(0).cumsum()
        tendencia_positiva = obv.iloc[-1] > obv.rolling(20).mean().iloc[-1]
        return tendencia_positiva
    except:
        return False

def verificar_veto_ia(simbolo):
    try:
        ativo = yf.Ticker(simbolo)
        noticias = ativo.news
        if not noticias: return False, "NoNews", 60
        titulos = [n.get("content", {}).get("title", "") for n in noticias[:5]]
        if not any(titulos): return False, "NoTitles", 60
        texto = "\n".join(titulos)

        cliente = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
        prompt = f"""Analisa estas notícias recentes sobre {simbolo} e responde APENAS com um JSON puro:
        {{
            "veto": true | false,
            "score_conviccao": 0-100,
            "razao": "explicação curta"
        }}
        Vetar (veto:true) apenas em desastres graves (fraude, falência). Se for ruído normal, veto:false.
        
        Notícias:
        {texto}"""

        resposta = cliente.messages.create(
            model="claude-3-5-haiku-latest", max_tokens=200, messages=[{"role": "user", "content": prompt}]
        )
        import re
        json_match = re.search(r"\{.*?\}", resposta.content[0].text, re.DOTALL)
        if json_match:
            dados = json.loads(json_match.group())
            return dados.get("veto", False), dados.get("razao", "IA"), dados.get("score_conviccao", 60)
    except Exception as e:
        pass
    return False, "Erro IA", 60

def calcular_divergencia_rsi(dados, rsi_series):
    try:
        preco_hoje = dados["Close"].iloc[-1]
        rsi_hoje = rsi_series.iloc[-1]
        historico_recente = dados["Close"].iloc[-20:-5]
        preco_min_passado = historico_recente.min()
        idx_min = historico_recente.idxmin()
        rsi_min_passado = rsi_series.loc[idx_min]
        if preco_hoje < preco_min_passado and rsi_hoje > rsi_min_passado:
            return True
        return False
    except:
        return False

def analisar_fundamental(info):
    pontos = 0
    total = 0
    criterios_ok = 0
    pe = info.get("forwardPE") or info.get("trailingPE")
    if pe:
        total += 1
        if pe < 20:
            pontos += 1
            criterios_ok += 1
    roe = info.get("returnOnEquity")
    if roe:
        total += 1
        if roe * 100 > 15:
            pontos += 1
            criterios_ok += 1
    de = info.get("debtToEquity")
    if de:
        total += 1
        if de / 100 < 0.8:
            pontos += 1
            criterios_ok += 1
    rg = info.get("revenueGrowth")
    if rg:
        total += 1
        if rg * 100 > 10:
            pontos += 1
            criterios_ok += 1
    beta = info.get("beta")
    if beta:
        total += 1
        if beta < 1.5:
            pontos += 1
            criterios_ok += 1
    margem = info.get("profitMargins")
    if margem:
        total += 1
        if margem * 100 > 15:
            pontos += 1
            criterios_ok += 1
    eps = info.get("earningsGrowth")
    if eps:
        total += 1
        if eps * 100 > 10:
            pontos += 1
            criterios_ok += 1
    peg = info.get("pegRatio")
    if peg:
        total += 1
        if peg < 2.0:
            pontos += 1
            criterios_ok += 1
    fcf = info.get("freeCashflow")
    market_cap = info.get("marketCap")
    if fcf and market_cap and fcf > 0:
        total += 1
        if (fcf / market_cap) > 0.03:
            pontos += 1
            criterios_ok += 1
    cr = info.get("currentRatio")
    if cr:
        total += 1
        if cr > 1.5:
            pontos += 1
            criterios_ok += 1
    div = info.get("dividendYield")
    dividendo = 0
    if div:
        dividendo = div * 100
        if dividendo > 20:
            dividendo = dividendo / 100
    score = (pontos / total * 100) if total > 0 else None
    return score, criterios_ok, total, dividendo

def calcular_score_tecnico(rsi, macd_hist, k_esto, adx, preco, mm20, mm50, b_inf, b_sup, obv_positivo, divergencia, mfi, squeeze, ichimoku_bullish):
    pontos = 0
    total = 11
    if rsi < 30:
        pontos += 1
    elif rsi > 70:
        pontos -= 1
    if macd_hist > 0:
        pontos += 1
    if k_esto < 20:
        pontos += 1
    elif k_esto > 80:
        pontos -= 1
    if adx > 25:
        pontos += 1
    if mm50 > 0 and preco > mm50:
        pontos += 1
    if preco < b_inf:
        pontos += 1
    elif preco > b_sup:
        pontos -= 1
    if obv_positivo:
        pontos += 1
    if divergencia:
        pontos += 1
    if mfi < 30:
        pontos += 1
    if squeeze:
        pontos += 1
    if ichimoku_bullish:
        pontos += 1
    return round((pontos / total) * 100)

def analisar_ativo(simbolo, e_acao=True, mercado_bull=True):
    try:
        ativo = yf.Ticker(simbolo)
        dados = ativo.history(period="1y")
        if dados.empty or len(dados) < 50:
            return None
        preco = dados["Close"].iloc[-1]
        preco_ontem = dados["Close"].iloc[-2]
        variacao = ((preco - preco_ontem) / preco_ontem) * 100
        if str(variacao) == "nan":
            variacao = 0.0
        rsi_series = calcular_rsi(dados["Close"])
        rsi = rsi_series.iloc[-1]
        divergencia = calcular_divergencia_rsi(dados, rsi_series)
        mfi = calcular_mfi(dados)
        squeeze = calcular_squeeze(dados)
        ichimoku = calcular_ichimoku(dados)
        
        mm20 = dados["Close"].rolling(20).mean().iloc[-1]
        mm50 = dados["Close"].rolling(50).mean().iloc[-1]
        mm200 = dados["Close"].rolling(200).mean().iloc[-1]
        macd_val, macd_sinal = calcular_macd(dados["Close"])
        macd_hist_val = macd_val - macd_sinal
        k_esto, _ = calcular_estocastico(dados)
        k_val = k_esto.iloc[-1]
        adx, plus_di, minus_di = calcular_adx(dados)
        banda_sup, _, banda_inf = calcular_bollinger(dados["Close"])
        b_sup = banda_sup.iloc[-1]
        b_inf = banda_inf.iloc[-1]
        minimo52, pct_acima = minimo_52_semanas(dados)
        obv_positivo = calcular_obv(dados)
        seta = "\U00002191" if variacao > 0 else "\U00002193"
        perto_minimo = pct_acima < 10
        golden_cross = mm50 > mm200
        beta_val = None
        de_val = None
        score_fund = None
        criterios_ok = 0
        total_criterios = 0
        dividendo = 0
        rec = ""
        preco_alvo = None
        dcf_valor = None
        dcf_conservador = None
        dcf_margem = None
        dcf_status = None
        inst_pct = None
        insider_pct = None
        insider_sinal = None
        insider_compras = 0
        insider_vendas = 0

        if e_acao:
            info = ativo.info
            beta_val = info.get("beta")
            de_temp = info.get("debtToEquity")
            de_val = de_temp / 100 if de_temp else None
            score_fund, criterios_ok, total_criterios, dividendo = analisar_fundamental(info)
            try:
                rec = info.get("recommendationKey", "")
                preco_alvo = info.get("targetMeanPrice", None)
            except:
                rec = ""
                preco_alvo = None
            
            dcf_valor, dcf_conservador = calcular_dcf(info)
            if dcf_valor and dcf_valor > 0:
                dcf_margem = round(((dcf_valor - preco) / preco) * 100, 1)
                if dcf_margem > 20:
                    dcf_status = "SUBVALORIZADA"
                elif dcf_margem < -20:
                    dcf_status = "SOBREVALORIZADA"
                else:
                    dcf_status = "JUSTA"
            
            inst_pct, insider_pct, insider_sinal, insider_compras, insider_vendas = obter_insider_institutional(ativo)
        else:
            info = {}

        risco = calcular_risco(rsi, beta_val, de_val, preco, b_inf, b_sup)
        score_tec = calcular_score_tecnico(rsi, macd_hist_val, k_val, adx, preco, mm20, mm50, b_inf, b_sup, obv_positivo, divergencia, mfi, squeeze, ichimoku)

        bollinger_sinal = ""
        if preco < b_inf:
            bollinger_sinal = "abaixo banda inf"
        elif preco > b_sup:
            bollinger_sinal = "acima banda sup"

        score_combinado = score_tec + (score_fund or 0)
        if divergencia: score_combinado += 25
        if dcf_status == "SUBVALORIZADA":
            score_combinado += 20
        elif dcf_status == "SOBREVALORIZADA":
            score_combinado -= 20
        if insider_sinal == "COMPRANDO":
            score_combinado += 15
        elif insider_sinal == "VENDENDO":
            score_combinado -= 10

        # DETERMINAR LIMITES FLUIDOS (VIX ADAPTIVE - Fase 7)
        is_crypto = simbolo.endswith("-USD") or simbolo in ["BTC-USD", "ETH-USD"]
        vix_valor = verificar_vix()
        
        if vix_valor < 18:
            rsi_buy_limit = 58
            regime_nome = "[MODO FLUIDO: CALMO / AGRESSIVO ⚡]"
            v_buffer = 1.5
        elif vix_valor > 28:
            rsi_buy_limit = 42
            regime_nome = "[MODO FLUIDO: PÂNICO / DEFENSIVO 🛡️]"
            v_buffer = 1.2
        else:
            rsi_buy_limit = 50
            regime_nome = "[MODO FLUIDO: NORMAL / SNIPER 🎯]"
            v_buffer = 1.4
            
        if is_crypto: rsi_buy_limit = 60
        rsi_sell_limit = 85 if is_crypto else 70
        
        # ANALISE MACRO GLOBAL
        macro_ok, dxy_v, yield_v = verificar_macro()
        vix_valor = verificar_vix()
        panico_mercado = vix_valor > 32 or not macro_ok
        
        # INICIALIZAÇÃO DE VARIÁVEIS (Segurança de Escopo)
        peso = 1.0
        score_ia = 60
        alpha = 0
        stop_loss = 0
        take_profit = 0
        pct_risco = 0
        
        # FORCA RELATIVA (ALPHA)
        try:
            dados_spy = yf.Ticker("SPY").history(period="50d")
            alpha = calcular_forca_relativa(dados, dados_spy)
        except:
            alpha = 0

        # VWAP (Preço Institucional)
        vwap_val = calcular_vwap(dados)
        perto_vwap = abs(preco - vwap_val) / vwap_val < 0.03 # Dentro de 3% do VWAP

        comprar = False
        abrir_short = False
        
        if panico_mercado:
            logging.warning("%s: Compra/Short bloqueado devido a risco macro/panico", simbolo)
        elif mercado_bull and preco > mm200:
            # MODO LONG (COMPRA)
            if rsi < rsi_buy_limit and alpha > -0.01:
                comprar = True
        elif not mercado_bull and preco < mm200:
            # MODO BEAR (SHORT) - SAFETY SWITCH ATIVO
            # Só permite short se o mercado global (mercado_bull) também estiver em queda
            if rsi > 65 and dxy_v > 0 and not mercado_bull:
                abrir_short = True
                
        # FILTRO DE PRECISAO IA
        if (comprar or abrir_short) and e_acao:
            # A IA agora retorna 3 valores (veto, razao, score)
            veto, ai_razao, score_ia = verificar_veto_ia(simbolo)
            if veto:
                comprar = False
                abrir_short = False
                bollinger_sinal = "VETO IA: " + str(ai_razao)
        else:
            score_ia = 60
        
        vender = False
        recomprar_short = False
        
        # Lógica de Fecho (Venda Long / Cover Short)
        if rsi > rsi_sell_limit:
            vender = True
        elif rsi < 35 and not mercado_bull:
            recomprar_short = True # Alvo de curto para o Short
        elif e_acao and score_fund is not None:
            if score_fund < 25 and score_tec <= 10: # Fundamentos Críticos
                vender = True
        
        # DEFINIÇÃO DE SL/TP DINÂMICOS ADAPTATIVOS (VIX FLUIDO - Fase 7)
        # O Stop Loss agora "respira" com a volatilidade do mercado
        if comprar:
            sl_pct = (10 + (vix_valor / v_buffer)) / 100
            stop_loss = round(preco * (1 - sl_pct), 2)
            take_profit = round(preco * 1.15, 2)
        elif abrir_short:
            sl_pct = (5 + (vix_valor / 3)) / 100
            stop_loss = round(preco * (1 + sl_pct), 2)
            take_profit = round(preco * 0.90, 2)
        else:
            stop_loss = round(preco * 0.85, 2)
            take_profit = round(preco * 1.15, 2)
        
        # MAPEAMENTO FINAL DE SINAL E RISCO (Fase 7)
        sinal = "AGUARDAR"
        if comprar: sinal = "COMPRAR"
        elif abrir_short: sinal = "SHORT"
        elif vender: sinal = "VENDER"
        elif recomprar_short: sinal = "COVER"
        
        pct_risco = round(abs(preco - stop_loss) / preco * 100, 1)
        setor_nome = obter_setor(simbolo)

        return {
            "simbolo": simbolo,
            "preco": preco,
            "variacao": variacao,
            "seta": seta,
            "rsi": rsi,
            "mfi": mfi,
            "squeeze": squeeze,
            "ichimoku": ichimoku,
            "macd": macd_hist_val,
            "estocastico": k_val,
            "adx": adx,
            "mm20": mm20,
            "mm50": mm50,
            "mm200": mm200,
            "golden_cross": golden_cross,
            "b_sup": b_sup,
            "b_inf": b_inf,
            "bollinger": bollinger_sinal,
            "minimo52": minimo52,
            "pct_acima_minimo": pct_acima,
            "perto_minimo": perto_minimo,
            "score_fund": score_fund,
            "criterios_ok": criterios_ok,
            "total_criterios": total_criterios,
            "dividendo": dividendo,
            "score_tec": score_tec,
            "score_combinado": score_combinado,
            "sinal": sinal,
            "setor": setor_nome,
            "peso": peso,
            "alpha": alpha,
            "macro_ok": macro_ok,
            "regime": regime_nome,
            "score_ia": score_ia,
            "risco": risco,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "pct_risco": pct_risco,
            "analyst_rec": rec,
            "preco_alvo": preco_alvo,
            "dcf_valor": dcf_valor,
            "dcf_conservador": dcf_conservador,
            "dcf_margem": dcf_margem,
            "dcf_status": dcf_status,
            "inst_pct": inst_pct,
            "insider_pct": insider_pct,
            "insider_sinal": insider_sinal,
            "insider_compras": insider_compras,
            "insider_vendas": insider_vendas
        }
    except Exception as e:
        logging.error("%s: Erro na analise - %s", simbolo, str(e))
        return None

def gerar_top5(resultados):
    agora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    candidatos = [r for r in resultados if r["sinal"] == "COMPRAR" and r["simbolo"] in acoes]
    top5 = sorted(candidatos, key=lambda x: x["score_combinado"], reverse=True)[:5]
    msg = "\U0001f3c6 TOP 5 MELHORES OPORTUNIDADES\n"
    msg += agora + "\n"
    msg += "\u2500" * 28 + "\n"
    if not top5:
        msg += "\nSem oportunidades de qualidade hoje.\n"
        return msg
    for i, r in enumerate(top5):
        er = emoji_risco(r["risco"])
        msg += "\n" + str(i+1) + ". \U0001f7e2 " + r["simbolo"] + " | $" + str(round(r["preco"],2)) + "\n"
        msg += "   MFI: " + str(round(r["mfi"],1)) + " | RSI: " + str(round(r["rsi"],1)) + " | ADX: " + str(round(r["adx"],1)) + "\n"
        indicadores = []
        if r["squeeze"]: indicadores.append("\U0001f4a5 Squeeze")
        if r["ichimoku"]: indicadores.append("\u2601\ufe0f Ichimoku Bull")
        if indicadores: msg += "   " + " | ".join(indicadores) + "\n"
        msg += "   Score tec: " + str(r["score_tec"]) + "%"
        if r["score_fund"]:
            msg += " | Fund: " + str(round(r["score_fund"])) + "%"
        msg += "\n"
        msg += "   Criterios OK: " + str(r["criterios_ok"]) + "/" + str(r["total_criterios"]) + "\n"
        if r["dcf_valor"] and r["dcf_margem"]:
            msg += "   DCF: $" + str(r["dcf_valor"]) + " | " + r["dcf_status"] + " (" + str(r["dcf_margem"]) + "%)\n"
        if r["inst_pct"]:
            msg += "   Institucional: " + str(r["inst_pct"]) + "%\n"
        if r["insider_sinal"]:
            emoji_ins = "\U0001f4c8" if r["insider_sinal"] == "COMPRANDO" else "\U0001f4c9"
            msg += "   Insiders: " + emoji_ins + " " + r["insider_sinal"]
            msg += " (" + str(r["insider_compras"]) + "C / " + str(r["insider_vendas"]) + "V)\n"
        if r["dividendo"] > 0:
            msg += "   Dividendo: " + str(round(r["dividendo"],2)) + "%\n"
        if r["analyst_rec"]:
            msg += "   Analistas: " + r["analyst_rec"].upper() + "\n"
        if r["preco_alvo"]:
            upside = round(((r["preco_alvo"] - r["preco"]) / r["preco"]) * 100, 1)
            msg += "   Preco alvo: $" + str(round(r["preco_alvo"],2)) + " (+" + str(upside) + "%)\n"
        msg += "   Risco: " + er + " " + r["risco"] + "\n"
        msg += "   \U0001f6d1 SL: $" + str(r["stop_loss"]) + " | \U0001f3af TP: $" + str(r["take_profit"]) + "\n"
        if r["golden_cross"]:
            msg += "   \U00002728 Golden Cross ativo\n"
    return msg

def gerar_mensagem_compras(lista):
    agora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    msg = "\U0001f6a8 ALERTA DE COMPRA (" + agora + ")\n"
    msg += "\u2500" * 28 + "\n"
    for r in lista:
        peso_txt = ""
        if r["peso"] >= 2.0: peso_txt = " [\U0001f48e INVESTIMENTO DOBRADO]"
        elif r["peso"] >= 1.5: peso_txt = " [\U0001f4b0 PESO FORTE]"
        
        er = emoji_risco(r["risco"])
        alpha_txt = "[RS+ ALPHA]" if r["alpha"] > 0 else "[RS- FRACA]"
        regime_txt = r["regime"]
        msg += "\n\U0001f7e2 " + r["simbolo"] + " | " + r["setor"] + " " + alpha_txt + "\n"
        msg += "  " + regime_txt + "\n"
        msg += "  Preço: $" + str(round(r["preco"],2)) + peso_txt + "\n"
        msg += "  Convicção IA: " + str(r["score_ia"]) + "% | Score Tec: " + str(r["score_tec"]) + "%\n"
        if r["score_fund"]:
            msg += " | Fund: " + str(round(r["score_fund"])) + "%"
        msg += "\n"
        msg += "  Criterios OK: " + str(r["criterios_ok"]) + "/" + str(r["total_criterios"]) + "\n"
        if r["dcf_valor"] and r["dcf_margem"]:
            msg += "  DCF: $" + str(r["dcf_valor"]) + " | " + r["dcf_status"] + " (" + str(r["dcf_margem"]) + "%)\n"
        if r["inst_pct"]:
            msg += "  Institucional: " + str(r["inst_pct"]) + "%\n"
        if r["insider_sinal"]:
            emoji_ins = "\U0001f4c8" if r["insider_sinal"] == "COMPRANDO" else "\U0001f4c9"
            msg += "  Insiders: " + emoji_ins + " " + r["insider_sinal"]
            msg += " (" + str(r["insider_compras"]) + "C / " + str(r["insider_vendas"]) + "V)\n"
        if r["analyst_rec"]:
            msg += "  Analistas: " + r["analyst_rec"].upper() + "\n"
        if r["preco_alvo"]:
            upside = round(((r["preco_alvo"] - r["preco"]) / r["preco"]) * 100, 1)
            msg += "  Preco alvo: $" + str(round(r["preco_alvo"],2)) + " (+" + str(upside) + "%)\n"
        msg += "  Risco: " + er + " " + r["risco"] + "\n"
        msg += "  \U0001f6d1 SL (ATR Trailing): $" + str(r["stop_loss"]) + " (-" + str(r["pct_risco"]) + "%)\n"
        msg += "  \U0001f3af TP: $" + str(r["take_profit"]) + "\n"
        if r["golden_cross"]:
            msg += "  \U00002728 Golden Cross\n"
        if r["perto_minimo"]:
            msg += "  \U000026a0 Perto minimo 52 sem\n"
        if r["bollinger"]:
            msg += "  " + r["bollinger"] + "\n"
    return msg

def gerar_mensagem_vendas(lista):
    agora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    msg = "\u26a0\ufe0f VENDA / FECHO DE POSIÇÃO - " + agora + "\n"
    msg += "\u2500" * 28 + "\n"
    for r in lista:
        er = emoji_risco(r["risco"])
        msg += "\n\U0001f534 " + r["simbolo"] + " | $" + str(round(r["preco"],2)) + "\n"
        msg += "  RSI: " + str(round(r["rsi"],1)) + " | ADX: " + str(round(r["adx"],1)) + "\n"
        msg += "  Score tec: " + str(r["score_tec"]) + "%"
        if r["score_fund"]:
            msg += " | Fund: " + str(round(r["score_fund"])) + "%"
        msg += "\n"
        if r["dcf_valor"] and r["dcf_margem"]:
            msg += "  DCF: $" + str(r["dcf_valor"]) + " | " + r["dcf_status"] + "\n"
        if r["insider_sinal"]:
            emoji_ins = "\U0001f4c8" if r["insider_sinal"] == "COMPRANDO" else "\U0001f4c9"
            msg += "  Insiders: " + emoji_ins + " " + r["insider_sinal"] + "\n"
        msg += "  Risco: " + er + " " + r["risco"] + "\n"
        if r["bollinger"]:
            msg += "  " + r["bollinger"] + "\n"
    return msg

def gerar_resumo_semanal(resultados):
    agora = datetime.datetime.now().strftime("%d/%m/%Y")
    comprar = [r for r in resultados if r["sinal"] == "COMPRAR"]
    vender = [r for r in resultados if r["sinal"] == "VENDER"]
    comprar_sorted = sorted(comprar, key=lambda x: x["score_combinado"], reverse=True)
    vender_sorted = sorted(vender, key=lambda x: x["rsi"], reverse=True)
    msg = "\U0001f4ca RESUMO SEMANAL - " + agora + "\n"
    msg += "Total: " + str(len(resultados)) + " ativos\n"
    msg += "\u2500" * 28 + "\n\n"
    msg += "\U0001f3c6 TOP 5 COMPRAS\n"
    if comprar_sorted:
        for i, r in enumerate(comprar_sorted[:5]):
            er = emoji_risco(r["risco"])
            msg += str(i+1) + ". " + r["simbolo"] + " | $" + str(round(r["preco"],2)) + "\n"
            msg += "   Score tec: " + str(r["score_tec"]) + "%"
            if r["score_fund"]:
                msg += " | Fund: " + str(round(r["score_fund"])) + "%"
            msg += "\n"
            if r["insider_sinal"]:
                emoji_ins = "\U0001f4c8" if r["insider_sinal"] == "COMPRANDO" else "\U0001f4c9"
                msg += "   Insiders: " + emoji_ins + " " + r["insider_sinal"] + "\n"
            msg += "   \U0001f6d1 SL: $" + str(r["stop_loss"]) + " | \U0001f3af TP: $" + str(r["take_profit"]) + "\n"
    else:
        msg += "Sem oportunidades\n"
    msg += "\n\U0001f4c9 TOP 5 VENDAS\n"
    if vender_sorted:
        for i, r in enumerate(vender_sorted[:5]):
            er = emoji_risco(r["risco"])
            msg += str(i+1) + ". " + r["simbolo"] + " | $" + str(round(r["preco"],2)) + "\n"
            msg += "   RSI: " + str(round(r["rsi"],1)) + " | Risco: " + er + " " + r["risco"] + "\n"
    else:
        msg += "Sem sinais de venda\n"
    msg += "\n" + "\u2500" * 28 + "\n"
    msg += "\U0001f4c8 Comprar: " + str(len(comprar)) + "\n"
    msg += "\U0001f4c9 Vender: " + str(len(vender)) + "\n"
    msg += "\u23f8 Aguardar: " + str(len(resultados) - len(comprar) - len(vender)) + "\n"
    return msg

def gerar_resumo_diario(resultados):
    comprar = [r for r in resultados if r["sinal"] == "COMPRAR"]
    vender = [r for r in resultados if r["sinal"] == "VENDER"]
    minimos = [r for r in resultados if r["perto_minimo"] and r["sinal"] == "AGUARDAR"]
    agora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    msg = "\U0001f4ca RESUMO DIARIO - " + agora + "\n"
    msg += "Total: " + str(len(resultados)) + " ativos\n"
    msg += "\u2500" * 28 + "\n"
    msg += "\U0001f4c8 Comprar: " + str(len(comprar)) + "\n"
    msg += "\U0001f4c9 Vender: " + str(len(vender)) + "\n"
    msg += "\U000026a0 Perto minimos: " + str(len(minimos)) + "\n"
    if not comprar and not vender:
        msg += "\nSem sinais hoje."
    return msg

def enviar_telegram_especial(resultados):
    agora = datetime.datetime.now().strftime("%H:%M")
    shorts = [r for r in resultados if r["sinal"] == "SHORT"]
    covers = [r for r in resultados if r["sinal"] == "COVER"]
    
    if shorts:
        msg = "\U0001f534 ALERTA DE SHORT BEAR MODE (" + agora + ")\n"
        msg += "\u2500" * 28 + "\n"
        for r in shorts:
            msg += "\n\U0001f534 SHORT: " + r["simbolo"] + " | $" + str(round(r["preco"],2)) + "\n"
            msg += "   RSI: " + str(round(r["rsi"],1)) + " | Convicção: " + str(r["score_ia"]) + "%\n"
            msg += "   \U0001f6d1 SL: $" + str(r["stop_loss"]) + " | \U0001f3af TP: $" + str(r["take_profit"]) + "\n"
        enviar_telegram(msg)
        
    if covers:
        msg = "\U0001f4a0 RECOMPRA DE SHORT (COVER) (" + agora + ")\n"
        msg += "\u2500" * 28 + "\n"
        for r in covers:
            msg += "\n\U0001f4a0 COVER: " + r["simbolo"] + " | Lucro no sinal!\n"
        enviar_telegram(msg)

# MAIN
agora = datetime.datetime.now()
hora_atual = agora.hour
dia_semana = agora.weekday()
e_domingo = (dia_semana == 6)
e_resumo_diario = (hora_atual == 8)
e_resumo_semanal = (e_domingo and hora_atual == 9)

logging.info("=" * 55)
logging.info("  SISTEMA DE ANALISE DE ATIVOS (MODO SERVIDOR)")
logging.info("  " + agora.strftime("%d/%m/%Y %H:%M"))
logging.info("=" * 55)

alertas_guardados = carregar_alertas()
resultados = []
novos_comprar = []
novos_vender = []
todos = [(s, True) for s in acoes] + [(s, False) for s in etfs_cripto]

mercado_bull = verificar_tendencia_mercado()
print("Tendencia Global (SPY): " + ("BULLISH [UP]" if mercado_bull else "BEARISH [DOWN]"))

def processar_ativo(item):
    simbolo, e_acao = item
    return analisar_ativo(simbolo, e_acao, mercado_bull)

logging.info("A iniciar analise paralela (" + str(len(todos)) + " ativos)...")
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
    resultados_futuros = {executor.submit(processar_ativo, item): item for item in todos}
    for future in concurrent.futures.as_completed(resultados_futuros):
        r = future.result()
        if r is None:
            continue
        resultados.append(r)
        
        linha = r["simbolo"] + ": $" + str(round(r["preco"],2))
        linha += " | RSI: " + str(round(r["rsi"],1))
        linha += " | Tec: " + str(r["score_tec"]) + "%"
        if r["score_fund"]:
            linha += " | Fund: " + str(round(r["score_fund"])) + "%"
            linha += " | OK: " + str(r["criterios_ok"]) + "/" + str(r["total_criterios"])
        if r["dcf_status"]:
            linha += " | DCF: " + r["dcf_status"]
        if r["insider_sinal"]:
            linha += " | INS: " + r["insider_sinal"]
        linha += " | " + r["sinal"]
        linha += " | " + r["risco"]
        if r["golden_cross"]:
            linha += " | GOLDEN"
        if r["bollinger"]:
            linha += " | " + r["bollinger"]
            
        if r["sinal"] == "COMPRAR":
            novos_comprar.append(r)
        elif r["sinal"] == "VENDER":
            novos_vender.append(r)
        logging.info(linha)

guardar_alertas(alertas_guardados)

print("\n" + "=" * 55)
print("  Analise concluida!")
print("  Total comprar: " + str(len(novos_comprar)) + " | Total vender: " + str(len(novos_vender)))
print("=" * 55)

if novos_comprar:
    logging.info("\nA enviar oportunidades de compra...")
    # Ordenar por score combinado (Maior primeiro)
    novos_comprar.sort(key=lambda x: x["score_combinado"], reverse=True)
    enviar_telegram_lista(novos_comprar, gerar_mensagem_compras)

if novos_vender:
    logging.info("\nA enviar sinais de venda...")
    # Ordenar por RSI (Maior primeiro) ou Score Combinado
    novos_vender.sort(key=lambda x: x["rsi"], reverse=True)
    enviar_telegram_lista(novos_vender, gerar_mensagem_vendas)

enviar_telegram_especial(resultados)

if novos_comprar:
    logging.info("\nA enviar Top 5...")
    enviar_telegram(gerar_top5(resultados))

if e_resumo_semanal:
    print("\nA enviar resumo semanal...")
    enviar_telegram(gerar_resumo_semanal(resultados))

if not novos_comprar and not novos_vender and not e_resumo_semanal:
    if e_resumo_diario:
        enviar_telegram(gerar_resumo_diario(resultados))
        print("\nResumo diario enviado.")
    else:
        print("\nSem alertas novos hoje.")

# Fim de script (Removido input bloqueante para servidor)