import schedule
import time
import subprocess
import datetime
import logging
import os
import sys

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler("app.log", encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

# Caminho base do projeto
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ANALISADOR_PATH = os.path.join(BASE_DIR, "analisar.py")
NOTICIAS_PATH = os.path.join(BASE_DIR, "noticias.py")

def executar_analise():
    logging.info("A iniciar analisador principal...")
    try:
        resultado = subprocess.run([sys.executable, ANALISADOR_PATH], capture_output=True, text=True)
        if resultado.returncode == 0:
            logging.info("Analise concluida com sucesso!")
        else:
            logging.error("Erro na analise. Stdout: %s | Stderr: %s", resultado.stdout[-200:], resultado.stderr[-200:])
    except Exception as e:
        logging.error("Falha ao invocar analisar.py em %s: %s", ANALISADOR_PATH, str(e))

def executar_noticias():
    logging.info("A iniciar analise de noticias (AI)...")
    try:
        resultado = subprocess.run([sys.executable, NOTICIAS_PATH], capture_output=True, text=True)
        if resultado.returncode == 0:
            logging.info("Noticias analisadas com sucesso!")
        else:
            logging.error("Erro no script de noticias: %s", resultado.stderr)
    except Exception as e:
        logging.error("Falha ao invocar noticias.py em %s: %s", NOTICIAS_PATH, str(e))

logging.info("=" * 55)
logging.info("  SCHEDULER PROFISSIONAL INICIADO (Modo Servidor)")
logging.info("=" * 55)

schedule.every(4).hours.do(executar_analise)
schedule.every().day.at("14:00").do(executar_noticias)
schedule.every().day.at("22:00").do(executar_noticias)

logging.info("Tarefas agendadas. O bot esta agora ativo em background.")

executar_analise()

while True:
    try:
        schedule.run_pending()
        time.sleep(60)
    except KeyboardInterrupt:
        logging.info("Scheduler terminado manualmente.")
        break
    except Exception as e:
        logging.critical("Erro fatal no loop do scheduler: %s", str(e))
        time.sleep(60)