import yfinance as yf
import pandas as pd
import numpy as np

def calcular_rsi(precos, periodo=14):
    delta = precos.diff()
    ganho = delta.where(delta > 0, 0).rolling(periodo).mean()
    perda = -delta.where(delta < 0, 0).rolling(periodo).mean()
    rs = ganho / perda
    return 100 - (100 / (1 + rs))

def testar_parametros(dados, rsi_c, rsi_v, sl):
    capital_inicial = 10000.0
    capital = capital_inicial
    posicao = 0
    preco_media_compra = 0
    max_preco = 0
    trades_vencedores = 0
    trades_perdedores = 0

    for i in range(200, len(dados)):
        dia = dados.iloc[i]
        rsi = dia["RSI"]
        preco = dia["Close"]
        obv_positivo = dia["OBV"] > dia["OBV_MA"]
        
        if posicao == 0:
            if rsi < rsi_c and obv_positivo and preco > dia["MM200"]:
                posicao = capital / preco
                capital = 0
                preco_media_compra = preco
        elif posicao > 0:
            lucro_pct = (preco - preco_media_compra) / preco_media_compra
            
            # Saída Precision: Alvo Fixo ou Stop Fixo
            if rsi > rsi_v or lucro_pct <= -sl:
                capital = posicao * preco
                posicao = 0
                if lucro_pct > 0: trades_vencedores += 1
                else: trades_perdedores += 1

    if posicao > 0:
        capital = posicao * dados.iloc[-1]["Close"]
        
    return ((capital - capital_inicial) / capital_inicial) * 100, trades_vencedores, trades_perdedores

    if posicao > 0:
        capital = posicao * dados.iloc[-1]["Close"]
        
    return ((capital - capital_inicial) / capital_inicial) * 100, trades_vencedores, trades_perdedores

def otimizar(simbolo):
    print(f"[{simbolo}] A descarregar e a tentar mais de 100 simulacoes matematicas...")
    dados = yf.Ticker(simbolo).history(period="5y")
    dados["RSI"] = calcular_rsi(dados["Close"])
    dados["MM200"] = dados["Close"].rolling(200).mean()
    dados["OBV"] = (np.sign(dados["Close"].diff()) * dados["Volume"]).fillna(0).cumsum()
    dados["OBV_MA"] = dados["OBV"].rolling(20).mean()
    
    melhor_lucro = -9999
    melhores_params = {}
    
    list_rsi_c = [40, 45, 50, 55]
    list_rsi_v = [65, 70, 75]
    list_sl = [0.10, 0.15, 0.20]
    
    for r_c in list_rsi_c:
         for r_v in list_rsi_v:
             for sl in list_sl:
                 lucro, gains, perdas = testar_parametros(dados, r_c, r_v, sl)
                 if lucro > melhor_lucro:
                     melhor_lucro = lucro
                     melhores_params = {'rsi_compra': r_c, 'rsi_venda': r_v, 'stop_loss': sl, 'ganhos': gains, 'perdas': perdas}

    print(f"===============================")
    print(f"  RESULTADO OTIMIZADO: {simbolo}")
    print(f"===============================")
    print(f" Lucro Absoluto 5 Anos: {melhor_lucro:.2f}%")
    print(f" Metrica de Ganhos: {melhores_params['ganhos']} vitorias / {melhores_params['perdas']} derrotas")
    print(f" [ESTRATEGIA IDEAL A APLICAR]")
    print(f" -> Comprar se RSI for < {melhores_params['rsi_compra']}")
    print(f" -> Vender se RSI for > {melhores_params['rsi_venda']}")
    print(f" -> Stop Loss maximo: {melhores_params['stop_loss']*100}%\n")

if __name__ == "__main__":
    print("="*50)
    print(" MOTOR DE INTELIGENCIA QUANTITATIVA POR FORÇA BRUTA")
    print("="*50)
    otimizar("AAPL")
    otimizar("MSFT")
    otimizar("NVDA")
