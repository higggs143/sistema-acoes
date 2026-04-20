import yfinance as yf
import pandas as pd
import numpy as np
import concurrent.futures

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

# Dicionario Global de Exposicao (Desativado no backtest unitario)
LIMIT_POR_SETOR = 100 
carteira_setorial = {}

acoes = [
    "AAPL", "MSFT", "GOOGL", "NVDA", "META", "AMZN", "TSM", "ASML",
    "JNJ", "PFE", "UNH", "ABBV", "LLY", "XOM", "CVX", "JPM", "BRK-B", "V",
    "COST", "MCD", "NKE", "MA", "BAC", "WMT", "PG", "KO", "PEP",
    "ADBE", "CRM", "AMD", "AVGO", "CAT", "DE", "HON", "GE", 
    "GS", "LMT", "RTX", "TSLA", "DIS", "NFLX",
    "MC.PA", "SAP.DE", "NOVO-B.CO"
]
etfs_cripto = ["SXR8.DE", "EQAC.DE", "4GLD.DE", "BTC-USD", "ETH-USD", "SOL-USD"]
todos_ativos = acoes + etfs_cripto

def calcular_rsi(precos, periodo=14):
    delta = precos.diff()
    ganho = delta.where(delta > 0, 0).rolling(periodo).mean()
    perda = -delta.where(delta < 0, 0).rolling(periodo).mean()
    rs = ganho / perda
    return 100 - (100 / (1 + rs))

def calcular_mfi(dados, periodo=14):
    try:
        tp = (dados["High"] + dados["Low"] + dados["Close"]) / 3
        mf = tp * dados["Volume"]
        delta_tp = tp.diff()
        pos_mf = mf.where(delta_tp > 0, 0).rolling(periodo).sum()
        neg_mf = mf.where(delta_tp < 0, 0).rolling(periodo).sum()
        return 100 - (100 / (1 + (pos_mf / neg_mf)))
    except:
        return pd.Series(50, index=dados.index)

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

def calcular_stop_loss(preco, sinal="LONG"):
    if sinal == "SHORT":
        return round(preco * 1.05, 2)
    else: # LONG
        return round(preco * 0.85, 2)

def calcular_squeeze(dados):
    try:
        close = dados["Close"]
        mm20 = close.rolling(20).mean()
        std20 = close.rolling(20).std()
        bb_sup, bb_inf = mm20 + (std20 * 2), mm20 - (std20 * 2)
        tr = (dados["High"] - dados["Low"]).combine(abs(dados["High"] - close.shift()), max).combine(abs(dados["Low"] - close.shift()), max)
        atr = tr.rolling(20).mean()
        kc_sup, kc_inf = mm20 + (atr * 1.5), mm20 - (atr * 1.5)
        return (bb_inf > kc_inf) & (bb_sup < kc_sup)
    except:
        return pd.Series(False, index=dados.index)

def calcular_ichimoku(dados):
    try:
        tenkan = (dados["High"].rolling(9).max() + dados["Low"].rolling(9).min()) / 2
        kijun = (dados["High"].rolling(26).max() + dados["Low"].rolling(26).min()) / 2
        return (dados["Close"] > tenkan) & (dados["Close"] > kijun)
    except:
        return pd.Series(False, index=dados.index)

def obter_vix_historico(periodo_hist="5y"):
    try:
        vix_dados = yf.Ticker("^VIX").history(period=periodo_hist)
        return vix_dados
    except:
        return None

