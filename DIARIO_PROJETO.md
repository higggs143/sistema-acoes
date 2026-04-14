# 📔 Diário do Projeto: Evolução do Sistema de Análise Institucional

Este documento serve como a **Memória Viva** da nossa colaboração. Regista as decisões técnicas e a evolução do código, permitindo que qualquer pessoa (ou tu no futuro) entenda a "alma" deste algoritmo.

---

## 🚀 A Evolução: De Excel a Hedge Fund
O projeto começou como um dashboard de portfólio para a XTB e evoluiu para um sistema de análise quantitativa autónomo preparado para servidores.

### Fase 1: O Motor Core
- Implementação de indicadores clássicos: RSI, MACD, Bollinger, OBV e Médias Móveis.
- Introdução de Análise Fundamental automática (ROE, P/E, PEG).
- Cálculo de Valor Real via DCF (Discounted Cash Flow).

### Fase 2: Inteligência Artificial e Veto
- Integração com a Antigravity IA (Claude 3.5 Haiku) para ler notícias em tempo real.
- Sistema de "Veto": O bot cancela compras se detetar notícias de desastre corporativo iminente.

### Fase 3: Camada Institucional (A nossa sessão de hoje)
Adicionámos filtros de alta precisão para reduzir sinais falsos:
- **Money Flow Index (MFI)**: Filtra movimentos de preço sem volume real.
- **Volatility Squeeze**: Identifica explosões de momentum antes de acontecerem.
- **Ichimoku Cloud**: Confirmação tripla de tendência.
- **Market Regime Filter**: O bot observa o S&P 500 (SPY) e só ataca quando o mercado global está saudável.

---

## 🛠️ Especificações Técnicas

### 1. Filtro Global (The Trend Is Your Friend)
O sistema consulta o `SPY` (S&P 500). Se o preço estiver abaixo da **SMA 200**, o bot entra em "Modo Defensivo" e bloqueia sinais de compra agressivos.

### 2. Gestão de Risco ATR
O Stop Loss não é fixo. Ele adapta-se à volatilidade da ação usando o **ATR (Average True Range)**. Ações mais "nervosas" têm stops mais largos, evitando que sejas expulso de um trade cedo demais por causa de ruído.

---

## 📂 Estrutura de Ficheiros (Pronta para Servidor)
- `analisar.py`: O cérebro que toma decisões a cada 4 horas.
- `scheduler.py`: O coração que mantém o sistema a bater 24/7.
- `noticias.py`: O analista de sentimento que estuda os setores.
- `backtest.py`: A máquina do tempo para testar novas ideias.
- `setup_servidor.bat`: O instalador automático para o teu pai usar no servidor Windows.

---

## 🛡️ Notas de Segurança e Manutenção
- **Secrets**: Todas as chaves API devem estar no ficheiro `.env`. Nunca as metas diretamente no código.
- **Logs**: Se o Telegram parar de enviar mensagens, verifica o ficheiro `app.log`. Ele contém todo o histórico de pensamentos do bot.

---

**Sessão Finalizada em: 09/04/2026**
*Este diário foi criado para preservar a essência da nossa conversa e garantir que o conhecimento não se perde.*