def backtest_ativo(simbolo, dados_spy=None, dados_dxy=None, dados_yield=None, dados_vix=None, modo_simulacao="DUAL", periodo_hist="5y"):
    rsi_limite_venda = 70  # Alvo clássico
    capital_inicial = 1000.0
    capital = capital_inicial
    posicao = 0 
    preco_media_compra = 0
    reserva_dca = 0
    trades_vencedores = 0
    trades_perdedores = 0

    try:
        dados = yf.Ticker(simbolo).history(period=periodo_hist)
        if dados.empty or len(dados) < 200:
            return simbolo, capital, trades_vencedores, trades_perdedores
            
        dados["RSI"] = calcular_rsi(dados["Close"])
        dados["MFI"] = calcular_mfi(dados)
        dados["Squeeze"] = calcular_squeeze(dados)
        dados["Ichimoku"] = calcular_ichimoku(dados)
        is_crypto = simbolo.endswith("-USD")
        
        # Buffer de VIX para acesso rpido
        vix_cache = 20
        dados["MM20"] = dados["Close"].rolling(20).mean() # Adicionado para Trend-Lock
        dados["MM50"] = dados["Close"].rolling(50).mean()
        dados["MM200"] = dados["Close"].rolling(200).mean()
        dados["OBV"] = (np.sign(dados["Close"].diff()) * dados["Volume"]).fillna(0).cumsum()
        dados["OBV_MA"] = dados["OBV"].rolling(20).mean()
        
        # Calcular VWAP Historico (Fase 4)
        dados["VWAP"] = (dados["Close"] * dados["Volume"]).rolling(20).sum() / dados["Volume"].rolling(20).sum()
        
        # Calcular ATR para o Trailing Stop
        tr = (dados["High"] - dados["Low"]).combine(abs(dados["High"] - dados["Close"].shift()), max).combine(abs(dados["Low"] - dados["Close"].shift()), max)
        dados["ATR"] = tr.rolling(14).mean()
        
        # Clase do ativo
        setor_ativo = obter_setor(simbolo)
        rsi_sell_limit = 85 if is_crypto else 70
        stop_loss_base = 0.20 if is_crypto else 0.15

        posicoes_reforco = 0 # Contador de DCA

        for i in range(200, len(dados)):
            dia = dados.iloc[i]
            rsi = dia["RSI"]
            mfi = dia["MFI"]
            preco = dia["Close"]
            obv_positivo = dia["OBV"] > dia["OBV_MA"]
            
            # Condição de Compra (Precision Mode + Peso Dinamico + Alpha)
            if posicao == 0:
                # Filtro Macro Historico
                macro_liberado = True
                if dados_dxy is not None and dados_yield is not None:
                    try:
                        data_i = dados.index[i]
                        dxy_slice = dados_dxy.loc[:data_i].tail(5)
                        yield_slice = dados_yield.loc[:data_i].tail(5)
                        dxy_var = (dxy_slice["Close"].iloc[-1] - dxy_slice["Close"].iloc[0]) / dxy_slice["Close"].iloc[0]
                        yield_var = (yield_slice["Close"].iloc[-1] - yield_slice["Close"].iloc[0]) / yield_slice["Close"].iloc[0]
                        if dxy_var > 0.02 or yield_var > 0.02: macro_liberado = False
                    except: macro_liberado = True
                
                # Filtro de Força Relativa (Alpha) Historico
                alpha_ok = True
                if dados_spy is not None:
                    try:
                        data_i = dados.index[i]
                        ret_ativo = (dados["Close"].iloc[i] - dados["Close"].iloc[i-20]) / dados["Close"].iloc[i-20]
                        spy_i = dados_spy.index.get_indexer([data_i], method='pad')[0]
                        ret_spy = (dados_spy["Close"].iloc[spy_i] - dados_spy["Close"].iloc[spy_i-20]) / dados_spy["Close"].iloc[spy_i-20]
                        if (ret_ativo - ret_spy) < -0.01: alpha_ok = False
                    except: alpha_ok = True

                # MODO FLUIDO (VIX ADAPTIVE - Fase 7)
                try:
                    data_i = dados.index[i]
                    if dados_vix is not None:
                        vix_row = dados_vix.index.get_indexer([data_i], method='pad')[0]
                        vix_cache = dados_vix["Close"].iloc[vix_row]
                except:
                    vix_cache = 20
                
                # Regras de RSI Fluido
                if vix_cache < 18: rsi_limit_current = 58   # Bull/Calmo
                elif vix_cache > 28: rsi_limit_current = 42 # Panic
                else: rsi_limit_current = 50                # Neutral
                
                if is_crypto: rsi_limit_current = 60
                
                mm200_h = dia["MM200"]

                # MODO DUAL: Long ou Short?
                if vix_cache < 32 and macro_liberado:
                    # MODO LONG (Mercado Bull)
                    if modo_simulacao in ["DUAL", "LONG"] and preco > mm200_h and rsi < rsi_limit_current and obv_positivo and alpha_ok:
                        capital_alocado_inicial = capital * 0.7
                        posicao = capital_alocado_inicial / preco 
                        capital_investido_t = capital_alocado_inicial
                        reserva_dca = capital * 0.3
                        capital = 0
                        
                        preco_media_compra = preco
                        # Stop Loss Fluido (Fase 7)
                        stop_loss_pct_v = (10 + (vix_cache / 1.5)) / 100
                        stop_loss_atual = round(preco * (1 - stop_loss_pct_v), 2)
                        break_even_ativo = False
                        posicoes_reforco = 0
                        tipo_operacao = "LONG"
                    
                    # MODO SHORT (REVERSÃO PARA SIMPLICIDADE)
                    elif modo_simulacao in ["DUAL", "SHORT"] and preco < mm200_h and rsi > 65:
                        # Safety Switch: So shortar se o SPY tambem estiver em Bear Market
                        try:
                            spy_i = dados_spy.index.get_indexer([data_i], method='pad')[0]
                            spy_mm200 = dados_spy["Close"].rolling(200).mean().iloc[spy_i]
                            spy_preco = dados_spy["Close"].iloc[spy_i]
                            spy_bull = spy_preco > spy_mm200
                        except: spy_bull = True # Se falhar, assume Bull por segurança
                        
                        if not spy_bull:
                            # Short exige stop muito mais curto (Fase 5)
                            capital_alocado_inicial = capital * 0.8
                            posicao = capital_alocado_inicial / preco 
                            capital_investido_t = capital_alocado_inicial
                            capital = 0
                            
                            preco_media_compra = preco
                            # Stop Loss Fluido Short (Mais curto)
                            stop_loss_pct_v = (5 + (vix_cache / 3)) / 100
                            stop_loss_atual = round(preco * (1 + stop_loss_pct_v), 2)
                            break_even_ativo = False
                            posicoes_reforco = 0
                            tipo_operacao = "SHORT"
            
            # Smart DCA: Se cair 5% com RSI baixo, compra mais 50%
            elif posicao > 0 and posicoes_reforco < 1:
                # DCA Simples: Se cair 5%, reforçar sem filtros extras
                if preco < preco_media_compra * 0.95:
                    reforco_shares = reserva_dca / preco
                    nova_posicao = posicao + reforco_shares
                    novo_investimento = capital_investido_t + reserva_dca
                    
                    preco_media_compra = novo_investimento / nova_posicao
                    posicao = nova_posicao
                    capital_investido_t = novo_investimento
                    reserva_dca = 0
                    posicoes_reforco += 1

            # Fecho de Posição (LOGICA DUAL)
            elif posicao > 0:
                if tipo_operacao == "LONG":
                    lucro_pct = (preco - preco_media_compra) / preco_media_compra
                    if not break_even_ativo and lucro_pct >= 0.10:
                        stop_loss_atual = preco_media_compra
                        break_even_ativo = True
                        
                    if rsi > rsi_sell_limit or preco <= stop_loss_atual:
                        capital = (posicao * preco) + reserva_dca
                        posicao = 0
                        if lucro_pct > 0: trades_vencedores += 1
                        else: trades_perdedores += 1
                
                elif tipo_operacao == "SHORT":
                    # Lucro no short é quando o preço CAI
                    lucro_pct = (preco_media_compra - preco) / preco_media_compra
                    
                    # Saída por Stop Loss (Preço acima do stop) ou Alvo (RSI baixo)
                    if rsi < 35 or preco >= stop_loss_atual:
                        capital = capital_investido_t * (1 + lucro_pct)
                        posicao = 0
                        if lucro_pct > 0: trades_vencedores += 1
                        else: trades_perdedores += 1

        if posicao > 0:
            capital = posicao * dados.iloc[-1]["Close"]
            
    except Exception as e:
        print(f"Erro no ativo {simbolo}: {e}")
        
    return simbolo, capital, trades_vencedores, trades_perdedores

def executar_simulacao(modo, periodo="5y"):
    print(f"\n>>> INICIANDO BACKTEST MODO: {modo} ({periodo}) <<<")
    capital_total_final = 0.0
    vitorias_globais = 0
    derrotas_globais = 0
    
    # Recarregar macro para o período correto
    dados_spy = yf.Ticker("SPY").history(period=periodo)
    dados_dxy = yf.Ticker("DX-Y.NYB").history(period=periodo)
    dados_yield = yf.Ticker("^TNX").history(period=periodo)
    dados_vix = obter_vix_historico(periodo)
    
    print("Tendencia Global (SPY): " + ("BULL" if dados_spy["Close"].iloc[-1] > dados_spy["Close"].rolling(200).mean().iloc[-1] else "BEAR"))

    def executar_backtest(s):
        return backtest_ativo(s, dados_spy, dados_dxy, dados_yield, dados_vix, modo, periodo)

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futuros = {executor.submit(executar_backtest, s): s for s in todos_ativos}
        for future in concurrent.futures.as_completed(futuros):
            simbolo, capital_final, vitorias, derrotas = future.result()
            capital_total_final += capital_final
            vitorias_globais += vitorias
            derrotas_globais += derrotas
    
    lucro_global_pct = ((capital_total_final - capital_total_inicial) / capital_total_inicial) * 100
    win_rate = (vitorias_globais / (vitorias_globais + derrotas_globais)) * 100 if (vitorias_globais + derrotas_globais) > 0 else 0
    
    print(f"[{modo}] Capital Final: ${capital_total_final:,.2f} | Lucro: {lucro_global_pct:.2f}% | Win Rate: {win_rate:.2f}%")
    return lucro_global_pct, win_rate

if __name__ == "__main__":
    print("==================================================")
    print("  TESTE DE ROBUSTEZ TEMPORAL (STRESS TEST)")
    print("==================================================")

    capital_total_inicial = len(todos_ativos) * 1000.0

    # Teste 1: Longo Prazo (5 Anos) - O "Benchmark"
    res_5y = executar_simulacao("DUAL", "5y")

    # Teste 2: O Desafio Macro (2 Anos - 2022/2023 - Juros Altos)
    res_2y = executar_simulacao("DUAL", "2y")

    # Teste 3: Regime Atual (1 Ano)
    res_1y = executar_simulacao("DUAL", "1y")

    print("\n" + "="*50)
    print("  RESULTADOS DA PROVA DE ROBUSTEZ")
    print("="*50)
    print(f"5 ANOS (Cíclico):  Lucro {res_5y[0]:.2f}% | Win Rate {res_5y[1]:.2f}%")
    print(f"2 ANOS (Bearish):  Lucro {res_2y[0]:.2f}% | Win Rate {res_2y[1]:.2f}%")
    print(f"1 ANO  (Moderno):  Lucro {res_1y[0]:.2f}% | Win Rate {res_1y[1]:.2f}%")
    print("="*50)
    print("Se o lucro for positivo em todos os períodos, o sistema é ROBUSTO.")
